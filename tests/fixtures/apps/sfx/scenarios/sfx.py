"""Scenarios for the sfx fixture App: effects borrow voice 3 from the music and hand it back."""
from c64 import Session

VOICE3 = 0xD40E  # voice 3's seven registers: frequency, pulse width, control, attack/decay, sustain/release

# jump: pulse, pulse width $0800, envelope 0 9 0 0, steps A4 $2000 $2400*2 $1000.
# A4 (440 Hz) on a PAL C64 is $1d45.
JUMP_FREQUENCIES = [0x1D45, 0x2000, 0x2400, 0x2400, 0x1000]


# $d400-$d418 after n calls of the tune's play, recorded from the music
# fixture App, which plays the same tune with no effects.
MUSIC_ALONE = {
    51: bytes.fromhex("660300084109a951010000210a00a50600001100f00000000f"),
    53: bytes.fromhex("6a0300084109a951010000210a00a50600001100f00000000f"),
    55: bytes.fromhex("6e0300084109a923030000210a00a50600001100f00000000f"),
    56: bytes.fromhex("700300084109a991010000210a00a50600001100f00000000f"),
    100: bytes.fromhex("c80300084109a951010000210a00760700001000f00000000f"),
}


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


def scenario_the_music_keeps_its_other_voices_and_gets_its_voice_back(s: Session):
    wait_for_plays(s, 50)
    trigger(s, 0)
    for plays in (51, 53, 55):  # jump plays on voice 3 for 5 frames
        wait_for_plays(s, plays)
        sid = s.read(0xD400, 25)
        assert sid[:14] == MUSIC_ALONE[plays][:14], (plays, sid.hex())  # voices 1 and 2
        assert sid[21:] == MUSIC_ALONE[plays][21:], (plays, sid.hex())  # filter and volume
        assert sid[14:21] != MUSIC_ALONE[plays][14:21], (plays, sid.hex())
    assert s.read_byte("sfx_playing")
    for plays in (56, 100):  # the frame after its last step, voice 3 is the music's
        wait_for_plays(s, plays)
        assert s.read(0xD400, 25) == MUSIC_ALONE[plays], (plays, s.read(0xD400, 25).hex())
    assert not s.read_byte("sfx_playing")


def scenario_without_music_the_voice_is_released_after_the_effect(s: Session):
    """For the App built with WITH_MUSIC = 0 and no music group."""
    wait_for_plays(s, 50)
    trigger(s, 0)
    wait_for_plays(s, 55)
    assert s.read(VOICE3 + 4, 1)[0] == 0x41  # its last step: pulse, gate on
    wait_for_plays(s, 56)
    assert s.read(VOICE3, 7) == bytes([0x00, 0x10, 0x00, 0x08, 0x40, 0x09, 0x00])  # gate off
    assert not s.read_byte("sfx_playing")
