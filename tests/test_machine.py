"""Machine options in c64.toml: the Scenarios run on the machine the App asks for."""
from conftest import c64

# The KERNAL sets $02A6 at reset: 1 on a PAL machine, 0 on an NTSC one.
STANDARD_SCENARIO = '''
from c64 import Session


def scenario_is_pal(s: Session):
    s.run_until("exec", "done")
    assert s.read_byte(0x02A6) == 1, "not a PAL machine"


def scenario_is_ntsc(s: Session):
    s.run_until("exec", "done")
    assert s.read_byte(0x02A6) == 0, "not an NTSC machine"
'''


def set_machine(app, **options):
    lines = "".join(f"{k} = {v!r}\n".replace("'", '"') for k, v in options.items())
    (app / "c64.toml").write_text((app / "c64.toml").read_text() + "\n[machine]\n" + lines)


def test_a_pal_app_runs_its_scenarios_on_a_pal_machine(hello):
    set_machine(hello, standard="pal")
    (hello / "scenarios" / "standard.py").write_text(STANDARD_SCENARIO)

    result = c64("test", "standard", cwd=hello)

    assert "pass  standard.scenario_is_pal" in result.stdout, result.stdout + result.stderr
    assert "fail  standard.scenario_is_ntsc: not an NTSC machine" in result.stdout


def test_an_ntsc_app_runs_its_scenarios_on_an_ntsc_machine(hello):
    set_machine(hello, standard="ntsc")
    (hello / "scenarios" / "standard.py").write_text(STANDARD_SCENARIO)

    result = c64("test", "standard", cwd=hello)

    assert "pass  standard.scenario_is_ntsc" in result.stdout, result.stdout + result.stderr
    assert "fail  standard.scenario_is_pal: not a PAL machine" in result.stdout


# Stash 4 bytes from C64 memory into the REU, wipe them, fetch them back.
# Without an REU the registers at $DF00 are not there and nothing comes back.
REU_SCENARIO = '''
from c64 import Session

REU = 0xDF00


def reu_transfer(s: Session, command):
    s.write(REU + 2, bytes([0x00, 0xC0, 0x00, 0x00, 0x00, 0x04, 0x00]))
    s.write(REU + 1, bytes([command]))
    s.run_until("exec", "done")  # the transfer happens once the CPU runs


def scenario_round_trips_through_the_reu(s: Session):
    s.run_until("exec", "done")
    s.write(0xC000, b"REU!")
    reu_transfer(s, 0b10010000)  # execute, stash C64 -> REU
    s.write(0xC000, bytes(4))
    reu_transfer(s, 0b10010001)  # execute, fetch REU -> C64
    assert s.read(0xC000, 4) == b"REU!", "no REU"
'''


def test_an_app_with_an_reu_can_use_it(hello):
    set_machine(hello, reu_kb=512)
    (hello / "scenarios" / "reu.py").write_text(REU_SCENARIO)

    result = c64("test", "reu", cwd=hello)

    assert "pass  reu.scenario_round_trips_through_the_reu" in result.stdout, result.stdout + result.stderr


def test_an_app_without_an_reu_has_none(hello):
    (hello / "scenarios" / "reu.py").write_text(REU_SCENARIO)

    result = c64("test", "reu", cwd=hello)

    assert "fail  reu.scenario_round_trips_through_the_reu: no REU" in result.stdout, result.stdout + result.stderr


def test_an_reu_size_vice_cannot_emulate_is_a_config_error(hello):
    set_machine(hello, reu_kb=300)

    result = c64("test", cwd=hello)

    assert result.returncode != 0
    assert "reu_kb" in result.stderr and "300" in result.stderr
    assert "512" in result.stderr  # names the sizes that work
