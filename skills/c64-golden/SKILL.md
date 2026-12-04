---
name: c64-golden
description: Goldens - the reference screenshots a Scenario's screen must match pixel for pixel. Use when a Golden comparison fails, when a change is meant to alter what the screen shows, or when adding a Golden to a Scenario.
---

# Goldens

A Golden is `goldens/<name>.png` (`[test] goldens` in `c64.toml`); `s.assert_golden("<name>")` runs to a complete frame, saves the screen as `build/test/<scenario>/<name>.png` and fails on any pixel that differs. Committed Goldens come only from CI's VICE, the reference emulator, through the App's Golden workflow.

## When a Golden may change

A Golden changes only when the task you are doing is meant to change that screen, and the new screen is right. Decide before regenerating anything:

1. Read the failure: `N pixels differ, the first at (x, y): #rrggbbaa vs #rrggbbaa`, or a size difference.
2. Look at both images (read them as images): `build/test/<scenario>/<name>.png` (what the App drew now) and `goldens/<name>.png`.
3. Judge:
   - The difference is the intended effect of the task, and nothing else on the screen moved: **regenerate** (below).
   - The task was not meant to touch this screen, or more changed than intended: **it is a regression**. Fix the code; the Golden stays.
   - Unsure: it is a regression until the developer says otherwise. Ask, with both PNG paths.

A Scenario that fails for any other reason (an assertion, a timeout) never gets a new Golden: `c64 golden` writes Goldens only for Scenarios that pass.

## Regenerating through CI

1. Make the code change and its Scenario pass every non-Golden check.
2. The branch must be on GitHub: the Golden workflow runs on a pushed ref. Pushing is the developer's call; ask if you have not been told you may.
3. Run the workflow, for some Scenarios or all (empty input):

   ```sh
   gh workflow run golden.yml --ref <branch> -f scenarios="screen.scenario_shows_the_greeting"
   gh run list --workflow golden.yml --limit 1        # its run id
   gh run watch <run-id> --exit-status
   gh run download <run-id> --name goldens --dir goldens
   ```

   The `goldens` artifact holds the whole `goldens/` directory as CI's VICE wrote it. If the run fails, its `scenario-output` artifact holds `build/` (logs, screenshots).

4. Check the downloaded PNGs show the intended screen, `c64 test` locally, and commit only the Golden files that were meant to change, in the same commit as the code that changed them.

## Locally

`c64 golden [scenario...]` runs the same Scenarios as `c64 test` and writes their Goldens from the local VICE. Use it to see a new screen quickly or to create the first Golden of a new Scenario while working; the committed one still comes from the workflow, since a local VICE may draw differently from CI's. `c64 test` never writes Goldens.

A missing Golden fails with `no Golden goldens/<name>.png: run 'c64 golden' to create it`. For a new Scenario: write it with `assert_golden`, run `c64 golden <module>` to see the screen, then generate the committed Golden through CI as above.

Several Scenarios may share one Golden name; the names are one flat namespace in `goldens/`.
