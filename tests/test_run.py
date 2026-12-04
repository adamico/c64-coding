"""`c64 run`: boot the App in a normal VICE window, as its Scenarios see it, labels in the monitor.

A real window can't open under test, so a stand-in x64sc records how it was started.
"""
from pathlib import Path

from conftest import c64


def recording_x64sc(tmp_path):
    """A stand-in x64sc that answers --version and writes its arguments, one per line, to argv.txt."""
    fake = tmp_path / "x64sc"
    fake.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = --version ]; then echo "x64sc (VICE 3.10)"; exit 0; fi\n'
        f'printf "%s\\n" "$@" > "{tmp_path}/argv.txt"\n'
    )
    fake.chmod(0o755)
    return {"X64SC": str(fake)}, tmp_path / "argv.txt"


def test_boots_the_built_app_with_its_labels_in_the_monitor(hello, tmp_path):
    env, argv = recording_x64sc(tmp_path)

    result = c64("run", cwd=hello, env=env)

    assert result.returncode == 0, result.stderr
    args = argv.read_text().splitlines()
    assert (hello / "build" / "hello.prg").is_file()
    assert args[args.index("-autostart") + 1] == str(hello / "build" / "hello.prg")
    labels = Path(args[args.index("-moncommands") + 1])
    assert labels == hello / "build" / "hello.lbl"
    assert ".answer" in labels.read_text()
    # a normal window, not the headless test machine
    assert "-console" not in args and "-warp" not in args and "-limitcycles" not in args


def test_boots_the_same_machine_the_scenarios_get(hello, tmp_path):
    env, argv = recording_x64sc(tmp_path)
    (hello / "c64.toml").write_text(
        (hello / "c64.toml").read_text() + '\n[machine]\nstandard = "ntsc"\nreu_kb = 512\n'
    )

    result = c64("run", cwd=hello, env=env)

    assert result.returncode == 0, result.stderr
    args = argv.read_text().splitlines()
    assert args[args.index("-model") + 1] == "c64cntsc"
    assert "-reu" in args and args[args.index("-reusize") + 1] == "512"


def test_an_app_without_an_reu_boots_without_one(hello, tmp_path):
    env, argv = recording_x64sc(tmp_path)

    c64("run", cwd=hello, env=env)

    args = argv.read_text().splitlines()
    assert args[args.index("-model") + 1] == "c64c"
    assert "+reu" in args and "-reu" not in args  # even if the developer's vicerc enables one


def test_a_build_error_stops_before_vice_starts(hello, tmp_path):
    env, argv = recording_x64sc(tmp_path)
    (hello / "src" / "main.asm").write_text("        lda #\n")

    result = c64("run", cwd=hello, env=env)

    assert result.returncode != 0
    assert "src/main.asm:1:" in result.stderr
    assert not argv.exists()
