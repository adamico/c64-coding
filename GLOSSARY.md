# C64 Coding

An environment for creating Commodore 64 programs with coding agents: the agent writes, builds and verifies the program itself, and a developer judges the result. This glossary names the environment's concepts; it holds no implementation detail.

## Language

### Distribution

**Toolkit**:
The versioned, shared part of the environment that every App depends on, so a fix made once reaches all of them.
_Avoid_: Library, framework, SDK

**Project**:
A repository created by `setuprepo`'s command from the generic Template; the base every App starts as.
_Avoid_: Repo, new repo

**Template**:
The generic agent-driven project template that every Project starts from; it knows nothing about the C64.
_Avoid_: Skeleton, boilerplate, starter

**Overlay**:
The C64-specific files laid over a Project once to turn it into an App; after that, they belong to the App.
_Avoid_: Sub-template, C64 template, scaffold

**App**:
One C64 program: a Project with the Overlay applied, built and verified with the Toolkit.
_Avoid_: Game, application, program

### Assets

**Asset**:
A graphics or sound source file that the build turns into C64 data the App's code refers to by name.
_Avoid_: Resource, media, data file

**Layout**:
The App's declared placement of its Assets in C64 memory, checked against the VIC-II's banking rules.
_Avoid_: Memory map (that is the C64's own), linker config

**Authoring Tool**:
A program outside the Toolkit that a person uses to make an Asset, such as a music tracker; the build never runs it.
_Avoid_: External tool, editor, ext tool

**Hardware Limit**:
A C64 constraint an Asset must satisfy, such as colours per cell or sprite size; breaking one stops the build.
_Avoid_: Validation error, art error

### Verification

**Closed Loop**:
The cycle in which an agent changes an App, builds it, runs it in an emulator and judges the outcome without a human.
_Avoid_: Feedback loop, CI loop, dev loop

**Scenario**:
A scripted run of an App in the emulator that drives the machine and ends in a Verdict.
_Avoid_: Test case, script, check

**Verdict**:
The outcome of a Scenario: pass, fail or timeout. A timeout is never a pass.
_Avoid_: Result, status

**Golden**:
A reference screenshot that a Scenario's screen must match exactly, produced only by the Reference Emulator.
_Avoid_: Snapshot, baseline, expected image

**Reference Emulator**:
The one emulator version that Goldens are produced by and guaranteed to match on; another version may differ by a pixel.
_Avoid_: CI VICE, pinned VICE
