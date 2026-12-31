"""The command analysis package decides on findings and command text alone, without the services that run analyzers."""

import subprocess
import sys

import pytest

import tests.support.isolated_environment  # noqa: F401, I001 - before any app import
from app.services import execution_runtime, security_analyzer
from app.services.command_analysis import contract
from app.services.command_analysis.command_text import command_text_and_tokens
from app.services.command_analysis.contract import SecurityAnalyzerFinding
from app.services.command_analysis.decision import action_rank, report_from_findings
from app.services.command_analysis.segments import shell_command_segments


def _finding(analyzer: str, action: str, risk_level: str) -> SecurityAnalyzerFinding:
    return SecurityAnalyzerFinding(analyzer, action, risk_level, f"{analyzer} reason", {})


def test_the_strictest_action_decides_then_the_highest_risk():
    findings = [_finding("a", "allow", "critical"), _finding("b", "review", "high"),
                _finding("c", "deny", "medium"), _finding("d", "deny", "critical")]
    report = report_from_findings(findings, ["a", "b", "c", "d"])
    assert (report.action, report.risk_level, report.reason) == ("deny", "critical", "d reason")
    assert report.findings == findings and report.analyzer_chain == ["a", "b", "c", "d"]


def test_the_first_finding_decides_a_tie():
    report = report_from_findings([_finding("a", "review", "high"), _finding("b", "review", "high")], ["a", "b"])
    assert report.reason == "a reason"


def test_allowed_findings_report_the_highest_risk():
    report = report_from_findings([_finding("a", "allow", "low"), _finding("b", "allow", "medium")], ["a", "b"])
    assert (report.action, report.risk_level, report.reason) == ("allow", "medium", "b reason")


def test_no_finding_is_an_explicit_low_risk_allow():
    report = report_from_findings([], ["exec_policy"])
    assert (report.action, report.risk_level, report.findings) == ("allow", "low", [])
    assert report.reason == "No security analyzers were active for this request."


@pytest.mark.parametrize(("action", "rank"), [("deny", 3), (" Review ", 2), ("allow", 1), ("", 1)])
def test_action_rank(action, rank):
    assert action_rank(action) == rank


def test_the_public_analyzer_surface_is_the_same_contract():
    for name in ("AVAILABLE_SECURITY_ANALYZERS", "DEFAULT_SECURITY_ANALYZER_CHAIN", "SecurityAnalysisReport",
                 "SecurityAnalyzerFinding", "list_security_analyzer_options", "normalize_security_analyzer_chain"):
        assert getattr(security_analyzer, name) is getattr(contract, name)


def test_command_text_rules():
    assert command_text_and_tokens(" ls 'a b' ") == ("ls 'a b'", ["ls", "a b"])
    assert command_text_and_tokens(["ls", "a b"]) == ("ls a b", ["ls", "a b"])
    assert [segment.words for segment in shell_command_segments("make a && ls > out") or []] == [("make", "a"), ("ls",)]
    assert shell_command_segments("echo 'open") is None


@pytest.mark.parametrize(("raw", "chain"), [
    ("", contract.DEFAULT_SECURITY_ANALYZER_CHAIN), (None, contract.DEFAULT_SECURITY_ANALYZER_CHAIN),
    ('["LLM_RISK", "unknown", "llm_risk"]', ["llm_risk"]), ("secret_access, exec_policy", ["secret_access", "exec_policy"]),
    ("{}", contract.DEFAULT_SECURITY_ANALYZER_CHAIN), (("exec_policy",), ["exec_policy"]),
])
def test_chain_normalization(raw, chain):
    assert contract.normalize_security_analyzer_chain(raw) == chain


_FORBIDDEN = ("app.services.security_analyzer", "app.services.system_config", "app.services.model_gateway",
              "app.services.agent_gateway", "app.services.run_capability", "app.tools")


@pytest.mark.parametrize("module", [
    "app.services.command_analysis.decision", "app.services.command_analysis.segments", execution_runtime.__name__,
])
def test_a_fresh_process_loads_no_higher_service(module):
    code = (f"import sys, {module}\n"
            f"print([name for name in sys.modules if name.startswith({_FORBIDDEN!r})])")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=True)
    assert result.stdout.strip().splitlines()[-1] == "[]"
