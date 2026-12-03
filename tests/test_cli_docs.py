"""docs/cli.md's synopsis lists every command and every option of the parser."""

import argparse
import re
from pathlib import Path

from srim.cli import build_parser

CLI_DOC = Path(__file__).resolve().parent.parent / "docs" / "cli.md"


def _commands(parser, path=()):
    """Yield (command path, parser) for the parser and every subparser, recursively."""
    yield path, parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield from _commands(sub, (*path, name))


def _options(parser):
    """The option strings a user types: the long ones, or the short one if there is no long one."""
    found = []
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction) or not action.option_strings:
            continue
        longs = [o for o in action.option_strings if o.startswith("--")]
        found.extend(longs or action.option_strings[:1])
    return found


def _synopsis():
    """Map each command path in the synopsis block to its text (with continuation lines)."""
    block = re.search(r"```shell\n(.*?)```", CLI_DOC.read_text(encoding="utf-8"), re.S).group(1)
    entries = {}
    key = None
    for line in block.splitlines():
        if line.startswith("pysrim2"):
            words = line.split()[1:]
            names = []
            for word in words:
                if word.startswith(("-", "[")) or "." in word or word.isupper():
                    break
                names.append(word)
            key = tuple(names)
            entries[key] = entries.get(key, "") + " " + line
        elif key is not None:
            entries[key] += " " + line
    return entries


def _leaf_commands():
    return [
        (path, parser)
        for path, parser in _commands(build_parser())
        if path and not any(isinstance(a, argparse._SubParsersAction) for a in parser._actions)
    ]


def test_every_subcommand_is_in_the_synopsis():
    synopsis = _synopsis()
    missing = [
        " ".join(path)
        for path, _ in _leaf_commands()
        if not any(key[: len(path)] == path for key in synopsis)
    ]
    assert not missing, f"docs/cli.md synopsis lacks the commands: {missing}"


def test_every_option_is_in_the_synopsis():
    synopsis = _synopsis()
    missing = []
    for path, parser in _leaf_commands():
        text = " ".join(v for k, v in synopsis.items() if k[: len(path)] == path)
        missing += [
            f"{' '.join(path)} {opt}"
            for opt in _options(parser)
            if not re.search(rf"(?<![\w-]){re.escape(opt)}(?![\w-])", text)
        ]
    top = synopsis.get((), "")
    missing += [opt for opt in _options(build_parser()) if opt not in top]
    assert not missing, f"docs/cli.md synopsis lacks the options: {missing}"


def test_there_are_at_least_12_leaf_commands():
    assert len(_leaf_commands()) >= 12
