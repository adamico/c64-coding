"""`c64 upgrade [tag]`: move the App's Toolkit pin, and every workflow's action tag, forward.

The Toolkit's tags come from `git ls-remote` against $C64_TOOLKIT_REPO
(default: the GitHub repository), so these tests point it at a local repository
holding the tags they need and never touch the network.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import c64

REPO = Path(__file__).parent.parent
PINS = REPO / ".github" / "actions" / "toolchain" / "pins.py"
ACTION = "adamico/c64-coding/.github/actions/toolchain@"


def git(*args, cwd):
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
         "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
         *args],
        cwd=cwd, check=True, capture_output=True,
    )


def toolkit_repo(path, tags, fill=None):
    """A git repository at `path` standing in for the Toolkit's, carrying `tags`.

    `fill(path)` writes its files; by default it holds only a README.
    """
    path.mkdir(parents=True)
    git("init", "-q", cwd=path)
    if fill:
        fill(path)
    else:
        (path / "README").write_text("toolkit\n")
    git("add", "-A", cwd=path)
    git("commit", "-q", "-m", "toolkit", cwd=path)
    for tag in tags:
        git("tag", tag, cwd=path)
    return {"C64_TOOLKIT_REPO": path.as_uri()}


def app_pinned_at(tmp_path, tag):
    """A fresh App whose pin and workflows say `tag`."""
    app = tmp_path / "demo"
    app.mkdir()
    assert c64("init", cwd=app).returncode == 0
    for path in [app / ".c64-toolkit", *(app / ".github" / "workflows").glob("*.yml")]:
        text = path.read_text()
        path.write_text(re.sub(r"v\d+\.\d+\.\d+", tag, text))
    return app


def pinned(app):
    pin = subprocess.run([sys.executable, str(PINS), "toolkit"], cwd=app,
                         capture_output=True, text=True)
    assert pin.returncode == 0, pin.stderr
    return dict(line.split("=", 1) for line in pin.stdout.splitlines())["tag"]


def action_tags(app):
    """{workflow: [tags it uses the toolchain action at]}."""
    return {
        path.name: [line.split("@", 1)[1].strip() for line in path.read_text().splitlines()
                    if ACTION in line]
        for path in sorted((app / ".github" / "workflows").glob("*.yml"))
    }


def test_upgrade_moves_the_pin_and_every_workflows_action_to_the_latest_tag(tmp_path):
    env = toolkit_repo(tmp_path / "toolkit", ["v0.1.0", "v0.2.0", "v0.10.0", "nightly"])
    app = app_pinned_at(tmp_path, "v0.1.0")

    upgrade = c64("upgrade", "--pin-only", cwd=app, env=env)

    assert upgrade.returncode == 0, upgrade.stderr
    assert pinned(app) == "v0.10.0"
    assert action_tags(app) == {"golden.yml": ["v0.10.0"], "test.yml": ["v0.10.0"]}
    assert (app / ".c64-toolkit").read_text().startswith("# The c64 Toolkit")
    agree = subprocess.run([sys.executable, str(PINS), "toolkit", "--action-ref", "v0.10.0"],
                           cwd=app, capture_output=True, text=True)
    assert agree.returncode == 0, agree.stderr
    assert "v0.1.0 -> v0.10.0" in upgrade.stdout


def test_upgrade_to_a_given_tag(tmp_path):
    env = toolkit_repo(tmp_path / "toolkit", ["v0.1.0", "v0.2.0", "v0.3.0"])
    app = app_pinned_at(tmp_path, "v0.1.0")

    upgrade = c64("upgrade", "v0.2.0", "--pin-only", cwd=app, env=env)

    assert upgrade.returncode == 0, upgrade.stderr
    assert pinned(app) == "v0.2.0"
    assert action_tags(app) == {"golden.yml": ["v0.2.0"], "test.yml": ["v0.2.0"]}


@pytest.mark.parametrize("tag, says", [
    ("v0.1.0", "older than"),
    ("v0.9.0", "no tag v0.9.0"),
    ("latest", "like v0.1.0"),
])
def test_upgrade_refuses_a_tag_it_cannot_move_forward_to_and_changes_nothing(tmp_path, tag, says):
    env = toolkit_repo(tmp_path / "toolkit", ["v0.1.0", "v0.2.0"])
    app = app_pinned_at(tmp_path, "v0.2.0")
    before = {p: p.read_bytes() for p in app.rglob("*") if p.is_file()}

    upgrade = c64("upgrade", tag, "--pin-only", cwd=app, env=env)

    assert upgrade.returncode != 0
    assert says in upgrade.stderr
    assert {p: p.read_bytes() for p in app.rglob("*") if p.is_file()} == before


def test_upgrade_when_already_on_the_latest_tag_changes_nothing(tmp_path):
    env = toolkit_repo(tmp_path / "toolkit", ["v0.1.0", "v0.2.0"])
    app = app_pinned_at(tmp_path, "v0.2.0")

    upgrade = c64("upgrade", "--pin-only", cwd=app, env=env)

    assert upgrade.returncode == 0, upgrade.stderr
    assert "already pins v0.2.0" in upgrade.stdout
    assert pinned(app) == "v0.2.0"


def test_upgrade_outside_an_app_says_so(tmp_path):
    env = toolkit_repo(tmp_path / "toolkit", ["v0.1.0"])

    upgrade = c64("upgrade", "--pin-only", cwd=tmp_path, env=env)

    assert upgrade.returncode != 0
    assert ".c64-toolkit" in upgrade.stderr


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv")
def test_upgrade_installs_the_new_toolkit_so_the_local_c64_is_the_pinned_one(tmp_path):
    def toolkit_0_2_0(path):  # this Toolkit, released as 0.2.0
        shutil.copytree(REPO / "src", path / "src",
                        ignore=shutil.ignore_patterns("__pycache__"))
        pyproject = (REPO / "pyproject.toml").read_text()
        (path / "pyproject.toml").write_text(
            re.sub(r'(?m)^version = ".*"$', 'version = "0.2.0"', pyproject))

    env = toolkit_repo(tmp_path / "toolkit", ["v0.2.0"], toolkit_0_2_0)
    env.update(UV_TOOL_DIR=str(tmp_path / "tools"), UV_TOOL_BIN_DIR=str(tmp_path / "bin"))
    app = app_pinned_at(tmp_path, "v0.1.0")

    upgrade = c64("upgrade", cwd=app, env=env)

    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    assert pinned(app) == "v0.2.0"
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    clean = {**os.environ, **env}
    clean.pop("VIRTUAL_ENV", None)
    init = subprocess.run([str(tmp_path / "bin" / "c64"), "init", "--no-skills"], cwd=fresh, env=clean,
                          capture_output=True, text=True)
    assert init.returncode == 0, init.stderr
    assert pinned(fresh) == "v0.2.0"  # the installed c64 is the 0.2.0 Toolkit
