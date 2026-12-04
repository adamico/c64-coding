"""`c64 tools`: the pinned 64tass, built once into the per-machine cache."""
import subprocess

from conftest import c64


def test_builds_the_pinned_64tass_once_and_reuses_it(hello, tmp_path):
    cache = {"C64_CACHE": str(tmp_path / "cache")}

    first = c64("tools", cwd=hello, env=cache)
    assert first.returncode == 0, first.stderr
    assert "built 64tass 1.60.3243" in first.stdout

    second = c64("tools", cwd=hello, env=cache)
    assert second.returncode == 0, second.stderr
    assert "64tass 1.60.3243 is ready" in second.stdout
    assert "built" not in second.stdout

    tass = second.stdout.split("ready: ", 1)[1].strip()
    version = subprocess.run([tass, "--version"], capture_output=True, text=True)
    assert "V1.60.3243" in version.stdout
