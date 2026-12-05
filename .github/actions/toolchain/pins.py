"""What the toolchain action builds and installs, printed as `key=value` lines.

The action appends the output to $GITHUB_OUTPUT.

    pins.py toolkit [--pin-file .c64-toolkit] [--override SPEC] [--action-ref REF]
        tag=<the pinned tag>          spec=<what `uv tool install` installs>

    pins.py tass [--app DIR]          (run with the installed Toolkit's Python)
        version=<64tass version the App pins>   dir=<its cache directory>

    pins.py vice                      (run with the installed Toolkit's Python)
        version=<the Reference Emulator's VICE version>   sha256=<its release tarball's>

The Toolkit pin file holds one exact Toolkit tag (`vMAJOR.MINOR.PATCH`) on its
own line; blank lines and `#` comments are ignored.  The local install and the
action both read it, so they can't disagree.
"""
import argparse
import re
import sys
from pathlib import Path

PIN_FILE = ".c64-toolkit"
REPO = "https://github.com/adamico/c64-coding"
TAG = re.compile(r"v\d+\.\d+\.\d+")


class PinError(Exception):
    pass


def read_pin(path):
    path = Path(path)
    if not path.is_file():
        raise PinError(f"{path}: no Toolkit pin file; it holds the Toolkit tag, e.g. v0.1.0")
    lines = [
        line.strip() for line in path.read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if len(lines) != 1 or not TAG.fullmatch(lines[0]):
        raise PinError(f"{path}: must hold exactly one Toolkit tag like v0.1.0, found {lines!r}")
    return lines[0]


def toolkit(args):
    if args.override:
        return {"tag": "", "spec": args.override}
    tag = read_pin(args.pin_file)
    if args.action_ref and TAG.fullmatch(args.action_ref) and args.action_ref != tag:
        raise PinError(
            f"{args.pin_file} pins {tag} but the workflow uses the action @{args.action_ref}; "
            "make them the same tag"
        )
    return {"tag": tag, "spec": f"git+{REPO}@{tag}"}


def tass(args):
    from c64 import tass as tass_module
    from c64.app import load_app
    from c64.errors import C64Error

    try:
        version = load_app(args.app).tass_version
    except (C64Error, OSError) as e:
        raise PinError(str(e)) from e
    return {"version": version, "dir": str(tass_module.binary(version).parent)}


def vice(args):
    from c64 import vice as vice_module

    return {"version": vice_module.REFERENCE, "sha256": vice_module.REFERENCE_SHA256}


def main(argv=None):
    p = argparse.ArgumentParser(prog="pins.py")
    verbs = p.add_subparsers(dest="verb", required=True)
    t = verbs.add_parser("toolkit")
    t.add_argument("--pin-file", default=PIN_FILE)
    t.add_argument("--override", default="", help="install this instead of the pinned tag")
    t.add_argument("--action-ref", default="", help="the ref the workflow uses the action at")
    t.set_defaults(func=toolkit)
    a = verbs.add_parser("tass")
    a.add_argument("--app", default=".", help="the App directory holding c64.toml")
    a.set_defaults(func=tass)
    verbs.add_parser("vice").set_defaults(func=vice)
    args = p.parse_args(argv)
    try:
        values = args.func(args)
    except PinError as e:
        print(f"::error::{e}", file=sys.stderr)
        return 1
    for key, value in values.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
