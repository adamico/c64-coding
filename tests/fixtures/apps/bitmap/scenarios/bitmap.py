"""Scenarios for the bitmap fixture App: the title bitmap is on screen."""
from c64 import Session


def scenario_title_is_shown(s: Session):
    s.run_until("exec", "shown")
    s.screenshot("title.png")
