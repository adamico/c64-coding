"""The Toolkit installs with `uv tool install` and its `c64` command works from anywhere."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv")
def test_installs_with_uv_tool_install_and_builds_an_app(hello, tmp_path):
    env = {
        **os.environ,
        "UV_TOOL_DIR": str(tmp_path / "tools"),
        "UV_TOOL_BIN_DIR": str(tmp_path / "bin"),
    }
    env.pop("VIRTUAL_ENV", None)
    installed = subprocess.run(
        ["uv", "tool", "install", "--quiet", str(REPO)], env=env, capture_output=True, text=True
    )
    assert installed.returncode == 0, installed.stderr

    built = subprocess.run(
        [str(tmp_path / "bin" / "c64"), "build"], cwd=hello, env=env, capture_output=True, text=True
    )
    assert built.returncode == 0, built.stderr
    assert (hello / "build" / "hello.prg").is_file()
