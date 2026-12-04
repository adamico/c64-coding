"""Scenarios for the sprites fixture App: the ball's data is where its label says."""
from c64 import Session

BALL = bytes([0xFF, 0x00, 0x00, 0x80, 0x81, 0x00]) + bytes(57)


def scenario_ball_data_is_at_its_label(s: Session):
    s.run_until("exec", "done")
    assert s.read("ball", 63) == BALL, s.read("ball", 63).hex()


def scenario_sprite_0_points_at_the_ball(s: Session):
    s.run_until("exec", "done")
    assert s.read_byte(0x07F8) == 0x2000 // 64
    assert s.read_byte(0xD027) & 15 == 2  # red
