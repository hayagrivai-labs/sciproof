"""Tests for SciProof MCP server, Paper-to-Proof linter, HF model-card, and init wizard."""

from __future__ import annotations

import io
import json
from pathlib import Path

from sciproof import cli
from sciproof.mcp_server import MCP_PROTOCOL_VERSION, handle_message, serve_stdio
from sciproof.policy import load_policy


def test_check_paper_pass_fail_tampered_and_inconclusive(project, capsys):
    project.capture()
    actual_val = json.loads((project.root / "out" / "result.json").read_text())["value"]

    # Passing paper with LaTeX comment, \sciproof command, and Markdown percentage
    paper_ok = project.root / "paper_ok.tex"
    paper_ok.write_text(
        f"% sciproof: out/result.json $.value = {actual_val}\n"
        f"Our model achieved \\sciproof{{out/result.json}}{{$.value}}{{{actual_val}}}.\n"
        f"<!-- sciproof: out/result.json $.value = {actual_val * 100:.4f}% -->\n",
        encoding="utf-8",
    )
    assert cli.main(["check-paper", str(paper_ok), str(project.manifest)]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "Verdict: PASS" in out

    # JSON & Markdown formats
    assert (
        cli.main(["check-paper", str(paper_ok), str(project.manifest), "--format", "json"])
        == cli.EXIT_OK
    )
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "PASS" and data["checked"] == 3

    assert (
        cli.main(["check-paper", str(paper_ok), str(project.manifest), "--format", "markdown"])
        == cli.EXIT_OK
    )
    assert "## SciProof Paper Check:" in capsys.readouterr().out

    # Typo / misprinted number in paper -> FAIL
    paper_typo = project.root / "paper_typo.tex"
    paper_typo.write_text(
        f"% sciproof: out/result.json $.value = {actual_val + 99.0}\n", encoding="utf-8"
    )
    assert cli.main(["check-paper", str(paper_typo), str(project.manifest)]) == cli.EXIT_FAIL
    fail_out = capsys.readouterr().out
    assert "Verdict: FAIL" in fail_out
    assert "mismatch" in fail_out

    # Paper with no annotations -> INCONCLUSIVE
    paper_empty = project.root / "paper_empty.md"
    paper_empty.write_text("# No annotations here\n", encoding="utf-8")
    assert (
        cli.main(["check-paper", str(paper_empty), str(project.manifest)]) == cli.EXIT_INCONCLUSIVE
    )
    assert "Verdict: INCONCLUSIVE" in capsys.readouterr().out

    # Tampered output invalidates paper check even if paper text matches old value
    (project.root / "out" / "exact.txt").write_text("tampered!", encoding="utf-8")
    assert cli.main(["check-paper", str(paper_ok), str(project.manifest)]) == cli.EXIT_FAIL
    assert "manifest integrity check did not pass" in capsys.readouterr().out


def test_mcp_server_protocol_and_all_tools(project):
    project.capture(name="exp1")
    project.capture(name="exp2", note="second run")
    actual_val = json.loads((project.root / "out" / "result.json").read_text())["value"]
    paper = project.root / "paper.md"
    paper.write_text(
        f"<!-- sciproof: out/result.json $.value = {actual_val} -->\n", encoding="utf-8"
    )

    # initialize & ping & notification
    init_resp = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["protocolVersion"] == MCP_PROTOCOL_VERSION
    assert init_resp["result"]["serverInfo"]["name"] == "sciproof"
    assert handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert handle_message({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"] == {}

    # tools/list
    tools_resp = handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert tool_names == {
        "sciproof_verify",
        "sciproof_inspect",
        "sciproof_audit",
        "sciproof_doctor",
        "sciproof_diff",
        "sciproof_list",
        "sciproof_check_paper",
    }

    m1 = str(project.root / "exp1.sciproof.json")
    m2 = str(project.root / "exp2.sciproof.json")

    # Call every tool via stdio transport
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "sciproof_verify", "arguments": {"manifest_path": m1}},
        },
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "sciproof_inspect", "arguments": {"manifest_path": m1}},
        },
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {"name": "sciproof_audit", "arguments": {"manifest_path": m1}},
        },
        {
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {"name": "sciproof_doctor", "arguments": {"manifest_path": m1}},
        },
        {
            "jsonrpc": "2.0",
            "id": 14,
            "method": "tools/call",
            "params": {
                "name": "sciproof_diff",
                "arguments": {"old_manifest_path": m1, "new_manifest_path": m2},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 15,
            "method": "tools/call",
            "params": {
                "name": "sciproof_list",
                "arguments": {"directory": str(project.root), "check": True, "merkle": True},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 16,
            "method": "tools/call",
            "params": {
                "name": "sciproof_check_paper",
                "arguments": {"paper_path": str(paper), "manifest_path": m1},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 17,
            "method": "tools/call",
            "params": {"name": "unknown_tool", "arguments": {}},
        },
        {"jsonrpc": "2.0", "id": 18, "method": "unknown/method"},
    ]
    stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n{bad json\n")
    stdout = io.StringIO()
    assert serve_stdio(stdin, stdout) == 0

    responses = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
    by_id = {r["id"]: r for r in responses if r.get("id") is not None}

    assert json.loads(by_id[10]["result"]["content"][0]["text"])["result"] == "PASS"
    assert "SciProof manifest: exp1" in by_id[11]["result"]["content"][0]["text"]
    assert json.loads(by_id[12]["result"]["content"][0]["text"])["max_score"] == 100
    assert json.loads(by_id[13]["result"]["content"][0]["text"])["status"] == "READY"
    assert json.loads(by_id[14]["result"]["content"][0]["text"])["identical"] is False
    list_res = json.loads(by_id[15]["result"]["content"][0]["text"])
    assert len(list_res["merkle_root"]) == 64
    assert json.loads(by_id[16]["result"]["content"][0]["text"])["status"] == "PASS"
    assert by_id[17]["result"]["isError"] is True
    assert by_id[18]["error"]["code"] == -32601
    assert any(r.get("error", {}).get("code") == -32700 for r in responses)


def test_export_huggingface_model_card(project, capsys):
    project.capture()
    assert cli.main(["export", "exp.sciproof.json", "--format", "model-card"]) == cli.EXIT_OK
    card = capsys.readouterr().out
    assert card.startswith("---\n")
    assert "sciproof-verified" in card
    assert "model-index:" in card
    assert "## Verified Benchmark Metrics" in card
    assert "$.value" in card
    assert "sciproof verify exp.sciproof.json" in card


def test_sciproof_init_wizard(tmp_path: Path, capsys):
    (tmp_path / "train.py").write_text("print('hi')\n", encoding="utf-8")
    (tmp_path / "paper.tex").write_text("\\documentclass{article}\n", encoding="utf-8")
    (tmp_path / "analysis.ipynb").write_text("{}\n", encoding="utf-8")

    # Dry run creates nothing
    assert cli.main(["init", str(tmp_path), "--dry-run"]) == cli.EXIT_OK
    dry_out = capsys.readouterr().out
    assert "Would create sciproof.policy.toml" in dry_out
    assert not (tmp_path / "sciproof.policy.toml").exists()

    # Real init creates valid policy + workflow
    assert cli.main(["init", str(tmp_path)]) == cli.EXIT_OK
    init_out = capsys.readouterr().out
    assert "Created sciproof.policy.toml" in init_out
    assert "Created .github/workflows/sciproof.yml" in init_out
    workflow = (tmp_path / ".github" / "workflows" / "sciproof.yml").read_text(encoding="utf-8")
    assert "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1" in workflow
    assert "actions/checkout@v4" not in workflow
    assert "%%sciproof" in init_out
    assert "sciproof check-paper" in init_out
    assert '"args": ["mcp"]' in init_out

    # Generated policy passes strict SciProof policy validator!
    policy = load_policy(tmp_path / "sciproof.policy.toml")
    assert policy.rules["manifest"]["require_exit_code"] == 0

    # Second run without --force skips existing files
    assert cli.main(["init", str(tmp_path)]) == cli.EXIT_OK
    skip_out = capsys.readouterr().out
    assert "Skipped sciproof.policy.toml" in skip_out

    # With --force overwrites cleanly
    assert cli.main(["init", str(tmp_path), "--force"]) == cli.EXIT_OK
    assert "Created sciproof.policy.toml" in capsys.readouterr().out


def test_browser_verifier_playground_page_exists():
    repo_root = Path(__file__).resolve().parents[1]
    page = (repo_root / "website" / "src" / "pages" / "verify.astro").read_text(encoding="utf-8")
    assert "crypto.subtle.digest('SHA-256'" in page
    assert "Load Sample Experiment" in page
