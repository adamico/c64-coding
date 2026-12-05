"""The `c64` command: the single build, run and test surface for an App."""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from c64 import (
    assets,
    authoring,
    doctor,
    golden,
    images,
    init,
    new,
    tass,
    upgrade,
    vice,
    wizard,
)
from c64.app import find_app
from c64.errors import C64Error
from c64.runner import Verdict, run, window_command
from c64.scenarios import find_scenarios
from c64.symbols import read_symbols


def cmd_new(args):
    doctor.preflight("c64 new", {doctor.NEWPROJECT} | skills_needs(args))
    project = new.make_project(args.name, owner=args.owner, visibility=args.visibility)
    print(f"c64 new: step 2 of 2, c64 init in {project}", flush=True)
    status = init_app(project, skills=not args.no_skills)
    print(f"{args.name} is an App: cd {args.name} && c64 test; "
          "commit and push the Overlay when you are ready")
    return status


def skills_needs(args):
    """What installing the C64 skills needs: nothing with --no-skills."""
    return set() if args.no_skills else {doctor.NODE}


def cmd_doctor(args):
    return doctor.main(Path.cwd())


def cmd_upgrade(args):
    return upgrade.main(Path.cwd(), args.tag, install_toolkit=not args.pin_only)


def cmd_init(args):
    doctor.preflight("c64 init", skills_needs(args), app_dir=Path.cwd())
    return init_app(Path.cwd(), skills=not args.no_skills)


def init_app(root, skills=True):
    added, appended, skipped = init.apply(root)
    for path in added:
        print(f"added    {path}")
    for path in appended:
        print(f"appended {path} (the C64 section)")
    for path in skipped:
        print(f"skipped  {path} (already exists)")
    print(f"{len(added)} added, {len(appended)} appended, {len(skipped)} skipped; "
          f"the App pins the c64 Toolkit {init.toolkit_tag()} in .c64-toolkit", flush=True)
    if not skills:
        print("not installing the C64 skills (--no-skills)")
        return 0
    if init.install_skills(root):
        print(f"installed the C64 skills ({', '.join(init.SKILLS)}) "
              f"at {init.toolkit_tag()}, pinned in {init.LOCK}")
    else:
        print(f"the C64 skills are already in {init.LOCK}")
    return 0


def find_pinned_app():
    """The App here, which must pin this Toolkit if it pins one (.c64-toolkit)."""
    app = find_app()
    upgrade.check_pin(app.root, init.toolkit_tag())
    return app


def cmd_tools(args):
    app = find_app()
    path = tass.ensure(app.tass_version)
    print(f"64tass {app.tass_version} is ready: {path}")
    return 0


def cmd_authoring(args):
    if args.list or (not args.tools and not sys.stdin.isatty()):
        print("\n".join(authoring.listing()))
        if not args.list:  # no terminal to ask on: say how to install instead
            print("install one with: c64 authoring <tool>")
        return 0
    if not args.tools:
        return wizard.run()
    for tool in [authoring.find(name) for name in args.tools]:
        print("\n".join(authoring.report(authoring.install(tool))), flush=True)
    return 0


def build(app):
    """Convert `app`'s Assets, then assemble it, building its pinned 64tass first if needed."""
    if not app.source.is_file():
        raise C64Error(f"{app.source}: no such source file (see [app] source in c64.toml)")
    for fmt in ("d64", "crt"):  # no stale image from an earlier format or build
        (app.build_dir / f"{app.name}.{fmt}").unlink(missing_ok=True)
    converted = assets.prepare(app)
    warnings = tass.assemble(
        tass.ensure(app.tass_version), app.source, app.prg, app.labels, cwd=app.root,
        includes=converted.includes, memory_map=converted.memory_map,
    )
    try:
        converted.place(app.prg)
    except C64Error:
        app.prg.unlink(missing_ok=True)
        app.labels.unlink(missing_ok=True)
        raise
    if warnings:
        print(warnings.rstrip(), file=sys.stderr)
    if app.format == "d64":
        images.write_d64(app.prg, app.image, app.name)
    elif app.format == "crt":
        images.write_crt(tass.ensure(app.tass_version), app.prg, app.image, app.name)


def cmd_build(args):
    app = find_pinned_app()
    build(app)
    built = [app.prg, app.labels] + ([app.image] if app.image != app.prg else [])
    names = [str(p.relative_to(app.root)) for p in built]
    print(f"built {', '.join(names[:-1])} and {names[-1]}")
    return 0


def cmd_run(args):
    app = find_pinned_app()
    vice.check()
    build(app)
    cmd = window_command(app.image, app.labels, reu_kb=app.reu_kb, standard=app.standard)
    try:
        return subprocess.run(cmd).returncode
    except OSError as e:
        raise C64Error(f"cannot start {cmd[0]}: {e}") from e


def cmd_test(args):
    return run_scenarios(args, golden.Mode.COMPARE)


def cmd_golden(args):
    """Run the Scenarios with their screenshots becoming the Goldens."""
    return run_scenarios(args, golden.Mode.WRITE)


def run_scenarios(args, golden_mode):
    app = find_pinned_app()
    vice.check()
    build(app)
    scenarios = find_scenarios(app.scenarios, args.scenarios)
    symbols = read_symbols(app.labels)
    goldens = golden.Goldens(app.goldens, golden_mode, root=app.root)
    log_dir = app.build_dir / "test"
    log_dir.mkdir(parents=True, exist_ok=True)
    failed = 0
    for scenario in scenarios:
        # The Scenario's screenshots and snapshots, kept for inspection.
        output_dir = log_dir / scenario.name
        shutil.rmtree(output_dir, ignore_errors=True)
        try:
            outcome = run(
                app.image, scenario.func, symbols=symbols,
                log=log_dir / f"{scenario.name}.log", output_dir=output_dir,
                goldens=goldens,
                reu_kb=app.reu_kb, standard=app.standard, limit=app.cycle_limit,
            )
        except RuntimeError as e:  # the emulator itself failed; no Verdict
            raise C64Error(f"{scenario.name}: {e}") from e
        line = f"{outcome.verdict}  {scenario.name}"
        print(f"{line}: {outcome.reason}" if outcome.reason else line, flush=True)
        failed += outcome.verdict is not Verdict.PASS
        if outcome.verdict is Verdict.PASS:  # only a passing run makes Goldens
            for path in goldens.write_pending():
                print(f"  wrote {goldens.show(path)}", flush=True)
        goldens.discard_pending()
    print(f"{len(scenarios) - failed} of {len(scenarios)} Scenarios passed")
    return 1 if failed else 0


def parser():
    p = argparse.ArgumentParser(prog="c64", description=__doc__)
    verbs = p.add_subparsers(dest="verb", required=True, metavar="<verb>")
    make = verbs.add_parser("new", help="make a Project with setuprepo's newproject, then c64 init it")
    make.add_argument("name", help="the new Project, cloned into ./<name>")
    make.add_argument("--owner", help="the GitHub owner (newproject's --owner)")
    shown = make.add_mutually_exclusive_group()
    shown.add_argument("--public", dest="visibility", action="store_const", const="public")
    shown.add_argument("--private", dest="visibility", action="store_const", const="private",
                       help="the default")
    make.add_argument("--no-skills", action="store_true",
                      help="skip installing the C64 skills, as for c64 init")
    make.set_defaults(func=cmd_new, visibility="private")
    init_ = verbs.add_parser("init", help="lay the Overlay over this Project, skipping files it "
                             "already has, and install the C64 skills")
    init_.add_argument("--no-skills", action="store_true",
                       help="skip installing the C64 skills (npx skills add)")
    init_.set_defaults(func=cmd_init)
    verbs.add_parser("doctor", help="check every prerequisite and name the fix for each one missing"
                     ).set_defaults(func=cmd_doctor)
    verbs.add_parser("tools", help="build the 64tass version this App pins").set_defaults(func=cmd_tools)
    authoring_ = verbs.add_parser("authoring", help="set up the Authoring Tools a person uses to make "
                                  "Assets (a wizard without arguments)")
    authoring_.add_argument("tools", nargs="*", metavar="tool", help="install these, e.g. gtultra")
    authoring_.add_argument("--list", action="store_true", help="list the tools and their state here")
    authoring_.set_defaults(func=cmd_authoring)
    verbs.add_parser("build", help="assemble the App into a .prg and a VICE label file").set_defaults(func=cmd_build)
    verbs.add_parser("run", help="build the App and boot it in a VICE window, labels in the monitor").set_defaults(func=cmd_run)
    test = verbs.add_parser("test", help="build the App and run its Scenarios headless in VICE")
    test.add_argument("scenarios", nargs="*", metavar="scenario",
                      help='only these Scenarios or modules, e.g. "hello" or "hello.scenario_boots"')
    test.set_defaults(func=cmd_test)
    gold = verbs.add_parser("golden", help="run the Scenarios and write their screenshots as the Goldens")
    gold.add_argument("scenarios", nargs="*", metavar="scenario",
                      help="only these Scenarios or modules, as for c64 test")
    gold.set_defaults(func=cmd_golden)
    up = verbs.add_parser("upgrade", help="move the App's Toolkit pin to a newer tag and install it")
    up.add_argument("tag", nargs="?", help="the Toolkit tag, e.g. v0.2.0 (default: the latest)")
    up.add_argument("--pin-only", action="store_true",
                    help="only move the pin and the workflows; don't install the Toolkit locally")
    up.set_defaults(func=cmd_upgrade)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except C64Error as e:
        print(f"c64: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
