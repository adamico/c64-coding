"""`c64 test`: build the App, run its Scenarios headless, report a Verdict for each."""
from conftest import c64

BROKEN_SCENARIOS = '''
from c64 import Session


def scenario_expects_the_wrong_answer(s: Session):
    s.run_until("exec", "done")
    assert s.read_byte("answer") == 41, "answer is not 41"


def scenario_waits_for_code_that_never_runs(s: Session):
    s.run_until("exec", 0x0002)
'''


def test_an_app_whose_scenarios_all_pass_exits_zero(hello):
    result = c64("test", cwd=hello)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "pass  hello.scenario_stores_the_answer" in result.stdout
    assert "pass  hello.scenario_puts_an_h_on_screen" in result.stdout


def test_reports_fail_and_timeout_and_exits_non_zero(hello):
    (hello / "c64.toml").write_text(
        (hello / "c64.toml").read_text() + "\n[test]\ncycle_limit = 8000000\n"
    )
    (hello / "scenarios" / "broken.py").write_text(BROKEN_SCENARIOS)

    result = c64("test", cwd=hello)

    assert result.returncode != 0
    out = result.stdout
    assert "pass  hello.scenario_stores_the_answer" in out
    assert "fail  broken.scenario_expects_the_wrong_answer: answer is not 41" in out
    assert "timeout  broken.scenario_waits_for_code_that_never_runs" in out
    assert "pass  broken.scenario_waits_for_code_that_never_runs" not in out


def test_runs_only_the_scenarios_named(hello):
    (hello / "scenarios" / "broken.py").write_text(BROKEN_SCENARIOS)

    result = c64("test", "hello.scenario_stores_the_answer", cwd=hello)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "broken." not in result.stdout


def test_a_build_error_stops_before_any_scenario_runs(hello):
    (hello / "src" / "main.asm").write_text("        lda #\n")

    result = c64("test", cwd=hello)

    assert result.returncode != 0
    assert "src/main.asm:1:" in result.stderr
    assert "pass" not in result.stdout


SHOOTING_SCENARIOS = '''
from c64 import Session


def scenario_saves_its_screen_then_fails(s: Session):
    s.run_until("exec", "done")
    s.screenshot("screen.png")
    s.snapshot("machine.vsf")
    assert False, "failed on purpose"
'''


def test_a_failed_scenarios_screenshots_and_snapshots_stay_in_the_build_output(hello):
    (hello / "scenarios" / "shots.py").write_text(SHOOTING_SCENARIOS)

    result = c64("test", "shots", cwd=hello)

    assert "fail  shots.scenario_saves_its_screen_then_fails" in result.stdout
    output = hello / "build" / "test" / "shots.scenario_saves_its_screen_then_fails"
    assert (output / "screen.png").read_bytes().startswith(b"\x89PNG")
    assert (output / "machine.vsf").read_bytes().startswith(b"VICE Snapshot File")


def test_each_run_starts_a_scenarios_output_afresh(hello):
    output = hello / "build" / "test" / "hello.scenario_stores_the_answer"
    output.mkdir(parents=True)
    (output / "stale.png").write_bytes(b"from an older run")

    result = c64("test", "hello.scenario_stores_the_answer", cwd=hello)

    assert result.returncode == 0, result.stdout + result.stderr
    assert not (output / "stale.png").exists()


ERRING_SCENARIOS = '''
from c64 import Session


def scenario_reads_an_unknown_label(s: Session):
    s.read_byte("no_such_label")


def scenario_runs_after_the_error(s: Session):
    s.run_until("exec", "done")
'''


def test_a_scenario_raising_an_error_fails_and_the_rest_still_run(hello):
    (hello / "scenarios" / "erring.py").write_text(ERRING_SCENARIOS)

    result = c64("test", "erring", cwd=hello)

    assert result.returncode == 1
    assert "Traceback" not in result.stderr, result.stderr
    assert ("fail  erring.scenario_reads_an_unknown_label: "
            "KeyError: \"no symbol 'no_such_label'\"") in result.stdout
    assert "pass  erring.scenario_runs_after_the_error" in result.stdout
    assert "1 of 2 Scenarios passed" in result.stdout
