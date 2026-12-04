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
