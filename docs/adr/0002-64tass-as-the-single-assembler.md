---
status: accepted
---

# 64tass as the single assembler

Apps are written in 6502 assembly and built with 64tass, pinned to a tagged release and built from source by the Toolkit. 64tass is one command with no linker: the source itself says where everything sits (`* = $0801`), so an agent can't make silent layout mistakes in a separate config file. It writes VICE label files directly (`--vice-labels`), which the runner needs to drive Scenarios by name, and it is the C64 scene's common assembler.

## Considered Options

- **Oscar64** (C99 with inline assembly, chosen by Ghostbusters Enhanced in its ADR 0001): a good fit for a large game mixing C logic with asm hot paths, but Apps here are assembly first, and a C compiler adds a second layer between the agent and the hardware.
- **ca65 with ld65**: relocatable objects and the most expressive linker, but linker configs are where agents make silent layout errors, and cc65 has no tagged release since 2020.

## Consequences

- Neither 64tass nor cc65 is in mise's registry or the Arch repositories, so `c64 tools` builds the pinned 64tass into a per-machine cache shared by all Apps; two Apps can pin different versions.
- The runner stays assembler-neutral: it needs only an image and a VICE label file.
- Code places itself in source, but Assets do not: the App's Layout in `c64.toml` assigns their addresses, and the build checks it for overlaps and VIC-II bank rules before 64tass sees the generated includes.
