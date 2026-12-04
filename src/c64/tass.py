"""64tass: built from a pinned source release into a per-machine cache, then run.

The cache is shared by every App on the machine and keyed by version, so two
Apps that pin different versions coexist:

    $C64_CACHE (default $XDG_CACHE_HOME/c64, else ~/.cache/c64)
        downloads/64tass-<version>-src.zip
        64tass/<version>/64tass

A version is built in a temporary directory and renamed into place, so a
half-finished build never looks installed.
"""
import hashlib
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from c64.errors import C64Error

# Every version the Toolkit can build, with the SHA-256 of its source zip as
# published on SourceForge (project tass64) and checked on download.
RELEASES = {
    "1.60.3243": "9d83be3d23a2c55e085b7c7a7856c2f96080447ea120a6a8c21a217ed76427f0",
}
SOURCE_URL = "https://downloads.sourceforge.net/project/tass64/source/64tass-{version}-src.zip"


def cache_root():
    if os.environ.get("C64_CACHE"):
        return Path(os.environ["C64_CACHE"])
    xdg = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(xdg) / "c64"


def binary(version):
    """Where 64tass `version` lives once built."""
    return cache_root() / "64tass" / version / "64tass"


def ensure(version, log=print):
    """The path of 64tass `version`, building it first if the cache lacks it."""
    path = binary(version)
    if path.is_file():
        return path
    if version not in RELEASES:
        known = ", ".join(sorted(RELEASES))
        raise C64Error(f"64tass {version} is not a version this Toolkit can build (known: {known})")
    log(f"building 64tass {version} from source...")
    archive = _download(version)
    _build(version, archive, path.parent)
    log(f"built 64tass {version}: {path}")
    return path


def assemble(tass, source, prg, labels, *, cwd, includes=(), memory_map=None):
    """Assemble `source` into `prg` and the VICE label file `labels`.

    Files in `includes` are assembled after `source`, as if appended to it.
    With `memory_map`, 64tass writes its memory map of the output there.

    64tass runs in `cwd` with paths relative to it, so its diagnostics name
    files the way the developer sees them ("src/main.asm:3:7: error: ...").
    They are raised unchanged.  On failure no output is left behind.
    """
    prg, labels = Path(prg), Path(labels)
    prg.parent.mkdir(parents=True, exist_ok=True)
    for stale in (prg, labels):
        stale.unlink(missing_ok=True)
    partial_prg = prg.with_name(f".{prg.name}.part")
    partial_labels = labels.with_name(f".{labels.name}.part")
    extra = ["--map", _rel(memory_map, cwd)] if memory_map else []
    result = subprocess.run(
        [str(tass), "--quiet", "--vice-labels", "-l", _rel(partial_labels, cwd), *extra,
         "-o", _rel(partial_prg, cwd), _rel(source, cwd), *(_rel(i, cwd) for i in includes)],
        cwd=cwd, capture_output=True, text=True,
    )
    if result.returncode != 0:
        for partial in (partial_prg, partial_labels):
            partial.unlink(missing_ok=True)
        raise C64Error(f"64tass failed:\n{(result.stderr + result.stdout).rstrip()}")
    partial_labels.replace(labels)
    partial_prg.replace(prg)
    return result.stderr  # warnings, if any


def _rel(path, cwd):
    try:
        return str(Path(path).relative_to(cwd))
    except ValueError:
        return str(path)


def _download(version):
    archive = cache_root() / "downloads" / f"64tass-{version}-src.zip"
    if archive.is_file() and _sha256(archive) == RELEASES[version]:
        return archive
    archive.parent.mkdir(parents=True, exist_ok=True)
    url = SOURCE_URL.format(version=version)
    partial = archive.with_suffix(".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, open(partial, "wb") as f:
            shutil.copyfileobj(response, f)
    except OSError as e:
        raise C64Error(f"could not download 64tass {version} from {url}: {e}") from e
    digest = _sha256(partial)
    if digest != RELEASES[version]:
        partial.unlink()
        raise C64Error(
            f"64tass {version} source from {url} has SHA-256 {digest}, "
            f"expected {RELEASES[version]}; refusing to build it"
        )
    partial.replace(archive)
    return archive


def _build(version, archive, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=f".{version}-") as work:
        work = Path(work)
        with zipfile.ZipFile(archive) as z:
            z.extractall(work)
        src = work / f"64tass-{version}-src"
        jobs = str(os.cpu_count() or 1)
        made = subprocess.run(
            ["make", "-j", jobs, "CFLAGS=-O2"], cwd=src, capture_output=True, text=True
        )
        if made.returncode != 0:
            tail = "\n".join((made.stdout + made.stderr).splitlines()[-20:])
            raise C64Error(f"building 64tass {version} failed (needs make and a C compiler):\n{tail}")
        staged = work / "install"
        staged.mkdir()
        shutil.copy2(src / "64tass", staged / "64tass")
        try:
            staged.rename(dest)
        except OSError:
            if not (dest / "64tass").is_file():  # someone else finished first otherwise
                raise


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()
