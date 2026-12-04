"""Headless VICE runner: boot a .prg, drive it with a Scenario, get a Verdict.

Harvested from Ghostbusters Enhanced (tools/vice/runner.py); standard
library only.  It starts x64sc headless with warp, a dummy sound device, the
debug cartridge, a fixed seed and machine model, a cycle limit and the remote
monitor on a free local port.  A Scenario is a function taking a Session: it
returns to pass, raises AssertionError (or any other error) to fail, and
the Session raises Timeout when what it waits for never happens.  The Verdict is written to the
debug cartridge at $D7FF, so VICE itself exits with it, following the exit
codes of VICE's own test suite (0 pass, 255 fail, 1 timeout).

A run that times out is never reported as a pass, even if the Scenario
swallows the Timeout: VICE then ends the run on its cycle limit.
"""
import enum
import os
import socket
import subprocess
import tempfile
import time
from typing import NamedTuple

from c64 import vice
from c64.monitor import Monitor
from c64.session import Session, Timeout

DEBUGCART = 0xD7FF
DEFAULT_LIMIT = 40_000_000  # cycles, about 40 s of C64 time
WALL_TIMEOUT = 120.0  # seconds a whole Scenario may take before it is a timeout
SEED = 1  # fixed, so the same build gives the same Verdict
MODELS = {"pal": "c64c", "ntsc": "c64cntsc"}


class Verdict(enum.IntEnum):
    """The outcome of a Scenario; the value is VICE's exit code for it."""

    PASS = 0
    TIMEOUT = 1
    FAIL = 255

    def __str__(self):
        return self.name.lower()


class Outcome(NamedTuple):
    verdict: Verdict
    reason: str = ""  # why it failed or timed out


def vice_command(image, *, reu_kb=0, standard="pal", limit=DEFAULT_LIMIT,
                 port=None, exit_screenshot=None, extra=()):
    """The x64sc command line for one headless run.

    $X64SC, if set, names the emulator binary instead of x64sc (see c64.vice).
    """
    cmd = [vice.x64sc(), "-default", "-console", "-warp",
           "-sounddev", "dummy", "-debugcart", "-seed", str(SEED),
           "-limitcycles", str(limit), "-model", MODELS[standard],
           # Joysticks the monitor drives (jpdb), for Session.joystick().
           "-controlport1device", "37", "-controlport2device", "37"]
    if reu_kb:
        cmd += ["-reu", "-reusize", str(reu_kb)]
    ext = os.path.splitext(str(image))[1].lower()
    if ext == ".crt":
        cmd += ["-cartcrt", str(image)]
    elif ext in (".d64", ".prg"):
        cmd += ["-autostart", str(image)]
    else:
        raise ValueError(f"{image}: not a CRT, D64 or PRG")
    if port:
        cmd += ["-remotemonitor", "-remotemonitoraddress", f"ip4://127.0.0.1:{port}"]
    if exit_screenshot:
        cmd += ["-exitscreenshot", str(exit_screenshot)]
    return cmd + list(extra)


def window_command(image, labels, *, reu_kb=0, standard="pal"):
    """The x64sc command line for playing `image` in a normal VICE window.

    Same machine as the Scenarios get (model and REU), the labels loaded into
    the monitor, but real speed, sound and the developer's own VICE settings.
    """
    cmd = [vice.x64sc(), "-model", MODELS[standard]]
    cmd += ["-reu", "-reusize", str(reu_kb)] if reu_kb else ["+reu"]
    boot = "-cartcrt" if str(image).lower().endswith(".crt") else "-autostart"
    return cmd + ["-moncommands", str(labels), boot, str(image)]


def run(image, scenario, *, symbols=None, log=None, output_dir=None,
        goldens=None, wall_timeout=WALL_TIMEOUT, **options):
    """Boot `image`, run `scenario(session)`, and return its Outcome.

    options go to vice_command(): reu_kb, standard, limit, exit_screenshot,
    extra.  `log`, a path, receives VICE's own output.  The Session saves
    screenshots and snapshots under `output_dir` (default: the working
    directory) and checks them against `goldens`, a c64.golden.Goldens.
    Raises RuntimeError,
    with the tail of VICE's output, if the emulator dies before its monitor
    comes up.  Any other exception the Scenario raises (a KeyError for an
    unknown label, say) is a fail, its type and message the reason.
    """
    port = _free_port()
    cmd = vice_command(image, port=port, **options)
    out = open(log, "w+b") if log else tempfile.TemporaryFile()  # noqa: SIM115 -- closed in the finally below, after VICE exits
    try:
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT)
    except FileNotFoundError as e:
        out.close()
        raise RuntimeError(f"cannot start {cmd[0]}: {e}") from e
    session = None
    try:
        session = Session(proc, _connect(proc, port, out), symbols or {},
                          wall_timeout, output_dir, goldens)
        reason = ""
        try:
            scenario(session)
            verdict = Verdict.PASS
        except Timeout as e:
            verdict, reason = Verdict.TIMEOUT, str(e)
        except AssertionError as e:
            verdict, reason = Verdict.FAIL, str(e) or "assertion failed"
        except Exception as e:  # noqa: BLE001 -- a bug in the Scenario, e.g. an unknown label, is a fail
            verdict, reason = Verdict.FAIL, f"{type(e).__name__}: {e}"
        if proc.poll() is None:
            _finish(session, verdict)
        try:
            code = proc.wait(timeout=WALL_TIMEOUT)
        except subprocess.TimeoutExpired:
            return Outcome(Verdict.TIMEOUT, reason or "VICE did not exit")
        if verdict is Verdict.TIMEOUT:
            return Outcome(verdict, reason)
        # A run VICE ended itself (cycle limit, or the program's own write to
        # the debug cartridge) keeps VICE's code, so a timeout the Scenario
        # swallowed is still a timeout.
        if code == Verdict.TIMEOUT:
            return Outcome(Verdict.TIMEOUT, reason or "the cycle limit ended the run")
        if code == Verdict.PASS:
            return Outcome(Verdict.PASS)
        return Outcome(Verdict.FAIL, reason or f"VICE exited with {code}")
    finally:
        if session:
            session.mon.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        out.close()


def _finish(session, verdict):
    """End the run with the Verdict as VICE's exit code, through the debug cartridge."""
    mon = session.mon
    try:
        mon.cmd("bank io", timeout=WALL_TIMEOUT)
        mon.sock.sendall(f"> {DEBUGCART:04x} {int(verdict):02x}\n".encode())
        time.sleep(0.2)
        mon.sock.sendall(b"x\n")
    except OSError:
        pass


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _tail(out, lines=20):
    """The last lines VICE wrote to `out`, its open output file."""
    out.flush()
    out.seek(0)
    text = out.read().decode("latin-1", "replace")
    return "\n".join(text.splitlines()[-lines:])


def _connect(proc, port, out):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"x64sc exited at once with {proc.returncode}:\n{_tail(out)}")
        try:
            mon = Monitor(port=port, timeout=WALL_TIMEOUT)
            mon.stop()
            return mon
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"x64sc remote monitor did not come up:\n{_tail(out)}")
