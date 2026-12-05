"""Authoring Tools: programs a person uses to make Assets, set up for this machine.

The build never runs them; `c64 authoring` downloads the build the Toolkit
pins for this OS and processor, checks its SHA-256, and unpacks it into the
per-machine cache shared with 64tass:

    $C64_CACHE (see tass.cache_root)
        downloads/<archive name>
        <tool>/<version>/...

A launcher symlink in ~/.local/bin points at the cached binary.  A version is
unpacked in a temporary directory and renamed into place, so a half-finished
install never looks installed.

$C64_AUTHORING_RELEASES, when set, names a JSON file that replaces each listed
tool's version and builds; tests point it at fake releases.
"""
import json
import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from c64 import download
from c64.errors import C64Error
from c64.tass import cache_root

GTULTRA = "1.5.8"
GTULTRA_RELEASE = f"https://github.com/jpage8580/GTUltra/releases/download/v{GTULTRA}"

# Every Authoring Tool, its pinned version, and one build per "<os>-<processor>",
# with the SHA-256 the release publishes and the binary's path in the archive.
TOOLS = {
    "gtultra": {
        "purpose": "music tracker (GoatTracker 2 fork); exports the .sid files music Assets use",
        "releases_page": "https://github.com/jpage8580/GTUltra/releases",
        "version": GTULTRA,
        "needs_sdl2": True,
        "builds": {
            plat: {
                "url": f"{GTULTRA_RELEASE}/gtultra-v{GTULTRA}-{plat}.tar.gz",
                "sha256": digest,
                "binary": f"gtultra-v{GTULTRA}-{plat}/gtultra",
            }
            for plat, digest in {
                "linux-x86_64": "5d6856fc18f96dfc9d7166e8a3faa1d4cc0b37318acdfb74507b0c75b01225c5",
                "linux-aarch64": "483c75d874b4964c360f3f5b118be8bd657018cb11dd900b5f3fbc0172cc4109",
                "macos-arm64": "99b07272a225726a5ce829549cf194148934782922a7409e8c84d5db2b5a3f45",
            }.items()
        },
    },
}

SYSTEMS = {"Linux": "linux", "Darwin": "macos"}
PROCESSORS = {
    "linux": {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"},
    "macos": {"x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64"},
}


@dataclass
class Build:
    """One published build of a tool: where it is, its SHA-256, its binary in the archive."""
    url: str
    sha256: str
    binary: str

    @property
    def archive_name(self):
        return self.url.rsplit("/", 1)[-1]


@dataclass
class Tool:
    name: str
    purpose: str
    releases_page: str
    version: str
    builds: dict  # "<os>-<processor>" -> Build
    needs_sdl2: bool = False

    @property
    def build(self):
        """This machine's build, or None when the release has none."""
        return self.builds.get(this_platform())

    @property
    def needs_download(self):
        return self.build is not None and not self.installed

    @property
    def home(self):
        return cache_root() / self.name / self.version

    @property
    def binary(self):
        return self.home / self.build.binary if self.build else None

    @property
    def installed(self):
        return self.binary is not None and self.binary.is_file()


@dataclass
class Outcome:
    """What installing one tool did."""
    tool: Tool
    downloaded: bool = False
    launcher: Path | None = None  # the symlink on PATH, when one was made
    notes: list = field(default_factory=list)


def this_platform():
    system = SYSTEMS.get(platform.system(), platform.system().lower())
    machine = platform.machine().lower()
    return f"{system}-{PROCESSORS.get(system, {}).get(machine, machine)}"


def tools():
    """Every Authoring Tool, in registry order, with any release override applied.

    The override replaces a known tool's version and builds only.
    """
    table = {name: dict(spec) for name, spec in TOOLS.items()}
    override = os.environ.get("C64_AUTHORING_RELEASES")
    if override:
        for name, spec in json.loads(Path(override).read_text()).items():
            if name in table:
                table[name].update(version=spec["version"], builds=spec["builds"])
    return [
        Tool(name=name, **{**spec, "builds": {
            plat: Build(**build) for plat, build in spec["builds"].items()
        }})
        for name, spec in table.items()
    ]


def find(name):
    for tool in tools():
        if tool.name == name:
            return tool
    known = ", ".join(t.name for t in tools())
    raise C64Error(f"no Authoring Tool called {name!r} (known: {known})")


def state(tool):
    """`tool`'s state on this machine, in words."""
    if tool.build is None:
        return f"no build for {this_platform()}"
    return "installed" if tool.installed else "not installed"


def listing():
    """One line per tool: name, version, state here and purpose."""
    return [f"{t.name} {t.version}  {state(t)}  - {t.purpose}" for t in tools()]


def report(outcome):
    """Lines saying what installing one tool did."""
    tool = outcome.tool
    if outcome.downloaded:
        lines = [f"installed {tool.name} {tool.version}: {tool.binary}"]
    else:
        lines = [f"{tool.name} {tool.version} is already installed: {tool.binary}"]
    if outcome.launcher:
        lines.append(f"  launcher {outcome.launcher}")
    return lines + [f"  {note}" for note in outcome.notes]


def install(tool, log=print):
    """Install `tool`'s pinned build for this machine and put its launcher on PATH."""
    if tool.build is None:
        raise C64Error(
            f"{tool.name} {tool.version} has no build for {this_platform()}; "
            f"see {tool.releases_page}"
        )
    outcome = Outcome(tool)
    if not tool.installed:
        archive = download.fetch(
            tool.build.url, cache_root() / "downloads" / tool.build.archive_name,
            tool.build.sha256, what=f"{tool.name} {tool.version}", purpose="install", log=log,
        )
        _unpack(tool, archive)
        outcome.downloaded = True
    _link(tool, outcome)
    if tool.needs_sdl2 and this_platform().startswith("linux-") and _sdl2_missing():
        outcome.notes.append(SDL2_HINT)
    return outcome


def _unpack(tool, archive):
    dest = tool.home
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=f".{tool.version}-") as work:
        staged = Path(work) / "install"
        with tarfile.open(archive) as tar:
            # Only plain files and directories inside `staged` (Python 3.11.4+).
            safe = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            tar.extractall(staged, **safe)
        if not (staged / tool.build.binary).is_file():
            raise C64Error(f"{archive.name} has no {tool.build.binary}")
        shutil.rmtree(dest, ignore_errors=True)  # an older, incomplete copy
        staged.rename(dest)


def _link(tool, outcome):
    """Point ~/.local/bin/<tool> at the cached binary, unless something not ours is there."""
    bin_dir = Path.home() / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    link = bin_dir / tool.name
    if link.is_symlink() and _ours(link, tool):
        link.unlink()
    elif link.is_symlink() or link.exists():
        outcome.notes.append(f"left {link} alone (not made by c64); run {tool.binary} instead")
        return
    link.symlink_to(tool.binary)
    outcome.launcher = link
    on_path = {Path(p).resolve() for p in os.environ.get("PATH", "").split(os.pathsep) if p}
    if bin_dir.resolve() not in on_path:
        outcome.notes.append(f"{bin_dir} is not on PATH: add it to start {tool.name} by name")


def _ours(link, tool):
    """Whether `link` points into this tool's part of the cache (any version).

    Both sides are fully resolved, so a cache reached through a symlink still counts.
    """
    target = Path(os.path.realpath(link))
    return Path(os.path.realpath(cache_root() / tool.name)) in target.parents


SDL2_HINT = ("SDL2 is not installed; install it with your package manager, e.g. "
             "sdl2-compat (Arch), libsdl2-2.0-0 (Debian, Ubuntu) or SDL2 (Fedora)")


def _sdl2_missing():
    """Whether the dynamic linker's cache lacks libSDL2 (False when it can't be read)."""
    ldconfig = shutil.which("ldconfig") or next(
        (p for p in ("/sbin/ldconfig", "/usr/sbin/ldconfig") if os.access(p, os.X_OK)), None)
    if ldconfig is None:
        return False
    listed = subprocess.run([ldconfig, "-p"], capture_output=True, text=True)
    return listed.returncode == 0 and "libSDL2-2.0.so" not in listed.stdout

