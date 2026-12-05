"""`c64 authoring`: set up the Authoring Tools a person uses to make Assets.

The real releases live on GitHub, so these tests point $C64_AUTHORING_RELEASES
at a table whose builds are fake tarballs on disk (file:// URLs). $HOME is a
temporary directory, so the launcher lands in a temporary ~/.local/bin, and a
fake `ldconfig` on PATH decides whether SDL2 looks installed.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile

import pytest
from conftest import FAKES, c64

PLATFORMS = ["linux-x86_64", "linux-aarch64", "macos-arm64"]


def fake_tarball(path, top, message):
    """A tarball holding `top`/gtultra, a script that prints `message`."""
    script = f"#!/bin/sh\necho '{message}'\n".encode()
    with tarfile.open(path, "w:gz") as tar:
        info = tarfile.TarInfo(f"{top}/gtultra")
        info.size, info.mode = len(script), 0o755
        tar.addfile(info, io.BytesIO(script))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def release_table(tmp_path, version="1.5.8", platforms=PLATFORMS, sha256=None, message=None):
    """A releases file with one GTUltra `version` build per platform, all the same tarball."""
    top = f"gtultra-v{version}"
    archive = tmp_path / f"{top}.tar.gz"
    digest = fake_tarball(archive, top, message or f"fake gtultra {version}")
    table = {"gtultra": {"version": version, "builds": {
        p: {"url": archive.as_uri(), "sha256": sha256 or digest, "binary": f"{top}/gtultra"}
        for p in platforms
    }}}
    path = tmp_path / f"releases-{version}.json"
    path.write_text(json.dumps(table))
    return path


@pytest.fixture
def machine(tmp_path):
    """The environment of a machine with an empty cache and home, SDL2 installed."""
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    return {
        "HOME": str(home),
        "C64_CACHE": str(tmp_path / "cache"),
        "C64_AUTHORING_RELEASES": str(release_table(tmp_path)),
        "PATH": f"{home / '.local' / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "FAKE_LDCONFIG_SDL2": "1",
    }


def launcher(env):
    return os.path.join(env["HOME"], ".local", "bin", "gtultra")


def test_installs_the_pinned_build_into_the_cache_with_a_launcher_on_path(machine, tmp_path):
    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 0, result.stderr
    assert "installed gtultra 1.5.8" in result.stdout
    ran = subprocess.run([launcher(machine)], capture_output=True, text=True)
    assert ran.stdout.strip() == "fake gtultra 1.5.8"
    assert os.path.realpath(launcher(machine)).startswith(os.path.realpath(machine["C64_CACHE"]))


def test_a_second_install_reuses_the_cache_and_downloads_nothing(machine, tmp_path):
    first = c64("authoring", "gtultra", cwd=tmp_path, env=machine)
    assert "downloading" in first.stdout

    second = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert second.returncode == 0, second.stderr
    assert "gtultra 1.5.8 is already installed" in second.stdout
    assert "downloading" not in second.stdout


def test_a_build_whose_checksum_differs_is_refused_and_nothing_is_installed(machine, tmp_path):
    machine["C64_AUTHORING_RELEASES"] = str(release_table(tmp_path, sha256="0" * 64))

    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 1
    actual = hashlib.sha256((tmp_path / "gtultra-v1.5.8.tar.gz").read_bytes()).hexdigest()
    assert f"has SHA-256 {actual}, expected {'0' * 64}" in result.stderr
    assert "refusing to install" in result.stderr
    assert not os.path.lexists(launcher(machine))
    assert not (tmp_path / "cache" / "gtultra").exists()


def test_a_machine_with_no_published_build_is_told_where_the_releases_are(machine, tmp_path):
    machine["C64_AUTHORING_RELEASES"] = str(release_table(tmp_path, platforms=[]))

    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 1
    assert "gtultra 1.5.8 has no build for" in result.stderr
    assert "https://github.com/jpage8580/GTUltra/releases" in result.stderr
    assert not os.path.lexists(launcher(machine))


def test_an_unknown_tool_is_refused_with_the_known_ones_named(machine, tmp_path):
    result = c64("authoring", "spritepad", cwd=tmp_path, env=machine)

    assert result.returncode == 1
    assert "no Authoring Tool called 'spritepad' (known: gtultra)" in result.stderr


def test_a_gtultra_the_developer_put_on_path_is_left_alone(machine, tmp_path):
    own = tmp_path / "home" / ".local" / "bin" / "gtultra"
    own.write_text("#!/bin/sh\necho mine\n")

    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 0, result.stderr
    assert own.read_text() == "#!/bin/sh\necho mine\n" and not own.is_symlink()
    assert f"left {own} alone" in result.stdout
    assert "installed gtultra 1.5.8" in result.stdout


def test_the_launcher_moves_to_a_newly_pinned_version(machine, tmp_path):
    assert c64("authoring", "gtultra", cwd=tmp_path, env=machine).returncode == 0
    machine["C64_AUTHORING_RELEASES"] = str(release_table(tmp_path, version="1.6.0"))

    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 0, result.stderr
    ran = subprocess.run([launcher(machine)], capture_output=True, text=True)
    assert ran.stdout.strip() == "fake gtultra 1.6.0"


def test_a_launcher_directory_missing_from_path_gets_a_warning(machine, tmp_path):
    machine["PATH"] = os.environ["PATH"]

    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 0, result.stderr
    assert "is not on PATH" in result.stdout


linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="SDL2 is checked on Linux")


@linux_only
def test_missing_sdl2_gets_a_package_hint(machine, tmp_path):
    machine["FAKE_LDCONFIG_SDL2"] = "0"

    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 0, result.stderr
    assert "SDL2 is not installed" in result.stdout
    assert "sdl2-compat" in result.stdout and "libsdl2-2.0-0" in result.stdout


@linux_only
def test_installed_sdl2_gets_no_hint(machine, tmp_path):
    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 0, result.stderr
    assert "SDL2" not in result.stdout


def test_list_shows_each_tool_with_its_purpose_version_and_state_here(machine, tmp_path):
    before = c64("authoring", "--list", cwd=tmp_path, env=machine)
    c64("authoring", "gtultra", cwd=tmp_path, env=machine)
    after = c64("authoring", "--list", cwd=tmp_path, env=machine)
    machine["C64_AUTHORING_RELEASES"] = str(release_table(tmp_path, version="2.0.0", platforms=[]))
    unavailable = c64("authoring", "--list", cwd=tmp_path, env=machine)

    assert before.returncode == after.returncode == unavailable.returncode == 0
    assert "gtultra 1.5.8" in before.stdout and "music tracker" in before.stdout
    assert "not installed" in before.stdout
    assert "installed" in after.stdout and "not installed" not in after.stdout
    assert "gtultra 2.0.0" in unavailable.stdout and "no build for" in unavailable.stdout


def test_without_a_terminal_it_lists_the_tools_and_never_waits_for_an_answer(machine, tmp_path):
    result = c64("authoring", cwd=tmp_path, env=machine)  # stdin is not a terminal

    assert result.returncode == 0, result.stderr
    assert "gtultra 1.5.8" in result.stdout and "not installed" in result.stdout
    assert "c64 authoring <tool>" in result.stdout
    assert not os.path.lexists(launcher(machine))


def in_terminal(env, cwd, answers, timeout=20):
    """Run `c64 authoring` on a pseudo-terminal, typing each answer once its prompt shows.

    `answers` pairs a prompt fragment with the line to type; returns (exit status, output).
    """
    import pty
    import select
    import time

    leader, follower = pty.openpty()
    proc = subprocess.Popen(
        [sys.executable, "-m", "c64", "authoring"], cwd=cwd,
        env={**os.environ, **env, "PATH": f"{FAKES}{os.pathsep}{env['PATH']}"},
        stdin=follower, stdout=follower, stderr=follower, close_fds=True,
    )
    os.close(follower)
    output, pending, deadline = "", list(answers), time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready, _, _ = select.select([leader], [], [], 0.1)
        if ready:
            try:
                chunk = os.read(leader, 4096).decode(errors="replace")
            except OSError:  # the follower closed: the command finished
                break
            if not chunk:
                break
            output += chunk
        if pending and pending[0][0] in output.rsplit("\n", 1)[-1]:
            os.write(leader, (pending.pop(0)[1] + "\n").encode())
        if proc.poll() is not None and not ready:
            break
    os.close(leader)
    return proc.wait(timeout=5), output


def test_the_wizard_installs_the_picked_tool_in_a_stage_and_sums_up(machine, tmp_path):
    status, output = in_terminal(machine, tmp_path, [("Install which?", "1"), ("Go ahead?", "y")])

    assert status == 0, output
    assert "1. gtultra 1.5.8  not installed" in output
    assert "This downloads:" in output and "gtultra 1.5.8 from file://" in output
    assert "Stage 1/1 · gtultra 1.5.8" in output
    assert "Summary" in output and "installed gtultra 1.5.8" in output
    assert os.path.lexists(launcher(machine))


def test_the_wizard_installs_nothing_when_the_download_is_declined(machine, tmp_path):
    status, output = in_terminal(machine, tmp_path, [("Install which?", "1"), ("Go ahead?", "")])

    assert status == 0, output
    assert "nothing installed" in output and "Stage" not in output
    assert not os.path.lexists(launcher(machine))


def test_the_launcher_moves_to_a_newly_pinned_version_behind_a_symlinked_cache(machine, tmp_path):
    real = tmp_path / "real-cache"
    real.mkdir()
    (tmp_path / "linked-cache").symlink_to(real)
    machine["C64_CACHE"] = str(tmp_path / "linked-cache")
    assert c64("authoring", "gtultra", cwd=tmp_path, env=machine).returncode == 0
    machine["C64_AUTHORING_RELEASES"] = str(release_table(tmp_path, version="1.6.0"))

    result = c64("authoring", "gtultra", cwd=tmp_path, env=machine)

    assert result.returncode == 0, result.stderr
    ran = subprocess.run([launcher(machine)], capture_output=True, text=True)
    assert ran.stdout.strip() == "fake gtultra 1.6.0"
