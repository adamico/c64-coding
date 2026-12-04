"""`c64 new <name>`: setuprepo's `newproject`, then `c64 init` inside the new Project.

The real `newproject` creates GitHub repositories, so these tests put a fake one
first on PATH: it records its arguments and makes the clone directory.
"""
import os
import stat
from pathlib import Path

from conftest import c64

FAKE = """#!/bin/sh
printf '%s\\n' "$@" > "{log}"
{body}
"""

CLONES = """name="$1"
mkdir "$name"
printf '## Agent skills\\n\\nIssues are tracked in GitHub Issues.\\n' > "$name/CLAUDE.md"
echo "Created adamico/$name: cd $name && claude"
"""

FAILS = """echo "newproject: gh repo create failed; nothing was deleted" >&2
exit 1
"""


def fake_newproject(tmp_path, body):
    """A `newproject` on PATH running `body`; returns (env, file with its arguments)."""
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    log = tmp_path / "newproject.args"
    script = bin_dir / "newproject"
    script.write_text(FAKE.format(log=log, body=body))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}, log


def test_new_makes_the_project_with_newproject_and_lays_the_overlay_over_it(tmp_path):
    env, log = fake_newproject(tmp_path, CLONES)
    work = tmp_path / "work"
    work.mkdir()

    new = c64("new", "space-game", "--owner", "someone", "--public", cwd=work, env=env)

    assert new.returncode == 0, new.stderr
    assert log.read_text().split() == ["space-game", "--owner", "someone", "--public"]
    app = work / "space-game"
    assert (app / "c64.toml").is_file() and (app / ".c64-toolkit").is_file()
    instructions = (app / "CLAUDE.md").read_text()
    assert instructions.startswith("## Agent skills") and "## C64" in instructions
    assert "appended CLAUDE.md" in new.stdout


def test_new_is_private_unless_told_otherwise_so_newproject_never_prompts(tmp_path):
    env, log = fake_newproject(tmp_path, CLONES)

    new = c64("new", "quiet", cwd=tmp_path, env=env)

    assert new.returncode == 0, new.stderr
    assert log.read_text().split() == ["quiet", "--private"]


def test_new_stops_and_names_the_failed_step_when_newproject_fails(tmp_path):
    env, _ = fake_newproject(tmp_path, FAILS)

    new = c64("new", "doomed", cwd=tmp_path, env=env)

    assert new.returncode != 0
    assert "gh repo create failed" in new.stderr  # newproject's own word on its step
    assert "newproject doomed" in new.stderr and "failed" in new.stderr
    assert "Overlay was not applied" in new.stderr
    assert not (tmp_path / "doomed").exists()


def test_new_says_where_to_get_newproject_when_it_is_missing(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    python_dir = str(Path(os.sys.executable).parent)

    new = c64("new", "nowhere", cwd=tmp_path, env={"PATH": f"{empty}{os.pathsep}{python_dir}"})

    assert new.returncode != 0
    assert "newproject" in new.stderr and "setuprepo" in new.stderr
