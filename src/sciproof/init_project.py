"""Zero-config project onboarding wizard: ``sciproof init``.

Detects the repository layout (Git, Python, Jupyter notebooks, LaTeX papers) and scaffolds a
valid verification policy (``sciproof.policy.toml``) plus a GitHub Actions verification workflow
(``.github/workflows/sciproof.yml``) without overwriting existing files unless ``--force`` is set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sciproof.errors import UsageError

DEFAULT_POLICY = """\
# SciProof verification policy (validate with: sciproof check-policy sciproof.policy.toml)
version = 1

[manifest]
require_exit_code = 0
require_git = true
forbid_dirty_git = true

[outputs]
max_rtol = 1e-3
"""

DEFAULT_WORKFLOW = """\
name: SciProof Verification

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read
  pull-requests: write

jobs:
  verify-experiments:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - name: Verify SciProof manifests
        uses: hayagrivai-labs/sciproof@main
        with:
          audit: "true"
          comment-pr: "true"
"""


@dataclass
class InitResult:
    root: Path
    detected: dict[str, bool]
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    dry_run: bool = False

    def to_text(self) -> str:
        tags = [k for k, v in self.detected.items() if v]
        detected_str = ", ".join(tags) if tags else "generic project"
        action_word = "Would create" if self.dry_run else "Created"
        lines = [
            f"SciProof Init: {self.root}",
            f"  Detected: {detected_str}",
            "",
        ]
        for rel in self.created:
            lines.append(f"  + {action_word} {rel}")
        for rel in self.skipped:
            lines.append(f"  = Skipped {rel} (already exists; pass --force to overwrite)")

        lines += [
            "",
            "Next steps:",
            "  1. Capture your first experiment:",
            "       sciproof record --name baseline -- python train.py",
            "  2. Audit reproducibility readiness:",
            "       sciproof inspect baseline.sciproof.json --audit",
        ]
        if self.detected.get("notebooks"):
            lines.append(
                "  3. In Jupyter notebooks: %load_ext sciproof.jupyter  then  %%sciproof --name exp"
            )
        if self.detected.get("latex"):
            lines.append(
                "  3. Lint paper numbers: sciproof check-paper paper.tex baseline.sciproof.json"
            )
        lines += [
            "",
            "Connect AI agents via MCP (Claude Desktop / Cursor / Antigravity):",
            '  {"mcpServers": {"sciproof": {"command": "sciproof", "args": ["mcp"]}}}',
            "",
            "README badge:",
            "  [![SciProof Verified]"
            "(https://img.shields.io/badge/SciProof-Verified-16a34a)]"
            "(https://github.com/hayagrivai-labs/sciproof)",
        ]
        return "\n".join(lines)


def init_project(
    directory: Path | str = ".",
    *,
    force: bool = False,
    dry_run: bool = False,
) -> InitResult:
    """Scaffold starter SciProof policy and CI workflow in ``directory``."""
    root = Path(directory).resolve()
    if not root.exists():
        raise UsageError(f"directory not found: {root}")
    if not root.is_dir():
        raise UsageError(f"not a directory: {root}")

    detected = {
        "git": (root / ".git").exists(),
        "python": (
            (root / "pyproject.toml").is_file()
            or (root / "requirements.txt").is_file()
            or any(root.glob("*.py"))
        ),
        "notebooks": any(root.glob("*.ipynb")),
        "latex": any(root.glob("*.tex")),
    }

    plan: list[tuple[str, str]] = [
        ("sciproof.policy.toml", DEFAULT_POLICY),
        (".github/workflows/sciproof.yml", DEFAULT_WORKFLOW),
    ]

    result = InitResult(root=root, detected=detected, dry_run=dry_run)
    for rel, content in plan:
        target = root / rel
        if target.exists() and not force:
            result.skipped.append(rel)
            continue
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
        result.created.append(rel)

    return result
