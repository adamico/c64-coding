"""`c64 upgrade [tag]`: move the App's Toolkit pin to a newer tag (the latest by default).

`c64 build`, `test`, `golden` and `run` stop when the App's pin is not the
installed Toolkit (check_pin).

The pin lives in two places that must agree (the toolchain action checks it):
the App's `.c64-toolkit` and the tag each workflow uses the Toolkit's
toolchain action at.  Upgrade moves both, then installs that Toolkit tag with
`uv tool install`, the same spec the CI action installs, so the next local
`c64 tools` and the next CI run use the same new Toolkit.

The Toolkit's tags are read with `git ls-remote` from $C64_TOOLKIT_REPO, which
defaults to the Toolkit's GitHub repository; the install comes from there too.
Tests point it at a local repository.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

from c64.errors import C64Error

PIN_FILE = ".c64-toolkit"
REPO = "https://github.com/adamico/c64-coding"
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
ACTION = re.compile(r"(adamico/c64-coding/\.github/actions/toolchain@)(v\d+\.\d+\.\d+)\b")


def toolkit_repo():
    return os.environ.get("C64_TOOLKIT_REPO") or REPO


def version(tag):
    return tuple(int(n) for n in TAG.fullmatch(tag).groups())


def find_pin(start):
    here = Path(start).resolve()
    for directory in (here, *here.parents):
        if (directory / PIN_FILE).is_file():
            return directory / PIN_FILE
    raise C64Error(f"no {PIN_FILE} in {here} or any parent: not inside an App")


def read_pin(path):
    """(the pinned tag, the index of its line in the file's lines)."""
    lines = path.read_text().splitlines(keepends=True)
    tags = [(i, line.strip()) for i, line in enumerate(lines)
            if line.strip() and not line.strip().startswith("#")]
    if len(tags) != 1 or not TAG.fullmatch(tags[0][1]):
        raise C64Error(f"{path}: must hold exactly one Toolkit tag like v0.1.0, "
                       f"found {[t for _, t in tags]!r}")
    return tags[0][1], tags[0][0]


def check_pin(root, installed):
    """Stop unless the App at `root` pins the `installed` Toolkit tag (if it pins one).

    The local `c64` and the CI action both read `.c64-toolkit`, so they can
    never build an App with different Toolkits.
    """
    pin_file = Path(root) / PIN_FILE
    if not pin_file.is_file():
        return
    pinned, _ = read_pin(pin_file)
    if pinned != installed:
        found, fix = pin_mismatch(pinned, installed)
        raise C64Error(f"{found}; {fix}")


def pin_mismatch(pinned, installed):
    """(what is wrong, the fix) when an App pins `pinned` but this c64 is `installed`."""
    found = f"this App pins the c64 Toolkit {pinned} in {PIN_FILE}, but this c64 is {installed}"
    fix = (f"install the pinned one (uv tool install --force git+{toolkit_repo()}@{pinned}) "
           "or move the pin with 'c64 upgrade'")
    return found, fix


def released_tags(repo):
    """Every vMAJOR.MINOR.PATCH tag of the Toolkit at `repo`, oldest first."""
    try:
        listed = subprocess.run(["git", "ls-remote", "--tags", "--refs", repo],
                                capture_output=True, text=True)
    except OSError as e:
        raise C64Error(f"cannot run git to list the Toolkit's tags: {e}") from e
    if listed.returncode != 0:
        raise C64Error(f"cannot list the Toolkit's tags at {repo}: {listed.stderr.strip()}")
    tags = [line.rsplit("refs/tags/", 1)[-1] for line in listed.stdout.splitlines()]
    return sorted((t for t in tags if TAG.fullmatch(t)), key=version)


def choose(current, wanted, tags, repo):
    if not tags:
        raise C64Error(f"the Toolkit at {repo} has no tags like v0.1.0")
    if wanted is None:
        return tags[-1]
    if not TAG.fullmatch(wanted):
        raise C64Error(f"{wanted!r} is not a Toolkit tag; give one like v0.1.0")
    if wanted not in tags:
        raise C64Error(f"the Toolkit at {repo} has no tag {wanted}; latest is {tags[-1]}")
    if version(wanted) < version(current):
        raise C64Error(f"{wanted} is older than the pinned {current}; "
                       "c64 upgrade only moves the pin forward")
    return wanted


def workflows(root):
    directory = root / ".github" / "workflows"
    return sorted(p for p in directory.glob("*") if p.suffix in (".yml", ".yaml"))


def move_pin(pin_file, line, tag):
    """Point `.c64-toolkit` and every workflow's toolchain action at `tag`: the changed paths."""
    lines = pin_file.read_text().splitlines(keepends=True)
    ending = lines[line][len(lines[line].rstrip("\r\n")):]
    lines[line] = tag + ending
    pin_file.write_text("".join(lines))
    changed = [pin_file]
    for workflow in workflows(pin_file.parent):
        text = workflow.read_text()
        moved = ACTION.sub(lambda m: m.group(1) + tag, text)
        if moved != text:
            workflow.write_text(moved)
            changed.append(workflow)
    return changed


def install(repo, tag):
    """Install the Toolkit at `tag` as the local `c64`, as the CI action does."""
    spec = f"git+{repo}@{tag}"
    uv = shutil.which("uv")
    if uv is None:
        raise C64Error(f"the pin is now {tag}, but uv is not on PATH to install it; "
                       f"run: uv tool install --force {spec}")
    print(f"installing the c64 Toolkit {tag}: uv tool install --force {spec}", flush=True)
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    if subprocess.run([uv, "tool", "install", "--force", spec], env=env).returncode != 0:
        raise C64Error(f"the pin is now {tag}, but installing it failed; "
                       f"run: uv tool install --force {spec}")


def main(start, wanted=None, install_toolkit=True):
    pin_file = find_pin(start)
    current, line = read_pin(pin_file)
    repo = toolkit_repo()
    tag = choose(current, wanted, released_tags(repo), repo)
    if tag == current:
        print(f"{pin_file.parent.name} already pins {current}, the "
              f"{'latest' if wanted is None else 'given'} Toolkit tag; nothing to do")
        return 0
    for path in move_pin(pin_file, line, tag):
        print(f"updated  {path.relative_to(pin_file.parent)}")
    print(f"the App's Toolkit pin moved {current} -> {tag}", flush=True)
    if install_toolkit:
        install(repo, tag)
    print("commit the pin and the workflows so CI uses the same Toolkit")
    return 0
