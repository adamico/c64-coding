"""The Session: one running x64sc that a Scenario drives through the monitor.

Harvested from Ghostbusters Enhanced (tools/vice/runner.py).  The machine is
stopped in the monitor between steps.  Addresses are ints, symbol names, or
"name+offset" with the offset in Python int syntax ("screen+40",
"screen+0x28").
"""
import contextlib
import re


class Timeout(Exception):
    """The machine never reached what the Scenario waited for."""


class Session:
    def __init__(self, proc, mon, symbols, wall_timeout):
        self.proc = proc
        self.mon = mon
        self.symbols = symbols
        self.wall_timeout = wall_timeout

    # ------------------------------------------------------------- addresses

    def addr(self, where):
        """An address from an int or a symbol name, optionally "name+offset"."""
        if isinstance(where, int):
            return where
        name, _, offset = where.partition("+")
        if name not in self.symbols:
            raise KeyError(f"no symbol {name!r}")
        return self.symbols[name] + (int(offset, 0) if offset else 0)

    # ---------------------------------------------------------------- memory

    def read(self, where, length=1):
        """Bytes as the CPU sees them now."""
        start = self.addr(where)
        out = self._cmd(f"m {start:04x} {start + length - 1:04x}")
        data = bytearray()
        for line in out.splitlines():
            m = re.match(r">C:([0-9a-f]{4})\s+((?:[0-9a-f]{2}\s+)+)", line)
            if m:
                data += bytes.fromhex(m.group(2).replace(" ", ""))
        return bytes(data[:length])

    def read_byte(self, where):
        return self.read(where, 1)[0]

    def read_word(self, where):
        """A little-endian 16-bit word."""
        lo, hi = self.read(where, 2)
        return lo | hi << 8

    def write(self, where, data):
        """Write bytes through the CPU's view of memory."""
        start = self.addr(where)
        for i in range(0, len(data), 16):
            chunk = " ".join(f"{b:02x}" for b in data[i:i + 16])
            self._cmd(f"> {start + i:04x} {chunk}")

    # ------------------------------------------------------------- execution

    def run_until(self, kind, where, until=None, max_hits=10_000):
        """Run until the CPU executes, loads or stores at an address.

        kind is "exec", "load" or "store".  With `until`, a callable taking
        this session, the machine keeps running past checkpoint hits until it
        returns true.  Raises Timeout if the cycle limit ends the run first.
        """
        if kind not in ("exec", "load", "store"):
            raise ValueError(f"kind must be exec, load or store, not {kind!r}")
        address = self.addr(where)
        command = (f"break {address:04x}" if kind == "exec"
                   else f"watch {kind} {address:04x}")
        with self._checkpoint(command) as number:
            for _ in range(max_hits):
                self._resume_until_checkpoint(number)
                if until is None or until(self):
                    return
        raise Timeout(f"{kind} {address:04x}: condition never held in {max_hits} hits")

    # --------------------------------------------------------------- plumbing

    @contextlib.contextmanager
    def _checkpoint(self, command):
        """Set a checkpoint for the length of a with-block; yields its number."""
        reply = self._cmd(command)
        m = re.search(r"(?:BREAK|WATCH):\s*(\d+)", reply)
        if not m:
            raise RuntimeError(f"monitor refused {command!r}: {reply.strip()}")
        try:
            yield m.group(1)
        finally:
            if self.proc.poll() is None:
                try:
                    self._cmd(f"delete {m.group(1)}")
                except Timeout:
                    pass  # VICE is exiting; the first error says why

    def _cmd(self, line):
        try:
            return self.mon.cmd(line, timeout=self.wall_timeout)
        except (ConnectionError, OSError) as e:
            raise Timeout(f"VICE stopped answering during {line!r}") from e

    def _resume_until_checkpoint(self, number):
        """Resume until checkpoint `number` stops the machine.

        Stops at other checkpoints are run past, so a Scenario's own
        breakpoint can't cut a wait short.
        """
        while True:
            try:
                self.mon.sock.sendall(b"x\n")
                reply = self.mon.read_until_prompt(timeout=self.wall_timeout)
            except (ConnectionError, OSError) as e:
                raise Timeout("the run ended before the checkpoint was hit "
                              "(cycle or wall-clock limit)") from e
            hit = re.search(r"#(\d+) \(Stop on", reply)
            if hit is None or hit.group(1) == number:
                return
