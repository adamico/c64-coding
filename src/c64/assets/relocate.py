"""Relocating a .sid tune: trace its player on an emulated 6502, then move it by whole pages.

A tune's player refers to its own code and data by absolute address, in
instruction operands and in data (pointer tables, addresses loaded as
immediates and stored in zero page, addresses pushed for an RTS jump).
Which bytes are such addresses can't be told from the bytes alone, so, as
sidreloc does, the relocator runs the player and watches it:

1. Trace.  For every song, init and then play for FRAMES frames run on an
   emulated 6502 in which every byte carries a tag: the address in the
   tune's file it was loaded from (or none).  Tags travel with values
   through registers, memory, the stack and arithmetic.  Whenever the CPU
   forms an address inside the tune (an absolute operand, a zero-page
   pointer, a JMP vector, an RTS return address), the tag of its high byte
   names the file byte that holds that address's page.
2. Fill in.  Code the trace never ran (branches never taken, rarely used
   commands) is followed statically from the code that did run; absolute
   operands there that point into the tune are added.
3. Move.  A tune moves by whole pages, so only those high bytes change.
4. Verify.  The moved tune runs again at its new address, and every SID
   register write of every frame of every song must be the same as the
   original's.  Anything the trace missed that matters shows up here, and
   the build stops rather than ship a tune that plays wrongly.

Limits: a player that installs its own interrupt (RSID, no play address),
writes outside its own memory (other than zero page, the stack and I/O), or
uses undocumented opcodes is refused.  Addresses formed only on paths the
trace never ran, other than absolute operands, are not seen; the
verification covers only the traced frames.

The tracer also records every SID write and the player instruction that
made it (SID_WRITERS), which is where a sound-effect routine can intercept
or redirect the player's writes to a voice.
"""
from dataclasses import dataclass, field

from c64.errors import C64Error

FRAMES = 1500          # play calls traced per song: 30 s of a PAL tune
MAX_STEPS = 200_000    # instructions one init or play call may take
IO = (0xD000, 0xE000)
SID = (0xD400, 0xD800)

# Addressing modes: (operand length, kind)
IMP, ACC, IMM, ZP, ZPX, ZPY, REL, IZX, IZY, ABS, ABX, ABY, IND = range(13)
LENGTH = {IMP: 1, ACC: 1, IMM: 2, ZP: 2, ZPX: 2, ZPY: 2, REL: 2, IZX: 2, IZY: 2,
          ABS: 3, ABX: 3, ABY: 3, IND: 3}


def _opcodes():
    ops = {}
    group = {IZX: 0x00, ZP: 0x04, IMM: 0x08, ABS: 0x0C, IZY: 0x10, ZPX: 0x14, ABY: 0x18, ABX: 0x1C}
    for k, name in enumerate(("ORA", "AND", "EOR", "ADC", "STA", "LDA", "CMP", "SBC")):
        for mode, off in group.items():
            if not (name == "STA" and mode == IMM):
                ops[0x01 + 0x20 * k + off] = (name, mode)
    shift = {ACC: 0x08, ZP: 0x04, ABS: 0x0C, ZPX: 0x14, ABX: 0x1C}
    for k, name in enumerate(("ASL", "ROL", "LSR", "ROR")):
        for mode, off in shift.items():
            ops[0x02 + 0x20 * k + off] = (name, mode)
    for base, name in ((0xC2, "DEC"), (0xE2, "INC")):
        for mode, off in shift.items():
            if mode != ACC:
                ops[base + off] = (name, mode)
    for op, name in ((0x10, "BPL"), (0x30, "BMI"), (0x50, "BVC"), (0x70, "BVS"),
                     (0x90, "BCC"), (0xB0, "BCS"), (0xD0, "BNE"), (0xF0, "BEQ")):
        ops[op] = (name, REL)
    ops.update({
        0x24: ("BIT", ZP), 0x2C: ("BIT", ABS), 0x00: ("BRK", IMP),
        0x18: ("CLC", IMP), 0xD8: ("CLD", IMP), 0x58: ("CLI", IMP), 0xB8: ("CLV", IMP),
        0x38: ("SEC", IMP), 0xF8: ("SED", IMP), 0x78: ("SEI", IMP),
        0xE0: ("CPX", IMM), 0xE4: ("CPX", ZP), 0xEC: ("CPX", ABS),
        0xC0: ("CPY", IMM), 0xC4: ("CPY", ZP), 0xCC: ("CPY", ABS),
        0xCA: ("DEX", IMP), 0x88: ("DEY", IMP), 0xE8: ("INX", IMP), 0xC8: ("INY", IMP),
        0x4C: ("JMP", ABS), 0x6C: ("JMP", IND), 0x20: ("JSR", ABS),
        0x40: ("RTI", IMP), 0x60: ("RTS", IMP), 0xEA: ("NOP", IMP),
        0xA2: ("LDX", IMM), 0xA6: ("LDX", ZP), 0xB6: ("LDX", ZPY), 0xAE: ("LDX", ABS), 0xBE: ("LDX", ABY),
        0xA0: ("LDY", IMM), 0xA4: ("LDY", ZP), 0xB4: ("LDY", ZPX), 0xAC: ("LDY", ABS), 0xBC: ("LDY", ABX),
        0x86: ("STX", ZP), 0x96: ("STX", ZPY), 0x8E: ("STX", ABS),
        0x84: ("STY", ZP), 0x94: ("STY", ZPX), 0x8C: ("STY", ABS),
        0x48: ("PHA", IMP), 0x08: ("PHP", IMP), 0x68: ("PLA", IMP), 0x28: ("PLP", IMP),
        0xAA: ("TAX", IMP), 0xA8: ("TAY", IMP), 0xBA: ("TSX", IMP), 0x8A: ("TXA", IMP),
        0x9A: ("TXS", IMP), 0x98: ("TYA", IMP),
    })
    return ops


OPCODES = _opcodes()
BRANCHES = {"BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ"}


class PlayerError(Exception):
    """The player did something the relocator can't follow."""


class CPU:
    """A 6502 with tagged bytes, running a tune's player in an otherwise empty 64K of RAM."""

    def __init__(self, data, load, pages):
        self.mem = bytearray(0x10000)
        self.mem[load:load + len(data)] = data
        self.tag = [-1] * 0x10000
        self.tag[load:load + len(data)] = range(load, load + len(data))
        self.load, self.end = load, load + len(data)
        self.pages = pages            # pages that belong to the tune
        self.marks = set()            # file addresses holding the high byte of a tune address
        self.executed = set()         # instruction addresses run
        self.read = set()             # tune addresses read as data
        self.written = set()          # addresses written outside I/O
        self.sid = []                 # (register, value) written this call
        self.sid_writers = set()      # instruction addresses that wrote the SID
        self.a = self.x = self.y = 0
        self.ta = self.tx = self.ty = -1
        self.sp = 0xFF
        self.n = self.v = self.d = self.i = self.z = self.c = 0
        self.pc = 0
        self.at = 0                   # the instruction running

    # ----------------------------------------------------------- memory

    def rd(self, addr):
        if IO[0] <= addr < IO[1]:
            return 0, -1
        if self.load <= addr < self.end:
            self.read.add(addr)
        return self.mem[addr], self.tag[addr]

    def wr(self, addr, value, tag):
        if IO[0] <= addr < IO[1]:
            if SID[0] <= addr < SID[1]:
                self.sid.append((addr & 0x1F, value))
                self.sid_writers.add(self.at)
            return
        self.mem[addr] = value
        self.tag[addr] = tag
        self.written.add(addr)

    def push(self, value, tag):
        self.mem[0x100 + self.sp] = value
        self.tag[0x100 + self.sp] = tag
        self.sp = (self.sp - 1) & 0xFF

    def pull(self):
        self.sp = (self.sp + 1) & 0xFF
        return self.mem[0x100 + self.sp], self.tag[0x100 + self.sp]

    def note(self, base, effective, tag):
        """An address was formed from a high byte tagged `tag`."""
        if tag >= 0 and (base >> 8 in self.pages or (effective >> 8) & 0xFF in self.pages):
            self.marks.add(tag)

    # ------------------------------------------------------------ calls

    def call(self, address, a=0):
        """Run the subroutine at `address` until it returns; its SID writes."""
        self.sid = []
        self.a, self.ta = a, -1
        self.push(0xFF, -1)  # returns to $0000, which ends the call
        self.push(0xFF, -1)
        self.pc = address
        for _ in range(MAX_STEPS):
            if self.pc == 0:
                return self.sid
            if not self.load <= self.pc < self.end:
                raise PlayerError(f"it runs code at ${self.pc:04x}, outside the tune")
            self.step()
        raise PlayerError(f"a call to ${address:04x} did not return in {MAX_STEPS} instructions")

    # ------------------------------------------------------------- step

    def step(self):
        mem, pc = self.mem, self.pc
        op = mem[pc]
        if op not in OPCODES:
            raise PlayerError(f"it uses opcode ${op:02x} at ${pc:04x}, not a documented 6502 instruction")
        name, mode = OPCODES[op]
        self.executed.add(pc)
        self.at = pc
        self.pc = (pc + LENGTH[mode]) & 0xFFFF
        ea = None
        if mode == IMM:
            ea = pc + 1
        elif mode == ZP:
            ea = mem[pc + 1]
        elif mode == ZPX:
            ea = (mem[pc + 1] + self.x) & 0xFF
        elif mode == ZPY:
            ea = (mem[pc + 1] + self.y) & 0xFF
        elif mode in (ABS, ABX, ABY, IND):
            base = mem[pc + 1] | mem[pc + 2] << 8
            ea = (base + (self.x if mode == ABX else self.y if mode == ABY else 0)) & 0xFFFF
            self.note(base, ea, self.tag[pc + 2])
        elif mode == IZX:
            p = (mem[pc + 1] + self.x) & 0xFF
            ea = mem[p] | mem[(p + 1) & 0xFF] << 8
            self.note(ea, ea, self.tag[(p + 1) & 0xFF])
        elif mode == IZY:
            p = mem[pc + 1]
            base = mem[p] | mem[(p + 1) & 0xFF] << 8
            ea = (base + self.y) & 0xFFFF
            self.note(base, ea, self.tag[(p + 1) & 0xFF])
        elif mode == REL:
            off = mem[pc + 1]
            ea = (self.pc + off - (0x100 if off & 0x80 else 0)) & 0xFFFF
        getattr(self, "op_" + name)(ea, mode)

    # -------------------------------------------------------- flags

    def nz(self, value):
        self.n = value >> 7
        self.z = int(value == 0)
        return value

    def status(self):
        return (self.n << 7 | self.v << 6 | 0x30 | self.d << 3 | self.i << 2
                | self.z << 1 | self.c)

    def set_status(self, p):
        self.n, self.v, self.d = p >> 7 & 1, p >> 6 & 1, p >> 3 & 1
        self.i, self.z, self.c = p >> 2 & 1, p >> 1 & 1, p & 1

    def combine(self, ta, a, tm, m):
        """The tag of a result computed from A and an operand: the side that looks like a tune page."""
        a_in, m_in = a in self.pages, m in self.pages
        if m_in and not a_in:
            return tm
        if a_in and not m_in:
            return ta
        return ta if ta >= 0 else tm

    # -------------------------------------------------- instructions

    def op_LDA(self, ea, mode):
        v, self.ta = self.rd(ea)
        self.a = self.nz(v)

    def op_LDX(self, ea, mode):
        v, self.tx = self.rd(ea)
        self.x = self.nz(v)

    def op_LDY(self, ea, mode):
        v, self.ty = self.rd(ea)
        self.y = self.nz(v)

    def op_STA(self, ea, mode):
        self.wr(ea, self.a, self.ta)

    def op_STX(self, ea, mode):
        self.wr(ea, self.x, self.tx)

    def op_STY(self, ea, mode):
        self.wr(ea, self.y, self.ty)

    def op_TAX(self, ea, mode):
        self.x, self.tx = self.nz(self.a), self.ta

    def op_TAY(self, ea, mode):
        self.y, self.ty = self.nz(self.a), self.ta

    def op_TXA(self, ea, mode):
        self.a, self.ta = self.nz(self.x), self.tx

    def op_TYA(self, ea, mode):
        self.a, self.ta = self.nz(self.y), self.ty

    def op_TSX(self, ea, mode):
        self.x, self.tx = self.nz(self.sp), -1

    def op_TXS(self, ea, mode):
        self.sp = self.x

    def op_PHA(self, ea, mode):
        self.push(self.a, self.ta)

    def op_PHP(self, ea, mode):
        self.push(self.status(), -1)

    def op_PLA(self, ea, mode):
        v, self.ta = self.pull()
        self.a = self.nz(v)

    def op_PLP(self, ea, mode):
        self.set_status(self.pull()[0])

    def _alu(self, ea, fn):
        m, tm = self.rd(ea)
        self.ta = self.combine(self.ta, self.a, tm, m)
        self.a = fn(m)

    def op_ORA(self, ea, mode):
        self._alu(ea, lambda m: self.nz(self.a | m))

    def op_AND(self, ea, mode):
        self._alu(ea, lambda m: self.nz(self.a & m))

    def op_EOR(self, ea, mode):
        self._alu(ea, lambda m: self.nz(self.a ^ m))

    def op_ADC(self, ea, mode):
        self._alu(ea, self._adc)

    def op_SBC(self, ea, mode):
        self._alu(ea, self._sbc)

    def _adc(self, m):
        a, c = self.a, self.c
        if self.d:
            lo = (a & 0xF) + (m & 0xF) + c
            if lo > 9:
                lo += 6
            hi = (a >> 4) + (m >> 4) + (lo > 0xF)
            self.z = int((a + m + c) & 0xFF == 0)
            self.n = int(bool(hi & 8))
            self.v = int(bool(~(a ^ m) & (a ^ (hi << 4)) & 0x80))
            if hi > 9:
                hi += 6
            self.c = int(hi > 0xF)
            return (hi << 4 | lo & 0xF) & 0xFF
        r = a + m + c
        self.v = int(bool(~(a ^ m) & (a ^ r) & 0x80))
        self.c = int(r > 0xFF)
        return self.nz(r & 0xFF)

    def _sbc(self, m):
        a, borrow = self.a, 1 - self.c
        r = a - m - borrow
        self.v = int(bool((a ^ m) & (a ^ r) & 0x80))
        self.c = int(r >= 0)
        self.nz(r & 0xFF)
        if self.d:
            lo = (a & 0xF) - (m & 0xF) - borrow
            hi = (a >> 4) - (m >> 4)
            if lo < 0:
                lo -= 6
                hi -= 1
            if hi < 0:
                hi -= 6
            return (hi << 4 | lo & 0xF) & 0xFF
        return r & 0xFF

    def _compare(self, reg, ea):
        m = self.rd(ea)[0]
        self.c = int(reg >= m)
        self.nz((reg - m) & 0xFF)

    def op_CMP(self, ea, mode):
        self._compare(self.a, ea)

    def op_CPX(self, ea, mode):
        self._compare(self.x, ea)

    def op_CPY(self, ea, mode):
        self._compare(self.y, ea)

    def op_BIT(self, ea, mode):
        m = self.rd(ea)[0]
        self.n, self.v, self.z = m >> 7, m >> 6 & 1, int(self.a & m == 0)

    def _modify(self, ea, mode, fn):
        if mode == ACC:
            self.a = self.nz(fn(self.a))
        else:
            m, t = self.rd(ea)
            self.wr(ea, self.nz(fn(m)), t)

    def op_INC(self, ea, mode):
        self._modify(ea, mode, lambda m: (m + 1) & 0xFF)

    def op_DEC(self, ea, mode):
        self._modify(ea, mode, lambda m: (m - 1) & 0xFF)

    def op_ASL(self, ea, mode):
        def fn(m):
            self.c = m >> 7
            return (m << 1) & 0xFF
        self._modify(ea, mode, fn)

    def op_LSR(self, ea, mode):
        def fn(m):
            self.c = m & 1
            return m >> 1
        self._modify(ea, mode, fn)

    def op_ROL(self, ea, mode):
        def fn(m):
            r = (m << 1 | self.c) & 0xFF
            self.c = m >> 7
            return r
        self._modify(ea, mode, fn)

    def op_ROR(self, ea, mode):
        def fn(m):
            r = m >> 1 | self.c << 7
            self.c = m & 1
            return r
        self._modify(ea, mode, fn)

    def op_INX(self, ea, mode):
        self.x = self.nz((self.x + 1) & 0xFF)

    def op_DEX(self, ea, mode):
        self.x = self.nz((self.x - 1) & 0xFF)

    def op_INY(self, ea, mode):
        self.y = self.nz((self.y + 1) & 0xFF)

    def op_DEY(self, ea, mode):
        self.y = self.nz((self.y - 1) & 0xFF)

    def _branch(self, ea, taken):
        if taken:
            self.pc = ea

    def op_BPL(self, ea, mode):
        self._branch(ea, not self.n)

    def op_BMI(self, ea, mode):
        self._branch(ea, self.n)

    def op_BVC(self, ea, mode):
        self._branch(ea, not self.v)

    def op_BVS(self, ea, mode):
        self._branch(ea, self.v)

    def op_BCC(self, ea, mode):
        self._branch(ea, not self.c)

    def op_BCS(self, ea, mode):
        self._branch(ea, self.c)

    def op_BNE(self, ea, mode):
        self._branch(ea, not self.z)

    def op_BEQ(self, ea, mode):
        self._branch(ea, self.z)

    def op_JMP(self, ea, mode):
        if mode == IND:  # the 6502 reads the vector's high byte from the same page
            hi_at = (ea & 0xFF00) | ((ea + 1) & 0xFF)
            target = self.mem[ea] | self.mem[hi_at] << 8
            self.note(target, target, self.tag[hi_at])
            ea = target
        self.pc = ea

    def op_JSR(self, ea, mode):
        ret = (self.pc - 1) & 0xFFFF
        self.push(ret >> 8, -1)
        self.push(ret & 0xFF, -1)
        self.pc = ea

    def op_RTS(self, ea, mode):
        lo = self.pull()[0]
        hi, tag = self.pull()
        target = ((hi << 8 | lo) + 1) & 0xFFFF
        self.note(target, target, tag)
        self.pc = target

    def op_RTI(self, ea, mode):
        self.set_status(self.pull()[0])
        lo = self.pull()[0]
        hi, tag = self.pull()
        target = hi << 8 | lo
        self.note(target, target, tag)
        self.pc = target

    def op_BRK(self, ea, mode):
        raise PlayerError(f"it reaches BRK at ${(self.pc - 2) & 0xFFFF:04x}")

    def op_NOP(self, ea, mode):
        pass

    def op_CLC(self, ea, mode):
        self.c = 0

    def op_SEC(self, ea, mode):
        self.c = 1

    def op_CLD(self, ea, mode):
        self.d = 0

    def op_SED(self, ea, mode):
        self.d = 1

    def op_CLI(self, ea, mode):
        self.i = 0

    def op_SEI(self, ea, mode):
        self.i = 1

    def op_CLV(self, ea, mode):
        self.v = 0


@dataclass
class Relocated:
    data: bytes                                     # the tune, moved (plus any memory past its file it uses)
    zero_page: set = field(default_factory=set)     # zero-page addresses the player writes
    sid_writers: set = field(default_factory=set)   # offsets of the instructions that write the SID


def relocate(tune, start, rel, frames=FRAMES):
    """`tune` (a c64.assets.music.Tune) moved to `start`; `rel` names its file in errors."""
    load, end = tune.load, tune.load + len(tune.data)
    pages = _pages(load, end)
    try:
        played, cpus = [], []
        for song in range(tune.songs):
            cpu = CPU(tune.data, load, pages)
            played.append(_play(cpu, tune.init, tune.play, song, frames))
            cpus.append(cpu)
    except PlayerError as e:
        raise C64Error(f"{rel}: can't relocate its player: {e}") from e

    marks = set().union(*(c.marks for c in cpus))
    written = set().union(*(c.written for c in cpus))
    outside = sorted(a for a in written if a >= 0x200 and (a >> 8) not in pages)
    if outside:
        raise C64Error(f"{rel}: its player writes to ${outside[0]:04x}, outside the tune "
                       "(only zero page, the stack and I/O may be shared); "
                       "the Toolkit can't place it safely")
    size = max([end] + [a + 1 for a in written if a >= end]) - load
    executed = set().union(*(c.executed for c in cpus))
    read = set().union(*(c.read for c in cpus))
    marks |= _unrun_operands(tune.data, load, pages, executed, read)

    delta = ((start - load) >> 8) & 0xFF
    moved = bytearray(tune.data) + bytes(size - len(tune.data))
    for m in marks:
        if load <= m < end:
            moved[m - load] = (moved[m - load] + delta) & 0xFF

    new_load = start
    new_pages = _pages(new_load, new_load + size)
    new_init, new_play = tune.init - load + start, tune.play - load + start
    for song in range(tune.songs):
        cpu = CPU(moved, new_load, new_pages)
        try:
            again = _play(cpu, new_init, new_play, song, frames)
        except PlayerError as e:
            raise C64Error(f"{rel}: relocated to ${start:04x}, its player breaks: {e}; "
                           "the Toolkit's relocator can't follow this player") from e
        for frame, (old, new) in enumerate(zip(played[song], again)):
            if old != new:
                raise C64Error(
                    f"{rel}: relocated to ${start:04x}, song {song} plays differently from "
                    f"frame {frame}; the Toolkit's relocator can't follow this player")
    return Relocated(
        data=bytes(moved),
        zero_page={a for a in written if a < 0x100},
        sid_writers={pc - load for c in cpus for pc in c.sid_writers},
    )


def _pages(load, end):
    """The pages a tune at load..end may use: its own, and the next one for its variables."""
    last = (end - 1) >> 8
    pages = set(range(load >> 8, last + 1))
    if last < 0xFF and not IO[0] >> 8 <= last + 1 < IO[1] >> 8:
        pages.add(last + 1)
    return pages


def _play(cpu, init, play, song, frames):
    """Init `song`, then play `frames` frames: each call's SID writes, init's first."""
    writes = [cpu.call(init, a=song)]
    for _ in range(frames):
        writes.append(cpu.call(play))
    return writes


def _unrun_operands(data, load, pages, executed, read):
    """Tune addresses in the absolute operands of code reachable from, but never run by, the trace."""
    end = load + len(data)
    seen, marks = set(executed), set()
    todo = []
    for pc in executed:
        todo += _successors(data, load, pc)
    while todo:
        pc = todo.pop()
        if pc in seen or not load <= pc < end:
            continue
        op = data[pc - load]
        if op not in OPCODES:
            continue
        _name, mode = OPCODES[op]
        length = LENGTH[mode]
        if pc + length > end or any(a in read for a in range(pc, pc + length)):
            continue  # runs into data the player reads: not code after all
        seen.add(pc)
        if mode in (ABS, ABX, ABY, IND) and data[pc + 2 - load] in pages:
            marks.add(pc + 2)
        todo += _successors(data, load, pc)
    return marks


def _successors(data, load, pc):
    name, mode = OPCODES[data[pc - load]]
    if name in ("RTS", "RTI", "BRK") or (name == "JMP" and mode == IND):
        return []
    following = pc + LENGTH[mode]
    if pc + LENGTH[mode] > load + len(data):
        return []
    if name == "JMP":
        return [data[pc + 1 - load] | data[pc + 2 - load] << 8]
    if name == "JSR":
        return [following, data[pc + 1 - load] | data[pc + 2 - load] << 8]
    if name in BRANCHES:
        off = data[pc + 1 - load]
        return [following, (following + off - (0x100 if off & 0x80 else 0)) & 0xFFFF]
    return [following]
