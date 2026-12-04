"""The runner's Session: the contract Scenarios are written against.

Each test boots the hello fixture .prg headless in VICE and drives it
through a Session, as an App's Scenario would.
"""
import time

import pytest

from c64 import Timeout, Verdict, run


def test_a_scenario_that_runs_to_a_label_and_checks_memory_passes(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("exec", "done")
        assert s.read_byte("answer") == 42

    assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS


def test_a_scenario_with_a_false_assertion_fails(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("exec", "done")
        assert s.read_byte("answer") == 41, "answer is not 41"

    outcome = run(prg, scenario, symbols=symbols)
    assert outcome.verdict is Verdict.FAIL
    assert "answer is not 41" in outcome.reason


def test_waiting_for_a_label_never_reached_times_out_never_passes(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("exec", 0x0002)  # nothing ever runs there

    assert run(prg, scenario, symbols=symbols, limit=8_000_000).verdict is Verdict.TIMEOUT


def test_a_timeout_the_scenario_swallows_is_still_a_timeout(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        try:
            s.run_until("exec", 0x0002)
        except Timeout:
            pass

    assert run(prg, scenario, symbols=symbols, limit=8_000_000).verdict is Verdict.TIMEOUT


def test_run_until_keeps_going_until_the_condition_holds(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("store", "ticks", until=lambda s: s.read_byte("ticks") == 200)
        assert s.read_byte("ticks") == 200

    assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS


def test_a_condition_that_never_holds_times_out(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("exec", "done", until=lambda s: s.read_byte("answer") == 7)

    assert run(prg, scenario, symbols=symbols, limit=8_000_000).verdict is Verdict.TIMEOUT


def test_runs_until_an_address_is_loaded(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("load", 0xDC04)  # the program reads the CIA timer once, at start
        assert s.read_byte("answer") == 0  # ...before it stores the answer

    assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS


def test_writes_and_reads_memory_by_label_offset_and_address(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("exec", "done")
        s.write("answer", bytes([0x34, 0x12]))
        assert s.read_word("answer") == 0x1234
        assert s.read_byte("answer+1") == 0x12
        assert s.read_byte(symbols["answer"]) == 0x34
        assert s.read(0x0400, 1) == bytes([8])  # "H" in the screen's corner

    assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS


def test_the_same_build_runs_the_same_way_every_time(hello_build):
    # A fixed seed and machine model: the program starts on the same cycle,
    # so even the free-running CIA timer reads the same.
    prg, symbols = hello_build
    seen = []

    def scenario(s):
        s.run_until("exec", "done")
        seen.append(s.read_byte("timer_at_start"))

    for _ in range(2):
        assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS
    assert seen[0] == seen[1]


def test_a_run_slower_than_the_wall_clock_limit_times_out(hello_build):
    prg, symbols = hello_build

    def scenario(s):
        s.run_until("exec", 0x0002)

    outcome = run(prg, scenario, symbols=symbols, limit=10**12, wall_timeout=1.0)
    assert outcome.verdict is Verdict.TIMEOUT


def test_the_wall_clock_limit_is_for_the_whole_scenario_not_each_step(hello_build):
    # Each step takes a fraction of the limit, but together they run far past it.
    prg, symbols = hello_build

    def scenario(s):
        while True:
            s.run_frames(1)

    started = time.monotonic()
    outcome = run(prg, scenario, symbols=symbols, limit=10**12, wall_timeout=3.0)
    assert outcome.verdict is Verdict.TIMEOUT
    assert "wall-clock limit of 3 s" in outcome.reason
    assert time.monotonic() - started < 15


def test_vice_that_dies_at_once_shows_its_own_output(hello_build, tmp_path, monkeypatch):
    # A crash before the monitor comes up is otherwise a bare exit code.
    prg, _ = hello_build
    fake = tmp_path / "x64sc"
    fake.write_text("#!/bin/sh\necho 'no ROMs found in /nowhere'\nexit 3\n")
    fake.chmod(0o755)
    monkeypatch.setenv("X64SC", str(fake))

    with pytest.raises(RuntimeError, match="no ROMs found in /nowhere"):
        run(prg, lambda s: None)
