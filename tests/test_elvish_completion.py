"""Keep examples/completions/sciproof.elv in sync with the CLI."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from sciproof.cli import _build_parser

SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "completions" / "sciproof.elv"


def _subcommands():
    parser = _build_parser()
    return next(a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction))


def _options(parser):
    return {
        option
        for action in parser._actions
        if action.option_strings and action.help != argparse.SUPPRESS
        for option in action.option_strings
    }


def _script_subcommands():
    text = SCRIPT.read_text(encoding="utf-8")
    block = text.split("var subcommands = [", 1)[1].split("]", 1)[0]
    return set(block.split())


def _script_global_options():
    text = SCRIPT.read_text(encoding="utf-8")
    block = text.split("var global-options = [", 1)[1].split("]", 1)[0]
    return set(block.split())


def _script_option_tables():
    text = SCRIPT.read_text(encoding="utf-8")
    block = text.split("var options = [", 1)[1].split("\n]\n", 1)[0]
    tables = {}
    for entry in re.findall(r"&([a-z-]+)=\[\s*([^\]]*)\s*\]", block):
        cmd, opts = entry
        tables[cmd] = {w for w in opts.split() if w.startswith("-")}
    return tables


def test_script_lists_every_subcommand():
    assert _script_subcommands() == set(_subcommands())


def test_script_lists_every_global_option():
    assert _script_global_options() == _options(_build_parser())


@pytest.mark.parametrize("command, parser", _subcommands().items())
def test_script_lists_every_option_of_each_subcommand(command, parser):
    assert _script_option_tables()[command] == _options(parser)


@pytest.mark.parametrize("command, parser", _subcommands().items())
def test_script_lists_the_choices_of_each_option(command, parser):
    text = SCRIPT.read_text(encoding="utf-8")
    block = text.split("var choices = [", 1)[1].split("\n]\n", 1)[0]
    for action in parser._actions:
        if action.choices is None or not action.option_strings:
            continue
        for choice in action.choices:
            pattern = rf"&{command}=\[\s*.*{re.escape(choice)}"
            assert re.search(pattern, block, flags=re.DOTALL), (command, choice)


@pytest.mark.skipif(shutil.which("elvish") is None, reason="needs Elvish")
def test_elvish_real_shell_completion():
    elvish = shutil.which("elvish")
    code = f"""
    eval (slurp < '{SCRIPT.as_posix()}')
    # Test that completer is registered
    if (has-key $edit:completion:arg-completer sciproof) {{
        echo "OK"
    }}
    """
    result = subprocess.run([elvish, "-c", code], capture_output=True, text=True, check=True)
    assert "OK" in result.stdout
