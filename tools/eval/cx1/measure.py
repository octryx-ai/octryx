"""The context pack measurement: each task with an agent (`claude -p`, or the stub), plain and with the pack a given
launcher builds, in a throwaway worktree at the task's base commit; tool calls before the first edit, tokens and recall."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "frozen.json"
ARMS = ("plain", "pack")
TOOLS = ("Read Grep Glob Edit Write MultiEdit Bash(ls:*) Bash(rg:*) Bash(grep:*) Bash(find:*) Bash(cat:*) "
         "Bash(sed -n:*) Bash(head:*) Bash(git diff:*) Bash(git log:*) Bash(git show:*)")
TAIL = ("\n\nMake the change in this repository's {area} (code only; no tests, no CHANGELOG). Do not run tests "
        "or any build. Stop when the change is written.")
EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SEARCH_BASH = ("rg ", "grep ", "find ", "ls ", "cat ", "sed -n", "head ", "git log", "git show")
PATH = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]+\.(?:py|pyi|ts|tsx|js|jsx|mjs|cjs))(?::\d+)?")
METRICS = ("tools_before_edit", "search_before_edit", "input_tokens", "duration_s", "tools_total")
# The plan's acceptance (WP-MAP-PLAN, "How we measure it"): at least 20 % fewer calls before the first edit than
# plain over the tasks, no task more than 2 calls worse than plain, recall at least the baseline pack's.
CALLS_RATIO, WORSE_BY = 0.8, 2


def repo_root() -> Path:
    return Path(git(HERE, "rev-parse", "--show-toplevel").strip())


def git(where: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=True).stdout


def frozen_problems() -> list[str]:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    found = []
    for name, digest in frozen["files"].items():
        actual = hashlib.sha256((HERE / name).read_bytes()).hexdigest()
        if actual != digest:
            found.append(f"{name} changed since it was frozen on {frozen['frozen_on']}")
    return found


def load_tasks(path: Path) -> list[dict[str, Any]]:
    return list(json.loads(path.read_text(encoding="utf-8"))["tasks"])


def load_pack(launcher: Path):
    # One launcher per process: the measured package is imported from the given checkout, never the installed one.
    sys.path.insert(0, str(launcher))
    module = importlib.import_module("octryx_claude.context_pack")
    if not Path(module.__file__).resolve().is_relative_to(launcher.resolve()):
        raise SystemExit(f"octryx_claude was imported from {module.__file__}, not from {launcher}")
    return module


def ensure_worktree(root: Path, worktree: Path) -> Path:
    if not (worktree / ".git").exists():
        git(root, "worktree", "add", "--detach", str(worktree), "HEAD")
    return worktree


def checkout(worktree: Path, base: str) -> None:
    git(worktree, "reset", "-q", "--hard")
    git(worktree, "clean", "-fdq")
    git(worktree, "checkout", "-q", "--detach", base)


def task_text(task: dict[str, Any]) -> str:
    return f"Task: {task['title']}\n\n{task['description']}" + TAIL.format(area=task.get("area", "backend"))


def pack_paths(text: str, event: dict[str, Any] | None) -> list[str]:
    named = (event or {}).get("paths")
    if isinstance(named, list):
        return sorted({str(path) for path in named})
    return sorted({match.group(1) for match in PATH.finditer(text or "")})


def recall(task: dict[str, Any], paths: list[str]) -> dict[str, Any]:
    real = list(task.get("real") or [])
    return {"primary": task.get("primary") in paths,
            "real": round(sum(1 for path in real if path in paths) / len(real), 2) if real else 0.0}


def build_pack(context_pack, state: Path, worktree: Path, task: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    request = {"item": task, "app_folder": task.get("folder", "backend"), "phase": task["id"]}
    return context_pack.build(state, str(worktree), request)


def metrics(log: Path) -> dict[str, Any]:
    tools, result = [], {}
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if item.get("type") == "assistant":
            for block in item.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    tools.append((block["name"], json.dumps(block.get("input", {}))[:200]))
        if item.get("type") == "result":
            result = item
    first = next((index for index, (name, _input) in enumerate(tools) if name in EDITS), len(tools))
    search = sum(1 for name, data in tools[:first] if name in ("Grep", "Glob", "Read") or (
        name == "Bash" and any(word in data for word in SEARCH_BASH)))
    usage = result.get("usage", {})
    tokens = sum(int(usage.get(key) or 0) for key in ("input_tokens", "cache_read_input_tokens",
                                                      "cache_creation_input_tokens"))
    return {"tools_before_edit": first, "search_before_edit": search, "tools_total": len(tools),
            "edited": first < len(tools), "input_tokens": tokens, "output_tokens": int(usage.get("output_tokens") or 0),
            "duration_s": round((result.get("duration_ms") or 0) / 1000, 1), "turns": result.get("num_turns"),
            "cost_usd": result.get("total_cost_usd")}


def run_agent(agent: str, prompt: str, worktree: Path, log: Path, model: str) -> None:
    if agent == "stub":
        spec = importlib.util.spec_from_file_location("cx1_stub_agent", HERE / "stub_agent.py")
        stub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(stub)
        stub.run(prompt, worktree, log)
        return
    with log.open("w") as out:
        subprocess.run(["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose",
                        "--permission-mode", "acceptEdits", "--allowedTools", TOOLS, "--max-turns", "40"],
                       cwd=worktree, stdout=out, stderr=subprocess.STDOUT, timeout=1200, check=False)


def measure(args: argparse.Namespace) -> dict[str, Any]:
    problems = frozen_problems()
    if problems and not args.allow_unfrozen:
        raise SystemExit("frozen task files changed:\n" + "\n".join(problems))
    root = repo_root()
    tasks = load_tasks(Path(args.tasks))
    context_pack = load_pack(Path(args.launcher))
    worktree = ensure_worktree(root, Path(args.worktree).expanduser())
    out = Path(args.out)
    logs = out.with_suffix("")
    logs.mkdir(parents=True, exist_ok=True)
    results = json.loads(out.read_text()) if out.exists() else {}
    results["meta"] = {"launcher": str(Path(args.launcher).resolve()), "agent": args.agent, "model": args.model,
                       "launcher_commit": git(Path(args.launcher), "rev-parse", "HEAD").strip(),
                       "tasks": str(args.tasks), "frozen": not problems, "runs": args.runs}
    packs, runs = results.setdefault("packs", {}), results.setdefault("runs", {})
    with tempfile.TemporaryDirectory() as state:
        for task in tasks:
            checkout(worktree, task["base"])
            text, event = build_pack(context_pack, Path(state), worktree, task)
            packs[task["id"]] = {"paths": pack_paths(text, event), "chars": len(text),
                                 "confident": bool(text), "recall": recall(task, pack_paths(text, event)),
                                 "text": text}
            for rep in range(args.runs):
                for arm in (ARMS if rep % 2 == 0 else ARMS[::-1]):
                    key = f"{task['id']}/{arm}/{rep}"
                    if key in runs or arm not in args.arms:
                        continue
                    checkout(worktree, task["base"])
                    prompt = task_text(task)
                    if arm == "pack" and text:
                        prompt = f"{text}\n\n{context_pack.FOLLOWS}\n\n{prompt}"
                    log = logs / f"{task['id']}-{arm}-{time.time_ns()}.jsonl"
                    started = time.time()
                    run_agent(args.agent, prompt, worktree, log, args.model)
                    found = metrics(log)
                    found["wall_s"] = round(time.time() - started, 1)
                    found["diff_files"] = git(worktree, "diff", "--name-only").split()
                    runs[key] = found
                    out.write_text(json.dumps(results, indent=1))
    out.write_text(json.dumps(results, indent=1))
    return results


def medians(results: dict[str, Any]) -> dict[tuple[str, str], dict[str, float]]:
    rows: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for key, value in results.get("runs", {}).items():
        task, arm, _rep = key.split("/")
        rows.setdefault((task, arm), []).append(value)
    return {row: {metric: statistics.median(value[metric] for value in values) for metric in METRICS}
            for row, values in rows.items()}


def acceptance(candidate: dict[str, Any], baseline: dict[str, Any] | None) -> dict[str, Any]:
    found = medians(candidate)
    tasks = sorted({task for task, _arm in found})
    plain = sum(found[(task, "plain")]["tools_before_edit"] for task in tasks if (task, "plain") in found)
    pack = sum(found[(task, "pack")]["tools_before_edit"] for task in tasks if (task, "pack") in found)
    worse = [task for task in tasks if (task, "plain") in found and (task, "pack") in found
             and found[(task, "pack")]["tools_before_edit"] - found[(task, "plain")]["tools_before_edit"] > WORSE_BY]
    hits = sum(1 for pack_ in candidate.get("packs", {}).values() if pack_["recall"]["primary"])
    base_hits = sum(1 for pack_ in (baseline or {}).get("packs", {}).values() if pack_["recall"]["primary"])
    checks = {"calls_before_edit": {"plain": plain, "pack": pack, "ok": bool(plain) and pack <= CALLS_RATIO * plain},
              "no_task_worse_than_plain": {"worse": worse, "ok": not worse},
              "recall": {"pack": hits, "baseline": base_hits if baseline else None,
                         "ok": baseline is None or hits >= base_hits}}
    return {"checks": checks, "ok": all(check["ok"] for check in checks.values())}


def report(results: dict[str, Any], baseline: dict[str, Any] | None) -> str:
    lines = [f"agent {results['meta']['agent']}, launcher {results['meta']['launcher_commit'][:10]}, "
             f"frozen {results['meta']['frozen']}"]
    for task, pack in sorted(results.get("packs", {}).items()):
        lines.append(f"{task} pack: {pack['chars']} chars, primary {'in' if pack['recall']['primary'] else 'not in'} "
                     f"pack, real recall {pack['recall']['real']}")
    for (task, arm), values in sorted(medians(results).items()):
        lines.append(f"{task} {arm} | " + " | ".join(f"{metric} {values[metric]}" for metric in METRICS))
    lines.append("acceptance " + json.dumps(acceptance(results, baseline)))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run")
    run_parser.add_argument("--launcher", required=True, help="a checkout's clients/octryx-claude")
    run_parser.add_argument("--tasks", default=str(HERE / "tasks" / "f4_f9.json"))
    run_parser.add_argument("--runs", type=int, default=5)
    run_parser.add_argument("--agent", choices=("claude", "stub"), default="claude")
    run_parser.add_argument("--model", default="sonnet")
    run_parser.add_argument("--arms", default=",".join(ARMS))
    run_parser.add_argument("--worktree", default=os.environ.get("CX1_WORKTREE")
                            or str(Path(tempfile.gettempdir()) / "octryx-cx1-eval"))
    run_parser.add_argument("--out", required=True)
    run_parser.add_argument("--allow-unfrozen", action="store_true")
    report_parser = sub.add_parser("report")
    report_parser.add_argument("results")
    report_parser.add_argument("--baseline")
    args = parser.parse_args(argv)
    if args.command == "run":
        args.arms = tuple(arm for arm in args.arms.split(",") if arm in ARMS)
        print(report(measure(args), None))
        return 0
    baseline = json.loads(Path(args.baseline).read_text()) if args.baseline else None
    print(report(json.loads(Path(args.results).read_text()), baseline))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
