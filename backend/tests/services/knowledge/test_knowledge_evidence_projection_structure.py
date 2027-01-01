"""Structural guarantees of the projection slice: no create_task dispatch, no process beyond the Git client, and the registered lexical statements as the only retrieval path."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from app.services import knowledge as evidence_package
from app.services.knowledge.evidence_index.operations import (
    SEARCH_EVIDENCE_LEXICAL,
    SEARCH_EVIDENCE_LEXICAL_PAIR,
)
from tests.services.knowledge.knowledge_process_scan_support import ImportedNames, process_references


def test_the_slice_never_dispatches_with_create_task_and_spawns_no_subprocess():
    package = Path(inspect.getfile(evidence_package)).parent
    sources = sorted(package.rglob("*.py"))
    assert sources
    # The Source Sync Git client starts ``git`` at exactly one place; nothing else starts a process.
    managed_processes = {"sources/sync/git_clone.py": ["asyncio.create_subprocess_exec"]}
    found_processes: dict[str, list[str]] = {}
    # The projection worker, the Source Sync scheduler, the structured build runner (owned by the projection
    # worker) and the retention reconcile worker each own exactly one managed task.
    managed_workers = {"projection/worker.py", "sources/sync/scheduler.py", "structured/build_runner.py",
                       "retention/scheduled.py"}
    managed_worker_task_calls = 0
    # The local query embedder's warm-up: the application lifespan starts it once in the
    # background on the running loop so the first search does not pay the model load; it dispatches nothing.
    lifespan_warmups = {"embedding/warmup.py"}
    lifespan_warmup_tasks = 0
    # The evaluation CLIs (retrieval; change typing; the Library evaluation's ``capture``) are
    # operator entry points: each ``__main__`` runs one event loop.
    operator_entries = {"eval/run.py", "eval/change_typing.py", "eval/library_run.py"}
    operator_entry_loops = 0
    for path in sources:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.add(node.module)
        # ``os`` itself is allowed: the runtime reads os.environ. Process spawning
        # is excluded by the modules below plus the resolved process references.
        assert not modules & {"subprocess", "multiprocessing", "shlex", "pty", "asyncio.subprocess"}, path.name
        relative = path.relative_to(package).as_posix()
        if processes := process_references(tree):
            found_processes[relative] = processes
        names = ImportedNames(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            resolved = names.resolve(node.func)
            if "asyncio.run" in resolved:
                assert relative in operator_entries, f"{relative} runs an event loop"
                operator_entry_loops += 1
                continue
            creates_task = isinstance(node.func, ast.Attribute) and node.func.attr == "create_task"
            if not creates_task and "asyncio.create_task" not in resolved:
                continue
            if relative in managed_workers and "asyncio.create_task" in resolved:
                managed_worker_task_calls += 1
                continue
            receiver = getattr(node.func, "value", None)
            assert (
                relative in lifespan_warmups
                and isinstance(receiver, ast.Call)
                and getattr(receiver.func, "attr", None) == "get_running_loop"
            ), f"{relative} dispatches with create_task"
            lifespan_warmup_tasks += 1
    assert found_processes == managed_processes
    assert managed_worker_task_calls == len(managed_workers)
    assert operator_entry_loops == len(operator_entries)
    assert lifespan_warmup_tasks == len(lifespan_warmups)


def test_the_registered_lexical_statements_are_the_only_retrieval_path():
    from app.services.knowledge.retrieval import index_query_store, lexical_recall

    plan_source = inspect.getsource(lexical_recall)
    adapter_source = inspect.getsource(index_query_store)
    # The plan names the registry constants; neither module holds statement text.
    assert "SEARCH_EVIDENCE_LEXICAL" in plan_source and "SEARCH_EVIDENCE_LEXICAL_PAIR" in plan_source
    assert SEARCH_EVIDENCE_LEXICAL == "search_evidence_lexical_v2"
    assert SEARCH_EVIDENCE_LEXICAL_PAIR == "search_evidence_lexical_pair_v2"
    for source in (plan_source, adapter_source):
        assert "SELECT " not in source
        # No fallback import anywhere on the retrieval path.
        for legacy in ("knowledge_chunking", "knowledge_graph", "knowledge_embedding", "legacy_query_store"):
            assert legacy not in source
