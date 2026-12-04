"""The App's Scenarios: every function named scenario_* is one, run by `c64 test`."""
from c64 import Session


def scenario_shows_the_greeting(s: Session):
    s.run_until("exec", "done")           # the App has finished drawing
    assert s.read_byte("drawn") == 11     # len("hello, c64!")
    s.assert_golden("screen")             # goldens/screen.png, made on CI's VICE
