"""Scenarios for the bitmap fixture App: the title bitmap is on screen."""
from c64 import Session


def shown(s: Session):
    """Run until the App has set up the screen, then one whole frame drawn with it."""
    s.run_until("exec", "shown")
    s.run_frames(1)


def scenario_title_is_shown(s: Session):
    shown(s)
    s.screenshot("title.png")


def scenario_title_matches_its_golden(s: Session):
    shown(s)
    s.assert_golden("title")
