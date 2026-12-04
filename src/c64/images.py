"""Shipping formats beyond the .prg: a D64 disk image and a cartridge image.

Both wrap the .prg 64tass wrote, so the same program runs from any of them.

D64: a 35-track 1541 disk holding the program as its only file, named after
the App, so LOAD"*",8,1 (what VICE's autostart types) loads it.

CRT: a Magic Desk cartridge (VICE type 19, 8 KiB banks at $8000).  Bank 0
starts with a boot routine, assembled by 64tass from cartridge.asm, that
initialises the KERNAL and BASIC, copies the program out of the banks to its
load address, switches the cartridge off (so all 64 KiB of RAM is the
program's again) and RUNs it.  The program must start with a BASIC stub at
$0801, as `c64 build`'s .prg does.
"""
import struct
import subprocess
import tempfile
from pathlib import Path

from c64.errors import C64Error

# --- D64 --------------------------------------------------------------------

TRACKS = 35
DIR_TRACK = 18
INTERLEAVE = 10


def _sectors(track):
    return 21 if track <= 17 else 19 if track <= 24 else 18 if track <= 30 else 17


def _offset(track, sector):
    return (sum(_sectors(t) for t in range(1, track)) + sector) * 256


def _petscii(name, length=16):
    text = name.upper().encode("ascii", "replace")[:length]
    return text.ljust(length, b"\xa0")


def write_d64(prg, d64, name):
    """Write `prg` as the only file on a fresh D64 at `d64`, named `name`."""
    data = Path(prg).read_bytes()
    image = bytearray(_offset(TRACKS + 1, 0))
    used = {(DIR_TRACK, 0), (DIR_TRACK, 1)}

    # Allocate data sectors: the tracks nearest the directory first.
    chunks = [data[i:i + 254] for i in range(0, len(data), 254)] or [b""]
    tracks = [*range(DIR_TRACK - 1, 0, -1), *range(DIR_TRACK + 1, TRACKS + 1)]
    chain = []
    for track in tracks:
        sector = 0
        free = [s for s in range(_sectors(track))]
        while free and len(chain) < len(chunks):
            while sector not in free:
                sector = (sector + 1) % _sectors(track)
            free.remove(sector)
            chain.append((track, sector))
            sector = (sector + INTERLEAVE) % _sectors(track)
        if len(chain) == len(chunks):
            break
    if len(chain) < len(chunks):
        raise C64Error(f"{prg}: {len(data)} bytes do not fit on a D64")
    for i, ((track, sector), chunk) in enumerate(zip(chain, chunks)):
        at = _offset(track, sector)
        link = chain[i + 1] if i + 1 < len(chain) else (0, len(chunk) + 1)
        image[at:at + 2] = bytes(link)
        image[at + 2:at + 2 + len(chunk)] = chunk
        used.add((track, sector))

    # Directory: one PRG entry.
    entry = bytearray(32)
    entry[0:2] = b"\x00\xff"
    entry[2] = 0x82  # PRG, closed
    entry[3:5] = bytes(chain[0])
    entry[5:21] = _petscii(name)
    entry[30:32] = struct.pack("<H", len(chain))
    at = _offset(DIR_TRACK, 1)
    image[at:at + 32] = entry

    # BAM.
    bam = bytearray(256)
    bam[0:4] = bytes([DIR_TRACK, 1, 0x41, 0])
    for track in range(1, TRACKS + 1):
        bits = sum(1 << s for s in range(_sectors(track)) if (track, s) not in used)
        bam[4 * track:4 * track + 4] = bytes([bin(bits).count("1")]) + bits.to_bytes(3, "little")
    bam[144:160] = _petscii(name)
    bam[160:171] = b"\xa0\xa0" + b"01" + b"\xa0" + b"2A" + b"\xa0" * 4
    at = _offset(DIR_TRACK, 0)
    image[at:at + 256] = bam

    Path(d64).write_bytes(image)


# --- CRT --------------------------------------------------------------------

BOOT = Path(__file__).with_name("cartridge.asm")
BANK = 0x2000
MAGIC_DESK = 19
BASIC_START = 0x0801
IO = 0xD000


def write_crt(tass, prg, crt, name):
    """Write `prg` into a Magic Desk cartridge at `crt` that boots and RUNs it.

    `tass` is the 64tass binary that assembles the boot routine.
    """
    data = Path(prg).read_bytes()
    load, body = int.from_bytes(data[:2], "little"), data[2:]
    end = load + len(body)
    if load != BASIC_START or not body:
        raise C64Error(f"{prg}: a cartridge needs a program with a BASIC stub at $0801, "
                       f"not one loading at ${load:04x}")
    if end > IO:
        raise C64Error(f"{prg}: a cartridge program must end below $d000, "
                       f"but ${load:04x}-${end - 1:04x} runs into the I/O area")
    with tempfile.TemporaryDirectory(prefix="c64-crt-") as work:
        work = Path(work)
        (work / "crt.asm").write_text(
            f"LOAD = ${load:04x}\nLENGTH = ${len(body):04x}\nEND = ${end:04x}\n"
            f'.include "{BOOT}"\n'
        )
        result = subprocess.run(
            [str(tass), "--quiet", "--nostart", "-o", "boot.bin", "crt.asm"],
            cwd=work, capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise C64Error(f"64tass failed on the cartridge boot routine:\n"
                           f"{(result.stderr + result.stdout).rstrip()}")
        rom = (work / "boot.bin").read_bytes() + body
    rom += b"\xff" * (-len(rom) % BANK)

    header = struct.pack(
        ">16sIHHBB6x32s", b"C64 CARTRIDGE   ", 0x40, 0x0100, MAGIC_DESK,
        0, 1,  # EXROM active, GAME inactive: 8 KiB at $8000
        name.upper().encode("ascii", "replace")[:32],
    )
    chips = b"".join(
        struct.pack(">4sIHHHH", b"CHIP", 0x10 + BANK, 0, bank, 0x8000, BANK)
        + rom[bank * BANK:(bank + 1) * BANK]
        for bank in range(len(rom) // BANK)
    )
    Path(crt).write_bytes(header + chips)
