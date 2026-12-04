"""Scenarios for the charset fixture App: the level's map is drawn on screen."""
from c64 import Session


def scenario_the_level_is_drawn(s: Session):
    s.run_until("exec", "done")
    s.screenshot("level.png")
