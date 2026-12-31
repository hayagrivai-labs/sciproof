"""Zero-dependency Model Context Protocol (MCP) server for AI coding and research agents.

Exposes SciProof's cryptographic verification, audit, environment doctor, diff, ledger, and
paper-to-proof linting tools over standard JSON-RPC 2.0 stdio so AI agents (Claude Desktop,
Cursor, Antigravity, VS Code Copilot) can verify benchmark numbers instead of hallucinating them.

Security boundary: every tool exposed by this server is strictly read-only. It never executes
commands recorded inside manifests.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from sciproof import __version__
from sciproof.diffmanifests import diff_manifests
from sciproof.errors import SciProofError
from sciproof.inspect_manifest import audit_manifest, doctor_manifest, inspect_file
from sciproof.ledger import ledger_merkle_root, list_manifests, worst_verdict
from sciproof.paper_check import check_paper
from sciproof.verify import report_to_dict, verify

MCP_PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "sciproof_verify",
        "description": (
            "Cryptographically verify the integrity of a SciProof manifest (.sciproof.json) or "
            "portable evidence bundle (.bundle.zip). Read-only: never executes recorded commands."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {
                    "type": "string",
                    "description": "Path to a .sciproof.json manifest or .bundle.zip archive.",
                }
            },
            "required": ["manifest_path"],
        },
    },
    {
        "name": "sciproof_inspect",
        "description": "Return a readable summary of a SciProof manifest or bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {
                    "type": "string",
                    "description": "Path to a .sciproof.json manifest or .bundle.zip archive.",
                }
            },
            "required": ["manifest_path"],
        },
    },
    {
        "name": "sciproof_audit",
        "description": (
            "Compute a 0-100 Reproducibility Readiness Audit score (Gold/Silver/Bronze) and "
            "actionable recommendations for a manifest or bundle."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {
                    "type": "string",
                    "description": "Path to a .sciproof.json manifest or .bundle.zip archive.",
                }
            },
            "required": ["manifest_path"],
        },
    },
    {
        "name": "sciproof_doctor",
        "description": (
            "Compare a manifest's recorded Python, OS, and installed packages against the current "
            "live machine without executing code, returning drift diagnostics and pip fix commands."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {
                    "type": "string",
                    "description": "Path to a .sciproof.json manifest or .bundle.zip archive.",
                }
            },
            "required": ["manifest_path"],
        },
    },
    {
        "name": "sciproof_diff",
        "description": "Compare two SciProof manifests to explain what changed between runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_manifest_path": {"type": "string", "description": "Baseline manifest path."},
                "new_manifest_path": {"type": "string", "description": "Candidate manifest path."},
            },
            "required": ["old_manifest_path", "new_manifest_path"],
        },
    },
    {
        "name": "sciproof_list",
        "description": (
            "List all SciProof manifests in a directory, optionally checking integrity and "
            "computing the SHA-256 Merkle root over the ledger."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Directory to scan (default '.')."},
                "recursive": {"type": "boolean", "description": "Scan subdirectories recursively."},
                "check": {"type": "boolean", "description": "Verify integrity of each manifest."},
                "merkle": {"type": "boolean", "description": "Include ledger SHA-256 Merkle root."},
            },
        },
    },
    {
        "name": "sciproof_check_paper",
        "description": (
            "Verify that numbers annotated in a LaTeX, Markdown, or Typst paper match the "
            "cryptographically verified outputs of a SciProof manifest."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paper_path": {"type": "string", "description": "Path to paper (.tex/.md/.typ)."},
                "manifest_path": {"type": "string", "description": "Path to .sciproof.json."},
                "rtol": {"type": "number", "description": "Relative tolerance (default 1e-3)."},
                "atol": {"type": "number", "description": "Absolute tolerance (default 1e-6)."},
            },
            "required": ["paper_path", "manifest_path"],
        },
    },
]


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    try:
        if name == "sciproof_verify":
            report = verify(Path(arguments["manifest_path"]))
            text = json.dumps(report_to_dict(report), indent=2)
        elif name == "sciproof_inspect":
            text = inspect_file(Path(arguments["manifest_path"]))
        elif name == "sciproof_audit":
            text = json.dumps(audit_manifest(arguments["manifest_path"]), indent=2)
        elif name == "sciproof_doctor":
            text = json.dumps(doctor_manifest(arguments["manifest_path"]), indent=2)
        elif name == "sciproof_diff":
            diff = diff_manifests(arguments["old_manifest_path"], arguments["new_manifest_path"])
            text = json.dumps(diff.to_dict(), indent=2)
        elif name == "sciproof_list":
            directory = arguments.get("directory", ".")
            recursive = bool(arguments.get("recursive", False))
            check = bool(arguments.get("check", False))
            merkle = bool(arguments.get("merkle", False))
            entries = list_manifests(directory, recursive=recursive, check=check)
            payload: dict[str, Any] = {
                "count": len(entries),
                "result": worst_verdict(entries),
                "manifests": [e.to_dict() for e in entries],
            }
            if merkle:
                payload["merkle_root"] = ledger_merkle_root(entries)
            text = json.dumps(payload, indent=2)
        elif name == "sciproof_check_paper":
            res = check_paper(
                arguments["paper_path"],
                arguments["manifest_path"],
                rtol=float(arguments.get("rtol", 1e-3)),
                atol=float(arguments.get("atol", 1e-6)),
            )
            text = res.to_json()
        else:
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
            }
        return {"isError": False, "content": [{"type": "text", "text": text}]}
    except (SciProofError, KeyError, TypeError, ValueError, OSError) as exc:
        return {"isError": True, "content": [{"type": "text", "text": f"error: {exc}"}]}


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 MCP message and return a response dict (or None)."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    # Notifications have no id and require no reply
    if msg_id is None and method in ("notifications/initialized", "notifications/cancelled"):
        return None

    if method == "initialize":
        result: Any = {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "sciproof", "version": __version__},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        tool_name = params.get("name", "")
        tool_args = params.get("arguments") or {}
        result = _call_tool(tool_name, tool_args)
    else:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve_stdio(stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
    """Run the SciProof MCP JSON-RPC 2.0 server loop over stdio until EOF."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout

    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write(json.dumps(err) + "\n")
            out_stream.flush()
            continue

        if not isinstance(message, dict):
            continue
        response = handle_message(message)
        if response is not None:
            out_stream.write(json.dumps(response) + "\n")
            out_stream.flush()
    return 0
