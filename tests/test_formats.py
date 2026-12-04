"""Output formats: an App can ship as a D64 disk image or a cartridge, besides its .prg."""
from conftest import c64


def set_format(app, fmt):
    config = app / "c64.toml"
    lines = [line for line in config.read_text().splitlines(True) if not line.startswith("format =")]
    config.write_text("".join(lines).replace("[app]\n", f'[app]\nformat = "{fmt}"\n', 1))


def test_without_a_format_only_the_prg_is_produced(hello):
    result = c64("build", cwd=hello)

    assert result.returncode == 0, result.stderr
    assert sorted(p.suffix for p in (hello / "build").iterdir()) == [".lbl", ".prg"]


def test_d64_output_builds_a_disk_image_that_scenarios_boot(hello):
    set_format(hello, "d64")

    built = c64("build", cwd=hello)
    tested = c64("test", "hello.scenario_stores_the_answer", cwd=hello)

    assert built.returncode == 0, built.stderr
    assert "build/hello.d64" in built.stdout
    assert (hello / "build" / "hello.d64").stat().st_size == 174848  # 35 tracks
    assert (hello / "build" / "hello.prg").is_file()
    assert tested.returncode == 0, tested.stdout + tested.stderr
    log = (hello / "build" / "test" / "hello.scenario_stores_the_answer.log").read_text()
    assert "hello.d64' as a disk image" in log


def test_an_unknown_format_fails_naming_the_choices(hello):
    set_format(hello, "tap")

    result = c64("build", cwd=hello)

    assert result.returncode != 0
    assert "format" in result.stderr and '"d64"' in result.stderr and '"crt"' in result.stderr


def test_crt_output_builds_a_cartridge_that_scenarios_boot(hello):
    set_format(hello, "crt")

    built = c64("build", cwd=hello)
    tested = c64("test", cwd=hello)

    assert built.returncode == 0, built.stderr
    assert "build/hello.crt" in built.stdout
    crt = (hello / "build" / "hello.crt").read_bytes()
    assert crt[:16] == b"C64 CARTRIDGE   "
    assert (hello / "build" / "hello.prg").is_file()
    assert tested.returncode == 0, tested.stdout + tested.stderr
    log = (hello / "build" / "test" / "hello.scenario_stores_the_answer.log").read_text()
    assert "hello.crt" in log and "AUTOSTART" not in log


def test_a_cartridge_carries_a_program_bigger_than_a_bank_and_gets_out_of_its_way(hello):
    set_format(hello, "crt")
    source = hello / "src" / "main.asm"
    source.write_text(source.read_text() + "        .fill 34000, $ea\nlast    .byte $5a\n")
    (hello / "scenarios" / "big.py").write_text(
        "def scenario_finds_the_last_byte(s):\n"
        "    s.run_until('exec', 'done')\n"
        "    assert s.addr('last') > 0x8000\n"
        "    assert s.read_byte('last') == 0x5a, 'last byte not copied, or cartridge still on'\n"
    )

    result = c64("test", "big", cwd=hello)

    assert result.returncode == 0, result.stdout + result.stderr


def test_a_cartridge_needs_a_program_with_a_basic_stub(hello):
    set_format(hello, "crt")
    (hello / "src" / "main.asm").write_text("        * = $c000\n        rts\n")

    result = c64("build", cwd=hello)

    assert result.returncode != 0
    assert "BASIC stub at $0801" in result.stderr and "$c000" in result.stderr


def test_c64_run_boots_the_image_the_app_ships_as(hello, tmp_path):
    from test_run import recording_x64sc

    env, argv = recording_x64sc(tmp_path)
    set_format(hello, "d64")
    assert c64("run", cwd=hello, env=env).returncode == 0
    args = argv.read_text().splitlines()
    assert args[args.index("-autostart") + 1] == str(hello / "build" / "hello.d64")

    set_format(hello, "crt")
    assert c64("run", cwd=hello, env=env).returncode == 0
    args = argv.read_text().splitlines()
    assert args[args.index("-cartcrt") + 1] == str(hello / "build" / "hello.crt")
