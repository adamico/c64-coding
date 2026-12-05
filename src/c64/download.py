"""Checksummed downloads into the per-machine cache (see tass.cache_root).

A download lands in a `.part` file first and is renamed into place only once
its SHA-256 matches the pinned one, so a cached archive is always a good one.
"""
import hashlib
import shutil
import urllib.request

from c64.errors import C64Error


def fetch(url, archive, expected, what, purpose, log=None):
    """`archive`, downloaded from `url` unless already cached, with SHA-256 `expected`.

    `what` names the thing in errors ("64tass 1.60 source") and `purpose` is
    what a bad checksum stops ("build", "install").
    """
    if archive.is_file() and sha256(archive) == expected:
        return archive
    archive.parent.mkdir(parents=True, exist_ok=True)
    partial = archive.with_name(archive.name + ".part")
    if log:
        log(f"downloading {url}")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, open(partial, "wb") as f:
            shutil.copyfileobj(response, f)
    except OSError as e:
        partial.unlink(missing_ok=True)
        raise C64Error(f"could not download {what} from {url}: {e}") from e
    digest = sha256(partial)
    if digest != expected:
        partial.unlink()
        raise C64Error(
            f"{what} from {url} has SHA-256 {digest}, expected {expected}; refusing to {purpose} it"
        )
    partial.replace(archive)
    return archive


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()
