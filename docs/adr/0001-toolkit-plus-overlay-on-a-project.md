---
status: accepted
---

# A versioned Toolkit plus an Overlay laid on a setuprepo Project

An App is made in two steps: `setuprepo`'s `newproject` creates a generic Project from the Template, then `c64 init` lays the Overlay over it (`c64 new <name>` chains the two). Everything shared (the `c64` CLI, the headless VICE runner, the CI toolchain action, the C64 skills) lives in this repo as the Toolkit, which each App pins to one semver tag in a single file that the CLI install and the CI action both read. This keeps one source of truth for the generic agent setup and lets a fix to the runner or the CI action reach every App by bumping a tag.

## Considered Options

- **A standalone C64 template repository** (`gh repo create --template`, as `setuprepo`'s own ADR 0001 prefers): it would start as a copy of the generic Template and drift from it, so every generic improvement would need porting by hand.
- **A `kind` flag in `newproject`**: it would teach the generic command about the C64.
- **Template only, no Toolkit**: each App's copy of the runner and CI action would drift, as Ghostbusters Enhanced's already would.
- **Toolkit as a git submodule or vendored copy**: rejected for a Python package installed from a git tag (`uv tool install git+…@<tag>`) plus a reusable composite action; submodules confuse agents and vendored copies drift.

## Consequences

- This does not contradict `setuprepo`'s ADR 0001: the Overlay adds C64 files to an existing Project rather than reimplementing GitHub's template step.
- `c64 <verb>` is the only build, run and test surface, with no Makefile; an App's own settings live in its `c64.toml`.
- The C64 skills ship from this repo through the same `npx skills add` mechanism as the generic skills, so their versions follow this repo's tags.
- Ghostbusters Enhanced stays independent. Its runner, CI action and golden discipline are harvested by copy, not migrated onto the Toolkit.
