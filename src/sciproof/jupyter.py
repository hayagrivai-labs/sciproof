"""SciProof Jupyter / IPython integration.

Enables reproducible execution directly inside computational Jupyter notebooks::

    %load_ext sciproof.jupyter

    %%sciproof --name model_training --output metrics.json
    import json
    metrics = {"accuracy": 0.942, "loss": 0.038}
    with open("metrics.json", "w") as f:
        json.dump(metrics, f)

The cell source is written to a deterministic companion file (<name>.cell.py)
and executed via `capture()`, recording true evidence so `verify --rerun` succeeds,
and then executed in the user's IPython namespace so interactive variables remain accessible.
"""

from __future__ import annotations

import argparse
import shlex
import sys
from pathlib import Path
from typing import Any

from sciproof.capture import DEFAULT_ATOL, DEFAULT_MAX_LOG_BYTES, DEFAULT_RTOL, capture
from sciproof.errors import CaptureError


def _build_magic_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="%%sciproof", add_help=False)
    parser.add_argument("--name", default="cell_experiment")
    parser.add_argument("--input", "--inputs", dest="inputs", action="append", default=[])
    parser.add_argument("--output", "--outputs", dest="outputs", action="append", default=[])
    parser.add_argument("--output-numeric", dest="output_numeric", action="append", default=[])
    parser.add_argument("--rtol", type=float, default=DEFAULT_RTOL)
    parser.add_argument("--atol", type=float, default=DEFAULT_ATOL)
    parser.add_argument(
        "--claim",
        dest="claims",
        nargs=2,
        action="append",
        metavar=("OUTPUT", "EXPRESSION"),
        default=[],
    )
    parser.add_argument("--timeout", type=float, default=None)
    parser.add_argument("--max-log-bytes", type=int, default=DEFAULT_MAX_LOG_BYTES)
    parser.add_argument("--note", default=None)
    parser.add_argument("--record-hardware", action="store_true")
    parser.add_argument("--record-env", dest="record_env", action="append", default=[])
    parser.add_argument("--manifest-dir", default=".")
    parser.add_argument("--force", action="store_true")
    return parser


def register_sciproof_magics(ipython: Any) -> None:
    """Register %%sciproof cell magic with the active IPython instance."""
    from IPython.core.magic import register_cell_magic

    parser = _build_magic_parser()

    @register_cell_magic
    def sciproof(line: str, cell: str) -> Any:
        try:
            tokens = shlex.split(line)
        except ValueError as exc:
            raise CaptureError(f"invalid %%sciproof arguments: {exc}") from exc

        try:
            args = parser.parse_args(tokens)
        except SystemExit as exc:
            raise CaptureError("invalid or unrecognized %%sciproof arguments") from exc

        base = Path(args.manifest_dir).resolve()
        base.mkdir(parents=True, exist_ok=True)

        # Write cell source to deterministic script file
        cell_filename = f"{args.name}.cell.py"
        cell_path = base / cell_filename
        cell_path.write_text(cell, encoding="utf-8")

        # Inputs include any declared inputs plus the cell script itself
        all_inputs = list(args.inputs)
        if cell_filename not in all_inputs:
            all_inputs.append(cell_filename)

        claims = [tuple(pair) for pair in args.claims]

        # Run capture using standard 'python' so evidence is portable across environments
        # (while sys.executable is invoked by runner).
        # We pass argv=["python", cell_filename].
        res = capture(
            name=args.name,
            argv=["python", cell_filename],
            base=base,
            inputs=all_inputs,
            outputs=args.outputs,
            numeric_outputs=args.output_numeric,
            rtol=args.rtol,
            atol=args.atol,
            timeout=args.timeout,
            max_log_bytes=args.max_log_bytes,
            force=args.force,
            claims=claims,
            note=args.note,
            record_hardware=args.record_hardware,
            record_env=args.record_env or None,
        )

        for warning in res.warnings:
            print(f"[sciproof warning] {warning}", file=sys.stderr)

        print(f"[sciproof] Captured {res.manifest_path.name}")

        # Execute cell in the interactive user namespace so defined variables remain accessible
        if hasattr(ipython, "user_ns") and isinstance(ipython.user_ns, dict):
            exec(cell, ipython.user_ns)  # noqa: S102

        return None


def load_ipython_extension(ipython: Any) -> None:
    """Called by IPython when '%load_ext sciproof.jupyter' is run."""
    register_sciproof_magics(ipython)
