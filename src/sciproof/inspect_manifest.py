"""Readable summary of a manifest. This module never executes anything."""

from __future__ import annotations

import importlib.metadata
import platform
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from sciproof.claims import claim_text
from sciproof.environment import normalize_package_name
from sciproof.errors import ManifestError
from sciproof.manifest import load_manifest
from sciproof.textutil import safe_text

_PREVIEW_LINES = 8


def _kind(item: dict[str, Any]) -> str:
    """Words that tell a directory (and how many files it holds) apart from a file."""
    if item.get("kind") == "directory":
        return f"directory, {len(item.get('files') or [])} files, tree "
    return ""


def _stream_preview(stream: dict[str, Any]) -> list[str]:
    text = stream["text"]
    if not text.strip():
        return ["      (empty)"]
    lines = text.splitlines()
    shown = [f"      | {safe_text(line, 200)}" for line in lines[:_PREVIEW_LINES]]
    if len(lines) > _PREVIEW_LINES or stream["truncated"]:
        shown.append("      | ...")
    return shown


def describe(manifest: dict[str, Any]) -> str:
    env = manifest["environment"]
    execution = manifest["execution"]
    git = manifest.get("git")
    lines = [
        f"SciProof manifest: {safe_text(manifest['name'])}",
        f"  format:      {manifest['schema']} {manifest['schema_version']}",
        f"  captured:    {safe_text(manifest['created_at'])}",
        "",
        "Command (recorded, NOT executed by 'inspect'):",
        "  " + " ".join(safe_text(part, 200) for part in manifest["command"]["argv"]),
        "  working directory: the directory containing the manifest",
        "",
        "Environment:",
        f"  python:      {safe_text(env['python']['version'])} "
        f"({safe_text(env['python'].get('implementation', '?'))})",
        f"  platform:    {safe_text(env['platform'].get('platform', '?'))}",
        f"  recorded by: {safe_text(env.get('source', 'unknown'))}",
        f"  packages:    {len(manifest['dependencies'])} recorded",
    ]
    if env["env_vars"]:
        lines.append(
            "  variables:   "
            + ", ".join(
                f"{safe_text(k)}={safe_text(v, 80)}" for k, v in sorted(env["env_vars"].items())
            )
        )
    lockfiles = env.get("lockfiles") or []
    if lockfiles:
        lines.append(
            "  lockfiles:   "
            + ", ".join(
                f"{safe_text(lf['path'])} ({safe_text(lf['sha256'])[:8]}...)" for lf in lockfiles
            )
        )
    if git:
        state = "UNCOMMITTED CHANGES" if git["dirty"] else "clean"
        lines.append(f"  git:         {safe_text(git['commit'])[:12]} ({state})")
    else:
        lines.append("  git:         not recorded")

    hardware = env.get("hardware")
    if hardware:
        gpus = ", ".join(safe_text(g["name"], 60) for g in hardware["gpus"]) or (
            "none found" if hardware["gpu_probe"] == "nvidia-smi" else "not probed (no nvidia-smi)"
        )
        processor = safe_text(hardware["processor"], 60)
        lines.append(f"  hardware:    {hardware['cpu_count']} CPUs, {processor}; GPUs: {gpus}")
    if manifest.get("note"):
        lines += ["", "Note:"]
        lines += [f"  {safe_text(line, 300)}" for line in manifest["note"].splitlines()[:10]]

    lines += ["", f"Inputs ({len(manifest['inputs'])}):"]
    lines += [
        f"  {safe_text(i['path'])}  {_kind(i)}sha256:{i['sha256'][:16]}...  {i['size']} bytes"
        for i in manifest["inputs"]
    ] or ["  (none)"]

    lines += ["", "Execution:"]
    lines.append(f"  exit code:   {execution['exit_code']}")
    lines.append(f"  duration:    {execution['duration_seconds']} s")
    lines.append(f"  stdout:      {execution['stdout']['size']} bytes")
    lines += _stream_preview(execution["stdout"])
    lines.append(f"  stderr:      {execution['stderr']['size']} bytes")
    lines += _stream_preview(execution["stderr"])

    lines += ["", f"Outputs ({len(manifest['outputs'])}):"]
    for item in manifest["outputs"]:
        compare = item["compare"]
        if compare["mode"] == "numeric":
            how = f"numeric (rtol={compare['rtol']}, atol={compare['atol']})"
        else:
            how = "exact hash"
        if item["present"]:
            lines.append(
                f"  {safe_text(item['path'])}  {_kind(item)}sha256:{item['sha256'][:16]}...  "
                f"{item['size']} bytes  compare: {how}"
            )
        else:
            lines.append(f"  {safe_text(item['path'])}  (absent when captured)  compare: {how}")
    if not manifest["outputs"]:
        lines.append("  (none)")

    claims = manifest.get("claims") or []
    if claims:
        lines += ["", f"Claims ({len(claims)}), checked by verify:"]
        lines += [f"  {safe_text(claim_text(c), 300)}" for c in claims]

    lines += [
        "",
        "Next: 'sciproof verify <manifest>' checks that the files still match this evidence.",
        "      Add --rerun only if you trust the command shown above.",
    ]
    return "\n".join(lines)


def _load_manifest_and_sig(path: Path) -> tuple[dict[str, Any], bool]:
    """Load manifest from a JSON file or bundle ZIP and report whether a .sig file is present."""
    path = Path(path).resolve()
    if zipfile.is_zipfile(path):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with zipfile.ZipFile(path, "r") as zf:
                zf.extractall(tmp)
            candidates = list(tmp.glob("*.sciproof.json"))
            if not candidates and (tmp / "manifest.json").is_file():
                candidates = [tmp / "manifest.json"]
            if not candidates:
                raise ManifestError(f"no manifest found inside bundle: {path}")
            inner = candidates[0]
            has_sig = (
                inner.with_name(inner.name + ".sig").is_file()
                or (tmp / "manifest.json.sig").is_file()
            )
            return load_manifest(inner), has_sig
    has_sig = path.with_name(path.name + ".sig").is_file()
    return load_manifest(path), has_sig


def inspect_file(path: Path) -> str:
    manifest, _ = _load_manifest_and_sig(path)
    return describe(manifest)


def audit_manifest(path: Path | str) -> dict[str, Any]:
    """Compute a transparent, rule-based Reproducibility Readiness Audit (0-100)."""
    manifest_path = Path(path).resolve()
    manifest, has_sig = _load_manifest_and_sig(manifest_path)

    checks: list[dict[str, Any]] = []
    recommendations: list[str] = []

    # 1. Inputs declared (15 pts)
    inputs_ok = bool(manifest.get("inputs"))
    checks.append(
        {
            "id": "inputs_declared",
            "points": 15 if inputs_ok else 0,
            "max_points": 15,
            "passed": inputs_ok,
            "detail": f"{len(manifest.get('inputs', []))} input(s) declared",
        }
    )
    if not inputs_ok:
        recommendations.append("Declare input scripts/datasets with --input (+15 pts)")

    # 2. Outputs declared & present (15 pts)
    outputs = [o for o in manifest.get("outputs", []) if o.get("present", True)]
    outputs_ok = bool(outputs)
    checks.append(
        {
            "id": "outputs_declared",
            "points": 15 if outputs_ok else 0,
            "max_points": 15,
            "passed": outputs_ok,
            "detail": f"{len(outputs)} present output(s) declared",
        }
    )
    if not outputs_ok:
        recommendations.append("Declare output artifacts with --output or --output-numeric (+15)")

    # 3. Clean Git provenance (20 pts: 10 commit + 10 clean tree)
    git = manifest.get("git")
    git_pts = 0
    if git and git.get("commit"):
        git_pts += 10
        if not git.get("dirty"):
            git_pts += 10
    checks.append(
        {
            "id": "clean_git_provenance",
            "points": git_pts,
            "max_points": 20,
            "passed": git_pts == 20,
            "detail": (
                "clean git commit recorded"
                if git_pts == 20
                else ("git commit recorded (dirty tree)" if git_pts == 10 else "no git repository")
            ),
        }
    )
    if git_pts == 0:
        recommendations.append("Run inside a Git repository to record commit provenance (+20 pts)")
    elif git_pts == 10:
        recommendations.append("Commit all local changes before capturing to remove dirty state")

    # 4. Cryptographic signature (15 pts)
    checks.append(
        {
            "id": "cryptographic_signature",
            "points": 15 if has_sig else 0,
            "max_points": 15,
            "passed": has_sig,
            "detail": "detached .sig signature present" if has_sig else "unsigned manifest",
        }
    )
    if not has_sig:
        recommendations.append(
            f"Sign the manifest with 'sciproof sign {manifest_path.name} --key <ssh-key>' (+15)"
        )

    # 5. Environment & dependencies captured (15 pts)
    env = manifest.get("environment", {})
    has_deps = bool(manifest.get("dependencies")) or bool(env.get("lockfiles"))
    has_env_meta = bool(env.get("env_vars")) or bool(env.get("recorded_env"))
    env_pts = (10 if has_deps else 0) + (5 if has_env_meta else 0)
    dep_count = len(manifest.get("dependencies", []))
    env_flag = "yes" if has_env_meta else "no"
    checks.append(
        {
            "id": "environment_captured",
            "points": env_pts,
            "max_points": 15,
            "passed": env_pts == 15,
            "detail": f"{dep_count} deps, env vars={env_flag}",
        }
    )
    if not has_env_meta:
        recommendations.append("Capture key runtime variables with --record-env (+5 pts)")

    # 6. Hardware metadata recorded (10 pts)
    has_hw = bool(env.get("hardware"))
    checks.append(
        {
            "id": "hardware_recorded",
            "points": 10 if has_hw else 0,
            "max_points": 10,
            "passed": has_hw,
            "detail": "CPU/RAM/GPU hardware recorded" if has_hw else "no hardware metadata",
        }
    )
    if not has_hw:
        recommendations.append("Re-capture with --record-hardware for compute provenance (+10 pts)")

    # 7. Scientific claims or numeric tolerances (10 pts)
    has_claims = bool(manifest.get("claims"))
    has_numeric = any(
        o.get("compare", {}).get("mode") == "numeric" for o in manifest.get("outputs", [])
    )
    sci_ok = has_claims or has_numeric
    checks.append(
        {
            "id": "claims_or_tolerances",
            "points": 10 if sci_ok else 0,
            "max_points": 10,
            "passed": sci_ok,
            "detail": (
                f"{len(manifest.get('claims') or [])} claim(s), numeric={has_numeric}"
                if sci_ok
                else "no claims or numeric tolerances"
            ),
        }
    )
    if not sci_ok:
        recommendations.append("Add --claim or --output-numeric tolerances for quantitative checks")

    score = sum(c["points"] for c in checks)
    if score >= 90:
        tier = "Gold (Artifact Evaluation Ready)"
    elif score >= 70:
        tier = "Silver (Strong Provenance)"
    elif score >= 50:
        tier = "Bronze (Basic Integrity)"
    else:
        tier = "Needs Work"

    return {
        "name": manifest["name"],
        "manifest": manifest_path.name,
        "score": score,
        "max_score": 100,
        "tier": tier,
        "checks": checks,
        "recommendations": recommendations,
    }


def format_audit(audit: dict[str, Any]) -> str:
    """Format a Reproducibility Readiness Audit as readable terminal text."""
    lines = [
        f"SciProof Reproducibility Audit: {safe_text(audit['name'])}",
        f"  Score: {audit['score']}/{audit['max_score']}  —  {audit['tier']}",
        "",
        "Criteria:",
    ]
    for c in audit["checks"]:
        mark = "PASS" if c["passed"] else ("PART" if c["points"] > 0 else "MISS")
        lines.append(
            f"  [{mark}] {c['id']:<26} {c['points']:>2}/{c['max_points']:<2}  {c['detail']}"
        )
    if audit["recommendations"]:
        lines += ["", "Actionable Recommendations:"]
        for rec in audit["recommendations"]:
            lines.append(f"  - {rec}")
    return "\n".join(lines)


def _installed_packages() -> dict[str, str]:
    pkgs: dict[str, str] = {}
    for dist in importlib.metadata.distributions():
        name = dist.metadata.get("Name")
        if name and dist.version:
            pkgs[normalize_package_name(name)] = dist.version
    return pkgs


def doctor_manifest(path: Path | str) -> dict[str, Any]:
    """Compare a manifest's recorded environment against the live machine without running code."""
    manifest_path = Path(path).resolve()
    missing_inputs: list[str] = []

    if zipfile.is_zipfile(manifest_path):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with zipfile.ZipFile(manifest_path, "r") as zf:
                zf.extractall(tmp)
            candidates = list(tmp.glob("*.sciproof.json"))
            if not candidates and (tmp / "manifest.json").is_file():
                candidates = [tmp / "manifest.json"]
            if not candidates:
                raise ManifestError(f"no manifest found inside bundle: {manifest_path}")
            manifest = load_manifest(candidates[0])
            for inp in manifest.get("inputs", []):
                if not (tmp / inp["path"]).exists():
                    missing_inputs.append(inp["path"])
    else:
        manifest = load_manifest(manifest_path)
        base = manifest_path.parent
        for inp in manifest.get("inputs", []):
            if not (base / inp["path"]).exists():
                missing_inputs.append(inp["path"])

    env = manifest["environment"]
    rec_py = env["python"].get("version", "")
    cur_py = platform.python_version()
    rec_minor = ".".join(rec_py.split(".")[:2])
    cur_minor = ".".join(cur_py.split(".")[:2])
    if rec_py == cur_py:
        py_status = "exact"
    elif rec_minor == cur_minor:
        py_status = "minor_match"
    else:
        py_status = "drift"

    rec_os = env["platform"].get("system", "")
    cur_os = platform.system()
    rec_arch = env["platform"].get("machine", "")
    cur_arch = platform.machine()
    platform_match = (rec_os == cur_os) and (not rec_arch or rec_arch == cur_arch)

    installed = _installed_packages()
    matched = 0
    mismatched: list[dict[str, str]] = []
    missing_pkgs: list[dict[str, str]] = []

    for dep in manifest.get("dependencies", []):
        norm = normalize_package_name(dep["name"])
        rec_ver = dep["version"]
        cur_ver = installed.get(norm)
        if cur_ver is None:
            missing_pkgs.append({"name": dep["name"], "recorded": rec_ver})
        elif cur_ver != rec_ver:
            mismatched.append({"name": dep["name"], "recorded": rec_ver, "installed": cur_ver})
        else:
            matched += 1

    if missing_inputs or missing_pkgs:
        status = "BLOCKED"
    elif py_status == "drift" or not platform_match or mismatched:
        status = "COMPATIBLE_WITH_DRIFT"
    else:
        status = "READY"

    fix_specs = [f"{p['name']}=={p['recorded']}" for p in (*missing_pkgs, *mismatched)]
    fix_command = f"pip install {' '.join(fix_specs)}" if fix_specs else None

    return {
        "name": manifest["name"],
        "manifest": manifest_path.name,
        "status": status,
        "python": {"recorded": rec_py, "current": cur_py, "status": py_status},
        "platform": {
            "recorded": f"{rec_os} {rec_arch}".strip(),
            "current": f"{cur_os} {cur_arch}".strip(),
            "match": platform_match,
        },
        "packages": {
            "total": len(manifest.get("dependencies", [])),
            "matched": matched,
            "missing": missing_pkgs,
            "mismatched": mismatched,
        },
        "missing_inputs": missing_inputs,
        "fix_command": fix_command,
    }


def format_doctor(report: dict[str, Any]) -> str:
    """Format a live environment compatibility preflight report as terminal text."""
    py = report["python"]
    plat = report["platform"]
    pkgs = report["packages"]
    lines = [
        f"SciProof Environment Doctor: {safe_text(report['name'])}",
        f"  Preflight Status: {report['status']}",
        "",
        "Runtime Comparison (recorded -> current machine):",
        f"  Python:   {py['recorded']} -> {py['current']} ({py['status']})",
        f"  Platform: {plat['recorded']} -> {plat['current']} "
        f"({'match' if plat['match'] else 'drift'})",
        f"  Packages: {pkgs['matched']}/{pkgs['total']} exact match, "
        f"{len(pkgs['mismatched'])} version drift, {len(pkgs['missing'])} missing",
    ]
    if report["missing_inputs"]:
        lines += ["", "Missing Declared Inputs:"]
        for item in report["missing_inputs"]:
            lines.append(f"  - {safe_text(item)}")
    if pkgs["missing"]:
        lines += ["", "Missing Packages:"]
        for p in pkgs["missing"][:15]:
            lines.append(f"  - {p['name']}=={p['recorded']}")
    if pkgs["mismatched"]:
        lines += ["", "Package Version Drift:"]
        for p in pkgs["mismatched"][:15]:
            lines.append(f"  ~ {p['name']}: recorded {p['recorded']} != installed {p['installed']}")
    if report["fix_command"]:
        lines += ["", "Suggested Fix:", f"  {report['fix_command']}"]
    return "\n".join(lines)
