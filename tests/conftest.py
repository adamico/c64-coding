"""Shared helpers: fixture Apps copied to a temporary directory and the real `c64` command."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
FAKES = Path(__file__).parent / "fakes"  # a fake `npx`: `c64 init` never reaches the network


def with_fakes(env):
    """`env` with the fake commands first on PATH."""
    return {**env, "PATH": f"{FAKES}{os.pathsep}{env.get('PATH', '')}"}


def c64(*args, cwd, env=None, fakes=True):
    """Run the installed `c64` command the way a developer would.

    The fake `npx` comes first on PATH, even when `env` sets its own PATH,
    unless `fakes` is false.
    """
    env = {**os.environ, **(env or {})}
    return subprocess.run(
        [sys.executable, "-m", "c64", *args],
        cwd=cwd,
        env=with_fakes(env) if fakes else env,
        stdin=subprocess.DEVNULL,  # never a terminal, so nothing waits for an answer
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


def build_app(name, tmp_path_factory):
    """Fixture App `name`, built: (path of its .prg, its symbols)."""
    from c64.symbols import read_symbols

    app = copy_app(name, tmp_path_factory.mktemp("built"))
    result = c64("build", cwd=app)
    assert result.returncode == 0, result.stderr
    return app / "build" / f"{name}.prg", read_symbols(app / "build" / f"{name}.lbl")


@pytest.fixture(scope="session")
def hello_build(tmp_path_factory):
    """The hello fixture App, built once: (path of its .prg, its symbols)."""
    return build_app("hello", tmp_path_factory)


@pytest.fixture(scope="session")
def frames_build(tmp_path_factory):
    """The frames fixture App, built once: it counts frames and records input."""
    return build_app("frames", tmp_path_factory)
