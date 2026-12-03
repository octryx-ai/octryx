"""The flow generation measurement: each frozen case through the product's own attempt loop
(`app.services.flows.generation.attempt_line`), with `claude -p` (a signed-in claude CLI, no tools, one model) answering
the product's system prompt and message, then scored against the case's expectation."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2] / "backend"


def _frozen(cases: str) -> dict[str, Any]:
    frozen = json.loads((HERE / "frozen.json").read_text())
    for name, digest in frozen["files"].items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"{name} changed since it was frozen; a case is dropped and named, never edited")
    return json.loads((HERE / cases).read_text())


def _import_backend() -> Any:
    # Only to import the product's prompt and loop: throwaway settings, no database is opened, no key is read.
    os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))
    os.environ.setdefault("ENCRYPTION_KEY", secrets.token_urlsafe(32))
    os.environ.setdefault("FORCE_SECURE_AUTH_COOKIES", "true")
    sys.path.insert(0, str(BACKEND))
    from app.services.flows import generation

    return generation


def claude_ask(model: str):
    from app.services.workflow_runs.review.model import answer_object

    async def ask(system: str, message: str) -> Any:
        done = await asyncio.to_thread(subprocess.run, [
            "claude", "-p", message, "--system-prompt", system, "--tools", "", "--model", model,
            "--output-format", "json"], capture_output=True, text=True, timeout=300, check=False)
        try:
            text = json.loads(done.stdout).get("result") or ""
        except ValueError:
            text = ""
        return answer_object(text)

    return ask


def _cron_equal(got: str, want: str) -> bool:
    return got.lower().split() == want.lower().split()


def _when_misses(expect: dict[str, Any], when: list[dict[str, Any]]) -> list[str]:
    misses = []
    if "when_at_most" in expect and len(when) > expect["when_at_most"]:
        misses.append(f"{len(when)} triggers, at most {expect['when_at_most']}")
    if "when" not in expect:
        return misses
    wanted = expect["when"]
    if len(when) != len(wanted):
        misses.append(f"triggers {[item['type'] for item in when]} != {[item['type'] for item in wanted]}")
    for want in wanted:
        found = [item for item in when if item["type"] == want["type"]
                 and (not want.get("source") or item.get("source") == want["source"])]
        if not found:
            misses.append(f"no trigger {want['type']}{' from ' + want['source'] if want.get('source') else ''}")
        elif not any(set(want.get("filter_keys") or []) <= set(item.get("filter") or {}) for item in found):
            misses.append(f"{want['type']} not filtered by {want['filter_keys']}")
    return misses


def score(case: dict[str, Any], result: dict[str, Any]) -> list[str]:
    expect, misses = case["expect"], []
    blocks = result["blocks"]
    read = {block.get("source") for block in blocks if block.get("kind") == "gather"}
    kinds = [block["kind"] for block in blocks]
    if not result["valid"]:
        misses.append(f"invalid after {result['attempts']} attempts: {result['problem']}")
    if expect.get("no_blocks") and blocks:
        misses.append("blocks where none were expected")
    required, allowed = set(expect.get("required") or []), set(expect.get("allowed") or [])
    if required - read:
        misses.append(f"not read: {sorted(required - read)}")
    if (required or allowed or blocks) and read - required - allowed:
        misses.append(f"read too: {sorted(read - required - allowed)}")
    if required and "compose" not in kinds:
        misses.append("no brief written")
    approval = expect.get("approval", "any")
    if approval == "required" and "approval" not in kinds:
        misses.append("no approval")
    if approval == "none" and "approval" in kinds:
        misses.append("an approval nobody asked for")
    named = " | ".join(f"{gap['need']} {gap['missing']}".lower() for gap in result["gaps"])
    for word in expect.get("gaps") or []:
        if (word and word.lower() not in named) or (not word and not result["gaps"]):
            misses.append(f"gap not named: {word or '(any)'}")
    misses.extend(_when_misses(expect, result.get("when") or []))
    schedule, want = result.get("schedule"), expect.get("schedule")
    if want is None and "schedule" in expect and schedule:
        misses.append(f"a schedule nobody asked for: {schedule}")
    if want is True and not schedule:
        misses.append("no schedule")
    if isinstance(want, dict):
        if not schedule or not _cron_equal(schedule["cron"], want["cron"]):
            misses.append(f"schedule {schedule} != {want}")
        elif want.get("timezone") and schedule.get("timezone") != want["timezone"]:
            misses.append(f"timezone {schedule.get('timezone')} != {want['timezone']}")
    return misses


async def run(args: argparse.Namespace) -> None:
    frozen = _frozen(args.cases)
    generation = _import_backend()
    ask = claude_ask(args.model)
    sources = frozen["world"]["sources"]
    from app.services.flows.trigger_catalog import EventType

    def when_types(case: dict[str, Any]) -> list[EventType]:
        listed = [*frozen["world"].get("when_types", []), *([frozen["mail_type"]] if case.get("with_mail_type") else [])]
        return [EventType(item["type"], item["title"], item["subject_kind"], tuple(item["filterable"]),
                          item["external"], tuple(item["sources"])) for item in listed]

    rows = []
    for case in frozen["cases"]:
        if args.only and case["id"] not in args.only:
            continue
        for index in range(args.runs):
            started = time.monotonic()
            result = await generation.attempt_line(ask, description=case["description"], sources=sources,
                                                   when_types=when_types(case))
            misses = score(case, result)
            rows.append({"case": case["id"], "run": index + 1, "passed": not misses, "misses": misses,
                         "seconds": round(time.monotonic() - started, 1), "result": result})
            print(f"{case['id']} #{index + 1}: {'pass' if not misses else 'FAIL ' + '; '.join(misses)}", flush=True)
    Path(args.out).write_text(json.dumps({"model": args.model, "runs": args.runs, "rows": rows}, indent=2) + "\n")


def report(path: str) -> None:
    rows = json.loads(Path(path).read_text())["rows"]
    by_case: dict[str, list[bool]] = {}
    for row in rows:
        by_case.setdefault(row["case"], []).append(row["passed"])
    for case, passed in by_case.items():
        print(f"{case:28} {sum(passed)}/{len(passed)}")
    total = sum(row["passed"] for row in rows)
    print(f"pass rate {total}/{len(rows)} = {total / max(1, len(rows)):.0%}; "
          f"cases passing every run {sum(all(p) for p in by_case.values())}/{len(by_case)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--runs", type=int, default=3)
    run_parser.add_argument("--model", default="sonnet")
    run_parser.add_argument("--only", nargs="*")
    run_parser.add_argument("--out", required=True)
    run_parser.add_argument("--cases", default="cases.json", choices=["cases.json", "cases_when.json"])
    report_parser = commands.add_parser("report")
    report_parser.add_argument("path")
    args = parser.parse_args()
    if args.command == "run":
        asyncio.run(run(args))
    else:
        report(args.path)


if __name__ == "__main__":
    main()
