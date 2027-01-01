"""Regression tests for OSError handling in the MCP server."""

from __future__ import annotations

import io
import json

import pytest

from sciproof import mcp_server


@pytest.mark.parametrize(
    "exc",
    [
        OSError("unreadable manifest"),
        PermissionError("permission denied"),
    ],
)
def test_call_tool_catches_oserror(monkeypatch: pytest.MonkeyPatch, exc: OSError) -> None:
    def fail(_path):
        raise exc

    monkeypatch.setattr(mcp_server, "verify", fail)
    result = mcp_server._call_tool("sciproof_verify", {"manifest_path": "unreadable.sciproof.json"})
    assert result["isError"] is True
    assert result["content"][0]["type"] == "text"
    assert "error:" in result["content"][0]["text"]
    assert str(exc) in result["content"][0]["text"]


def test_serve_stdio_survives_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_path):
        raise PermissionError("permission denied")

    monkeypatch.setattr(mcp_server, "verify", fail)
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "sciproof_verify",
            "arguments": {"manifest_path": "secret.sciproof.json"},
        },
    }
    stdout = io.StringIO()
    exit_code = mcp_server.serve_stdio(stdin=io.StringIO(json.dumps(request) + "\n"), stdout=stdout)
    assert exit_code == 0
    response = json.loads(stdout.getvalue())
    assert response["id"] == 1
    assert response["result"]["isError"] is True
    assert "permission denied" in response["result"]["content"][0]["text"]
