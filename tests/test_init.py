"""`c64 init` lays the Overlay over a Project and turns it into an App."""
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from conftest import c64

REPO = Path(__file__).parent.parent
PINS = REPO / ".github" / "actions" / "toolchain" / "pins.py"


def project(tmp_path, name="demo"):
    path = tmp_path / name
    path.mkdir()
    return path


def tree(root):
    """Every file under `root` and its bytes."""
    return {p.relative_to(root): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_init_in_an_empty_project_makes_an_app_whose_build_and_test_pass(tmp_path):
    app = project(tmp_path)

    init = c64("init", cwd=app)

    assert init.returncode == 0, init.stderr
    built = c64("build", cwd=app)
    assert built.returncode == 0, built.stderr
    assert (app / "build" / "demo.prg").is_file()
    tested = c64("test", cwd=app)
    assert tested.returncode == 0, tested.stdout + tested.stderr
    assert "1 of 1 Scenarios passed" in tested.stdout


OVERLAY = [
    ".c64-toolkit",
    ".github/workflows/golden.yml",
    ".github/workflows/test.yml",
    ".gitignore",
    "CLAUDE.md",
    "c64.toml",
    "goldens/screen.png",
    "scenarios/screen.py",
    "src/main.asm",
]


def test_init_again_changes_nothing_and_lists_every_file_it_skipped(tmp_path):
    app = project(tmp_path)
    assert c64("init", cwd=app).returncode == 0
    before = tree(app)

    again = c64("init", cwd=app)

    assert again.returncode == 0, again.stderr
    assert tree(app) == before
    skipped = [line.split()[1] for line in again.stdout.splitlines() if line.startswith("skipped")]
    assert skipped == OVERLAY
    assert "0 added, 0 appended, 9 skipped" in again.stdout


def test_init_appends_the_c64_sections_to_a_projects_own_claude_md_and_gitignore(tmp_path):
    app = project(tmp_path)
    claude = "## Agent skills\n\nIssues are tracked in GitHub Issues.\n"
    (app / "CLAUDE.md").write_text(claude)
    (app / ".gitignore").write_text("node_modules/\n")
    (app / "src").mkdir()
    (app / "src" / "main.asm").write_text("; my own code\n")

    init = c64("init", cwd=app)

    assert init.returncode == 0, init.stderr
    instructions = (app / "CLAUDE.md").read_text()
    assert instructions.startswith(claude)
    assert "## C64" in instructions and "c64 test" in instructions
    ignored = (app / ".gitignore").read_text().splitlines()
    assert ignored[0] == "node_modules/" and "/build/" in ignored
    assert (app / "src" / "main.asm").read_text() == "; my own code\n"
    assert "appended CLAUDE.md" in init.stdout and "appended .gitignore" in init.stdout
    assert "skipped  src/main.asm" in init.stdout

    before = tree(app)
    again = c64("init", cwd=app)
    assert tree(app) == before
    assert "skipped  CLAUDE.md" in again.stdout and "skipped  .gitignore" in again.stdout


def test_the_app_pins_this_toolkit_and_its_workflows_use_the_action_at_that_tag(tmp_path):
    app = project(tmp_path)
    assert c64("init", cwd=app).returncode == 0
    version = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]

    pin = subprocess.run(
        [sys.executable, str(PINS), "toolkit"], cwd=app, capture_output=True, text=True
    )

    assert pin.returncode == 0, pin.stderr
    assert f"tag=v{version}" in pin.stdout.splitlines()
    for workflow in ("test.yml", "golden.yml"):
        text = (app / ".github" / "workflows" / workflow).read_text()
        uses = [line.split("@", 1)[1].strip() for line in text.splitlines()
                if "uses: adamico/c64-coding/.github/actions/toolchain@" in line]
        assert uses == [f"v{version}"], workflow
        agree = subprocess.run(
            [sys.executable, str(PINS), "toolkit", "--action-ref", uses[0]],
            cwd=app, capture_output=True, text=True,
        )
        assert agree.returncode == 0, agree.stderr


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv")
def test_the_installed_toolkit_carries_the_whole_overlay(tmp_path):
    env = {**os.environ, "UV_TOOL_DIR": str(tmp_path / "tools"),
           "UV_TOOL_BIN_DIR": str(tmp_path / "bin")}
    env.pop("VIRTUAL_ENV", None)
    installed = subprocess.run(
        ["uv", "tool", "install", "--quiet", str(REPO)], env=env, capture_output=True, text=True
    )
    assert installed.returncode == 0, installed.stderr
    app = project(tmp_path)

    init = subprocess.run([str(tmp_path / "bin" / "c64"), "init", "--no-skills"], cwd=app, env=env,
                          capture_output=True, text=True)

    assert init.returncode == 0, init.stderr
    files = tree(app)
    assert [str(p) for p in files] == OVERLAY
    golden = REPO / "src" / "c64" / "overlay" / "goldens" / "screen.png"
    assert files[Path("goldens/screen.png")] == golden.read_bytes()
