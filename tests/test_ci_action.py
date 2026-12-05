"""The reusable CI toolchain action's scripts, run the way the action runs them.

GitHub CI can't run here, so these drive the scripts the action calls: reading
the App's Toolkit pin, fetching and checking the VICE tarball, and the checks
made before VICE is put on PATH.
"""
import hashlib
import os
import subprocess
import sys
import tarfile
from pathlib import Path

ACTION = Path(__file__).parent.parent / ".github" / "actions" / "toolchain"


def script(name, *args, env=None):
    return subprocess.run(
        ["bash", str(ACTION / name), *map(str, args)],
        capture_output=True, text=True, env={**os.environ, **(env or {})},
    )


def tarball(tmp_path):
    """A stand-in VICE release tarball and its SHA-256."""
    src = tmp_path / "release" / "vice-3.10"
    src.mkdir(parents=True)
    (src / "configure").write_text("#!/bin/sh\n")
    archive = tmp_path / "vice-3.10.tar.gz"
    with tarfile.open(archive, "w:gz") as t:
        t.add(src, arcname="vice-3.10")
    return archive, hashlib.sha256(archive.read_bytes()).hexdigest()


def test_fetches_and_unpacks_a_vice_tarball_whose_checksum_matches(tmp_path):
    archive, sha = tarball(tmp_path)
    work = tmp_path / "work"

    result = script("fetch-vice.sh", archive.as_uri(), sha, work)

    assert result.returncode == 0, result.stderr
    assert (work / "vice-3.10" / "configure").is_file()


def test_a_vice_tarball_with_the_wrong_checksum_fails_the_build(tmp_path):
    archive, _ = tarball(tmp_path)
    work = tmp_path / "work"

    result = script("fetch-vice.sh", archive.as_uri(), "0" * 64, work)

    assert result.returncode != 0
    assert "checksum" in (result.stdout + result.stderr).lower()
    assert not (work / "vice-3.10").exists()


def vice_prefix(tmp_path, roms):
    """A stand-in installed VICE: an x64sc that reports 3.10, with or without ROMs."""
    prefix = tmp_path / "vice"
    (prefix / "bin").mkdir(parents=True)
    x64sc = prefix / "bin" / "x64sc"
    x64sc.write_text("#!/bin/sh\necho 'x64sc (VICE 3.10)'\n")
    x64sc.chmod(0o755)
    (prefix / "share" / "vice" / "C64").mkdir(parents=True)
    if roms:
        (prefix / "share" / "vice" / "C64" / "kernal-901227-03.bin").write_bytes(b"\0" * 8192)
    return prefix


def test_installed_vice_gets_its_log_directory(tmp_path):
    state = tmp_path / "state"

    result = script("check-vice.sh", vice_prefix(tmp_path, roms=True),
                    env={"XDG_STATE_HOME": str(state)})

    assert result.returncode == 0, result.stderr
    assert "VICE 3.10" in result.stdout
    assert (state / "vice").is_dir()


def test_vice_installed_without_the_c64_roms_fails(tmp_path):
    result = script("check-vice.sh", vice_prefix(tmp_path, roms=False),
                    env={"XDG_STATE_HOME": str(tmp_path / "state")})

    assert result.returncode != 0
    assert "without the C64 ROMs" in result.stderr


def pins(*args, cwd):
    return subprocess.run(
        [sys.executable, str(ACTION / "pins.py"), *args], cwd=cwd, capture_output=True, text=True
    )


def outputs(result):
    return dict(line.split("=", 1) for line in result.stdout.splitlines())


def test_reads_the_toolkit_tag_from_the_pin_file(tmp_path):
    (tmp_path / ".c64-toolkit").write_text("# the Toolkit this App builds with\nv0.3.1\n")

    result = pins("toolkit", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert outputs(result) == {
        "tag": "v0.3.1",
        "spec": "git+https://github.com/adamico/c64-coding@v0.3.1",
    }


def test_a_missing_or_malformed_pin_stops_the_action(tmp_path):
    missing = pins("toolkit", cwd=tmp_path)
    assert missing.returncode == 1
    assert ".c64-toolkit: no Toolkit pin file" in missing.stderr

    (tmp_path / ".c64-toolkit").write_text("main\n")
    malformed = pins("toolkit", cwd=tmp_path)
    assert malformed.returncode == 1
    assert "must hold exactly one Toolkit tag" in malformed.stderr


def test_the_pin_and_the_actions_tag_must_agree(tmp_path):
    (tmp_path / ".c64-toolkit").write_text("v0.3.1\n")

    result = pins("toolkit", "--action-ref", "v0.4.0", cwd=tmp_path)

    assert result.returncode == 1
    assert "pins v0.3.1 but the workflow uses the action @v0.4.0" in result.stderr
    assert pins("toolkit", "--action-ref", "v0.3.1", cwd=tmp_path).returncode == 0
    assert pins("toolkit", "--action-ref", "main", cwd=tmp_path).returncode == 0


def test_the_toolkits_own_ci_installs_its_checkout_instead_of_a_pin(tmp_path):
    result = pins("toolkit", "--override", ".", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert outputs(result)["spec"] == "."


def test_names_the_64tass_version_the_app_pins_and_its_cache(hello, tmp_path):
    result = subprocess.run(
        [sys.executable, str(ACTION / "pins.py"), "tass", "--app", str(hello)],
        capture_output=True, text=True,
        env={"C64_CACHE": str(tmp_path / "cache"), "PATH": "/usr/bin:/bin"},
    )

    assert result.returncode == 0, result.stderr
    assert outputs(result) == {
        "version": "1.60.3243",
        "dir": str(tmp_path / "cache" / "64tass" / "1.60.3243"),
    }


def test_names_the_reference_emulator_the_toolkit_pins_and_its_tarball_checksum(tmp_path):
    result = pins("vice", cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    assert outputs(result) == {
        "version": "3.10",
        "sha256": "8e5bac18cbcb9f192380ad3ef881f8790f5b75c41d7b3da65d831985d864d6d1",
    }
