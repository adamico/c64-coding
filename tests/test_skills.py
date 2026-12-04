"""The C64 skills: `c64 init` installs them with `npx skills add`, pinned to this Toolkit's tag."""
import json
import tomllib
from pathlib import Path

from conftest import c64

REPO = Path(__file__).parent.parent
SKILLS = ["c64-closed-loop", "c64-debugging", "c64-explaining", "c64-golden", "c64-layout"]


def version():
    return tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]


def npx_calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def init(app, *args, log, fakes=True, **env):
    return c64("init", *args, cwd=app, env={"FAKE_NPX_LOG": str(log), **env}, fakes=fakes)


def test_init_installs_the_c64_skills_pinned_to_this_toolkits_tag(tmp_path):
    app = tmp_path / "demo"
    app.mkdir()
    log = tmp_path / "npx.log"

    result = init(app, log=log)

    assert result.returncode == 0, result.stderr
    [call] = npx_calls(log)
    assert Path(call["cwd"]) == app
    expected = ["--yes", "skills@latest", "add", f"adamico/c64-coding@v{version()}"]
    for name in SKILLS:
        expected += ["--skill", name]
    assert call["args"] == expected + ["--agent", "claude-code", "--yes"]
    assert f"installed the C64 skills ({', '.join(SKILLS)})" in result.stdout


def test_init_again_leaves_the_installed_skills_alone(tmp_path):
    app = tmp_path / "demo"
    app.mkdir()
    log = tmp_path / "npx.log"
    assert init(app, log=log).returncode == 0
    lock = (app / "skills-lock.json").read_bytes()

    again = init(app, log=log)

    assert again.returncode == 0, again.stderr
    assert len(npx_calls(log)) == 1
    assert (app / "skills-lock.json").read_bytes() == lock
    assert "the C64 skills are already in skills-lock.json" in again.stdout


def test_init_no_skills_lays_the_overlay_without_running_npx(tmp_path):
    app = tmp_path / "demo"
    app.mkdir()
    log = tmp_path / "npx.log"

    result = init(app, "--no-skills", log=log)

    assert result.returncode == 0, result.stderr
    assert npx_calls(log) == []
    assert (app / "c64.toml").is_file()
    assert not (app / "skills-lock.json").exists()


def test_init_without_npx_applies_the_overlay_and_fails_naming_npx(tmp_path):
    app = tmp_path / "demo"
    app.mkdir()
    empty = tmp_path / "empty-path"
    empty.mkdir()

    result = init(app, log=tmp_path / "npx.log", fakes=False, PATH=str(empty))

    assert result.returncode == 1
    assert (app / "c64.toml").is_file()
    assert "the C64 skills are not installed: npx is not on PATH" in result.stderr


def test_init_fails_when_the_skills_install_fails_and_a_rerun_retries_it(tmp_path):
    app = tmp_path / "demo"
    app.mkdir()
    log = tmp_path / "npx.log"

    failed = init(app, log=log, FAKE_NPX_EXIT="1")
    retried = init(app, log=log)

    assert failed.returncode == 1
    assert "exited with 1" in failed.stderr and "skills@latest add" in failed.stderr
    assert retried.returncode == 0, retried.stderr
    assert len(npx_calls(log)) == 2
    assert "installed the C64 skills" in retried.stdout


def test_new_installs_the_c64_skills_into_the_new_project(tmp_path):
    from test_new import CLONES, fake_newproject

    env, _ = fake_newproject(tmp_path, CLONES)
    log = tmp_path / "npx.log"

    new = c64("new", "space-game", cwd=tmp_path, env={**env, "FAKE_NPX_LOG": str(log)})

    assert new.returncode == 0, new.stderr
    [call] = npx_calls(log)
    assert Path(call["cwd"]) == tmp_path / "space-game"
    assert call["args"][3] == f"adamico/c64-coding@v{version()}"
    assert "installed the C64 skills" in new.stdout
