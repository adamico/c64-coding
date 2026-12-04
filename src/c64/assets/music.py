"""Music: .sid files from any tracker, relocated to the Layout's address.

    [assets.music]
    kind = "music"
    files = ["assets/theme.sid", "assets/gameover.sid"]   # or { path = "..." }

Each file is a PSID file (what GoatTracker 2, SID Factory II and most other
trackers export; RSID files, whose players need a whole running C64, are
refused).  The tunes are placed one after another from the group's address.
Relocation moves a tune by whole 256-byte pages, so a tune's address keeps
the low byte it was composed for: a tune made at $1000 goes to $xx00.  The
first tune must sit at such an address; later ones are padded up to one.

For a file assets/theme.sid the include defines:
    theme             where the tune starts
    theme_init        call with A = the song (0-based) to start it
    theme_play        call once a frame (from the raster interrupt)
    theme_songs       how many songs the file holds
    theme_start_song  the song the composer marked as the default, 0-based
and the include's comments say which zero-page bytes the player uses, so
the App can keep clear of them.

How relocation works and where it stops is in c64.assets.relocate.
"""
from dataclasses import dataclass

from c64.assets import relocate
from c64.assets.converter import Converted
from c64.errors import C64Error

HEADER = 0x76  # a version 1 header; versions 2-4 add 6 bytes
IO = relocate.IO


@dataclass(frozen=True)
class Tune:
    name: str
    author: str
    load: int
    data: bytes
    init: int
    play: int
    songs: int
    start_song: int  # 0-based


def convert(group):
    data, out = bytearray(), Converted(data=b"", sid_writers=[])
    for entry in _files(group):
        rel = entry["path"]
        name = group.label_for(rel)
        tune = read(group.source(rel), rel)
        at = group.address + len(data)
        start = at + ((tune.load - at) & 0xFF)
        if not data and start != at:
            raise C64Error(
                f"Layout: music group {group.name} at ${at:04x}: {rel} was composed at "
                f"${tune.load:04x} and moves only by whole pages, so it must start at an "
                f"address ending in ${tune.load & 0xFF:02x} (such as ${start:04x})")
        data += bytes(start - at)
        if start < IO[1] and start + len(tune.data) > IO[0]:
            raise C64Error(
                f"Layout: music group {group.name}: {rel} at ${start:04x}-"
                f"${start + len(tune.data) - 1:04x} overlaps I/O (${IO[0]:04x}-${IO[1] - 1:04x}), "
                "where the CPU sees the chips, not RAM")
        moved = relocate.relocate(tune, start, rel)
        offset = len(data)
        data += moved.data
        out.sid_writers += sorted(offset + w for w in moved.sid_writers)
        out.labels[name] = offset
        out.labels[f"{name}_init"] = offset + tune.init - tune.load
        out.labels[f"{name}_play"] = offset + tune.play - tune.load
        out.constants[f"{name}_songs"] = tune.songs
        out.constants[f"{name}_start_song"] = tune.start_song
        out.comments.append(
            f"{name}: \"{tune.name}\" by {tune.author or 'unknown'} from {rel}, "
            f"{tune.songs} song(s), composed at ${tune.load:04x}")
        out.comments.append(f"  {name}_init with A = song (0-based), then {name}_play once a frame")
        if moved.zero_page:
            out.comments.append(f"  its player uses zero page {_ranges(moved.zero_page)}")
    out.data = bytes(data)
    return out


def read(path, rel):
    """The tune in PSID file `path` (named `rel` in errors)."""
    raw = path.read_bytes()

    def word(at):
        return raw[at] << 8 | raw[at + 1]

    if raw[:4] == b"RSID":
        raise C64Error(f"{rel}: an RSID file, whose player needs a whole running C64; "
                       "export it from the tracker as PSID")
    if raw[:4] != b"PSID" or len(raw) < HEADER + 2:
        raise C64Error(f"{rel}: not a .sid file (a PSID file starts with \"PSID\")")
    version, offset = word(4), word(6)
    if version not in (1, 2, 3, 4) or offset not in (0x76, 0x7C) or len(raw) < offset + 2:
        raise C64Error(f"{rel}: not a .sid file this Toolkit reads "
                       f"(PSID version {version}, data at ${offset:x})")
    load, init, play, songs, start = word(8), word(10), word(12), word(14), word(16)
    data = raw[offset:]
    if load == 0:  # the usual case: the data starts with its load address
        load, data = data[0] | data[1] << 8, data[2:]
    if not data or load + len(data) > 0x10000:
        raise C64Error(f"{rel}: its data ({len(data)} bytes at ${load:04x}) does not fit in memory")
    init = init or load
    end = load + len(data)
    if play == 0:
        raise C64Error(f"{rel}: its player installs its own interrupt (no play address); "
                       "the Toolkit needs a tune the App calls once a frame")
    for what, address in (("init", init), ("play", play)):
        if not load <= address < end:
            raise C64Error(f"{rel}: its {what} address ${address:04x} is outside its data "
                           f"(${load:04x}-${end - 1:04x})")
    if not 1 <= songs <= 256:
        raise C64Error(f"{rel}: it says it holds {songs} songs")
    return Tune(name=_text(raw[0x16:0x36]), author=_text(raw[0x36:0x56]), load=load,
                data=bytes(data), init=init, play=play, songs=songs,
                start_song=max(1, min(start, songs)) - 1)


def _text(field):
    return field.split(b"\0")[0].decode("latin-1").strip()


def _files(group):
    files = group.option("files")
    if not isinstance(files, list) or not files:
        raise C64Error(f"{group.where}: files must list the .sid files")
    entries = []
    for f in files:
        entry = {"path": f} if isinstance(f, str) else f
        if not isinstance(entry, dict) or "path" not in entry:
            raise C64Error(f"{group.where}: each file is a path or {{ path = ... }}")
        entries.append(entry)
    return entries


def _ranges(addresses):
    """"$fb-$fe, $02" for a set of zero-page addresses."""
    out, ordered = [], sorted(addresses)
    first = prev = ordered[0]
    for a in ordered[1:] + [None]:
        if a is not None and a == prev + 1:
            prev = a
            continue
        out.append(f"${first:02x}" if first == prev else f"${first:02x}-${prev:02x}")
        if a is not None:
            first = prev = a
    return ", ".join(out)
