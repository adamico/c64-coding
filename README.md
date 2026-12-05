# C64 Coding

An environment for making Commodore 64 programs with coding agents. The agent writes the program, builds it and checks it in an emulator, and you judge the result.

This repository is the **Toolkit**, the versioned part that every C64 program depends on. It contains:

- the `c64` command, which builds, runs and tests programs,
- a headless VICE runner that drives the emulator from scripts,
- a reusable GitHub Actions toolchain action for CI,
- the C64 agent skills.

The words in **bold** are defined in [GLOSSARY.md](GLOSSARY.md). This README uses them in exactly that sense.

## How it fits together

An **App** is one C64 program. You make one in two steps:

1. `setuprepo`'s `newproject` creates a generic **Project** from the **Template**.
2. `c64 init` lays the **Overlay** over it. The Overlay is the C64-specific files: `c64.toml`, a starter `src/main.asm`, a first **Scenario** and **Golden**, a CI workflow, and the `.c64-toolkit` pin.

`c64 new <name>` runs both steps. After that the Overlay's files belong to the App.

Each App pins one Toolkit tag in `.c64-toolkit`. Your local `c64` and the App's CI both read that file, so moving the tag moves both. [ADR 0001](docs/adr/0001-toolkit-plus-overlay-on-a-project.md) explains why it's split this way.

This repository must stay public. An App's CI uses its [toolchain action](.github/actions/toolchain/action.yml), which installs the Toolkit with a plain `git` fetch of this repository and no credentials. If the repository is private, every App's CI fails at that step.

Apps are written in 6502 assembly and built with 64tass ([ADR 0002](docs/adr/0002-64tass-as-the-single-assembler.md)).

## Install

1. Install [uv](https://docs.astral.sh/uv/).
2. Install the `c64` command.

   ```bash
   uv tool install git+https://github.com/adamico/c64-coding@v0.2.0
   ```

3. Run `c64 doctor`. It checks everything else the Toolkit needs (VICE, the tools that build 64tass, Node.js for the C64 skills, `setuprepo`'s `newproject`) and prints the fix for each one missing.

   ```bash
   c64 doctor
   ```

## Quickstart

```bash
c64 new my-app        # make a Project and lay the Overlay over it
cd my-app
c64 build             # assemble build/<name>.prg (builds the pinned 64tass on first use)
c64 run               # boot it in a VICE window
c64 test              # run its Scenarios headless; each ends in a Verdict
```

That cycle of change, build, run and judge, with no human in it, is the **Closed Loop**. An agent working in the App follows it through the `c64-closed-loop` skill.

## Commands

| Verb                     | What it does                                                                                             |
| ------------------------ | -------------------------------------------------------------------------------------------------------- |
| `c64 new <name>`         | Makes a Project with `newproject`, then runs `c64 init` in it                                            |
| `c64 init`               | Lays the Overlay over the current Project (keeping any files it already has) and installs the C64 skills |
| `c64 doctor`             | Checks every prerequisite and names the fix for each one missing                                         |
| `c64 tools`              | Builds the 64tass version the App pins ahead of time; `c64 build` otherwise does it on first use         |
| `c64 build`              | Turns the App's **Assets** into data, checks the **Layout** and **Hardware Limits**, then assembles      |
| `c64 run`                | Builds, then boots the App in a VICE window with labels loaded in the monitor                            |
| `c64 test [scenario…]`   | Builds, then runs the Scenarios headless in VICE                                                         |
| `c64 golden [scenario…]` | Runs the Scenarios and writes their screenshots as the Goldens                                           |
| `c64 upgrade [tag]`      | Moves the App's Toolkit pin and CI workflows to a newer tag (the latest by default) and installs it      |
| `c64 authoring [tool…]`  | Sets up the **Authoring Tools** you use to make Assets (a wizard without arguments; `--list` shows them) |

`c64 <verb> --help` lists each verb's options. An App's own settings live in its `c64.toml`.

### Making music

Music Assets are `.sid` files exported from a tracker. The Toolkit pins one, GTUltra:

```bash
c64 authoring gtultra   # download the build for this OS and processor, checksum-checked
gtultra                 # start it (from ~/.local/bin)
```

It goes into the per-machine cache that 64tass also uses (`$C64_CACHE`, else `$XDG_CACHE_HOME/c64`, else `~/.cache/c64`), under `gtultra/<version>/`, with its archive in `downloads/` and a launcher symlink at `~/.local/bin/gtultra`. On Linux it needs SDL2, and `c64 authoring` says which package to install if it's missing. To remove it, delete those three. How to export a tune the build accepts is in the `c64-layout` skill.

## Where the details live

- **C64 skills** in [`skills/`](skills/). `c64 init` installs them into each App at the pinned tag:
  - `c64-closed-loop`
  - `c64-layout`
  - `c64-golden`
  - `c64-debugging`
  - `c64-explaining`

  They cover Scenario writing, Asset formats, the Layout, Goldens and debugging.

- **Concepts:** [GLOSSARY.md](GLOSSARY.md)
- **Decisions:** [docs/adr/](docs/adr/)
- **Agent setup for this repo:** [CLAUDE.md](CLAUDE.md) and [docs/agents/](docs/agents/)

## Working on the Toolkit

```bash
uv sync               # Python dev dependencies (pytest, ruff)
npm install           # pre-commit hooks: Prettier and ruff via lint-staged
uv run pytest         # the test suite; needs VICE and builds 64tass on first run
uv run ruff check .
```

CI ([`.github/workflows/test.yml`](.github/workflows/test.yml)) does the following:

1. Runs ruff and pytest.
2. Makes a fresh App with `c64 init --no-skills`.
3. Builds and tests that App through the same [toolchain action](.github/actions/toolchain/action.yml) that Apps use.

Releases are semver tags (`vX.Y.Z`). An App picks up a new one with `c64 upgrade`.
