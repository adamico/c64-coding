"""Finding an App's Scenarios: every function named scenario_* in its Scenario modules.

The Scenario directory (c64.toml [test] scenarios, default "scenarios") holds
plain Python modules; files starting with "_" are helpers, not Scenario
modules.  The directory is put on sys.path, so modules can share helpers.
A Scenario is named "<module>.<function>", e.g. "hello.scenario_boots".
"""
import importlib.util
import inspect
import sys
from collections.abc import Callable
from typing import NamedTuple

from c64.errors import C64Error

PREFIX = "scenario_"


class Scenario(NamedTuple):
    name: str
    func: Callable


def find_scenarios(directory, selected=()):
    """The Scenarios in `directory`, in file and source order.

    `selected` narrows them to the names given, each a module ("hello") or
    a Scenario ("hello.scenario_boots").
    """
    if not directory.is_dir():
        raise C64Error(f"{directory}: no Scenario directory (see [test] scenarios in c64.toml)")
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    found = []
    for path in sorted(directory.glob("*.py")):
        if path.name.startswith("_"):
            continue
        module = _load(path)
        funcs = [
            (name, f) for name, f in vars(module).items()
            if name.startswith(PREFIX) and inspect.isfunction(f) and f.__module__ == module.__name__
        ]
        funcs.sort(key=lambda item: item[1].__code__.co_firstlineno)
        found += [Scenario(f"{path.stem}.{name}", f) for name, f in funcs]
    if selected:
        unknown = [s for s in selected if not any(_matches(sc.name, s) for sc in found)]
        if unknown:
            raise C64Error(f"no Scenario named {', '.join(unknown)}")
        found = [sc for sc in found if any(_matches(sc.name, s) for s in selected)]
    if not found:
        raise C64Error(f"{directory}: no {PREFIX}* functions found")
    return found


def _matches(name, selector):
    return name == selector or name.split(".", 1)[0] == selector


def _load(path):
    spec = importlib.util.spec_from_file_location(f"c64_scenarios.{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
