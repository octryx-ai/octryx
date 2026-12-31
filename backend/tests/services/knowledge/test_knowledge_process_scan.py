"""The process scan accepts in-process inference and still finds every way of starting a process."""

from __future__ import annotations

import ast
import inspect

import pytest

from app.services.knowledge.rerank import local
from tests.services.knowledge.knowledge_process_scan_support import process_references


def test_the_local_reranker_inference_is_not_a_process():
    source = inspect.getsource(local)
    assert "session.run(" in source
    assert process_references(ast.parse(source)) == []


@pytest.mark.parametrize(
    "source",
    [
        "import onnxruntime as ort\nsession = ort.InferenceSession(b'')\nsession.run(['logits'], {})",
        "async def search(client):\n    return await client.run('workspace', 'operation', {})",
        "import platform\nplatform.system()",
        "import os\nos.environ.get('HOME')",
        "import asyncio\nLIMIT = asyncio.subprocess.PIPE",
        "from concurrent.futures import ThreadPoolExecutor\nThreadPoolExecutor(1)",
    ],
)
def test_calls_that_start_no_process_are_accepted(source: str):
    assert process_references(ast.parse(source)) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import subprocess\nsubprocess.run(['x'])", "subprocess.run"),
        ("import subprocess as session\nsession.run(['x'])", "subprocess.run"),
        ("from subprocess import run\nrun(['x'])", "subprocess.run"),
        ("from subprocess import call as client\nclient(['x'])", "subprocess.call"),
        ("import os\nos.system('x')", "os.system"),
        ("from os import system as run\nrun('x')", "os.system"),
        ("import os\nos.execvpe('x', [], {})", "os.execvpe"),
        ("import os\nos.posix_spawn('x', [], {})", "os.posix_spawn"),
        ("import os\nshell = os\nshell.popen('x')", "os.popen"),
        ("import os\ngetattr(os, 'system')('x')", "os.system"),
        ("import asyncio, os\nasyncio.to_thread(os.system, 'x')", "os.system"),
        ("import asyncio\nasyncio.create_subprocess_shell('x')", "asyncio.create_subprocess_shell"),
        ("from asyncio import subprocess as s\ns.create_subprocess_exec('x')",
         "asyncio.subprocess.create_subprocess_exec"),
        ("async def go(loop):\n    await loop.subprocess_exec(None, 'x')", "?.subprocess_exec"),
        ("def go(module):\n    module.Popen(['x'])", "?.Popen"),
        ("import importlib\nimportlib.import_module('subprocess').run(['x'])", "subprocess.run"),
        ("__import__('os').system('x')", "os.system"),
        ("import multiprocessing as mp\nmp.Process()", "multiprocessing.Process"),
        ("from concurrent.futures import ProcessPoolExecutor\nProcessPoolExecutor()",
         "concurrent.futures.ProcessPoolExecutor"),
        ("from os import *\nsystem('x')", "os.*"),
    ],
)
def test_process_calls_stay_forbidden(source: str, expected: str):
    assert expected in process_references(ast.parse(source))
