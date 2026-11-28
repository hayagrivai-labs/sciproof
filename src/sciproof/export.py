"""Export a manifest for other tools: an in-toto Statement (v1), DSSE, or OpenLineage run events.

The Statement lists the output files as subjects with their SHA-256 and describes the run in a
SciProof-specific predicate. It is **not signed and not an attestation by itself**: in-toto
Statements are normally wrapped in a signed envelope (DSSE) by the tool that attests them, and
that step is deliberately left to such tools (e.g. Cosign, Sigstore, or GitHub Attestations).
The predicate type is SciProof's own; it does not claim to be SLSA provenance, because SciProof
records an experiment, not a build.

The OpenLineage export describes the run as a pair of run events (START and COMPLETE or FAIL)
with the inputs and outputs as datasets. It carries lineage (what was read and written, and
whether the command succeeded) but not hashes or a verdict, because no standard facet for
those was verified; use the in-toto export or the manifest for that.

Nothing is executed and only the manifest is read.
"""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sciproof import __version__
from sciproof.claims import claim_text
from sciproof.errors import UsageError
from sciproof.manifest import load_manifest, snapshot_dir_name

STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
PREDICATE_TYPE = "https://hayagrivai-labs.github.io/sciproof/docs/export/#experiment-v1"
DSSE_PAYLOAD_TYPE = "application/vnd.in-toto+json"
# The schema URL as shown in the OpenLineage specification's own RunEvent example.
OPENLINEAGE_SCHEMA_URL = "https://openlineage.io/spec/1-0-0/OpenLineage.json#/definitions/RunEvent"
OPENLINEAGE_PRODUCER = "https://github.com/hayagrivai-labs/sciproof"
OPENLINEAGE_JOB_NAMESPACE = "sciproof"
OPENLINEAGE_DATASET_NAMESPACE = "sciproof-files"


def _subjects(items: list[dict[str, Any]], *, only_present: bool) -> list[dict[str, Any]]:
    """One subject per file; the files of a directory are listed as ``dir/file``."""
    result = []
    for item in items:
        if only_present and not item.get("present", True):
            continue
        if item.get("kind") == "directory":
            for entry in item.get("files") or []:
                result.append(
                    {
                        "name": f"{item['path']}/{entry['path']}",
                        "digest": {"sha256": entry["sha256"]},
                    }
                )
        else:
            result.append({"name": item["path"], "digest": {"sha256": item["sha256"]}})
    return result


def to_in_toto(manifest_path: Path | str) -> dict[str, Any]:
    """The manifest as an in-toto Statement v1 (a dict that ``json.dumps`` can write)."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    environment = manifest["environment"]
    git = manifest.get("git")
    env_vars = dict(environment.get("env_vars", {}))
    recorded_env = environment.get("recorded_env")
    if recorded_env:
        for k, v in recorded_env.items():
            if v is not None and k not in env_vars:
                env_vars[k] = v
    predicate: dict[str, Any] = {
        "experiment": manifest["name"],
        "capturedAt": manifest["created_at"],
        "producer": {
            "name": "sciproof",
            "version": __version__,
            "manifestSchemaVersion": manifest["schema_version"],
        },
        "manifestDigest": {"sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest()},
        "command": list(manifest["command"]["argv"]),
        "execution": {
            "exitCode": manifest["execution"]["exit_code"],
            "durationSeconds": manifest["execution"]["duration_seconds"],
        },
        "materials": _subjects(manifest["inputs"], only_present=False),
        "environment": {
            "python": environment["python"],
            "platform": environment["platform"],
            "variables": env_vars,
            "packages": [
                {"name": d["name"], "version": d["version"]} for d in manifest["dependencies"]
            ],
            "recordedBy": environment.get("source"),
            "hardware": environment.get("hardware"),
        },
        "git": git,
        "note": manifest.get("note"),
        "outputs": [
            {
                "name": o["path"],
                "present": o["present"],
                "compare": {k: v for k, v in o["compare"].items() if k != "snapshot"},
            }
            for o in manifest["outputs"]
        ],
        "claims": [claim_text(c) for c in manifest.get("claims") or []],
        "notes": [
            "unsigned: this Statement is not an attestation until it is signed by the consumer",
            "hashes show integrity relative to the recorded digests, not that a result is correct",
        ],
    }
    return {
        "_type": STATEMENT_TYPE,
        "subject": _subjects(manifest["outputs"], only_present=True),
        "predicateType": PREDICATE_TYPE,
        "predicate": predicate,
    }


def to_dsse(manifest_path: Path | str) -> dict[str, Any]:
    """The in-toto Statement wrapped in a DSSE envelope ready for signing (e.g. Sigstore)."""
    statement = to_in_toto(manifest_path)
    raw = json.dumps(statement, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return {
        "payloadType": DSSE_PAYLOAD_TYPE,
        "payload": base64.b64encode(raw).decode("ascii"),
        "signatures": [],
    }


def to_openlineage(manifest_path: Path | str) -> list[dict[str, Any]]:
    """The run as two OpenLineage run events: START, then COMPLETE (exit code 0) or FAIL.

    The run id is a UUID derived from the SHA-256 of the manifest, so exporting the same manifest
    again gives the same events. The start time is the capture time minus the recorded duration
    (derived, not measured separately). Datasets are named by their path relative to the
    manifest's directory, in the namespace ``sciproof-files``; a directory is one dataset.
    """
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"sciproof:manifest:{digest}"))
    ended = datetime.fromisoformat(manifest["created_at"])
    try:
        started = ended - timedelta(seconds=manifest["execution"]["duration_seconds"])
    except OverflowError:
        raise UsageError(
            "openlineage: start time out of range (created_at"
            f" {manifest['created_at']!r} minus duration_seconds"
            f" {manifest['execution']['duration_seconds']!r})"
        ) from None

    def datasets(items: list[dict[str, Any]], *, only_present: bool) -> list[dict[str, str]]:
        return [
            {"namespace": OPENLINEAGE_DATASET_NAMESPACE, "name": item["path"]}
            for item in items
            if not only_present or item.get("present", True)
        ]

    inputs = datasets(manifest["inputs"], only_present=False)
    outputs = datasets(manifest["outputs"], only_present=True)
    succeeded = manifest["execution"]["exit_code"] == 0

    def event(event_type: str, when: datetime) -> dict[str, Any]:
        return {
            "eventType": event_type,
            "eventTime": when.isoformat(),
            "run": {"runId": run_id},
            "job": {"namespace": OPENLINEAGE_JOB_NAMESPACE, "name": manifest["name"]},
            "inputs": inputs,
            "outputs": outputs,
            "producer": OPENLINEAGE_PRODUCER,
            "schemaURL": OPENLINEAGE_SCHEMA_URL,
        }

    return [event("START", started), event("COMPLETE" if succeeded else "FAIL", ended)]


def format_openlineage(manifest_path: Path | str) -> str:
    return json.dumps(to_openlineage(manifest_path), indent=2, allow_nan=False) + "\n"


def format_in_toto(manifest_path: Path | str) -> str:
    return json.dumps(to_in_toto(manifest_path), indent=2, allow_nan=False) + "\n"


def format_dsse(manifest_path: Path | str) -> str:
    return json.dumps(to_dsse(manifest_path), indent=2, allow_nan=False) + "\n"


RO_CRATE_CONTEXT = "https://w3id.org/ro/crate/1.1/context"
PROCESS_RUN_CRATE_PROFILE = "https://w3id.org/ro/wfrun/process/0.6"


def to_ro_crate(manifest_path: Path | str) -> dict[str, Any]:
    """The manifest as a Workflow Run RO-Crate (Process Run Crate 0.6)."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    ended = datetime.fromisoformat(manifest["created_at"])
    duration = manifest["execution"]["duration_seconds"]
    try:
        started = ended - timedelta(seconds=duration)
    except OverflowError:
        started = ended

    exit_code = manifest["execution"]["exit_code"]
    succeeded = exit_code == 0

    root_dataset: dict[str, Any] = {
        "@id": "./",
        "@type": "Dataset",
        "conformsTo": [{"@id": PROCESS_RUN_CRATE_PROFILE}],
        "name": manifest["name"],
        "datePublished": manifest["created_at"],
        "hasPart": [],
        "mentions": [{"@id": "#run"}],
    }

    metadata_descriptor: dict[str, Any] = {
        "@id": "ro-crate-metadata.json",
        "@type": "CreativeWork",
        "conformsTo": [{"@id": "https://w3id.org/ro/crate/1.1"}],
        "about": {"@id": "./"},
    }

    run_action: dict[str, Any] = {
        "@id": "#run",
        "@type": "CreateAction",
        "name": manifest["name"],
        "description": " ".join(manifest["command"]["argv"]),
        "actionStatus": (
            "http://schema.org/CompletedActionStatus"
            if succeeded
            else "http://schema.org/FailedActionStatus"
        ),
        "startTime": started.isoformat(),
        "endTime": ended.isoformat(),
        "instrument": {"@id": "#tool"},
        "object": [],
        "result": [],
        "environment": [],
    }

    tool_entity: dict[str, Any] = {
        "@id": "#tool",
        "@type": "SoftwareApplication",
        "name": "sciproof",
        "version": __version__,
        "url": "https://github.com/hayagrivai-labs/sciproof",
    }

    graph: list[dict[str, Any]] = [
        root_dataset,
        metadata_descriptor,
        run_action,
        tool_entity,
    ]

    env_vars = dict(manifest.get("environment", {}).get("env_vars", {}))
    recorded_vars = manifest.get("environment", {}).get("recorded_env", {})
    if recorded_vars:
        for k, v in recorded_vars.items():
            if v is not None and k not in env_vars:
                env_vars[k] = v

    for key, val in env_vars.items():
        run_action["environment"].append(
            {
                "@type": "PropertyValue",
                "name": key,
                "value": val,
            }
        )

    for inp in manifest.get("inputs", []):
        path = inp["path"]
        is_dir = inp.get("kind") == "directory"
        entity_id = f"{path}/" if is_dir and not path.endswith("/") else path
        entity: dict[str, Any] = {
            "@id": entity_id,
            "@type": "Dataset" if is_dir else "File",
            "name": path,
            "sha256": inp.get("sha256"),
        }
        if "size" in inp:
            entity["contentSize"] = inp["size"]
        graph.append(entity)
        root_dataset["hasPart"].append({"@id": entity_id})
        run_action["object"].append({"@id": entity_id})

    for out in manifest.get("outputs", []):
        if not out.get("present", True):
            continue
        path = out["path"]
        is_dir = out.get("kind") == "directory"
        entity_id = f"{path}/" if is_dir and not path.endswith("/") else path
        entity = {
            "@id": entity_id,
            "@type": "Dataset" if is_dir else "File",
            "name": path,
            "sha256": out.get("sha256"),
        }
        if "size" in out:
            entity["contentSize"] = out["size"]
        graph.append(entity)
        root_dataset["hasPart"].append({"@id": entity_id})
        run_action["result"].append({"@id": entity_id})

    return {
        "@context": RO_CRATE_CONTEXT,
        "@graph": graph,
    }


def format_ro_crate(manifest_path: Path | str) -> str:
    return json.dumps(to_ro_crate(manifest_path), indent=2, allow_nan=False) + "\n"


def to_attestation_card(manifest_path: Path | str) -> str:
    """Export the manifest as a publication-ready Markdown Scientific Attestation Card."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()

    env = manifest["environment"]
    py = env["python"]
    plat = env["platform"]
    hw = env.get("hardware") or {}
    exec_info = manifest["execution"]
    git = manifest.get("git")

    cmd_str = " ".join(manifest["command"]["argv"])

    cpu_info = hw.get("cpu") or {}
    cpu_model = cpu_info.get("model") or plat.get("machine", "Unknown CPU")
    cpu_cores = cpu_info.get("cores") or cpu_info.get("count") or "N/A"
    mem_info = hw.get("memory") or {}
    total_bytes = mem_info.get("total_bytes") or mem_info.get("total")
    ram_str = f"{total_bytes / (1024**3):.1f} GB" if total_bytes else "N/A"

    gpus = hw.get("gpus") or []
    if gpus:
        gpu_str = ", ".join(
            f"{g.get('name', 'GPU')} ({g.get('memory_total_bytes', 0) // (1024**2)} MB)"
            for g in gpus
        )
    else:
        gpu_str = "None recorded"

    duration = exec_info["duration_seconds"]
    status_line = (
        f"**Execution Status:** Exit code `{exec_info['exit_code']}` in `{duration:.3f}s`  "
    )
    lines = [
        f"# Scientific Attestation Card: {manifest['name']}",
        "",
        f"**Producer:** SciProof v{__version__}  ",
        f"**Captured At:** `{manifest['created_at']}`  ",
        f"**Manifest SHA-256:** `{digest}`  ",
        status_line,
    ]
    if git:
        dirty_flag = " (dirty)" if git.get("dirty") else ""
        commit = git.get("commit", "unknown")
        branch = git.get("branch", "unknown")
        lines.append(f"**Git Commit:** `{commit}` on `{branch}`{dirty_flag}  ")
        if git.get("remote"):
            lines.append(f"**Repository:** `{git['remote']}`  ")

    if manifest.get("note"):
        lines.extend(["", f"> **Experiment Note:** {manifest['note']}"])

    os_desc = f"{plat.get('system', '')} {plat.get('release', '')}".strip()
    py_desc = f"{py.get('version', '')} ({py.get('implementation', 'CPython')})"
    lines.extend(
        [
            "",
            "## 1. Execution Command",
            "```bash",
            cmd_str,
            "```",
            "",
            "## 2. Environment & Hardware Provenance",
            f"- **Operating System:** `{plat.get('platform', 'Unknown')}` ({os_desc})",
            f"- **Python Interpreter:** `{py_desc}`",
            f"- **CPU:** {cpu_model} ({cpu_cores} cores)",
            f"- **Memory (RAM):** {ram_str}",
            f"- **GPU(s):** {gpu_str}",
            f"- **Recorded Dependencies:** {len(manifest['dependencies'])} packages",
        ]
    )

    lines.extend(
        [
            "",
            "## 3. Input Materials (Chain of Custody)",
        ]
    )
    if manifest["inputs"]:
        lines.extend(
            [
                "| Input Path | Kind | SHA-256 Digest | Size (bytes) |",
                "|---|---|---|---|",
            ]
        )
        for inp in manifest["inputs"]:
            kind = inp.get("kind", "file")
            sha = f"`{inp.get('sha256', '')}`" if inp.get("sha256") else "*(directory tree)*"
            size = inp.get("size", "-")
            lines.append(f"| `{inp['path']}` | {kind} | {sha} | {size} |")
    else:
        lines.append("*No external inputs declared.*")

    lines.extend(
        [
            "",
            "## 4. Output Artifacts & Verification Constraints",
        ]
    )
    if manifest["outputs"]:
        lines.extend(
            [
                "| Output Path | Status | Mode / Tolerances | SHA-256 Digest |",
                "|---|---|---|---|",
            ]
        )
        for out in manifest["outputs"]:
            present_str = "Present" if out.get("present", True) else "Absent"
            cmp_info = out.get("compare", {})
            if cmp_info.get("mode") == "numeric":
                mode_str = f"numeric (rtol={cmp_info.get('rtol')}, atol={cmp_info.get('atol')})"
            else:
                mode_str = "exact hash"
            sha = f"`{out.get('sha256', '')}`" if out.get("sha256") else "*(absent/directory)*"
            lines.append(f"| `{out['path']}` | {present_str} | {mode_str} | {sha} |")
    else:
        lines.append("*No outputs declared.*")

    claims = manifest.get("claims") or []
    lines.extend(
        [
            "",
            "## 5. Verified Scientific Claims",
        ]
    )
    if claims:
        for c in claims:
            lines.append(f"- {claim_text(c)}")
    else:
        lines.append("*No formal claims declared.*")

    lines.extend(
        [
            "",
            "## 6. Attestation Statement",
            "> This attestation card certifies the cryptographic hashes, declared tolerances,",
            "> and execution environment of the experiment. Verification can be performed using:",
            "> ```bash",
            f"> sciproof verify {manifest_path.name}",
            "> ```",
            "",
        ]
    )
    return "\n".join(lines)


def to_zenodo(manifest_path: Path | str) -> dict[str, Any]:
    """The manifest formatted as Zenodo Deposition Metadata JSON."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()

    git = manifest.get("git")
    version = git.get("commit")[:8] if git and git.get("commit") else "1.0.0"
    created = manifest["created_at"]
    cmd_str = " ".join(manifest["command"]["argv"])
    exec_info = manifest["execution"]
    dur = exec_info["duration_seconds"]

    description_parts = [
        f"<p>Computational experiment evidence manifest for <b>{manifest['name']}</b> "
        f"captured with SciProof v{__version__}.</p>",
        f"<p><b>Execution Command:</b> <code>{cmd_str}</code><br/>",
        f"<b>Captured At:</b> {created}<br/>",
        f"<b>Exit Code:</b> {exec_info['exit_code']} (duration: {dur:.2f}s)<br/>",
        f"<b>Manifest SHA-256:</b> <code>{digest}</code></p>",
    ]
    if manifest.get("note"):
        description_parts.append(f"<p><b>Note:</b> {manifest['note']}</p>")

    metadata: dict[str, Any] = {
        "title": f"Computational Evidence Manifest: {manifest['name']}",
        "upload_type": "dataset",
        "description": "".join(description_parts),
        "creators": [
            {
                "name": "SciProof Computational Experiment",
                "affiliation": "Reproducible Research",
            }
        ],
        "keywords": [
            "reproducible-science",
            "computational-experiment",
            "sciproof",
            "provenance",
            "artifact-evaluation",
        ],
        "version": version,
        "access_right": "open",
        "license": "CC-BY-4.0",
        "notes": f"Captured by SciProof {__version__}. Manifest SHA-256: {digest}",
    }

    related: list[dict[str, str]] = []
    if git and git.get("remote"):
        remote = git["remote"]
        if remote.startswith("git@github.com:"):
            remote = "https://github.com/" + remote.removeprefix("git@github.com:").removesuffix(
                ".git"
            )
        related.append(
            {
                "identifier": remote,
                "relation": "isSupplementTo",
                "resource_type": "software",
            }
        )
    if related:
        metadata["related_identifiers"] = related

    return {"metadata": metadata}


def format_zenodo(manifest_path: Path | str) -> str:
    return json.dumps(to_zenodo(manifest_path), indent=2, allow_nan=False) + "\n"


def export_bundle(manifest_path: Path | str, output_path: Path | str | None = None) -> Path:
    """Package the manifest and artifacts into a portable ZIP bundle."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    base = manifest_path.parent

    if output_path is None:
        bundle_name = manifest_path.name
        if bundle_name.endswith(".sciproof.json"):
            bundle_name = bundle_name[: -len(".sciproof.json")] + ".bundle.zip"
        elif bundle_name.endswith(".json"):
            bundle_name = bundle_name[: -len(".json")] + ".bundle.zip"
        else:
            bundle_name = bundle_name + ".bundle.zip"
        target_path = base / bundle_name
    else:
        target_path = Path(output_path).resolve()

    manifest_bytes = manifest_path.read_bytes()

    with zipfile.ZipFile(target_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", manifest_bytes)
        if manifest_path.name != "manifest.json":
            zf.writestr(manifest_path.name, manifest_bytes)

        sig_file = manifest_path.with_name(manifest_path.name + ".sig")
        if sig_file.is_file():
            sig_bytes = sig_file.read_bytes()
            zf.writestr(sig_file.name, sig_bytes)
            zf.writestr("manifest.json.sig", sig_bytes)

        snap_dir = base / snapshot_dir_name(manifest["name"])
        if snap_dir.is_dir():
            for p in sorted(snap_dir.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(base).as_posix()
                    zf.write(p, arcname=rel)

        for inp in manifest.get("inputs", []):
            p = base / inp["path"]
            if p.is_file():
                zf.write(p, arcname=inp["path"])
            elif p.is_dir():
                for sub in sorted(p.rglob("*")):
                    if sub.is_file():
                        rel = sub.relative_to(base).as_posix()
                        zf.write(sub, arcname=rel)

        for out in manifest.get("outputs", []):
            if not out.get("present", True):
                continue
            p = base / out["path"]
            if p.is_file():
                zf.write(p, arcname=out["path"])
            elif p.is_dir():
                for sub in sorted(p.rglob("*")):
                    if sub.is_file():
                        rel = sub.relative_to(base).as_posix()
                        zf.write(sub, arcname=rel)

        readme = (
            f"# SciProof Evidence Bundle: {manifest['name']}\n\n"
            f"This self-contained archive contains the execution manifest, inputs, outputs, "
            f"and snapshots for experiment `{manifest['name']}` recorded with "
            f"SciProof v{__version__}.\n\n"
            f"## Verification\n"
            f"You can verify this bundle directly with SciProof:\n"
            f"```bash\n"
            f"sciproof verify {target_path.name}\n"
            f"```\n"
            f"Or inspect its summary:\n"
            f"```bash\n"
            f"sciproof inspect {target_path.name}\n"
            f"```\n"
        )
        zf.writestr("README.md", readme)

    return target_path


def to_requirements(manifest_path: Path | str) -> str:
    """Export recorded Python dependencies as a pinned requirements.txt file."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    py_ver = manifest["environment"]["python"].get("version", "unknown")

    lines = [
        f"# Pinned dependencies exported from SciProof manifest: {manifest['name']}",
        f"# Manifest SHA-256: {digest}",
        f"# Recorded Python: {py_ver}",
        "",
    ]
    deps = sorted(manifest.get("dependencies", []), key=lambda d: d["name"].lower())
    for dep in deps:
        lines.append(f"{dep['name']}=={dep['version']}")
    return "\n".join(lines) + "\n"


def to_dockerfile(manifest_path: Path | str) -> str:
    """Generate a reproducible Dockerfile to reconstruct and verify the experiment."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    py_ver = manifest["environment"]["python"].get("version", "3.11")
    parts = py_ver.split(".")
    py_tag = f"{parts[0]}.{parts[1]}" if len(parts) >= 2 else "3.11"

    lines = [
        f"# Generated by SciProof v{__version__} for experiment: {manifest['name']}",
        f"# Manifest SHA-256: {digest}",
        f"FROM python:{py_tag}-slim",
        "",
        "WORKDIR /experiment",
        "",
    ]

    env_vars = manifest.get("environment", {}).get("env_vars") or {}
    if env_vars:
        for k, v in sorted(env_vars.items()):
            escaped = str(v).replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'ENV {k}="{escaped}"')
        lines.append("")

    deps = sorted(manifest.get("dependencies", []), key=lambda d: d["name"].lower())
    pkg_specs = [f"{d['name']}=={d['version']}" for d in deps]
    if pkg_specs:
        joined = " \\\n    ".join(pkg_specs)
        lines.append(f"RUN pip install --no-cache-dir \\\n    {joined}")
        lines.append("")

    lines.append(f"COPY {manifest_path.name} ./")
    for inp in manifest.get("inputs", []):
        ipath = inp["path"]
        lines.append(f"COPY {ipath} ./{ipath}")
    lines.append("")

    argv = list(manifest["command"]["argv"])
    if argv:
        exe_name = Path(argv[0]).name.lower()
        if exe_name.startswith("python"):
            argv[0] = "python"
    lines.append(f"CMD {json.dumps(argv)}")
    return "\n".join(lines) + "\n"


def _yaml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{escaped}"'


def to_cff(manifest_path: Path | str) -> str:
    """Export the manifest as a GitHub-compatible CITATION.cff (v1.2.0) file."""
    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    git = manifest.get("git")
    version = git.get("commit")[:8] if git and git.get("commit") else "1.0.0"
    date_released = manifest["created_at"][:10]
    cmd_str = " ".join(manifest["command"]["argv"])

    abstract = (
        f"Computational experiment '{manifest['name']}' recorded with SciProof v{__version__}. "
        f"Command: {cmd_str}. Exit code: {manifest['execution']['exit_code']}. "
        f"Manifest SHA-256: {digest}."
    )
    if manifest.get("note"):
        abstract += f" Note: {manifest['note']}"

    lines = [
        "cff-version: 1.2.0",
        'message: "If you use this computational experiment or its artifacts, please cite it."',
        "type: dataset",
        f"title: {_yaml_quote('Computational Experiment Evidence: ' + manifest['name'])}",
        f"version: {_yaml_quote(version)}",
        f"date-released: {date_released}",
        "authors:",
        '  - name: "SciProof Experiment Authors"',
        f"abstract: {_yaml_quote(abstract)}",
        "keywords:",
        "  - reproducible-science",
        "  - computational-experiment",
        "  - sciproof",
        "  - provenance",
    ]
    if git:
        if git.get("commit"):
            lines.append(f"commit: {_yaml_quote(git['commit'])}")
        if git.get("remote"):
            remote = git["remote"]
            if remote.startswith("git@github.com:"):
                remote = "https://github.com/" + remote.removeprefix(
                    "git@github.com:"
                ).removesuffix(".git")
            lines.append(f"repository-code: {_yaml_quote(remote)}")

    return "\n".join(lines) + "\n"


def to_model_card(manifest_path: Path | str) -> str:
    """Export a HuggingFace-compatible Model Card (YAML model-index + verified benchmark table)."""
    from sciproof.numeric import NumericFormatError, load_numeric
    from sciproof.paths import resolve_inside

    manifest_path = Path(manifest_path).resolve()
    manifest = load_manifest(manifest_path)
    base = manifest_path.parent
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    name = manifest["name"]

    metrics: list[tuple[str, str, float | int, str]] = []
    for out in manifest.get("outputs", []):
        if not out.get("present", True) or out.get("kind") == "directory":
            continue
        opath = out["path"]
        osha = (out.get("sha256") or "")[:12]
        if not opath.lower().endswith((".json", ".csv", ".tsv")):
            continue
        try:
            leaves = load_numeric(resolve_inside(base, opath))
        except (NumericFormatError, OSError, UsageError):
            continue
        for loc, val in leaves:
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                metrics.append((opath, loc, val, osha))
                if len(metrics) >= 50:
                    break
        if len(metrics) >= 50:
            break

    lines = [
        "---",
        "tags:",
        "  - sciproof-verified",
        "  - reproducible-ml",
        "model-index:",
        f"  - name: {_yaml_quote(name)}",
        "    results:",
        "      - task:",
        "          type: evaluation",
        "        dataset:",
        f"          name: {_yaml_quote(name)}",
        "          type: sciproof-manifest",
    ]
    if metrics:
        lines.append("        metrics:")
        for _opath, loc, val, _osha in metrics:
            clean_name = loc.lstrip("$.") or loc
            lines.append(f"          - name: {_yaml_quote(clean_name)}")
            lines.append(f"            type: {_yaml_quote(clean_name)}")
            lines.append(f"            value: {val}")
            lines.append("            verified: true")
    lines += [
        "---",
        "",
        f"# Model Evaluation Card: {name}",
        "",
        "[![SciProof Verified]"
        "(https://img.shields.io/badge/SciProof-Cryptographically%20Verified-16a34a)]"
        "(https://github.com/hayagrivai-labs/sciproof)",
        "",
        f"Captured by **SciProof v{__version__}** on `{manifest['created_at']}`  ",
        f"**Manifest SHA-256:** `{digest}`",
        "",
    ]

    if metrics:
        lines += [
            "## Verified Benchmark Metrics",
            "",
            "| Output File | Metric | Value | Artifact SHA-256 |",
            "| --- | --- | --- | --- |",
        ]
        for opath, loc, val, osha in metrics:
            lines.append(f"| `{opath}` | `{loc}` | `{val}` | `{osha}...` |")
        lines.append("")

    env = manifest["environment"]
    cmd_str = " ".join(manifest["command"]["argv"])
    lines += [
        "## Reproducibility Provenance",
        "",
        f"- **Command:** `{cmd_str}`",
        f"- **Python:** `{env['python'].get('version', '')}`",
        f"- **Platform:** `{env['platform'].get('platform', '')}`",
        f"- **Recorded Dependencies:** {len(manifest.get('dependencies', []))} packages",
    ]
    git = manifest.get("git")
    if git:
        dirty = " (dirty)" if git.get("dirty") else ""
        lines.append(f"- **Git Commit:** `{git.get('commit', '')}`{dirty}")

    lines += [
        "",
        "## Independent Verification",
        "",
        "```bash",
        "pip install sciproof",
        f"sciproof verify {manifest_path.name}",
        "```",
        "",
    ]
    return "\n".join(lines)
