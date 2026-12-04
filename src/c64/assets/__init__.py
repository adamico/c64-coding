"""The Asset pipeline: Asset sources become C64 data placed by the App's Layout.

In c64.toml, each `[assets.<group>]` table is one Asset group of one kind,
and `[layout]` gives every group its address:

    [layout]
    vic_bank = 0                # the active 16K VIC bank: 0-3 ($0000, $4000, $8000, $c000)
    sprites = "$2000"           # each Asset group's address ("$2000" or 0x2000)

    [assets.sprites]
    kind = "sprites"            # which converter reads it (see CONVERTERS)
    files = ["assets/ball.png"] # the rest is the kind's own settings

`c64 build` runs `prepare` before assembling: each group's converter turns
its sources into bytes (stopping on any Hardware Limit), the Layout is
checked, and everything generated goes to build/assets/:

    build/assets/<group>.bin    the group's bytes, placed at its address
    build/assets/assets.asm     the 64tass include of every Asset label and constant
    build/assets/code.map       64tass's memory map of the code, checked against the Layout

The include is assembled after the App's own source, so code uses Asset
labels without including anything.  It only defines labels (in .virtual
blocks), so 64tass's memory map shows the code alone; `Assets.place` then
checks the code against the Layout and merges the Asset bytes into the .prg.

To add an Asset kind, write a converter (see c64.assets.converter) and
register it in CONVERTERS.  A converter may place Parts of its data at
other addresses (a bitmap's screen data); each is its own Layout region.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from c64.assets import bitmap, charset, layout, music, sfx, sprites
from c64.assets.converter import Converted, Group
from c64.errors import C64Error

CONVERTERS = {
    "bitmap": bitmap.convert,
    "charset": charset.convert,
    "music": music.convert,
    "sfx": sfx.convert,
    "sprites": sprites.convert,
}

INCLUDE = "assets.asm"


@dataclass
class Assets:
    """The converted Asset groups of one build."""
    regions: list = field(default_factory=list)
    data: dict = field(default_factory=dict)  # group name -> bytes
    includes: list = field(default_factory=list)
    memory_map: Path | None = None  # where 64tass should write its memory map, if needed

    def place(self, prg):
        """Check the code (from 64tass's memory map) against the Layout, then merge the data into `prg`."""
        if not self.regions:
            return
        layout.check_code(self.regions, _code_ranges(self.memory_map))
        image = prg.read_bytes()
        load = image[0] | image[1] << 8
        chunks = [(load, image[2:])] + [(r.start, self.data[r.name]) for r in self.regions]
        low = min(start for start, _ in chunks)
        high = max(start + len(data) for start, data in chunks)
        merged = bytearray(high - low)
        for start, data in chunks:
            merged[start - low:start - low + len(data)] = data
        partial = prg.with_name(f".{prg.name}.part")
        partial.write_bytes(bytes([low & 0xFF, low >> 8]) + merged)
        partial.replace(prg)


def prepare(app):
    """Convert every Asset group of `app`, check the Layout, and write build/assets/."""
    config = app.config
    groups = _groups(app.root, config)
    out_dir = app.build_dir / "assets"
    for stale in out_dir.glob("*") if out_dir.is_dir() else ():
        stale.unlink()
    if not groups:
        return Assets()
    converted = {g.name: CONVERTERS[g.kind](g) for g in groups}
    for c in list(converted.values()):
        if c.link:
            c.link(converted)
    assets = Assets()
    for g in groups:
        c = converted[g.name]
        assets.regions.append(layout.Region(g.name, g.address, g.address + len(c.data), c.graphics))
        assets.data[g.name] = c.data
        for part in c.parts:
            assets.regions.append(layout.Region(part.name, part.address,
                                                part.address + len(part.data), part.graphics))
            assets.data[part.name] = part.data
    layout.check(assets.regions, _vic_bank(config))
    out_dir.mkdir(parents=True, exist_ok=True)
    for g in groups:
        (out_dir / f"{g.name}.bin").write_bytes(converted[g.name].data)
        for part in converted[g.name].parts:
            (out_dir / f"{part.name}.bin").write_bytes(part.data)
    include = out_dir / INCLUDE
    include.write_text(_include(groups, converted))
    assets.includes.append(include)
    assets.memory_map = out_dir / "code.map"
    return assets


def _vic_bank(config):
    return layout.parse_bank(config.get("layout", {}).get("vic_bank", 0), "c64.toml [layout]")


def _groups(root, config):
    tables = config.get("assets", {})
    places = {k: v for k, v in config.get("layout", {}).items() if k != "vic_bank"}
    for name in places:
        if name not in tables:
            raise C64Error(f"c64.toml [layout] places {name}, but there is no [assets.{name}]")
    groups = []
    for name, table in tables.items():
        where = f"c64.toml [assets.{name}]"
        if not re.match(r"[A-Za-z][A-Za-z0-9_]*$", name):
            raise C64Error(f"{where}: an Asset group's name must make a label "
                           "(a letter, then letters, digits or _)")
        kind = table.get("kind")
        if kind not in CONVERTERS:
            raise C64Error(f"{where}: kind must be one of {', '.join(sorted(CONVERTERS))}, not {kind!r}")
        if name not in places:
            raise C64Error(f"{where}: the Layout gives it no address (add {name} = \"$xxxx\" to [layout])")
        address = layout.parse_address(places[name], f"c64.toml [layout] {name}")
        groups.append(Group(name=name, kind=kind, address=address, options=table, root=Path(root)))
    return groups


def _include(groups, converted):
    lines = ["; Generated by `c64 build` from c64.toml's [assets] and [layout]. Do not edit:",
             "; it is rebuilt on every build.", ""]
    for g in groups:
        c: Converted = converted[g.name]
        end = g.address + len(c.data)
        lines.append(f"; {g.name}: {g.kind} at ${g.address:04x}-${end - 1:04x}")
        lines += [f";   {comment}" for comment in c.comments]
        lines.append(f"        .virtual ${g.address:04x}")
        lines.append(g.name)
        at = 0
        for name, offset in sorted(c.labels.items(), key=lambda item: item[1]):
            if offset > at:
                lines.append(f"        .fill {offset - at}")
                at = offset
            lines.append(name)
        if len(c.data) > at:
            lines.append(f"        .fill {len(c.data) - at}")
        lines.append(f"{g.name}_end")
        lines.append("        .endv")
        for part in c.parts:
            lines.append(f"        .virtual ${part.address:04x}")
            lines.append(part.name)
            lines.append(f"        .fill {len(part.data)}")
            lines.append("        .endv")
        for name, value in c.constants.items():
            lines.append(f"{name} = {value}")
        lines.append("")
    return "\n".join(lines)


def _code_ranges(memory_map):
    """[(start, end exclusive)] of the Data ranges in a 64tass memory map file."""
    ranges = []
    for line in Path(memory_map).read_text().splitlines():
        m = re.match(r"Data:\s+\d+\s+\$([0-9a-fA-F]+)-\$([0-9a-fA-F]+)", line)
        if m:
            ranges.append((int(m.group(1), 16), int(m.group(2), 16) + 1))
    return ranges
