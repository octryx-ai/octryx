from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import durable_process_runtime
from app.services.durable_process_output import MAX_PROCESS_OUTPUT_CHARS, process_output_tails


@pytest.mark.parametrize("long_stream", ["stdout", "stderr"])
def test_a_cut_of_either_stream_marks_the_output_truncated(long_stream):
    streams = {"stdout": b"short", "stderr": b"short"}
    streams[long_stream] = b"\n".join([b"first line", *[b"filler"] * MAX_PROCESS_OUTPUT_CHARS, b"last line"])

    tails = process_output_tails(**streams)

    assert tails.truncated is True
    cut = getattr(tails, long_stream)
    assert len(cut) == MAX_PROCESS_OUTPUT_CHARS and cut.endswith("last line")
    assert {tails.stdout, tails.stderr} - {cut} == {"short"}


def test_short_output_is_kept_whole():
    tails = process_output_tails(b"out", b"")

    assert (tails.stdout, tails.stderr, tails.truncated) == ("out", "", False)


@pytest.mark.asyncio
@pytest.mark.parametrize(("requested", "bounded"), [(0, 1), (60, 60), (10**9, 8 * 60 * 60), ("invalid", 3600)])
async def test_the_stored_timeout_is_bounded(db, tmp_path, monkeypatch, requested, bounded):
    async def refuse(**_kwargs):
        raise OSError("synthetic spawn failure")

    monkeypatch.setattr(durable_process_runtime, "spawn_persistent_stdio_process", refuse)

    record = await durable_process_runtime.start_runtime_process(
        db, command=["true"], cwd=tmp_path, workspace_root=tmp_path, timeout_seconds=requested)

    assert (record["status"], record["timeout_seconds"]) == ("failed", bounded)


@pytest.mark.asyncio
@pytest.mark.parametrize(("exit_code", "status"), [(0, "completed"), (3, "failed"), (None, "failed")])
async def test_the_exit_code_decides_the_final_status(monkeypatch, exit_code, status):
    stored: list[dict] = []

    async def persist(_process_id, **facts):
        stored.append(facts)

    async def communicate():
        return b"out", b"err"

    monkeypatch.setattr(durable_process_runtime, "_persist_process_completion", persist)

    await durable_process_runtime._watch_process(
        "process-1", SimpleNamespace(communicate=communicate, returncode=exit_code), 5)

    assert [(facts["status"], facts["exit_code"]) for facts in stored] == [(status, exit_code)]
