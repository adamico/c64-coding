"""Scenarios for the hello fixture App: every function named scenario_* is one."""
from c64 import Session


def scenario_stores_the_answer(s: Session):
    s.run_until("exec", "done")
    assert s.read_byte("answer") == 42


def scenario_puts_an_h_on_screen(s: Session):
    s.run_until("exec", "done")
    assert s.read_byte(0x0400) == 8
