"""Scenarios for the sfx fixture App: effects borrow voice 3 from the music and hand it back."""
from c64 import Session

VOICE3 = 0xD40E  # voice 3's seven registers: frequency, pulse width, control, attack/decay, sustain/release

# jump: pulse, pulse width $0800, envelope 0 9 0 0, steps A4 $2000 $2400*2 $1000.
# A4 (440 Hz) on a PAL C64 is $1d45.
JUMP_FREQUENCIES = [0x1D45, 0x2000, 0x2400, 0x2400, 0x1000]


def wait_for_plays(s: Session, count):
    s.run_until("exec", "played", until=lambda s: s.read_byte("plays") == count)


def trigger(s: Session, effect):
    """Have the App start effect number `effect` (0 jump, 1 hit) before the next frame."""
    s.write("request", [s.read(s.addr("effects") + effect)[0]])


def scenario_the_borrowed_voice_follows_the_effects_steps(s: Session):
    wait_for_plays(s, 50)
    trigger(s, 0)
    for frame, frequency in enumerate(JUMP_FREQUENCIES):
        wait_for_plays(s, 51 + frame)
        voice = s.read(VOICE3, 7)
        assert voice[0] | voice[1] << 8 == frequency, (frame, voice.hex())
        assert voice[2:] == bytes([0x00, 0x08, 0x41, 0x09, 0x00]), (frame, voice.hex())
