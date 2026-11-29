"""Tests for Jupyter / IPython sciproof integration."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from sciproof.errors import CaptureError
from sciproof.jupyter import load_ipython_extension
from sciproof.verify import verify


class DummyIPython:
    def __init__(self):
        self.user_ns = {}
        self.magics = {}

    def register_magic_function(self, func, magic_kind="line", magic_name=None):
        name = magic_name or func.__name__
        self.magics[name] = func


@pytest.fixture
def ipython_fixture(monkeypatch):
    ipython = DummyIPython()

    fake_magic = types.ModuleType("IPython.core.magic")

    def register_cell_magic(func):
        ipython.magics[func.__name__] = func
        return func

    fake_magic.register_cell_magic = register_cell_magic

    fake_ipython_mod = types.ModuleType("IPython")
    fake_ipython_mod.core = types.ModuleType("IPython.core")
    fake_ipython_mod.core.magic = fake_magic

    monkeypatch.setitem(sys.modules, "IPython", fake_ipython_mod)
    monkeypatch.setitem(sys.modules, "IPython.core", fake_ipython_mod.core)
    monkeypatch.setitem(sys.modules, "IPython.core.magic", fake_magic)

    load_ipython_extension(ipython)
    return ipython


def test_jupyter_magic_captures_and_reruns(tmp_path: Path, ipython_fixture, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cell_magic = ipython_fixture.magics["sciproof"]

    cell_code = (
        "import json\n"
        "res = {'acc': 0.99}\n"
        "with open('res.json', 'w') as f:\n"
        "    json.dump(res, f)\n"
    )

    cell_magic("--name nb_exp --output res.json", cell_code)
    manifest_file = tmp_path / "nb_exp.sciproof.json"
    cell_file = tmp_path / "nb_exp.cell.py"

    assert manifest_file.exists()
    assert cell_file.exists()
    assert (tmp_path / "res.json").exists()
    assert ipython_fixture.user_ns.get("res") == {"acc": 0.99}

    # Verify that --rerun now actually works (Issue #313 fix)
    report = verify(manifest_file, rerun=True, assume_yes=True)
    assert report.status.name == "PASS"


def test_jupyter_magic_options_and_force(tmp_path: Path, ipython_fixture, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cell_magic = ipython_fixture.magics["sciproof"]

    cell_code = "with open('num.json', 'w') as f: f.write('{\"val\": 1.0000000001}')"

    # First run without --force succeeds
    cell_magic("--name num_exp --output-numeric num.json --rtol 1e-5", cell_code)
    manifest_file = tmp_path / "num_exp.sciproof.json"
    assert manifest_file.exists()

    # Second run without --force raises CaptureError
    with pytest.raises(CaptureError, match="already exists"):
        cell_magic("--name num_exp --output-numeric num.json", cell_code)

    # With --force it overwrites cleanly
    cell_magic("--name num_exp --output-numeric num.json --force", cell_code)
    assert manifest_file.exists()


def test_jupyter_magic_rejects_unknown_options(tmp_path: Path, ipython_fixture, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cell_magic = ipython_fixture.magics["sciproof"]

    with pytest.raises(CaptureError, match="invalid or unrecognized %%sciproof arguments"):
        cell_magic("--unknown-flag foo", "print(1)")
