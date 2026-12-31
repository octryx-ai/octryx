import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# A shell command judged by a tool's name of its own: a comparison with "Bash"/"Monitor", a set of them, or a
# name constant. Every judge asks ``shell_command`` / ``runs_shell`` instead, so a new shell tool cannot slip past one.
NAME_READ = re.compile(r'(?:==|!=)\s*"(?:Bash|Monitor)"|"(?:Bash|Monitor)"\s*(?:==|!=)|\{\s*"(?:Bash|Monitor)"'
                       r'|"(?:Bash|Monitor)"\s*\}|in\s*\(\s*"(?:Bash|Monitor)"|\bBASH_TOOL\w*\b|\bSHELL(?:_LIKE)?_TOOLS\b'
                       r'|\bSHELL_LIKE\b|^\s*\w+\s*(?::[^=]+)?=\s*"(?:Bash|Monitor)"\s*(?:#.*)?$')
OWNERS = {"backend/app/services/gateway_contract/shell_tools.py", "clients/octryx-claude/octryx_claude/shell_tools.py"}
# Only names, no command read: a client permission's text and a skill's allowed tools turned into policy.
NAME_ONLY = {"backend/app/services/agent_gateway/cedar_rules.py", "backend/app/services/skill_catalog/readiness.py"}

def _sources() -> list[Path]:
    return [*sorted((ROOT / "backend/app").rglob("*.py")),
            *sorted((ROOT / "clients/octryx-claude/octryx_claude").rglob("*.py"))]


def test_no_judge_reads_a_shell_command_by_a_tool_name_of_its_own():
    found = []
    for path in _sources():
        relative = path.relative_to(ROOT).as_posix()
        if relative in OWNERS | NAME_ONLY:
            continue
        found += [f"{relative}:{number}: {line.strip()}" for number, line in
                  enumerate(path.read_text(encoding="utf-8").splitlines(), 1) if NAME_READ.search(line)]
    assert not found, "read the command through shell_command / runs_shell:\n" + "\n".join(found)


def test_the_exceptions_still_name_tools():
    assert all(NAME_READ.search((ROOT / relative).read_text(encoding="utf-8")) for relative in NAME_ONLY)
