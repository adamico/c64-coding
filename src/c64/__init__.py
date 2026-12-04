"""The c64 Toolkit: build, run and test Commodore 64 Apps.

Scenarios are written against the names exported here:

    from c64 import Session, Timeout

    def scenario_shows_the_answer(s: Session):
        s.run_until("exec", "main_loop")
        assert s.read_byte("answer") == 42
"""
from c64.runner import Outcome, Verdict, run
from c64.session import DOWN, FIRE, LEFT, RIGHT, UP, Session, Timeout
from c64.symbols import read_symbols

__all__ = [
    "DOWN", "FIRE", "LEFT", "RIGHT", "UP",
    "Outcome", "Session", "Timeout", "Verdict", "read_symbols", "run",
]
