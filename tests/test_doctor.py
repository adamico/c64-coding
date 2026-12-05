"""`c64 doctor`: every prerequisite checked at once, one line each, with the fix.

Each test builds a PATH holding exactly the tools it wants: stand-ins for
x64sc (printing a chosen VICE version), make, cc and newproject, and the fake
npx from tests/fakes unless the test leaves it out.  The 64tass cache is a
fresh directory, so nothing is cached unless a test puts it there.
"""
import os
import stat
import sys
from importlib.metadata import version
from pathlib import Path

import pytest
from conftest import c64

PYTHON_DIR = str(Path(sys.executable).parent)


def tool(bin_dir, name, body="exit 0"):
    script = bin_dir / name
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


def machine(tmp_path, vice="3.10", tools=("make", "cc", "newproject")):
    """The env of a machine with `tools`, and x64sc at VICE `vice` unless it is None."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if vice is not None:
        tool(bin_dir, "x64sc", f'echo "x64sc (VICE {vice})"')
    for name in tools:
        tool(bin_dir, name)
    return {"PATH": f"{bin_dir}{os.pathsep}{PYTHON_DIR}", "C64_CACHE": str(tmp_path / "cache")}


def lines(result):
    return result.stdout.splitlines()


def line_for(result, name):
    """The one line of the check whose name starts with `name`."""
    found = [line for line in lines(result) if line[2:].startswith(name)]
    assert len(found) == 1, result.stdout
    return found[0]


def test_doctor_passes_a_machine_with_every_prerequisite_at_the_reference_vice(tmp_path):
    env = machine(tmp_path)

    doctor = c64("doctor", cwd=tmp_path, env=env)

    assert doctor.returncode == 0, doctor.stdout + doctor.stderr
    assert lines(doctor) and all(line.startswith("✓") for line in lines(doctor)), doctor.stdout
    assert "VICE 3.10" in line_for(doctor, "VICE")
    assert str(tmp_path / "bin" / "x64sc") in line_for(doctor, "VICE")
    for name in ("64tass", "Node", "newproject"):
        line_for(doctor, name)


def test_doctor_fails_without_vice_and_names_the_package(tmp_path):
    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path, vice=None))

    assert doctor.returncode == 1
    vice = line_for(doctor, "VICE")
    assert vice.startswith("✗") and "pacman -S vice" in vice


def test_doctor_fails_a_vice_older_than_the_minimum(tmp_path):
    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path, vice="3.9"))

    assert doctor.returncode == 1
    vice = line_for(doctor, "VICE")
    assert vice.startswith("✗") and "3.9" in vice and "pacman -S vice" in vice


def test_doctor_warns_but_passes_a_vice_that_is_not_the_reference_emulator(tmp_path):
    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path, vice="3.11"))

    assert doctor.returncode == 0, doctor.stdout
    vice = line_for(doctor, "VICE")
    assert vice.startswith("⚠") and "3.11" in vice
    assert "Reference Emulator" in vice and "3.10" in vice and "Golden" in vice


def test_doctor_takes_a_vice_that_names_its_version_with_a_patch_zero_as_the_reference(tmp_path):
    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path, vice="3.10.0"))

    assert line_for(doctor, "VICE").startswith("✓"), doctor.stdout


def test_doctor_checks_the_vice_that_x64sc_names(tmp_path):
    env = machine(tmp_path, vice=None)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    custom = tool(elsewhere, "my-vice", 'echo "x64sc (VICE 3.10)"')

    doctor = c64("doctor", cwd=tmp_path, env={**env, "X64SC": str(custom)})

    assert doctor.returncode == 0, doctor.stdout
    assert str(custom) in line_for(doctor, "VICE")


@pytest.mark.parametrize("missing", ["make", "cc"])
def test_doctor_fails_without_make_or_cc_and_names_base_devel(tmp_path, missing):
    present = tuple(t for t in ("make", "cc") if t != missing) + ("newproject",)

    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path, tools=present))

    assert doctor.returncode == 1
    build = line_for(doctor, "64tass")
    assert build.startswith("✗") and f"{missing} not on PATH" in build
    assert "pacman -S base-devel" in build


def test_doctor_skips_the_build_tools_when_the_apps_64tass_is_already_built(hello, tmp_path):
    env = machine(tmp_path, tools=("newproject",))
    cached = Path(env["C64_CACHE"]) / "64tass" / "1.60.3243" / "64tass"
    cached.parent.mkdir(parents=True)
    tool(cached.parent, "64tass")

    doctor = c64("doctor", cwd=hello, env=env)

    assert doctor.returncode == 0, doctor.stdout
    build = line_for(doctor, "64tass")
    assert build.startswith("✓") and "1.60.3243" in build


def test_doctor_fails_without_npx_and_names_the_node_packages(tmp_path):
    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path), fakes=False)

    assert doctor.returncode == 1
    node = line_for(doctor, "Node")
    assert node.startswith("✗") and "pacman -S nodejs npm" in node


def test_doctor_fails_without_newproject_and_points_at_setuprepo(tmp_path):
    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path, tools=("make", "cc")))

    assert doctor.returncode == 1
    found = line_for(doctor, "newproject")
    assert found.startswith("✗") and "setuprepo" in found


def test_doctor_fails_an_app_that_pins_a_different_toolkit_and_names_the_fixes(hello, tmp_path):
    (hello / ".c64-toolkit").write_text("v0.0.1\n")

    doctor = c64("doctor", cwd=hello / "src", env=machine(tmp_path))

    assert doctor.returncode == 1
    pin = line_for(doctor, "Toolkit pin")
    assert pin.startswith("✗") and "v0.0.1" in pin
    assert "c64 upgrade" in pin and "uv tool install" in pin


def test_doctor_passes_an_app_that_pins_this_toolkit(hello, tmp_path):
    (hello / ".c64-toolkit").write_text(f"# the Toolkit\nv{version('c64')}\n")

    doctor = c64("doctor", cwd=hello, env=machine(tmp_path))

    assert doctor.returncode == 0, doctor.stdout
    assert line_for(doctor, "Toolkit pin").startswith("✓")


def test_doctor_outside_an_app_leaves_the_pin_out(tmp_path):
    doctor = c64("doctor", cwd=tmp_path, env=machine(tmp_path))

    assert not [line for line in lines(doctor) if "Toolkit pin" in line], doctor.stdout


# `c64 init` and `c64 new` run the same checks before they touch anything.

def empty_project(tmp_path):
    project = tmp_path / "demo"
    project.mkdir()
    return project


def test_init_without_npx_stops_before_laying_the_overlay(tmp_path):
    project = empty_project(tmp_path)

    init = c64("init", cwd=project, env=machine(tmp_path), fakes=False)

    assert init.returncode == 1
    assert "npx" in init.stderr and "pacman -S nodejs npm" in init.stderr
    assert list(project.iterdir()) == []


def test_init_without_npx_goes_ahead_with_no_skills(tmp_path):
    project = empty_project(tmp_path)

    init = c64("init", "--no-skills", cwd=project, env=machine(tmp_path), fakes=False)

    assert init.returncode == 0, init.stderr
    assert (project / "c64.toml").is_file()


def test_new_without_npx_stops_before_newproject_runs(tmp_path):
    env = machine(tmp_path, tools=("make", "cc"))
    log = tmp_path / "newproject.args"
    tool(tmp_path / "bin", "newproject", f'echo "$@" > "{log}"; mkdir "$1"')

    new = c64("new", "doomed", cwd=tmp_path, env=env, fakes=False)

    assert new.returncode == 1
    assert "npx" in new.stderr
    assert not log.exists() and not (tmp_path / "doomed").exists()


def test_init_without_vice_still_makes_the_app_and_says_what_is_missing(tmp_path):
    project = empty_project(tmp_path)

    init = c64("init", cwd=project, env=machine(tmp_path, vice=None))

    assert init.returncode == 0, init.stderr
    assert (project / "c64.toml").is_file()
    vice = [line for line in init.stdout.splitlines() if line.startswith("✗ VICE")]
    assert vice and "pacman -S vice" in vice[0], init.stdout


def test_new_inside_another_app_does_not_report_that_apps_pin(hello, tmp_path):
    (hello / ".c64-toolkit").write_text("v0.0.1\n")
    env = machine(tmp_path, tools=("make", "cc"))
    tool(tmp_path / "bin", "newproject", 'python3 -c "import os, sys; os.mkdir(sys.argv[1])" "$1"')

    new = c64("new", "inner", cwd=hello, env=env)

    assert new.returncode == 0, new.stderr
    assert "Toolkit pin" not in new.stdout + new.stderr
