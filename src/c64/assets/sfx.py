"""Sound effects: text tables compiled for the Toolkit's sound-effect routine.

    [layout]
    sfx = "$4000"                # the routine and the effects; with music, a $xx00 address

    [assets.sfx]
    kind = "sfx"
    files = ["assets/effects.sfx"]
    voice = 3                    # the voice an effect borrows: 1, 2 or 3 (default 3)
    music = "music"              # optional: the music group the voice is borrowed from

A table file holds effects; "#" starts a comment:

    effect jump                  # a name: a letter, then letters, digits or _
        wave     pulse           # triangle, sawtooth, pulse or noise
        pulse    $0800           # pulse width $000-$fff (pulse only; default $0800)
        envelope 0 9 0 0         # attack decay sustain release, each 0-15
        steps    A4 C#5 $2000*3  # one frequency a frame: a note (C4, F#3, Bb2;
                                 # A4 is 440 Hz) or a SID frequency ($0000-$ffff),
                                 # *n holds it n frames; up to 255 frames in all

`steps` may be split over several lines.  Effects are numbered in order,
through every file.  For a group named sfx, the include defines:

    sfx_start        call with A = an effect's number to play it from its first step
    sfx_update       call once a frame, from the raster interrupt (after the music's play)
    sfx_playing      a byte, nonzero while an effect holds the voice
    sfx_<effect>     the effect's number, for sfx_start (lda #sfx_jump / jsr sfx_start)
    sfx_<effect>_data where its table is
    sfx_effects      how many effects there are

With `music`, the music's player is changed to write the SID's registers to
a shadow copy at the start of the group (hence the $xx00 address), and
sfx_update copies that copy to the SID: so call sfx_update every frame or the
music stays silent.  While an effect plays, the borrowed voice is the
effect's; on the frame after its last step the voice is the music's again.
A player that writes the SID other than through absolute addresses can't be
redirected and fails the build.  The routine is c64/sfx.asm.
"""
import re
import subprocess
import tempfile
from pathlib import Path

from c64 import tass
from c64.app import load_app
from c64.assets import relocate
from c64.assets.converter import LABEL, Converted
from c64.errors import C64Error
from c64.symbols import read_symbols

ROUTINE = Path(__file__).parent.parent / "sfx.asm"
WAVES = {"triangle": 0x10, "sawtooth": 0x20, "pulse": 0x40, "noise": 0x80}
CLOCKS = {"pal": 985248, "ntsc": 1022727}
NOTES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
ROUTINE_LABELS = ("start", "update", "playing", "shadow")
RESERVED = set(ROUTINE_LABELS) | {"effects"}
MAX_FRAMES = 255


def convert(group):
    app = load_app(group.root)
    voice = group.option("voice", 3)
    if voice not in (1, 2, 3):
        raise C64Error(f"{group.where}: voice must be 1, 2 or 3, not {voice!r}")
    music = group.option("music")
    if music is not None and not isinstance(music, str):
        raise C64Error(f"{group.where}: music names the music group the voice is borrowed from")
    if music and group.address & 0xFF:
        raise C64Error(
            f"Layout: sfx group {group.name} at ${group.address:04x}: borrowing a voice from "
            f"{music} puts a copy of the SID's registers at its start, which must start a page "
            f"(an address ending in $00, such as ${(group.address + 0xFF) & 0xFF00:04x})")
    clock = CLOCKS[app.standard]
    effects = []
    for rel in _files(group):
        effects += parse(group.source(rel), rel, clock)
    if not effects:
        raise C64Error(f"{group.where}: its files define no effects")
    seen = {}
    for e in effects:
        if e.name in seen:
            raise C64Error(f"{e.where}: effect {e.name} is already defined at {seen[e.name]}")
        seen[e.name] = e.where

    data, symbols = _assemble(tass.ensure(app.tass_version), group.address, voice - 1,
                              bool(music), effects)
    out = Converted(data=data)
    for name in ROUTINE_LABELS:
        if name in symbols:
            out.labels[f"{group.name}_{name}"] = symbols[name] - group.address
    for number, e in enumerate(effects):
        out.labels[f"{group.name}_{e.name}_data"] = symbols[f"effect_{number}"] - group.address
        out.constants[f"{group.name}_{e.name}"] = number
    out.constants[f"{group.name}_effects"] = len(effects)
    out.comments.append(f"{len(effects)} effect(s) on voice {voice}: "
                        f"lda #{group.name}_<effect> / jsr {group.name}_start; "
                        f"jsr {group.name}_update once a frame")
    if music:
        out.comments.append(f"borrows voice {voice} from music group {music}, whose player "
                            f"now writes ${group.address:04x}-${group.address + 24:04x}: "
                            f"{group.name}_update copies that to the SID")
        out.link = lambda converted: _borrow(group, music, converted)
    return out


class Effect:
    def __init__(self, name, where):
        self.name, self.where = name, where
        self.wave = self.envelope = None
        self.pulse = 0x800
        self.steps = []

    def table(self):
        attack, decay, sustain, release = self.envelope
        out = [self.wave, attack << 4 | decay, sustain << 4 | release,
               self.pulse & 0xFF, self.pulse >> 8, len(self.steps)]
        for f in self.steps:
            out += [f & 0xFF, f >> 8]
        return out


def parse(path, rel, clock):
    """The effects in table file `path` (named `rel` in errors)."""
    effects, current = [], None

    def done():
        if current is None:
            return
        for what in ("wave", "envelope"):
            if getattr(current, what) is None:
                raise C64Error(f"{current.where}: effect {current.name} has no {what}")
        if not current.steps:
            raise C64Error(f"{current.where}: effect {current.name} has no steps")
        effects.append(current)

    for number, line in enumerate(path.read_text().splitlines(), 1):
        where = f"{rel}:{number}"
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        key, values = words[0], words[1:]
        if key == "effect":
            done()
            if len(values) != 1 or not LABEL.match(values[0]):
                raise C64Error(f"{where}: effect needs one name (a letter, then letters, digits or _)")
            if values[0] in RESERVED:
                raise C64Error(f"{where}: an effect can't be called {values[0]}, "
                               "a name the routine uses")
            current = Effect(values[0], where)
            continue
        if current is None:
            raise C64Error(f"{where}: {key} before any effect (start one with `effect <name>`)")
        if key == "wave":
            if len(values) != 1 or values[0] not in WAVES:
                raise C64Error(f"{where}: wave must be one of {', '.join(WAVES)}")
            current.wave = WAVES[values[0]]
        elif key == "pulse":
            if len(values) != 1:
                raise C64Error(f"{where}: pulse needs one pulse width ($000-$fff)")
            current.pulse = _number(values[0], 0xFFF, where, "the pulse width")
        elif key == "envelope":
            if len(values) != 4:
                raise C64Error(f"{where}: envelope needs 4 values (attack decay sustain release), "
                               f"not {len(values)}")
            current.envelope = [_number(v, 15, where, "an envelope value") for v in values]
        elif key == "steps":
            if not values:
                raise C64Error(f"{where}: steps needs at least one frequency or note")
            for value in values:
                current.steps += _step(value, clock, where)
            if len(current.steps) > MAX_FRAMES:
                raise C64Error(f"{where}: effect {current.name} lasts {len(current.steps)} frames; "
                               f"the most is {MAX_FRAMES}")
        else:
            raise C64Error(f"{where}: unknown setting {key!r} "
                           "(an effect has wave, pulse, envelope and steps)")
    done()
    return effects


def _step(text, clock, where):
    value, _, repeat = text.partition("*")
    frames = 1
    if repeat:
        if not repeat.isdigit() or int(repeat) < 1:
            raise C64Error(f"{where}: {text}: *n needs a whole number of frames, 1 or more")
        frames = int(repeat)
    m = re.fullmatch(r"([A-G])([#b]?)(\d)", value)
    if m:
        letter, accidental, octave = m.groups()
        semitone = (int(octave) + 1) * 12 + NOTES[letter] + {"#": 1, "b": -1, "": 0}[accidental]
        frequency = round(440 * 2 ** ((semitone - 69) / 12) * (1 << 24) / clock)
        if frequency > 0xFFFF:
            raise C64Error(f"{where}: {value} is too high for the SID")
    else:
        frequency = _number(value, 0xFFFF, where, "a step",
                            "a note (C4, F#3, Bb2) or a SID frequency ($0000-$ffff)")
    return [frequency] * frames


def _number(text, top, where, what, expected=None):
    try:
        if text.startswith("$"):
            value = int(text[1:], 16)
        elif text.lower().startswith("0x"):
            value = int(text[2:], 16)
        else:
            value = int(text, 10)
    except ValueError:
        value = None
    if value is None or not 0 <= value <= top:
        raise C64Error(f"{where}: {text} is not {what}: expected {expected or f'0-{top}'}")
    return value


def _files(group):
    files = group.option("files")
    if not isinstance(files, list) or not files or not all(isinstance(f, str) for f in files):
        raise C64Error(f"{group.where}: files must list the sound-effect table files")
    return files


def _assemble(tass_binary, address, voice, music, effects):
    """The routine and the effects' tables at `address`: (bytes, {label: address})."""
    lines = [f"VOICE = {voice}", f"MUSIC = {int(music)}", f"        * = ${address:04x}",
             f'        .include "{ROUTINE}"',
             "effects_lo .byte " + ", ".join(f"<effect_{n}" for n in range(len(effects))),
             "effects_hi .byte " + ", ".join(f">effect_{n}" for n in range(len(effects)))]
    for n, e in enumerate(effects):
        lines.append(f"effect_{n} .byte " + ", ".join(f"${b:02x}" for b in e.table()))
    with tempfile.TemporaryDirectory(prefix="c64-sfx-") as work:
        work = Path(work)
        (work / "sfx.asm").write_text("\n".join(lines) + "\n")
        result = subprocess.run(
            [str(tass_binary), "--quiet", "--nostart", "--vice-labels", "-l", "sfx.lbl",
             "-o", "sfx.bin", "sfx.asm"],
            cwd=work, capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise C64Error(f"64tass failed on the sound-effect routine:\n"
                           f"{(result.stderr + result.stdout).rstrip()}")
        return (work / "sfx.bin").read_bytes(), read_symbols(work / "sfx.lbl")


def _borrow(group, music, converted):
    """Point the music group's SID writes at the shadow at the start of `group`."""
    tune = converted.get(music)
    if tune is None or tune.sid_writers is None:
        raise C64Error(f"{group.where}: music = {music!r} names no music group")
    data = bytearray(tune.data)
    shadow = group.address >> 8
    for at in tune.sid_writers:
        name, mode = relocate.OPCODES[data[at]]
        if mode not in (relocate.ABS, relocate.ABX, relocate.ABY) or data[at + 2] != 0xD4:
            raise C64Error(
                f"{group.where}: the player in music group {music} writes the SID with "
                f"{name} at offset ${at:04x} other than through a $d4xx address, so the "
                "sound-effect routine can't borrow a voice from it")
        data[at + 2] = shadow
    tune.data = bytes(data)
