"""Multi-step scientific pipeline DAG validation and execution.

In computational science, an experiment is often a multi-stage workflow:
    Data Prep -> Model Training -> Evaluation -> Plotting

A SciProof pipeline ties manifests together into a verifiable Directed Acyclic Graph (DAG),
checking that outputs of predecessor steps connect immutably to inputs of successor steps
(chain-of-custody), and verifying the end-to-end integrity of the research pipeline.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sciproof.errors import SciProofError, UsageError
from sciproof.manifest import load_manifest
from sciproof.paths import resolve_inside
from sciproof.verify import Status, verify


@dataclass
class StepResult:
    name: str
    manifest_path: Path
    status: Status
    reason: str
    violations: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    handoffs: list[tuple[str, str, str, bool]] = field(default_factory=list)


@dataclass
class PipelineReport:
    name: str
    steps: list[StepResult] = field(default_factory=list)

    @property
    def status(self) -> Status:
        if any(s.status is Status.FAIL for s in self.steps):
            return Status.FAIL
        if any(s.status is Status.INCONCLUSIVE for s in self.steps):
            return Status.INCONCLUSIVE
        return Status.PASS

    def to_text(self) -> str:
        lines = [
            f"SciProof Pipeline: {self.name}",
            f"Overall Verdict: {self.status.value}",
            "",
            "Steps:",
        ]
        for step in self.steps:
            lines.append(f"  [{step.status.value}] {step.name} ({step.manifest_path.name})")
            lines.append(f"      reason: {step.reason}")
            for v in step.violations:
                lines.append(f"      chain-of-custody break: {v}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "pipeline": self.name,
            "status": self.status.value,
            "steps": [
                {
                    "name": s.name,
                    "manifest": s.manifest_path.name,
                    "status": s.status.value,
                    "reason": s.reason,
                    "depends_on": list(s.depends_on),
                    "violations": list(s.violations),
                }
                for s in self.steps
            ],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2) + "\n"

    def to_markdown(self) -> str:
        lines = [
            f"## SciProof Pipeline: {self.name}",
            "",
            f"**Overall Verdict:** `{self.status.value}`",
            "",
            "| Step | Manifest | Depends On | Verdict | Notes |",
            "| --- | --- | --- | --- | --- |",
        ]
        for s in self.steps:
            deps = ", ".join(f"`{d}`" for d in s.depends_on) if s.depends_on else "-"
            notes = "; ".join(s.violations) if s.violations else s.reason
            mname = s.manifest_path.name
            lines.append(f"| `{s.name}` | `{mname}` | {deps} | **{s.status.value}** | {notes} |")
        return "\n".join(lines) + "\n"


def load_pipeline(path: Path | str) -> dict[str, Any]:
    """Parse a TOML pipeline configuration."""
    path = Path(path).resolve()
    if not path.is_file():
        raise UsageError(f"pipeline file not found: {path}")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SciProofError(f"cannot read pipeline {path.name}: {exc}") from exc

    if "pipeline" not in data or "name" not in data["pipeline"]:
        raise UsageError(f"{path.name}: missing [pipeline] table with 'name'")
    if "steps" not in data or not isinstance(data["steps"], list) or not data["steps"]:
        raise UsageError(f"{path.name}: [[steps]] list cannot be empty")
    return data


def verify_pipeline(path: Path | str) -> PipelineReport:
    """Verify all steps in a pipeline DAG and verify cross-step chain-of-custody."""
    pipe_path = Path(path).resolve()
    data = load_pipeline(pipe_path)
    base = pipe_path.parent
    name = data["pipeline"]["name"]
    report = PipelineReport(name=name)

    step_outputs: dict[str, dict[str, str]] = {}  # step_name -> {relative_path: sha256}
    step_defs = {s["name"]: s for s in data["steps"] if "name" in s}

    for step in data["steps"]:
        s_name = step.get("name")
        m_file = step.get("manifest")
        if not s_name or not m_file:
            raise UsageError(f"each step must have 'name' and 'manifest' (got {step!r})")

        m_path = resolve_inside(base, m_file)
        manifest = load_manifest(m_path)

        violations: list[str] = []
        handoffs: list[tuple[str, str, str, bool]] = []
        depends_on = list(step.get("depends_on", []))
        for dep_name in depends_on:
            if dep_name not in step_defs:
                raise UsageError(f"step {s_name!r} depends on unknown step {dep_name!r}")
            # Must precede the has-not-run check: the current step is not yet in
            # step_outputs, so a self-dependency would otherwise get the wrong message.
            if dep_name == s_name:
                raise UsageError(f"step {s_name!r} cannot depend on itself")
            # step_outputs only holds steps already processed in this loop, so a
            # missing key means a forward reference (or the back-edge of a cycle).
            if dep_name not in step_outputs:
                raise UsageError(
                    f"step {s_name!r} depends on {dep_name!r}, which has not run yet. "
                    "Steps must be ordered topologically or declare prerequisites "
                    "that appear before them."
                )
            dep_out = step_outputs[dep_name]
            # Check inputs of this step that were produced by dep_name
            for inp in manifest.get("inputs", []):
                ipath = inp["path"]
                if ipath in dep_out:
                    matched = inp.get("sha256") == dep_out[ipath]
                    short_sha = (inp.get("sha256") or "")[:8]
                    handoffs.append((dep_name, ipath, short_sha, matched))
                    if not matched:
                        violations.append(
                            f"input {ipath!r} sha256 {inp.get('sha256')[:12]} does not match "
                            f"output from prerequisite step {dep_name!r} ({dep_out[ipath][:12]})"
                        )

        rep = verify(m_path)
        step_status = rep.status
        if violations:
            step_status = Status.FAIL

        # Record this step's outputs for downstream steps
        step_outputs[s_name] = {
            o["path"]: o.get("sha256", "")
            for o in manifest.get("outputs", [])
            if o.get("present", True) and o.get("sha256")
        }

        reason = (
            rep.reason
            if not violations
            else "chain-of-custody broken by modified intermediate files"
            + (f"; {rep.reason}" if rep.reason else "")
        )
        report.steps.append(
            StepResult(
                name=s_name,
                manifest_path=m_path,
                status=step_status,
                reason=reason,
                violations=violations,
                depends_on=depends_on,
                handoffs=handoffs,
            )
        )

    return report


def _node_id(name: str, index: int) -> str:
    safe = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return f"step_{index}_{safe}"


def pipeline_to_mermaid(path: Path | str) -> str:
    """Render a pipeline DAG and its chain-of-custody verification as a Mermaid flowchart."""
    report = verify_pipeline(path)
    ids = {step.name: _node_id(step.name, i) for i, step in enumerate(report.steps)}
    lines = [
        "flowchart LR",
        f"    %% SciProof Pipeline: {report.name} ({report.status.value})",
        "    classDef pass fill:#d4edda,stroke:#28a745,color:#155724",
        "    classDef fail fill:#f8d7da,stroke:#dc3545,color:#721c24",
        "    classDef inconclusive fill:#fff3cd,stroke:#ffc107,color:#856404",
    ]
    for step in report.steps:
        nid = ids[step.name]
        label = f"{step.name} [{step.status.value}]"
        cls = step.status.value.lower()
        lines.append(f'    {nid}["{label}"]:::{cls}')

    for step in report.steps:
        dst = ids[step.name]
        linked_deps: set[str] = set()
        for src_name, art_path, short_sha, matched in step.handoffs:
            src = ids[src_name]
            linked_deps.add(src_name)
            tag = f"{art_path} ({short_sha})" if matched else f"{art_path} MISMATCH"
            arrow = "-->" if matched else "-.->"
            lines.append(f'    {src} {arrow}|"{tag}"| {dst}')
        for dep_name in step.depends_on:
            if dep_name not in linked_deps:
                src = ids[dep_name]
                lines.append(f"    {src} --> {dst}")

    return "\n".join(lines) + "\n"


def pipeline_to_dot(path: Path | str) -> str:
    """Render a pipeline DAG and its chain-of-custody verification as Graphviz DOT."""
    report = verify_pipeline(path)
    ids = {step.name: _node_id(step.name, i) for i, step in enumerate(report.steps)}
    colors = {
        Status.PASS: ("#d4edda", "#28a745"),
        Status.FAIL: ("#f8d7da", "#dc3545"),
        Status.INCONCLUSIVE: ("#fff3cd", "#ffc107"),
    }
    lines = [
        "digraph sciproof_pipeline {",
        "    rankdir=LR;",
        '    node [shape=box, style="rounded,filled", fontname="Helvetica"];',
        '    edge [fontname="Helvetica", fontsize=10];',
    ]
    for step in report.steps:
        nid = ids[step.name]
        fill, border = colors[step.status]
        label = f"{step.name}\\n[{step.status.value}]"
        lines.append(f'    {nid} [label="{label}", fillcolor="{fill}", color="{border}"];')

    for step in report.steps:
        dst = ids[step.name]
        linked_deps: set[str] = set()
        for src_name, art_path, short_sha, matched in step.handoffs:
            src = ids[src_name]
            linked_deps.add(src_name)
            if matched:
                lines.append(f'    {src} -> {dst} [label="{art_path} ({short_sha})"];')
            else:
                lines.append(
                    f'    {src} -> {dst} [label="{art_path} MISMATCH", color="#dc3545", '
                    f"style=dashed];"
                )
        for dep_name in step.depends_on:
            if dep_name not in linked_deps:
                src = ids[dep_name]
                lines.append(f"    {src} -> {dst};")

    lines.append("}")
    return "\n".join(lines) + "\n"
