"""Symbols by name, from a VICE label file or a hand-written list."""
import re


def read_symbols(path):
    """{name: address} from "al [C:]XXXX .name" lines and "name = $hex" lines.

    64tass --vice-labels writes the first form; the second lets a developer
    name addresses by hand.  "#" starts a comment.
    """
    symbols = {}
    with open(path, encoding="latin-1") as f:
        lines = f.read().splitlines()
    for line in lines:
        line = line.split("#", 1)[0].strip()
        m = re.match(r"al\s+(?:C:)?([0-9a-fA-F]+)\s+\.(\S+)$", line)
        if m:
            symbols[m.group(2)] = int(m.group(1), 16)
            continue
        m = re.match(r"(\w+)\s*=\s*\$?([0-9a-fA-F]+)$", line)
        if m:
            symbols[m.group(1)] = int(m.group(2), 16)
    return symbols
