"""`c64 doctor`: every prerequisite of the Toolkit checked at once.

Each check is a `Check`: a status (ok, warn or fail), what was found, and for
anything not ok the fix, worded for Arch Linux.  `c64 doctor` prints them all;
`c64 new` and `c64 init` run the same checks first (see `preflight`).
"""
import enum
import shutil
from dataclasses import dataclass

from c64 import init, tass, upgrade, vice
from c64.app import find_app
from c64.errors import C64Error

NODE = "Node (npx)"
NEWPROJECT = "newproject"


class Status(enum.Enum):
    OK = "✓"
    WARN = "⚠"
    FAIL = "✗"


@dataclass(frozen=True)
class Check:
    name: str
    status: Status
    found: str
    fix: str = ""

    def line(self):
        text = f"{self.status.value} {self.name}: {self.found}"
        return f"{text}; fix: {self.fix}" if self.fix else text


def check_vice():
    name = "VICE"
    try:
        version, path = vice.find()
    except C64Error as e:
        return Check(name, Status.FAIL, str(e), "pacman -S vice")
    shown = ".".join(map(str, version))
    found = f"VICE {shown} ({path})"
    if shown != vice.REFERENCE:
        return Check(name, Status.WARN,
                     f"{found} is not the Reference Emulator, VICE {vice.REFERENCE}, "
                     "so a Golden may not match here though it matches in CI",
                     f"write Goldens with VICE {vice.REFERENCE} or with the App's golden workflow")
    return Check(name, Status.OK, found)


def check_build_tools(app):
    """make and cc, needed to build 64tass unless `app`'s pinned 64tass is already built."""
    name = "64tass build tools (make, cc)"
    if app is not None and tass.binary(app.tass_version).is_file():
        return Check(name, Status.OK,
                     f"not needed: 64tass {app.tass_version} is already built "
                     f"({tass.binary(app.tass_version)})")
    missing = [tool for tool in ("make", "cc") if shutil.which(tool) is None]
    if missing:
        return Check(name, Status.FAIL, f"{' and '.join(missing)} not on PATH",
                     "pacman -S base-devel")
    return Check(name, Status.OK, "make and cc on PATH")


def check_on_path(name, command, purpose, fix):
    path = shutil.which(command)
    if path is None:
        return Check(name, Status.FAIL, f"{command} not on PATH ({purpose})", fix)
    return Check(name, Status.OK, path)


def check_pin(start):
    """Whether the App containing `start` pins this Toolkit; None outside an App."""
    name = "Toolkit pin"
    try:
        pin_file = upgrade.find_pin(start or ".")
    except C64Error:
        return None
    installed = init.toolkit_tag()
    try:
        pinned, _ = upgrade.read_pin(pin_file)
    except C64Error as e:
        return Check(name, Status.FAIL, str(e), f"put one tag in it, e.g. {installed}")
    if pinned != installed:
        return Check(name, Status.FAIL,
                     f"{pin_file} pins the c64 Toolkit {pinned}, but this c64 is {installed}",
                     f"uv tool install --force git+{upgrade.toolkit_repo()}@{pinned}, "
                     "or move the pin with 'c64 upgrade'")
    return Check(name, Status.OK, f"{pin_file} pins this c64, {installed}")


def app_here(start):
    """The App containing `start`, or None outside one (or if its c64.toml is broken)."""
    try:
        return find_app(start)
    except C64Error:
        return None


def run(start=None):
    """Every check, in the order `c64 doctor` prints them, for the directory `start`."""
    app = app_here(start)
    checks = [
        check_vice(),
        check_build_tools(app),
        check_on_path(NODE, "npx", "c64 init installs the C64 skills with it",
                      "pacman -S nodejs npm"),
        check_on_path(NEWPROJECT, "newproject", "c64 new makes the Project with it",
                      "install setuprepo; its install.sh links newproject into ~/.local/bin"),
        check_pin(start),
    ]
    return [check for check in checks if check is not None]


def preflight(verb, needs, start=None):
    """The checks `verb` runs before it touches anything.

    A failed check named in `needs` is something `verb` can't do without: it
    raises C64Error listing every check that is not ok, so nothing is changed.
    Any other check that is not ok only matters to later verbs (VICE for
    `c64 test`, make and cc for the first `c64 build`): its line is printed
    and `verb` goes ahead.
    """
    checks = run(start)
    not_ok = [c for c in checks if c.status is not Status.OK]
    if any(c.status is Status.FAIL and c.name in needs for c in not_ok):
        listed = "\n".join(c.line() for c in not_ok)
        raise C64Error(f"{verb} needs what is missing below; nothing was changed\n{listed}")
    for check in not_ok:
        print(check.line(), flush=True)


def main():
    checks = run()
    for check in checks:
        print(check.line())
    return 1 if any(c.status is Status.FAIL for c in checks) else 0
