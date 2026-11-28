"""Keep examples/completions/sciproof.nu in sync with the CLI."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from sciproof.cli import _build_parser

SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "completions" / "sciproof.nu"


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
    m = re.search(r"const subcommands = \[\s*([^\]]+)\]", text)
    assert m, "const subcommands array not found"
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def _script_global_options():
    text = SCRIPT.read_text(encoding="utf-8")
    m = re.search(r"const global_options = \[\s*([^\]]+)\]", text)
    assert m, "const global_options array not found"
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def _script_option_tables():
    text = SCRIPT.read_text(encoding="utf-8")
    m = re.search(r"const options = \{([\s\S]*?)\n\}", text)
    assert m, "const options dict not found"
    block = m.group(1)
    tables = {}
    for entry in re.finditer(r"([a-z-]+):\s*\[([^\]]*)\]", block):
        cmd = entry.group(1)
        opts = set(re.findall(r'"([^"]+)"', entry.group(2)))
        tables[cmd] = opts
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
    m = re.search(r"const choices = \{([\s\S]*?)\n\}", text)
    assert m, "const choices dict not found"
    block = m.group(1)
    for action in parser._actions:
        if action.choices is None or not action.option_strings:
            continue
        for choice in action.choices:
            pattern = rf"{command}:\s*\{{[^}}]*{re.escape(choice)}"
            assert re.search(pattern, block, flags=re.DOTALL), (command, choice)


@pytest.mark.skipif(shutil.which("nu") is None, reason="needs Nushell")
def test_nushell_real_shell_syntax():
    nu = shutil.which("nu")
    code = f"source '{SCRIPT.as_posix()}'"
    result = subprocess.run([nu, "-c", code], capture_output=True, text=True, check=True)
    assert result.returncode == 0
