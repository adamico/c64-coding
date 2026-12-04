"""Shared helpers: fixture Apps copied to a temporary directory and the real `c64` command."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def c64(*args, cwd, env=None):
    """Run the installed `c64` command the way a developer would."""
    return subprocess.run(
        [sys.executable, "-m", "c64", *args],
        cwd=cwd,
        env={**os.environ, **(env or {})},
        capture_output=True,
        text=True,
    )


def copy_app(name, dest):
    """A fresh copy of fixture App `name` under `dest`."""
    app = Path(dest) / name
    shutil.copytree(FIXTURES / "apps" / name, app)
    return app


@pytest.fixture
def hello(tmp_path):
    return copy_app("hello", tmp_path)


@pytest.fixture(scope="session")
def hello_build(tmp_path_factory):
    """The hello fixture App, built once: (path of its .prg, its symbols)."""
    from c64.symbols import read_symbols

    app = copy_app("hello", tmp_path_factory.mktemp("built"))
    result = c64("build", cwd=app)
    assert result.returncode == 0, result.stderr
    return app / "build" / "hello.prg", read_symbols(app / "build" / "hello.lbl")
