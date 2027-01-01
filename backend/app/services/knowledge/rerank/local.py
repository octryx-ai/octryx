"""Opt-in MiniLM cross-encoder. Only operator-mounted files and one CPU worker per process."""

from __future__ import annotations

import asyncio
import hashlib
import math
from collections import deque
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock
from time import monotonic

from ..embedding.port import EmbeddingError, EmbeddingState
from .bedrock import RerankScore
from .catalog import RerankerSpec

DIRECTORY_ENV = "OCTRYX_KNOWLEDGE_RERANKER_DIR"
MODEL = "model_quantized.onnx"
TOKENIZER = "tokenizer.json"
# cross-encoder/ms-marco-MiniLM-L-6-v2, revision 233902d25c440f23af6f7d6e94d2946bac0bee0a
_VOCABULARY_SHA256 = "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66"
_SHA256 = {
    MODEL: "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
    TOKENIZER: _VOCABULARY_SHA256,
}
BATCH_SIZE = 4
MAX_TOKENS = 256
_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="knowledge-rerank")
# Admit a small burst during model startup. Inference stays serial and a cancelled job retains its slot until done.
MAX_SUBMITTED = 4
_SLOTS = BoundedSemaphore(MAX_SUBMITTED)
# Further requests wait on the event loop, first come first served. Past either bound they get ``reranker_busy``.
MAX_WAITING = 6
SLOT_WAIT_SECONDS = 5.0
SLOT_POLL_SECONDS = 0.01
_WAITING: deque[object] = deque()
_WAITING_LOCK = Lock()


def artifact_directory(environ: Mapping[str, str]) -> Path:
    path = Path(str(environ.get(DIRECTORY_ENV) or "").strip())
    if not path.is_absolute() or not all((path / name).is_file() for name in (MODEL, TOKENIZER)):
        raise EmbeddingError(EmbeddingState.NEEDS_CONFIGURATION, "reranker_artifacts_missing")
    if not all(find_spec(package) is not None for package in ("onnxruntime", "tokenizers", "numpy")):
        raise EmbeddingError(EmbeddingState.NEEDS_CONFIGURATION, "reranker_runtime_missing")
    return path


def _verified(path: Path) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(32 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != _SHA256[path.name]:
        raise EmbeddingError(EmbeddingState.NEEDS_CONFIGURATION, "reranker_artifact_mismatch")
    return data


@lru_cache(maxsize=1)
def _load(path: Path):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_str(_verified(path / TOKENIZER).decode())
    tokenizer.enable_truncation(max_length=MAX_TOKENS)
    tokenizer.no_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.log_severity_level = 4
    session = ort.InferenceSession(_verified(path / MODEL), sess_options=options, providers=["CPUExecutionProvider"])
    return tokenizer, session


def _batch(tokenizer, session, query, documents):
    import numpy as np

    pairs = [tokenizer.encode(query, text) for text in documents]
    size = max(len(item.ids) for item in pairs)
    fields = {"input_ids": "ids", "attention_mask": "attention_mask", "token_type_ids": "type_ids"}
    inputs = {}
    for entry in session.get_inputs():
        values = np.zeros((len(pairs), size), dtype=np.int64)
        for index, item in enumerate(pairs):
            values[index, :len(item.ids)] = getattr(item, fields[entry.name])
        inputs[entry.name] = values
    logits = session.run(["logits"], inputs)[0]
    if logits.shape != (len(documents), 1) or not np.isfinite(logits).all():
        raise EmbeddingError(EmbeddingState.CONTRACT_VIOLATION, "reranker_logits_invalid")
    return [1.0 / (1.0 + math.exp(-max(-60.0, float(row[0])))) for row in logits]


async def _acquire_slot() -> BoundedSemaphore:
    slots = _SLOTS
    ticket = object()
    with _WAITING_LOCK:
        if not _WAITING and slots.acquire(blocking=False):
            return slots
        if len(_WAITING) >= MAX_WAITING:
            raise EmbeddingError(EmbeddingState.LIMIT_EXCEEDED, "reranker_busy")
        _WAITING.append(ticket)
    try:
        deadline = monotonic() + SLOT_WAIT_SECONDS
        while (remaining := deadline - monotonic()) > 0:
            await asyncio.sleep(min(SLOT_POLL_SECONDS, remaining))
            with _WAITING_LOCK:
                if _WAITING[0] is ticket and slots.acquire(blocking=False):
                    return slots
        raise EmbeddingError(EmbeddingState.LIMIT_EXCEEDED, "reranker_busy")
    finally:
        with _WAITING_LOCK:
            _WAITING.remove(ticket)


class LocalReranker:
    def __init__(self, spec: RerankerSpec, directory: Path) -> None:
        self.spec = spec
        self._directory = directory

    def _score(self, query: str, documents: list[str], abandoned: Event) -> list[RerankScore]:
        if abandoned.is_set():
            return []
        try:
            tokenizer, session = _load(self._directory)
            scores = []
            for start in range(0, len(documents), BATCH_SIZE):
                if abandoned.is_set():
                    return []  # The caller is gone: nobody reads this, and the next request can start.
                batch = documents[start:start + BATCH_SIZE]
                values = _batch(tokenizer, session, query, batch)
                scores.extend(RerankScore(start + offset, value) for offset, value in enumerate(values))
            return sorted(scores, key=lambda item: (-item.relevance, item.index))
        except EmbeddingError:
            raise
        except Exception:
            raise EmbeddingError(EmbeddingState.UNAVAILABLE, "reranker_local_unavailable") from None

    async def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        if not query.strip() or not 0 < len(documents) <= self.spec.max_documents:
            raise EmbeddingError(EmbeddingState.LIMIT_EXCEEDED, "rerank_batch")
        clipped = [document[:self.spec.max_document_chars] for document in documents]
        slots = await _acquire_slot()
        abandoned = Event()
        # No await between taking the slot and handing its release to the worker future.
        try:
            future = _WORKER.submit(self._score, query[:1024], clipped, abandoned)
        except RuntimeError:
            slots.release()
            raise EmbeddingError(EmbeddingState.UNAVAILABLE, "reranker_local_unavailable") from None
        future.add_done_callback(lambda _: slots.release())
        try:
            # Shielded: cancelling the worker future would free its slot while the executor still queues the job.
            return await asyncio.shield(asyncio.wrap_future(future))
        except asyncio.CancelledError:
            abandoned.set()
            raise
