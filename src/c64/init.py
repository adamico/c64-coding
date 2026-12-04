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
"""
from importlib import metadata, resources
from pathlib import Path

SECTION = ".append"
BINARY = (".png",)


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
    # Ticket #16 hooks in here: install the C64 skills into the Project with
    # `npx skills add adamico/c64-coding@<toolkit_tag()> --skill <names...>
    # --agent claude-code --yes`, the same way newproject installs the generic
    # ones, so skills-lock.json pins them to this Toolkit's tag.
    return added, appended, skipped
