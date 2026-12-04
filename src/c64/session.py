"""The Session: one running x64sc that a Scenario drives through the monitor.

Harvested from Ghostbusters Enhanced (tools/vice/runner.py).  The machine is
stopped in the monitor between steps.  Addresses are ints, symbol names, or
"name+offset" with the offset in Python int syntax ("screen+40",
"screen+0x28").

A Session has a wall-clock limit for the whole Scenario, counted from when
it starts: a step still waiting when it runs out raises Timeout, and so does
any step after it.
"""
import contextlib
import re
import time
from pathlib import Path

# Joystick directions for Session.joystick(), combined with |.  They are the
# bits the CIA reads for a control port, active-high here for readability.
UP, DOWN, LEFT, RIGHT, FIRE = 1, 2, 4, 8, 16
JOYSTICK_PORTS = {1: 0, 2: 1}  # control port -> the monitor's jpdb port


class Timeout(Exception):
    """The machine never reached what the Scenario waited for."""


class Session:
    def __init__(self, proc, mon, symbols, wall_timeout, output_dir=None, goldens=None):
        self.proc = proc
        self.mon = mon
        self.symbols = symbols
        self.wall_timeout = wall_timeout  # seconds the whole Scenario may take
        self.deadline = time.monotonic() + wall_timeout
        self.output_dir = Path(output_dir or Path.cwd()).resolve()
        self.goldens = goldens  # a c64.golden.Goldens, or None
        for port in JOYSTICK_PORTS:
            self.joystick(0, port=port)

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

    # ----------------------------------------------------------------- input

    def joystick(self, directions, port=2):
        """Hold a joystick in control port 1 or 2 until the next call.

        `directions` combines UP, DOWN, LEFT, RIGHT and FIRE with |; 0
        releases the stick.  Port 2 is the one most programs read.
        """
        if port not in JOYSTICK_PORTS:
            raise ValueError(f"port must be 1 or 2, not {port!r}")
        # The port's lines are active-low: a pressed direction pulls its bit to 0.
        self._cmd(f"jpdb {JOYSTICK_PORTS[port]} {0xFF ^ (directions & 0x1F):02x}")

    def press_keys(self, text):
        """Type `text` into the KERNAL's keyboard buffer.

        The App sees the keys as it reads them through the KERNAL (GETIN,
        CHRIN), one by one, as the machine runs: run some frames after
        pressing.  Lower-case letters are the plain keys ("a" is PETSCII
        $41), upper-case ones the shifted keys, "\\n" is RETURN, and other
        non-printing characters stand for the PETSCII code of their ordinal
        ("\\x93" clears the screen).  The KERNAL's buffer holds 10 keys.
        """
        self._cmd("keybuf " + "".join(_keybuf_char(c) for c in text))

    # ---------------------------------------------------------------- output

    def screenshot(self, name):
        """Save the screen as a PNG and return its path.

        The machine first runs on to the start of a frame, so the PNG shows
        a completely drawn frame, border included, and one drawn after this
        call.  `name` is relative
        to the Session's output directory (`c64 test` keeps one per Scenario
        in the build output).
        """
        path = self._output(name)
        # VICE's screenshot is the last frame it finished presenting, which
        # at the start of a frame is the one before the frame just drawn.
        # Two frames make the PNG a frame drawn wholly after this call.
        self.run_frames(2)
        self._cmd(f'screenshot "{path}" 2')  # 2: PNG
        return path

    def assert_golden(self, name):
        """Take a screenshot and fail unless it matches Golden `name` pixel for pixel.

        The screenshot is saved as "<name>.png" in the output directory, as
        for screenshot(); the Golden is "<name>.png" in the App's Golden
        directory.  A missing Golden fails too: `c64 golden` writes them.
        """
        if self.goldens is None:
            raise RuntimeError("this Session has no Goldens (run the Scenario with c64 test)")
        file = name if name.endswith(".png") else f"{name}.png"
        self.goldens.check(self.screenshot(file), file)

    def snapshot(self, name):
        """Save the whole machine, REU included, as a VICE snapshot (.vsf).

        Returns its path; `name` is relative to the output directory, as for
        screenshot().  c64.snapshot.reu_contents() reads the REU back out.
        """
        path = self._output(name)
        self._cmd(f'dump "{path}"')
        return path

    def _output(self, name):
        """The path of output file `name`, its directory made."""
        path = self.output_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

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

    def run_frames(self, frames):
        """Run until `frames` new video frames have begun.

        The machine stops at the start of raster line 0, so the frame before
        it has been drawn completely.
        """
        for _ in range(frames):
            self._run_until_raster("!=", 0)  # leave line 0 if we are on it
            self._run_until_raster("==", 0)

    def _run_until_raster(self, op, line):
        """Run until the raster line compares to `line` by `op`."""
        with self._checkpoint(f"break exec 0000 ffff if RL {op} ${line:02x}") as number:
            self._resume_until_checkpoint(number)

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

    def _remaining(self):
        """Seconds left of the Scenario's wall-clock limit; Timeout once there are none."""
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Timeout(self._past_deadline())
        return left

    def _past_deadline(self):
        return f"the Scenario ran past its wall-clock limit of {self.wall_timeout:g} s"

    def _lost(self, message, error):
        """The Timeout for a monitor connection that failed or ran out of time."""
        if time.monotonic() >= self.deadline:
            message = self._past_deadline()
        return Timeout(message)

    def _cmd(self, line):
        try:
            return self.mon.cmd(line, timeout=self._remaining())
        except (ConnectionError, OSError) as e:
            raise self._lost(f"VICE stopped answering during {line!r}", e) from e

    def _resume_until_checkpoint(self, number):
        """Resume until checkpoint `number` stops the machine.

        Stops at other checkpoints are run past, so a Scenario's own
        breakpoint can't cut a wait short.
        """
        while True:
            timeout = self._remaining()
            try:
                self.mon.sock.sendall(b"x\n")
                reply = self.mon.read_until_prompt(timeout=timeout)
            except (ConnectionError, OSError) as e:
                raise self._lost("the run ended before the checkpoint was hit "
                                 "(the cycle limit)", e) from e
            hit = re.search(r"#(\d+) \(Stop on", reply)
            if hit is None or hit.group(1) == number:
                return


def _keybuf_char(char):
    """`char` as the monitor's keybuf command reads it."""
    if char == "\n":
        return "\\x0d"
    if char.isascii() and char.isprintable() and char not in ' "\\':
        return char
    if ord(char) > 0xFF:
        raise ValueError(f"{char!r} is not a PETSCII key")
    return f"\\x{ord(char):02x}"
