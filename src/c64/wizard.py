"""The `c64 authoring` wizard: pick Authoring Tools, then install each in its own stage.

It follows the wizard skill's shape: an opening screen, one confirmation
before anything is downloaded, "Stage n/N" per tool with the screen cleared
in between (when stdout is a terminal), and a closing summary.
"""
import sys

from c64 import authoring
from c64.errors import C64Error


def run(ask=input, say=print):
    """Ask which tools to install, install them, and summarise; the exit status."""
    tools = authoring.tools()
    _clear()
    say("Authoring Tools: programs you use to make Assets; the build never runs them.\n")
    for number, line in enumerate(authoring.listing(), 1):
        say(f"  {number}. {line}")
    say("")
    chosen = _choose(tools, ask, say)
    if not chosen:
        say("nothing to install")
        return 0
    downloads = [t for t in chosen if t.build and not t.installed]
    if downloads:
        say("This downloads:")
        for t in downloads:
            say(f"  {t.name} {t.version} from {t.build['url']}")
        if ask("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
            say("nothing installed")
            return 0
    installed, skipped = [], []
    for index, tool in enumerate(chosen, 1):
        _clear()
        say(f"\n▸ Stage {index}/{len(chosen)} · {tool.name} {tool.version}")
        try:
            outcome = authoring.install(tool, log=lambda line: say(f"  {line}"))
        except C64Error as e:
            say(f"  skipped: {e}")
            skipped.append((tool, str(e)))
            continue
        installed.append(outcome)
    _clear()
    say("\nSummary")
    for outcome in installed:
        for line in authoring.report(outcome):
            say(f"  {line}")
    for tool, reason in skipped:
        say(f"  skipped {tool.name}: {reason}")
    return 1 if skipped else 0


def _choose(tools, ask, say):
    """The tools picked by number; Enter picks none."""
    while True:
        answer = ask("Install which? Numbers separated by spaces, Enter for none: ").split()
        try:
            picks = [int(a) for a in answer]
        except ValueError:
            picks = [0]
        if all(1 <= p <= len(tools) for p in picks):
            return [tools[p - 1] for p in dict.fromkeys(picks)]
        say(f"pick numbers from 1 to {len(tools)}")


def _clear():
    """Wipe the terminal so only the current step shows; nothing when output is piped."""
    if sys.stdout.isatty():
        sys.stdout.write("\033[2J\033[3J\033[H")
        sys.stdout.flush()
