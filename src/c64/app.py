"""An App as the `c64` command sees it: its root directory and its `c64.toml`.

    [app]
    name = "hello"            # build/hello.prg and build/hello.lbl
    source = "src/main.asm"   # the file handed to 64tass
    format = "prg"            # what the App ships as, and what Scenarios boot:
                              # "prg", "d64" (build/hello.d64) or "crt"
                              # (build/hello.crt); the .prg is always built

    [machine]
    standard = "pal"          # or "ntsc"
    reu_kb = 0                # REU size in KiB (128 ... 16384), 0 for none

    [tools]
    64tass = "1.60.3243"      # the 64tass version this App pins

    [test]
    scenarios = "scenarios"   # directory of Scenario modules
    cycle_limit = 40000000    # cycles a Scenario may run before it times out
    goldens = "goldens"       # directory of Goldens, written by `c64 golden`

    [layout] and [assets.<group>]: see c64.assets.
"""
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from c64.errors import C64Error

CONFIG = "c64.toml"
DEFAULT_64TASS = "1.60.3243"
DEFAULT_CYCLE_LIMIT = 40_000_000
FORMATS = ("prg", "d64", "crt")
REU_SIZES = (0, 128, 256, 512, 1024, 2048, 4096, 8192, 16384)  # KiB; 0 is none


@dataclass(frozen=True)
class App:
    root: Path
    name: str
    source: Path
    format: str = "prg"
    standard: str = "pal"
    reu_kb: int = 0
    tass_version: str = DEFAULT_64TASS
    scenarios: Path | None = None
    cycle_limit: int = DEFAULT_CYCLE_LIMIT
    goldens: Path | None = None
    config: dict = field(default_factory=dict, compare=False, repr=False)  # all of c64.toml

    @property
    def build_dir(self):
        return self.root / "build"

    @property
    def prg(self):
        return self.build_dir / f"{self.name}.prg"

    @property
    def labels(self):
        """The VICE label file 64tass writes beside the program."""
        return self.build_dir / f"{self.name}.lbl"

    @property
    def image(self):
        """What the App ships as and Scenarios boot: the .prg, .d64 or .crt."""
        return self.build_dir / f"{self.name}.{self.format}"


def find_app(start=None):
    """The App containing `start` (default: the working directory)."""
    here = Path(start or Path.cwd()).resolve()
    for directory in (here, *here.parents):
        if (directory / CONFIG).is_file():
            return load_app(directory)
    raise C64Error(f"no {CONFIG} in {here} or any parent: not inside an App")


def load_app(root):
    root = Path(root)
    path = root / CONFIG
    try:
        config = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise C64Error(f"{path}: {e}") from e
    app = config.get("app", {})
    machine = config.get("machine", {})
    tools = config.get("tools", {})
    test = config.get("test", {})
    if "name" not in app:
        raise C64Error(f"{path}: [app] needs a name")
    standard = machine.get("standard", "pal")
    if standard not in ("pal", "ntsc"):
        raise C64Error(f"{path}: [machine] standard must be \"pal\" or \"ntsc\", not {standard!r}")
    fmt = app.get("format", "prg")
    if fmt not in FORMATS:
        choices = ", ".join(f'"{f}"' for f in FORMATS)
        raise C64Error(f"{path}: [app] format must be one of {choices}, not {fmt!r}")
    reu_kb = machine.get("reu_kb", 0)
    if reu_kb not in REU_SIZES:
        sizes = ", ".join(map(str, REU_SIZES[1:]))
        raise C64Error(f"{path}: [machine] reu_kb must be 0 (no REU) or one of {sizes}, not {reu_kb!r}")
    return App(
        root=root,
        name=app["name"],
        source=root / app.get("source", "src/main.asm"),
        format=fmt,
        standard=standard,
        reu_kb=reu_kb,
        tass_version=str(tools.get("64tass", DEFAULT_64TASS)),
        scenarios=root / test.get("scenarios", "scenarios"),
        cycle_limit=int(test.get("cycle_limit", DEFAULT_CYCLE_LIMIT)),
        goldens=root / test.get("goldens", "goldens"),
        config=config,
    )
