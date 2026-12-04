"""`c64 init`: lay the Overlay over a Project, turning it into an App.

The Overlay is the package directory `c64/overlay/`.  Each of its files is
copied to the same path in the Project, unless that path already exists: then
it is skipped and listed, and the Project's file is left untouched.

A file named `<path>.append` is a section of a file the Project usually has
already (`CLAUDE.md`, `.gitignore`): it is appended to `<path>`, or becomes
`<path>` when there is none.  A section whose first line is already in the
file is skipped and listed like any other existing file, so a second
`c64 init` changes nothing.

Two placeholders are filled in text files: `@C64_TOOLKIT_TAG@` with this
Toolkit's own tag (`v` + the package version), so the App pins the Toolkit
that made it, and `@C64_APP_NAME@` with the Project directory's name.

Then `c64 init` installs the C64 skills (`install_skills`) with
`npx skills add`, pinned to the same tag, unless skills-lock.json already
lists them all.
"""
import json
import subprocess
from importlib import metadata, resources
from pathlib import Path

from c64.errors import C64Error

SECTION = ".append"
BINARY = (".png",)

# The C64 skills, in skills/ at the root of this repo, and the lock file the
# skills CLI writes in the Project.
SKILLS = ("c64-closed-loop", "c64-debugging", "c64-explaining", "c64-golden", "c64-layout")
SKILLS_SOURCE = "adamico/c64-coding"
LOCK = "skills-lock.json"
# The skills CLI, at an exact version so every `c64 init` installs the same
# way (the version this repo's own skills were last installed with).
SKILLS_CLI = "skills@1.10.1"


def toolkit_tag():
    """This Toolkit's tag: its package version, which each release tag repeats."""
    return "v" + metadata.version("c64")


def overlay_files():
    """(path in the Project, Traversable) for every file in the Overlay."""
    def walk(node, prefix):
        for child in sorted(node.iterdir(), key=lambda c: c.name):
            path = f"{prefix}{child.name}"
            if child.name == "__pycache__":
                continue
            if child.is_dir():
                yield from walk(child, path + "/")
            else:
                yield path, child
    return list(walk(resources.files("c64") / "overlay", ""))


def fill(text, values):
    for key, value in values.items():
        text = text.replace(f"@{key}@", value)
    return text


def toml_string(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def apply(root):
    """Apply the Overlay to the Project at `root`: (added, appended, skipped) paths."""
    root = Path(root).resolve()
    values = {"C64_TOOLKIT_TAG": toolkit_tag(), "C64_APP_NAME": toml_string(root.name)}
    added, appended, skipped = [], [], []
    for path, source in overlay_files():
        if path.endswith(BINARY):
            content = source.read_bytes()
        else:
            content = fill(source.read_text(), values).encode()
        if path.endswith(SECTION):
            path = path[: -len(SECTION)]
            target = root / path
            if target.exists():
                existing = target.read_bytes()
                marker = content.splitlines()[0]
                if marker in existing.splitlines():
                    skipped.append(path)
                    continue
                separator = b"" if not existing or existing.endswith(b"\n\n") else (
                    b"\n" if existing.endswith(b"\n") else b"\n\n")
                target.write_bytes(existing + separator + content)
                appended.append(path)
                continue
        target = root / path
        if target.exists():
            skipped.append(path)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        added.append(path)
    return added, appended, skipped


def skills_command():
    """The `npx skills add` command line that installs the C64 skills at this Toolkit's tag.

    The same mechanism newproject uses for the generic skills, so
    skills-lock.json pins the C64 skills to this Toolkit's tag.  The skills
    are named one by one: the Toolkit repo has other skills too.
    """
    cmd = ["npx", "--yes", SKILLS_CLI, "add", f"{SKILLS_SOURCE}@{toolkit_tag()}"]
    for name in SKILLS:
        cmd += ["--skill", name]
    return cmd + ["--agent", "claude-code", "--yes"]


def install_skills(root):
    """Install the C64 skills into the Project at `root`: the names, or [] if all were there."""
    root = Path(root)
    lock = root / LOCK
    installed = {}
    if lock.is_file():
        try:
            installed = json.loads(lock.read_text()).get("skills", {})
        except (json.JSONDecodeError, AttributeError):
            installed = {}
    if all(name in installed for name in SKILLS):
        return []
    cmd = skills_command()
    unapplied = "the Overlay is applied, but the C64 skills are not installed"
    try:
        code = subprocess.run(cmd, cwd=root).returncode
    except FileNotFoundError:
        raise C64Error(f"{unapplied}: npx is not on PATH (install Node.js, then run "
                       "'c64 init' again, or 'c64 init --no-skills' to go without)") from None
    if code != 0:
        raise C64Error(f"{unapplied}: '{' '.join(cmd)}' exited with {code} "
                       "(run 'c64 init' again once it can reach GitHub)")
    return list(SKILLS)
