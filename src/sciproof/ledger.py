"""List the manifests in a directory, and optionally check all of them at once.

There is no database and no index: a manifest is a file, so the "ledger" is the directory. The
listing reads each manifest (validated like any other) and, with ``check``, runs the integrity
verification of ``verify`` (never a rerun) on it. Nothing is executed.
"""

from __future__ import annotations

import html
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sciproof.errors import SciProofError, UsageError
from sciproof.hashing import sha256_file
from sciproof.manifest import MANIFEST_SUFFIX, load_manifest
from sciproof.markdown import escape
from sciproof.merkle import compute_merkle_root
from sciproof.signing import signature_path
from sciproof.textutil import safe_text
from sciproof.verify import verify

MAX_MANIFESTS = 1000
LIST_SCHEMA = "sciproof.list"
LIST_SCHEMA_VERSION = "1.0"
_SKIPPED_DIRECTORIES = {"node_modules", "__pycache__"}


@dataclass
class Entry:
    file: str  # path relative to the listed directory, '/'-separated
    name: str | None = None
    created_at: str | None = None
    exit_code: int | None = None
    commit: str | None = None
    dirty: bool | None = None
    inputs: int = 0
    outputs: int = 0
    claims: int = 0
    note: str | None = None
    signed: bool = False
    verdict: str | None = None  # PASS, FAIL or INCONCLUSIVE, only with check=True
    error: str | None = None  # why the manifest could not be read
    manifest_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _find(directory: Path, recursive: bool) -> list[Path]:
    found: list[Path] = []
    if not recursive:
        candidates = sorted(directory.glob(f"*{MANIFEST_SUFFIX}"))
        return [p for p in candidates if p.is_file() and not p.is_symlink()][: MAX_MANIFESTS + 1]
    for current, subdirectories, files in os.walk(directory, followlinks=False):
        subdirectories[:] = sorted(
            d for d in subdirectories if not d.startswith(".") and d not in _SKIPPED_DIRECTORIES
        )
        for file in sorted(files):
            path = Path(current) / file
            if file.endswith(MANIFEST_SUFFIX) and not path.is_symlink():
                found.append(path)
                if len(found) > MAX_MANIFESTS:
                    return found
    return found


def list_manifests(
    directory: Path | str, *, recursive: bool = False, check: bool = False
) -> list[Entry]:
    """Describe every ``*.sciproof.json`` below ``directory``, newest capture first."""
    directory = Path(directory).resolve()
    if not directory.is_dir():
        raise UsageError(f"not a directory: {directory}")
    paths = _find(directory, recursive)
    if len(paths) > MAX_MANIFESTS:
        raise UsageError(f"more than {MAX_MANIFESTS} manifests; list a smaller directory")
    entries: list[Entry] = []
    for path in paths:
        entry = Entry(path.relative_to(directory).as_posix())
        try:
            manifest = load_manifest(path)
        except SciProofError as exc:
            entry.error = safe_text(str(exc), 300)
            entries.append(entry)
            continue
        git = manifest.get("git")
        entry.name = manifest["name"]
        entry.created_at = manifest["created_at"]
        entry.exit_code = manifest["execution"]["exit_code"]
        entry.commit = git["commit"][:12] if git else None
        entry.dirty = git["dirty"] if git else None
        entry.inputs = len(manifest["inputs"])
        entry.outputs = len(manifest["outputs"])
        entry.claims = len(manifest.get("claims") or [])
        entry.note = manifest.get("note")
        entry.signed = signature_path(path).is_file()
        entry.manifest_sha256, _ = sha256_file(path)
        if check:
            try:
                entry.verdict = verify(path).status.value
            except SciProofError as exc:  # pragma: no cover - load_manifest succeeded above
                entry.error = safe_text(str(exc), 300)
        entries.append(entry)
    entries.sort(key=lambda e: (e.created_at or "", e.file), reverse=True)  # invalid ones last
    return entries


def ledger_merkle_root(entries: list[Entry]) -> str:
    """Compute a deterministic SHA-256 Merkle root over all valid entries in the ledger."""
    items = [(e.file, e.manifest_sha256) for e in entries if e.manifest_sha256 and not e.error]
    return compute_merkle_root(items)


def worst_verdict(entries: list[Entry]) -> str | None:
    """``FAIL`` if any manifest failed or is invalid, else ``INCONCLUSIVE``, else ``PASS``."""
    if any(e.error or e.verdict == "FAIL" for e in entries):
        return "FAIL"
    if any(e.verdict == "INCONCLUSIVE" for e in entries):
        return "INCONCLUSIVE"
    if any(e.verdict is not None for e in entries):
        return "PASS"
    return None


def summary(entries: list[Entry], checked: bool) -> str:
    text = f"{len(entries)} manifest(s)"
    if checked:
        counts = {
            v: sum(1 for e in entries if e.verdict == v) for v in ("PASS", "FAIL", "INCONCLUSIVE")
        }
        invalid = sum(1 for e in entries if e.error)
        text += ": " + ", ".join(f"{n} {v}" for v, n in counts.items() if n)
        if invalid:
            text += f", {invalid} invalid"
    return text


def format_text(entries: list[Entry], checked: bool, *, merkle: bool = False) -> str:
    if not entries:
        if merkle:
            return f"no manifests found\nmerkle root: {ledger_merkle_root(entries)}"
        return "no manifests found"
    lines = []
    for e in entries:
        if e.error:
            lines.append(f"  {safe_text(e.file)}  INVALID: {e.error}")
            continue
        state = ""
        if e.commit:
            state = f"  git {e.commit}{'+dirty' if e.dirty else ''}"
        verdict = f"  {e.verdict}" if e.verdict else ""
        lines.append(
            f"  {safe_text(e.file)}  captured {safe_text(e.created_at or '')}  exit {e.exit_code}"
            f"  in {e.inputs}  out {e.outputs}  claims {e.claims}"
            f"{'  signed' if e.signed else ''}{state}{verdict}"
            f"{('  note: ' + safe_text(e.note, 40)) if e.note else ''}"
        )
    footer = [*lines, "", f"summary: {summary(entries, checked)}"]
    if merkle:
        footer.append(f"merkle root: {ledger_merkle_root(entries)}")
    return "\n".join(footer)


def format_json(entries: list[Entry], checked: bool, *, merkle: bool = False) -> str:
    payload: dict[str, Any] = {
        "schema": LIST_SCHEMA,
        "schema_version": LIST_SCHEMA_VERSION,
        "checked": checked,
        "summary": summary(entries, checked),
        "result": worst_verdict(entries),
        "manifests": [e.to_dict() for e in entries],
    }
    if merkle:
        payload["merkle_root"] = ledger_merkle_root(entries)
    return json.dumps(payload, indent=2, allow_nan=False)


def format_markdown(entries: list[Entry], checked: bool, *, merkle: bool = False) -> str:
    lines = ["## SciProof manifests", "", f"> {escape(summary(entries, checked))}", ""]
    if merkle:
        lines += [f"**Ledger Merkle Root (SHA-256):** `{ledger_merkle_root(entries)}`", ""]
    if entries:
        lines += [
            "| File | Name | Captured | Exit | Git | Signed | Result | Note |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for e in entries:
            if e.error:
                lines.append(f"| {escape(e.file)} | | | | | | INVALID: {escape(e.error)} | |")
                continue
            git = f"{e.commit}{' (dirty)' if e.dirty else ''}" if e.commit else "-"
            note = escape(e.note) if e.note else "-"
            signed = "yes" if e.signed else "no"
            verdict = escape(e.verdict or "-")
            lines.append(
                f"| {escape(e.file)} | {escape(e.name)} | {escape(e.created_at)} | {e.exit_code} "
                f"| {escape(git)} | {signed} | {verdict} | {note} |"
            )
    lines.append("")
    return "\n".join(lines)


def format_html(entries: list[Entry], checked: bool, *, merkle: bool = False) -> str:
    """Render a self-contained, zero-dependency interactive HTML Experiment Ledger Dashboard."""
    total = len(entries)
    passed = sum(1 for e in entries if e.verdict == "PASS")
    failed = sum(1 for e in entries if e.verdict == "FAIL" or e.error)
    signed_count = sum(1 for e in entries if e.signed)
    claims_total = sum(e.claims for e in entries)
    merkle_root = ledger_merkle_root(entries)

    rows_html: list[str] = []
    for e in entries:
        if e.error:
            rows_html.append(
                '<tr data-status="FAIL" data-signed="no">'
                f"<td><code>{html.escape(e.file)}</code></td>"
                "<td>-</td><td>-</td><td>-</td><td>-</td><td>no</td>"
                f'<td><span class="badge fail">INVALID</span> '
                f"<small>{html.escape(e.error)}</small></td>"
                "<td>-</td></tr>"
            )
            continue
        verdict = e.verdict or "UNCHECKED"
        v_cls = verdict.lower()
        git_str = f"{e.commit}{'+dirty' if e.dirty else ''}" if e.commit else "-"
        signed_str = "yes" if e.signed else "no"
        note_str = html.escape(e.note) if e.note else "-"
        rows_html.append(
            f'<tr data-status="{html.escape(verdict)}" data-signed="{signed_str}">'
            f"<td><code>{html.escape(e.file)}</code></td>"
            f"<td><strong>{html.escape(e.name or '')}</strong></td>"
            f"<td><small>{html.escape(e.created_at or '')}</small></td>"
            f"<td>{e.exit_code}</td>"
            f"<td><code>{html.escape(git_str)}</code></td>"
            f'<td><span class="badge {"pass" if e.signed else "neutral"}">{signed_str}</span></td>'
            f'<td><span class="badge {v_cls}">{html.escape(verdict)}</span></td>'
            f"<td>{note_str}</td></tr>"
        )

    merkle_banner = (
        f'<div class="merkle"><strong>Ledger Merkle Root (SHA-256):</strong> '
        f"<code>{html.escape(merkle_root)}</code></div>"
        if merkle
        else ""
    )
    empty_row = (
        '<tr><td colspan="8" style="text-align:center;color:#64748b">No manifests found</td></tr>'
    )
    tbody = "\n".join(rows_html) if rows_html else empty_row
    pass_val = passed if checked else "-"
    fail_val = failed if checked else "-"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SciProof Experiment Ledger Dashboard</title>
<style>
  :root {{ --bg:#0f172a; --card:#1e293b; --text:#e2e8f0; --muted:#94a3b8; --border:#334155; }}
  @media (prefers-color-scheme: light) {{
    :root {{ --bg:#f8fafc; --card:#ffffff; --text:#0f172a; --muted:#475569; --border:#e2e8f0; }}
  }}
  body {{
    font-family:system-ui,-apple-system,sans-serif; background:var(--bg);
    color:var(--text); margin:0; padding:2rem;
  }}
  .wrap {{ max-width:1200px; margin:0 auto; }}
  h1 {{ margin:0 0 .25rem; font-size:1.75rem; }}
  .sub {{ color:var(--muted); margin:0 0 1.5rem; }}
  .kpis {{
    display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr));
    gap:1rem; margin-bottom:1.25rem;
  }}
  .kpi {{
    background:var(--card); border:1px solid var(--border);
    border-radius:10px; padding:1rem;
  }}
  .kpi .val {{ font-size:1.6rem; font-weight:700; }}
  .kpi .lbl {{
    font-size:.82rem; color:var(--muted); text-transform:uppercase; letter-spacing:.04em;
  }}
  .merkle {{
    background:var(--card); border:1px solid var(--border); border-radius:8px;
    padding:.75rem 1rem; margin-bottom:1.25rem; font-size:.88rem; overflow-x:auto;
  }}
  .controls {{
    display:flex; flex-wrap:wrap; gap:.5rem; margin-bottom:1rem; align-items:center;
  }}
  input[type=search] {{
    padding:.5rem .75rem; border-radius:8px; border:1px solid var(--border);
    background:var(--card); color:var(--text); min-width:240px;
  }}
  button.flt {{
    padding:.45rem .8rem; border-radius:8px; border:1px solid var(--border);
    background:var(--card); color:var(--text); cursor:pointer; font-size:.85rem;
  }}
  button.flt.active {{ background:#2563eb; color:#fff; border-color:#2563eb; }}
  .tbl-wrap {{
    background:var(--card); border:1px solid var(--border);
    border-radius:10px; overflow-x:auto;
  }}
  table {{ width:100%; border-collapse:collapse; font-size:.9rem; }}
  th, td {{ padding:.7rem .9rem; border-bottom:1px solid var(--border); text-align:left; }}
  th {{ font-size:.78rem; text-transform:uppercase; color:var(--muted); }}
  code {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.84em; }}
  .badge {{
    display:inline-block; padding:.15rem .5rem; border-radius:999px;
    font-size:.75rem; font-weight:600;
  }}
  .badge.pass {{ background:#16a34a22; color:#22c55e; border:1px solid #16a34a55; }}
  .badge.fail {{ background:#dc262622; color:#ef4444; border:1px solid #dc262655; }}
  .badge.inconclusive {{ background:#d9770622; color:#f59e0b; border:1px solid #d9770655; }}
  .badge.neutral, .badge.unchecked {{
    background:#64748b22; color:var(--muted); border:1px solid #64748b44;
  }}
</style>
</head>
<body>
<div class="wrap">
  <h1>SciProof Experiment Ledger</h1>
  <p class="sub">{html.escape(summary(entries, checked))}</p>
  <div class="kpis">
    <div class="kpi"><div class="val">{total}</div><div class="lbl">Manifests</div></div>
    <div class="kpi"><div class="val">{pass_val}</div><div class="lbl">Verified PASS</div></div>
    <div class="kpi"><div class="val">{fail_val}</div><div class="lbl">Failed / Invalid</div></div>
    <div class="kpi"><div class="val">{signed_count}</div><div class="lbl">Signed</div></div>
    <div class="kpi"><div class="val">{claims_total}</div><div class="lbl">Claims</div></div>
  </div>
  {merkle_banner}
  <div class="controls">
    <input id="q" type="search" placeholder="Filter by name, file, git commit, note...">
    <button class="flt active" data-filter="ALL">All</button>
    <button class="flt" data-filter="PASS">PASS</button>
    <button class="flt" data-filter="FAIL">FAIL</button>
    <button class="flt" data-filter="SIGNED">Signed</button>
  </div>
  <div class="tbl-wrap">
    <table>
      <thead><tr>
        <th>File</th><th>Name</th><th>Captured</th><th>Exit</th>
        <th>Git</th><th>Signed</th><th>Verdict</th><th>Note</th>
      </tr></thead>
      <tbody id="rows">
{tbody}
      </tbody>
    </table>
  </div>
</div>
<script>
(() => {{
  const q = document.getElementById('q');
  const rows = Array.from(document.querySelectorAll('#rows tr'));
  const btns = Array.from(document.querySelectorAll('button.flt'));
  let mode = 'ALL';
  function apply() {{
    const term = q.value.trim().toLowerCase();
    for (const r of rows) {{
      const txt = r.textContent.toLowerCase();
      const st = r.dataset.status || '';
      const sg = r.dataset.signed || '';
      const okMode = mode === 'ALL' || (mode === 'SIGNED' ? sg === 'yes' : st === mode);
      r.style.display = (okMode && (!term || txt.includes(term))) ? '' : 'none';
    }}
  }}
  q.addEventListener('input', apply);
  btns.forEach(b => b.addEventListener('click', () => {{
    btns.forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    mode = b.dataset.filter;
    apply();
  }}));
}})();
</script>
</body>
</html>
"""
