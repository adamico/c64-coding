"""`c64` refuses to run Scenarios on a missing or too-old x64sc, naming the version it needs."""
from conftest import c64


def fake_x64sc(tmp_path, version_line):
    fake = tmp_path / "x64sc"
    fake.write_text(f"#!/bin/sh\necho '{version_line}'\n")
    fake.chmod(0o755)
    return str(fake)


def test_a_too_old_x64sc_stops_c64_test(hello, tmp_path):
    x64sc = fake_x64sc(tmp_path, "x64sc (VICE 3.9)")

    result = c64("test", cwd=hello, env={"X64SC": x64sc})

    assert result.returncode != 0
    assert "VICE 3.9" in result.stderr
    assert "VICE 3.10 or newer is required" in result.stderr


def test_a_missing_x64sc_stops_c64_test(hello, tmp_path):
    result = c64("test", cwd=hello, env={"X64SC": str(tmp_path / "nowhere" / "x64sc")})

    assert result.returncode != 0
    assert "not found" in result.stderr
    assert "VICE 3.10 or newer is required" in result.stderr


def test_an_x64sc_that_hides_its_version_stops_c64_test(hello, tmp_path):
    x64sc = fake_x64sc(tmp_path, "some emulator")

    result = c64("test", cwd=hello, env={"X64SC": x64sc})

    assert result.returncode != 0
    assert "VICE 3.10 or newer is required" in result.stderr
