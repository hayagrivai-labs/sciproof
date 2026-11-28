"""Paper-to-Proof linter: verify that numbers printed in a paper match verified manifest outputs.

Scans LaTeX (``.tex``), Markdown (``.md``), or Typst (``.typ``) manuscripts for SciProof
annotations and checks every cited value against the cryptographically verified outputs of a
SciProof manifest. Nothing is executed.

Supported annotation forms (any line of the paper)::

    % sciproof: out/metrics.json $.accuracy = 0.934
    <!-- sciproof: out/metrics.json $.accuracy = 93.4% -->
    // sciproof: out/metrics.json $.loss = 0.025
    \\sciproof{out/metrics.json}{$.accuracy}{0.934}
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sciproof.errors import SciProofError, UsageError
from sciproof.manifest import load_manifest
from sciproof.numeric import NumericFormatError, load_numeric
from sciproof.paths import resolve_inside
from sciproof.verify import Status, verify

# Matches: sciproof: <output> <location> = <value> (inside %, //, #, or <!-- --> comments)
_COMMENT_RE = re.compile(
    r"sciproof\s*:\s*(?P<output>\S+)\s+(?P<location>\S+)\s*=\s*(?P<value>[^\s,;)<>]+)"
)
# Matches: \sciproof{<output>}{<location>}{<value>}
_LATEX_CMD_RE = re.compile(
    r"\\sciproof\{(?P<output>[^}]+)\}\{(?P<location>[^}]+)\}\{(?P<value>[^}]+)\}"
)


@dataclass
class PaperCheckItem:
    line: int
    output: str
    location: str
    printed: str
    verified: Any
    status: Status
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "line": self.line,
            "output": self.output,
            "location": self.location,
            "printed": self.printed,
            "verified": self.verified,
            "status": self.status.value,
            "detail": self.detail,
        }


@dataclass
class PaperCheckReport:
    paper_file: str
    manifest_file: str
    status: Status
    reason: str
    items: list[PaperCheckItem] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "paper": self.paper_file,
            "manifest": self.manifest_file,
            "status": self.status.value,
            "reason": self.reason,
            "checked": len(self.items),
            "items": [item.to_dict() for item in self.items],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2) + "\n"

    def to_text(self) -> str:
        lines = [
            f"SciProof Paper Check: {self.paper_file} vs {self.manifest_file}",
            f"  Verdict: {self.status.value}",
            f"  Reason:  {self.reason}",
        ]
        if self.items:
            lines.append("")
            lines.append("Checked citations:")
            for item in self.items:
                lines.append(
                    f"  [{item.status.value}] line {item.line}: "
                    f"{item.output} {item.location} (printed {item.printed}) — {item.detail}"
                )
        return "\n".join(lines)

    def to_markdown(self) -> str:
        lines = [
            f"## SciProof Paper Check: `{self.paper_file}`",
            "",
            f"**Verdict:** `{self.status.value}` — {self.reason}",
            "",
        ]
        if self.items:
            lines += [
                "| Line | Output | Location | Printed | Verified | Status | Detail |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
            for item in self.items:
                ver = "-" if item.verified is None else f"`{item.verified}`"
                lines.append(
                    f"| {item.line} | `{item.output}` | `{item.location}` | `{item.printed}` "
                    f"| {ver} | **{item.status.value}** | {item.detail} |"
                )
        return "\n".join(lines) + "\n"


def _parse_number(raw: str) -> tuple[float | None, bool]:
    """Return ``(float_value, is_percent)`` or ``(None, False)`` if not numeric."""
    cleaned = raw.strip().rstrip(".")
    is_pct = False
    if cleaned.endswith("\\%"):
        cleaned = cleaned[:-2].strip()
        is_pct = True
    elif cleaned.endswith("%"):
        cleaned = cleaned[:-1].strip()
        is_pct = True
    try:
        val = float(cleaned)
    except ValueError:
        return None, False
    if math.isnan(val) or math.isinf(val):
        return None, False
    return val, is_pct


def check_paper(
    paper_path: Path | str,
    manifest_path: Path | str,
    *,
    rtol: float = 1e-3,
    atol: float = 1e-6,
) -> PaperCheckReport:
    """Verify every SciProof citation in ``paper_path`` against ``manifest_path``."""
    paper = Path(paper_path).resolve()
    manifest_p = Path(manifest_path).resolve()

    if not paper.is_file():
        raise UsageError(f"paper file not found: {paper}")

    ver = verify(manifest_p)
    if ver.status is not Status.PASS:
        return PaperCheckReport(
            paper_file=paper.name,
            manifest_file=manifest_p.name,
            status=Status.FAIL,
            reason=f"manifest integrity check did not pass ({ver.status.value}: {ver.reason})",
        )

    manifest = load_manifest(manifest_p)
    base = manifest_p.parent
    declared_outputs = {o["path"]: o for o in manifest.get("outputs", []) if o.get("present", True)}

    text = paper.read_text(encoding="utf-8")
    matches: list[tuple[int, str, str, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for regex in (_LATEX_CMD_RE, _COMMENT_RE):
            for m in regex.finditer(line):
                matches.append(
                    (
                        lineno,
                        m.group("output").strip(),
                        m.group("location").strip(),
                        m.group("value"),
                    )
                )

    if not matches:
        return PaperCheckReport(
            paper_file=paper.name,
            manifest_file=manifest_p.name,
            status=Status.INCONCLUSIVE,
            reason=(
                "no SciProof citations found (add '% sciproof: <output> <location> = <value>' "
                "or '\\sciproof{<output>}{<location>}{<value>}')"
            ),
        )

    cache: dict[str, dict[str, object]] = {}
    items: list[PaperCheckItem] = []

    for lineno, out_rel, loc, printed in matches:
        if out_rel not in declared_outputs:
            items.append(
                PaperCheckItem(
                    line=lineno,
                    output=out_rel,
                    location=loc,
                    printed=printed,
                    verified=None,
                    status=Status.FAIL,
                    detail="output is not declared or present in manifest",
                )
            )
            continue

        if out_rel not in cache:
            try:
                cache[out_rel] = dict(load_numeric(resolve_inside(base, out_rel)))
            except (NumericFormatError, SciProofError) as exc:
                items.append(
                    PaperCheckItem(
                        line=lineno,
                        output=out_rel,
                        location=loc,
                        printed=printed,
                        verified=None,
                        status=Status.FAIL,
                        detail=f"cannot read output: {exc}",
                    )
                )
                continue

        leaves = cache[out_rel]
        if loc not in leaves:
            items.append(
                PaperCheckItem(
                    line=lineno,
                    output=out_rel,
                    location=loc,
                    printed=printed,
                    verified=None,
                    status=Status.FAIL,
                    detail=f"location {loc!r} not found in {out_rel}",
                )
            )
            continue

        actual = leaves[loc]
        num_printed, is_pct = _parse_number(printed)

        if (
            isinstance(actual, (int, float))
            and not isinstance(actual, bool)
            and num_printed is not None
        ):
            expected_num = float(actual) * 100.0 if is_pct else float(actual)
            diff = abs(num_printed - expected_num)
            bound = max(rtol * max(abs(num_printed), abs(expected_num)), atol)
            if diff <= bound:
                items.append(
                    PaperCheckItem(
                        line=lineno,
                        output=out_rel,
                        location=loc,
                        printed=printed,
                        verified=actual,
                        status=Status.PASS,
                        detail=(
                            f"matches verified value {actual!r} (diff={diff:.3g} <= {bound:.3g})"
                        ),
                    )
                )
            else:
                items.append(
                    PaperCheckItem(
                        line=lineno,
                        output=out_rel,
                        location=loc,
                        printed=printed,
                        verified=actual,
                        status=Status.FAIL,
                        detail=(
                            f"mismatch: printed {printed} != verified {expected_num:.6g} "
                            f"(diff={diff:.3g} > {bound:.3g})"
                        ),
                    )
                )
        else:
            if str(actual) == printed.strip():
                items.append(
                    PaperCheckItem(
                        line=lineno,
                        output=out_rel,
                        location=loc,
                        printed=printed,
                        verified=actual,
                        status=Status.PASS,
                        detail=f"exact match ({actual!r})",
                    )
                )
            else:
                items.append(
                    PaperCheckItem(
                        line=lineno,
                        output=out_rel,
                        location=loc,
                        printed=printed,
                        verified=actual,
                        status=Status.FAIL,
                        detail=f"mismatch: printed {printed!r} != verified {actual!r}",
                    )
                )

    failed = sum(1 for i in items if i.status is Status.FAIL)
    if failed:
        return PaperCheckReport(
            paper_file=paper.name,
            manifest_file=manifest_p.name,
            status=Status.FAIL,
            reason=f"{failed} of {len(items)} paper citation(s) do not match verified outputs",
            items=items,
        )
    return PaperCheckReport(
        paper_file=paper.name,
        manifest_file=manifest_p.name,
        status=Status.PASS,
        reason=f"all {len(items)} paper citation(s) match verified manifest outputs",
        items=items,
    )
