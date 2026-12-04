"""Scenarios for the music fixture App: the tune plays wherever the Layout puts it."""
from c64 import Session

# $d400-$d418 after 100 calls of play, recorded from the tune at the address
# it was composed for ($1000), where relocation changes nothing.
SID_AFTER_100_PLAYS = bytes.fromhex("c80300084109a951010000210a00760700001000f00000000f")


def wait_for_plays(s: Session, count):
    s.run_until("exec", "played", until=lambda s: s.read_byte("plays") == count)


def scenario_sid_registers_change_as_it_plays(s: Session):
    wait_for_plays(s, 10)
    before = s.read(0xD400, 25)
    wait_for_plays(s, 20)
    assert s.read(0xD400, 25) != before


def scenario_it_plays_what_it_was_composed_to_play(s: Session):
    wait_for_plays(s, 100)
    assert s.read(0xD400, 25) == SID_AFTER_100_PLAYS, s.read(0xD400, 25).hex()
