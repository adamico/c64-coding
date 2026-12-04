"""`c64 new <name>`: make a Project with setuprepo's `newproject`, then lay the Overlay over it.

`newproject` clones the new Project into `./<name>` and prints its own progress
and failures; `c64 new` only adds which of its two steps failed.  The Project is
private unless `--public` is given, so `newproject` never stops to ask.
"""
import shutil
import subprocess
from pathlib import Path

from c64.errors import C64Error

NEWPROJECT = "newproject"


def make_project(name, owner=None, visibility="private", cwd=None):
    """Run `newproject` for `name` in `cwd`; the new Project's directory."""
    cwd = Path(cwd or Path.cwd())
    if shutil.which(NEWPROJECT) is None:
        raise C64Error(f"{NEWPROJECT} is not on PATH; it comes from setuprepo "
                       "(its install.sh links it into ~/.local/bin)")
    command = [NEWPROJECT, name] + (["--owner", owner] if owner else []) + [f"--{visibility}"]
    try:
        status = subprocess.run(command, cwd=cwd).returncode
    except OSError as e:
        status = e
    if status != 0:
        raise C64Error(f"step 1 of 2, `{' '.join(command)}`, failed ({status}); "
                       "the Overlay was not applied")
    project = cwd / name
    if not project.is_dir():
        raise C64Error(f"step 1 of 2, `{' '.join(command)}`, made no {project}; "
                       "the Overlay was not applied")
    return project
