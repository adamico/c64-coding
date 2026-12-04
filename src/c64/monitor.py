"""Minimal client for the VICE text remote monitor (x64sc -remotemonitor).

Harvested from Ghostbusters Enhanced (tools/art/vicemon.py).  Commands are
sent one per line; a reply ends when the monitor prints its prompt,
"(C:$xxxx) ", while it is stopped.  After "x" (continue) the next reply
arrives only when the emulator stops again (breakpoint or watchpoint), so
read_until_prompt() doubles as "wait for the next stop".
"""
import re
import socket

PROMPT = re.compile(rb"\(C:\$[0-9a-f]{4}\) ")


class Monitor:
    def __init__(self, host="127.0.0.1", port=6510, timeout=30.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.timeout = timeout
        self.buf = b""

    def read_until_prompt(self, timeout=None, settle=False):
        if timeout is not None:
            self.sock.settimeout(timeout)
        while not PROMPT.search(self.buf):
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("VICE closed the monitor connection")
            self.buf += chunk
        if settle:
            # Some commands (undump) print an extra prompt; swallow output
            # that follows within a short quiet window so replies stay in step.
            self.sock.settimeout(0.3)
            try:
                while True:
                    chunk = self.sock.recv(65536)
                    if not chunk:
                        break
                    self.buf += chunk
            except (socket.timeout, TimeoutError):
                pass
            self.sock.settimeout(self.timeout)
        last = None
        for last in PROMPT.finditer(self.buf):
            pass
        out = PROMPT.sub(b"", self.buf[: last.start()])
        self.buf = self.buf[last.end():]
        return out.decode("latin-1")

    def cmd(self, line, timeout=None):
        self.sock.sendall(line.encode("latin-1") + b"\n")
        settle = line.split()[0] in ("undump", "reset", "autostart")
        return self.read_until_prompt(timeout, settle)

    def stop(self):
        """Enter the monitor if the emulator is running (any command does)."""
        self.sock.sendall(b"\n")
        return self.read_until_prompt(settle=True)

    def close(self):
        self.sock.close()
