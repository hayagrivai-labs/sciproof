# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Released versions are also published as
[GitHub Releases](https://github.com/hayagrivai-labs/sciproof/releases).

## [Unreleased]

## [0.8.0] - 2026-11-29

* **Zero-Dependency SciProof MCP Server (`sciproof mcp`):** Built-in Model Context Protocol JSON-RPC 2.0 stdio server exposing 7 strictly read-only verification tools (`sciproof_verify`, `sciproof_inspect`, `sciproof_audit`, `sciproof_doctor`, `sciproof_diff`, `sciproof_list`, `sciproof_check_paper`) so AI coding and research agents (Claude Desktop, Cursor, Antigravity, VS Code Copilot) can verify benchmark numbers instead of hallucinating them.
* **Paper-to-Proof Linter (`sciproof check-paper`):** Scans LaTeX (`.tex`), Markdown (`.md`), and Typst (`.typ`) manuscripts for SciProof annotations (`% sciproof:`, `<!-- sciproof: -->`, `// sciproof:`, `\sciproof{...}{...}{...}`, including percentage scaling) and verifies every printed number against cryptographically verified manifest outputs.
* **Zero-Install Browser Verifier Playground (`/verify/`):** 100% client-side Astro playground using Web Crypto API (`SHA-256`) to drag-and-drop `.sciproof.json` manifests and artifacts, inspect 0–100 Reproducibility Readiness Audit scores, and copy attestation cards with zero uploads.
* **Portable Offline Evidence Bundles (`export --format bundle`):** Packages manifest, inputs, outputs, numeric snapshots, and `.sig` signatures into a deterministic self-contained `.bundle.zip` archive that `sciproof verify` and `sciproof inspect` verify directly without manual extraction.
* **Cryptographic SHA-256 Merkle Tree Ledger (`sciproof list --merkle`):** Domain-separated binary Merkle tree (`sciproof.merkle`) computing deterministic Merkle roots and $O(\log N)$ inclusion proofs over entire experiment directories.
* **Interactive HTML Ledger Dashboard & Diff Report:** Self-contained, zero-dependency offline HTML dashboards for `sciproof list --format html` (with KPI cards, live search, filter pills, and Merkle root) and `sciproof diff --format html`.
* **Reproducibility Readiness Audit & Live Environment Doctor (`inspect --audit`, `inspect --doctor`):** Transparent 0–100 Gold/Silver/Bronze readiness audit with actionable recommendations, plus zero-execution live machine preflight checking Python/OS/installed-package drift with auto-generated `pip install` fix commands.
* **Pipeline DAG Visualizer & CI Formats (`sciproof pipeline graph`):** Render multi-step pipelines with verified artifact handoffs as Mermaid flowcharts (`--format mermaid`) or Graphviz DOT (`--format dot`), plus `--format json` and `--format markdown` for `pipeline verify`.
* **Publication, Archiving & Environment Exporters:** Added `export --format model-card` (HuggingFace YAML `model-index`), `attestation-card` (publication Markdown card), `zenodo` (Zenodo Deposition API JSON), `cff` (`CITATION.cff` v1.2.0), `dockerfile` (reproducible `Dockerfile`), and `requirements` (pinned `requirements.txt`).
* **10-Second Setup Wizard (`sciproof init`) & PR Auto-Comment Bot (`action.yml`):** Auto-detects project stack to scaffold `sciproof.policy.toml` and `.github/workflows/sciproof.yml`, and upgrades `action.yml` with sticky PR comments, audit scores, and Mermaid pipeline DAGs.
* **Jupyter `%%sciproof` Magic Overhaul (#313):** Persists cell code to `<name>.cell.py`, registers it as an input, parses full capture CLI flags, and enables real `verify --rerun` verification.
* **Native Shell Tab Completions (6 Shells):** Added standalone Zsh (`_sciproof`), Fish (`sciproof.fish`), Elvish (`sciproof.elv`, #325), and Nushell (`sciproof.nu`, #324) completions alongside Bash and PowerShell, all continuously tested against the CLI parser.
* **Pipeline Validation Hardening (#276):** Rejects self-dependencies and forward references / cycles in `pipeline.toml` with clear usage errors.

## [0.7.0] - 2026-11-22

* **Native PowerShell Tab Completion:** `examples/completions/sciproof.ps1` registers a zero-dependency argument completer for PowerShell 5.1 and PowerShell 7+ covering all 14 subcommands, options, and fixed `--format` choices (#323, #334).
* **Native Bash Tab Completion:** `examples/completions/sciproof.bash` provides standalone completion via `complete -F` compatible with Bash 3.2+ on macOS and Linux without third-party packages (#322, #335).
* **Interactive HTML Report Enhancements:** Tolerance sliders start from recorded `rtol`/`atol` values with an explicit `atol = 0` stop, and non-comparable mismatches (changed strings, NaNs, infinities) are visually flagged as exceeded with `n/a` labels (#314, #333). Rendered scope notes and unverified assumptions are included (#233, #303).
* **Claims on TSV Outputs:** Extended claims validation to `.tsv` files using `rNcM` row/column syntax (#316, #332).
* **Pipeline Chain-of-Custody Failure Priority:** Chain-of-custody breaks now unconditionally produce a `FAIL` verdict on pipeline steps even when other checks are `INCONCLUSIVE`, preserving diagnostic reasons (#312, #331).
* **Up-Front Rerun Timeout Validation:** `verify --rerun` and `badge --rerun` validate `--timeout` against `MAX_WAIT_SECONDS` up front, raising a usage error before confirmation prompts or touching output files (#315, #330).
* **Evidence Artifact Exclusion in Globs:** Glob pattern expansion in `capture` safely skips existing `.sciproof.json` manifests and snapshot directories (#318).
* **Comprehensive Shipped Features Documentation:** Documented RO-Crate JSON-LD exports, `.npz` multi-array archive comparison, input/output glob patterns, and SARIF 2.1.0 and interactive HTML report formats across all documentation guides (#227, #311).
* **Near-Zero Output Tolerance Derivation:** `record` and `calibrate` derive absolute tolerance `atol` when values fluctuate near zero, preventing inflated relative tolerances (#236, #307).
* **Pytest Plugin Safety Options:** Forward `--sciproof-clean-env`, `--sciproof-pass-env`, `--sciproof-timeout`, and policy options in pytest invocation (#234, #308), and handle corrupt manifests cleanly (#244, #299).
* **GitHub Action Interpreter Preservation:** Preserves custom ambient Python interpreters (virtual environments/conda) on `rerun: true` when `python-version` is empty, and adds `extras` input support for optional dependencies like NumPy (#239, #309).
* **In-Toto Predicate Specification:** Comprehensive specification and structural validation tests for the `#experiment-v1` in-toto predicate format (#240, #310).
* **SARIF 2.1.0 Enhancements:** Resolves artifact locations to repo-relative URIs and links non-file checks to the manifest (#232, #306).
* **Windows Environment Variable Normalization:** Case-folds and deduplicates environment variable keys on Windows in clean environment reruns (#248, #298).
* **Sitecustomize Module Chaining:** Re-execution environment hooks chain cleanly to existing sitecustomize modules without masking them (#238, #305).
* **Calibrate Seed Bounds:** Validates seed bounds and prevents run count overrides in Monte Carlo calibration (#245, #302).
* **Lockfile Visibility:** Displays captured lockfile hashes in environment inspection summaries (#242, #301).
* **Markdown Manifest Listing:** Added note column in `sciproof list --format markdown` (#243, #300).
* **Robust Signature Verification:** Gracefully returns unavailable status when manifest_path is missing, a directory, unreadable, or exceeds `MAX_MANIFEST_BYTES` (#264).

## [0.6.0] - 2026-11-05

* **Typst Scientific Publishing Module:** Native variable export for the modern Typst publishing ecosystem (`sciproof export <manifest> --format typst`), with support for IEEE 754 floats (`calc.nan`, `calc.inf`), booleans, strings, and auto-named variables.
* **Multi-Step Pipeline DAG Engine:** Validate multi-stage scientific pipelines (`sciproof pipeline verify <pipeline.toml>`) with strict cross-stage cryptographic chain-of-custody checks ensuring intermediate outputs match downstream inputs without tampering.
* **In-toto DSSE Envelope Export:** Wrap manifests into standards-compliant in-toto v1 Statement envelopes (`application/vnd.in-toto+json`) ready for keyless signing via Sigstore, Cosign, or GitHub Attestations (`sciproof export <manifest> --format dsse`).
* **Hermetic Container & Sandbox Execution:** Isolate experiment execution inside Docker, Podman, or Singularity/Apptainer (`.sif`) containers (`build_container_command`) with `/workspace` bind-mounts to eliminate cross-platform glibc/CUDA library drift.
* **Remote Content-Addressed Artifacts:** Declare external dataset and checkpoint references with URI resolvers (`uri: hf://...`, `zenodo:...`, `s3://...`) and verified SHA-256 digests in manifest inputs and outputs.
* **Concurrency Floating-Point Drift Profiler:** Detect multi-threaded numerical noise and reduction variance across core counts (`sciproof calibrate --threads 1,2,4,8`) configuring OpenMP, MKL, OpenBLAS, and NumExpr runtime threads.
* **Interactive HTML Report & Tolerance Inspector:** Single-file self-contained HTML verification reports with dynamic tolerance range sliders (`rtol` and `atol`) and visual gauge meters for exploring floating-point differences.
* **Jupyter / IPython `%sciproof` Cell Magic:** Inline experiment tracking and evidence capture within computational notebooks via `%load_ext sciproof.jupyter` and `%%sciproof`.


## [0.5.0] - 2026-10-30

* **RO-Crate 1.3 / Process Run Crate 0.6 Exporter:** Native export to standards-compliant JSON-LD (`sciproof export --format ro-crate`).
* **NumPy `.npz` Multi-Array Archives:** Full element-wise and per-array numerical tolerance comparison for compressed multi-array containers (`src/sciproof/numeric.py`).
* **Dynamic Input/Output Globs:** Safe pattern expansion for inputs and outputs (e.g. `--input "data/*.csv"` and `--output "shards/*.bin"`).
* **Smart Auto-Collapsing Directory Outputs:** In `sciproof record`, newly created directories with all-stable files automatically collapse into `--output DIR` instead of generating hundreds of single-file flags (#124).
* **Multi-Seed Monte Carlo Calibration:** `sciproof calibrate --seeds 42,43,44,45` samples stochastic seed variance, measures floating-point noise, and calculates empirical sample Mean $\mu$ and Standard Deviation $\sigma$ for research manuscripts.
* **Interactive HTML Verification Report:** Single-file self-contained HTML verification report with dark mode and visual tolerance meters (`verify --format html`).
* **SARIF 2.1.0 Exporter:** Native export for GitHub code scanning and security alerts (`verify --format sarif`).
* **Pytest Zero-Config Plugin:** Auto-discovery of manifests as pytest test cases via entry point (`pytest --sciproof`).
* **GIL-Free Multithreaded Tree Hashing:** High-speed parallel SHA-256 directory hashing in `treehash.py`.
* **Smart LaTeX Auto-Export:** Zero-argument LaTeX macro export (`sciproof export <manifest> --format latex`) automatically exporting all numerical leaf values.
* **JOSS Paper Alignment:** Paper documentation (`paper/paper.md`) synchronized with CLI flags and runtime implementation.

* Record root lockfile SHA-256 hashes with the environment and show added, changed or removed
  lockfiles in `sciproof diff`. Lockfile contents are never copied into the manifest.

* Optional Bash/Zsh completion (`pip install 'sciproof[completion]'`) reads subcommands,
  options and choices from the CLI parser, without executing a SciProof command.

## [0.4.1] - 2026-10-27

* Added dedicated researcher guide (`docs/RESEARCH.md`) covering paper reproducibility, LaTeX macro exports, and artifact evaluation.
* Enhanced PyPI and repository discoverability with research and open-science taxonomy.
* Zenodo archiving and DOI minting for academic citations.

## [0.4.0] - 2026-10-26

* Contributing is easier: a dev container (GitHub Codespaces) with the dependencies installed, a short
  welcome for first issues and pull requests, `/take` to claim an issue labelled `help wanted`, and
  claims without activity for 21 days go back to the pool.
* `sciproof badge MANIFEST -o FILE.svg` verifies a manifest and writes a static SVG badge with the
  verdict, whether the command was re-executed, and the date; nothing from the manifest goes into
  it. The exit status is the verdict's.
* `sciproof record --name NAME -- COMMAND` captures a command without declaring any file: the inputs
  (files Python read) and outputs (files created or changed) are detected, a second run decides
  which outputs are exact, numeric with a tolerance, or not declarable, and the equivalent
  `capture` command is printed.
* When a run of the command fails inside `record`, the error says which run (first or second),
  with its exit status, and shows the last lines of its standard error (#125).
* A mutation-fuzz test damages every field of a valid manifest and checks that no reader ends in
  a traceback (it finds all the crashes fixed in 0.3.2 when run against 0.3.1).
* `capture --tolerance OUTPUT 'rtol=X atol=Y'` gives one numeric output its own tolerance (the other
  numeric outputs keep `--rtol`/`--atol`). `update` now keeps per-output tolerances instead of
  refusing manifests that have them.
* `sciproof calibrate MANIFEST --runs N` runs the recorded command several times and reports how much
  each output varies: exact outputs must be identical, numeric outputs are measured against the
  recorded tolerance and a `--tolerance` is suggested. It asks for the same confirmation as
  `verify --rerun` and puts the outputs back afterwards.
* `export --format latex --value NAME OUTPUT LOCATION` writes values of the declared outputs as LaTeX
  macros, so the numbers of a paper come from the recorded outputs. Nothing is written unless the
  integrity verification passes.

## [0.3.2] - 2026-10-23

### Fixed

* `update` keeps the log limit of the manifest it replaces: a capture made with
  `--max-log-bytes 0` no longer gets its stdout/stderr text back after an update (#87).
* On Windows, a command given by its bare name can be a `.cmd` or `.bat` tool on `PATH` (`npm`,
  `mvn`, your own `tool.cmd`), as in a terminal. The manifest still records the name as typed (#102).
* `verify --save-json` and `export -o` report an unwritable path as `error: cannot write ...` with
  exit status 3 instead of a traceback with exit status 1 (which means verification failed).
  `verify --save-json` now writes the file after the verdict is printed (#73).
* Integers too large for a float no longer end in a traceback: the `~=` claim operator compares
  them exactly, and a number that no float can carry in a validated manifest field is reported as
  an invalid manifest (#88).
* A manifest whose `environment.hardware` has no `cpu_count` is rejected at validation instead of
  passing `verify` and crashing `inspect` and `diff` (#89).
* `created_at` must be an ISO 8601 timestamp with a timezone offset; any other value is rejected at
  validation instead of crashing `verify --policy` (`max_age_days`) or `export --format
  openlineage`. An OpenLineage export whose start time falls out of range is a clean usage error
  instead of an `OverflowError` (#90).
* `capture_experiment(base=...)` accepts a string or any `os.PathLike`, like the rest of the Python
  API (#103).
* Policy files with a leading UTF-8 BOM are accepted; the original file bytes remain covered by
  the policy SHA-256 digest (#74).

### Added

* Numeric comparison (`--output-numeric`) supports tab-separated values (`.tsv`), compared with
  the declared tolerance like `.csv`.
* Policies can require a note (`manifest.require_note`) or a hardware record
  (`manifest.require_hardware`); missing records fail these checks.
* A shell-pipeline tutorial for capturing and verifying non-Python experiments.

## [0.3.1] - 2026-10-21

### Changed

* The GitHub Action's description is short enough for the GitHub Marketplace (under 125 characters).

### Added

* `CITATION.cff` (GitHub's "Cite this repository"), a page on showing that results come with evidence
  (`docs/BADGE.md`), and more complete PyPI metadata (keywords, classifiers, documentation links).
* Pre-commit hooks for checking all manifests for integrity and optionally validating a policy file.

## [0.3.0] - 2026-10-21

Nothing here changes how existing manifests are read or written.

### Added

* **Verification policies.** `verify --policy FILE` checks the rules of a strict TOML file against the
  evidence (age of the evidence, exit code, Git state, signature, minimum number of claims, tolerance
  ceilings, rerun and clean-environment requirements) as checks of the report; a rule whose evidence
  is missing is `INCONCLUSIVE`. `sciproof check-policy FILE` validates a policy. An invalid policy is
  rejected before any command is executed. See `docs/POLICY.md`.
* **`sciproof update MANIFEST`**: capture the recorded experiment again with the declarations in the
  manifest (command, inputs, outputs, tolerance, claims, note, hardware), after the same confirmation
  as a rerun, replace the manifest and print what changed. `--dry-run` shows what would happen. The
  declared outputs are removed first and restored if the capture fails. See `docs/UPDATE.md`.
* **A GitHub Action** (`action.yml`): `uses: hayagrivai-labs/sciproof@v0.3.0` verifies a manifest,
  writes the Markdown report to the job summary and exposes `result` and `report` outputs. The
  repository tests it in its own CI. See `docs/CI.md`.
* **JUnit XML** (`verify --format junit`, `list --check --format junit`) for CI test viewers, and
  `verify --save-json FILE` to keep the JSON report next to any other format.
* `sciproof.update_baseline()` and the `policy=` argument of `verify_manifest()` in the Python API.

### Changed

* Installed packages are listed from the `dist-info` directory names instead of parsing every
  METADATA file (about 50 times faster; a capture on an interpreter with 96 packages takes 0.50 s
  instead of 0.63 s). Package names are compared in their standard normal form, so `jaraco.context`
  and `jaraco_context` are one package; manifests recorded by 0.2.x stay comparable.

## [0.2.0] - 2026-10-20

Manifest schema 1.1 is written only when a manifest uses directories, claims, a note or a hardware
record; every other manifest is still 1.0 and is read by 0.1.x. Read **Fixed** first: it changes
what a rerun reports.

### Added

* `capture --note TEXT`: free text stored with the run; shown by `inspect`, `list` and `diff`.
* `capture --record-hardware`: opt-in record of the CPU count, processor and NVIDIA GPUs (via
  `nvidia-smi`); a rerun on different hardware reports the difference (a warning, or
  `INCONCLUSIVE` with `--strict-env`), and `diff` compares it. No host name, user name or
  serial numbers are recorded. Manifest schema 1.1.
* `export --format openlineage`: the run as OpenLineage START and COMPLETE/FAIL events
  (lineage only: no hashes or verdict).
* `sciproof sign MANIFEST --key KEY` and `verify --allowed-signers FILE`: sign a manifest and
  check the signature with OpenSSH (`ssh-keygen -Y`). SciProof implements no cryptography and
  trusts only the allowed-signers file you name; a missing signature is `INCONCLUSIVE`, a wrong
  one `FAIL`. See `docs/SIGNING.md`.
* Claims: `capture --claim OUTPUT 'LOCATION OP VALUE'` records a mechanically checkable statement
  about a value in a `.json` or `.csv` output (`'$.accuracy >= 0.9'`, `~=` with `rtol=`/`atol=`);
  `verify` checks it on the recorded output and on every rerun. Manifest schema 1.1. See
  `docs/CLAIMS.md`.
* `sciproof list [DIR] [-r] [--check]`: the manifests in a directory, newest first; with
  `--check` all of them are verified (integrity only) and the exit status is the worst result.
* `sciproof export MANIFEST`: the manifest as an unsigned in-toto Statement v1 with a SciProof
  predicate. See `docs/LIST_AND_EXPORT.md`.
* `sciproof diff OLD NEW`: what changed between two recorded runs (command, environment and
  packages, Git state, inputs, outputs, exit code), without executing anything. Numeric
  outputs are compared with the baseline tolerance and reported as equivalent or outside it.
  Text, JSON (`sciproof.diff` 1.0) and Markdown formats; `sciproof.diff_manifests()` in
  Python. See `docs/DIFF.md`.
* `verify --format markdown` (and `Report.to_markdown()`): the report as GitHub-flavoured
  Markdown for CI summaries, with a table of numeric differences. `--json` keeps working as
  an alias of `--format json`.
* The JSON report's numeric evidence has `difference_details`: per difference the location,
  recorded and found value, absolute and relative difference and the allowed difference.
* `sciproof suggest-inputs -- COMMAND`: runs a Python command once and lists the files it read
  that are not declared. It exits with `2` (inconclusive) when its audit hook never started
  (the command is not Python, or Python ran with `-I`/`-S`), instead of claiming that nothing
  was missed. The log is hex-encoded so a file name with a line break cannot corrupt it, and
  SciProof's own files (`*.sciproof.json`, `*.sciproof.d/`, rerun directories) are never
  suggested.
* `verify` explains its verdict. The text report ends with a `basis:` line (why the verdict was
  chosen) and `not checked:` lines (what was not established); `verify --json` is now a versioned
  document (`schema: "sciproof.report"`, `schema_version: "1.0"`) with `reason`, `counts`,
  `rerun_executed`, `not_checked` and, per check, structured `evidence` (digests, tolerance rule,
  exact differences). Existing fields are unchanged. See `docs/REPORT.md`.
* `capture` warns when `--rtol` is 1 or more, because such a tolerance accepts values that differ
  by 100% or more.
* CSV differences name the column: `r2c1 (column 'loss'): recorded 0.4, found 0.9`.
* Documentation: exact numeric comparison rules (`docs/COMPARISON.md`), the report format
  (`docs/REPORT.md`), baseline audit, product roadmap, benchmark results and an architecture
  decision record. The competitive analysis covers the widely used tools (more than 1,000
  GitHub stars): DVC and MLflow.
* `benchmarks/run_benchmarks.py`: ten reproducible verification scenarios.
* Tests: report schema and aggregation, and one test per numeric comparison rule.
* `verify --rerun --clean-env` (with `--pass-env NAME`) runs the recorded command with a
  minimal environment instead of a copy of yours; the report lists the passed variable
  names. The confirmation prompt now says which environment the command gets.
* A supported Python API: `capture_experiment`, `verify_manifest`, `load_manifest`,
  `report_to_dict`, `Report`, `Check`, `Status`, `CaptureResult` and the exception types,
  documented in `docs/PYTHON_API.md`, with a runnable `examples/api_usage.py`. The package
  ships a `py.typed` marker. `Report.to_dict()` returns the JSON report as data.

* Directories as inputs and exact outputs (`--input DIR`, `--output DIR`, schema `1.1`): the
  manifest records the sorted list of regular files and a tree digest, and verification and
  `--rerun` name the files that were added, removed or modified. Symbolic links and special
  files inside a declared directory are refused, there is a limit of 10,000 files, and the
  originals of a directory output are restored after a rerun. Manifests without directories
  stay at `1.0`. Closes #5.

### Changed

* A repeated key in a JSON object is now an error in manifests and in numeric output files. It
  was silently resolved to the last value before. SciProof never writes repeated keys, so
  manifests it created are unaffected.
* `SECURITY.md` states that a confirmed rerun inherits the full environment of the calling
  process.

* Declaring a path that is the capture's own manifest or snapshot directory is refused.

### Fixed

* **A rerun could pass without the command writing its outputs.** The previous outputs stayed in
  place while the command ran, so a command that wrote nothing (a bug, a wrong path, an early
  exit) was compared with its own old files and reported as reproduced. The declared outputs
  are now removed before the rerun (they are backed up and restored afterwards), and an output
  the command does not write is reported as `FAIL`: "the rerun did not produce this file".
* `ssh-keygen -Y sign` keeps an existing signature and exits 0 when it cannot ask whether to
  overwrite it; `sciproof sign` now replaces the old signature (and keeps it if signing fails).
* The manifests, snapshots and rerun directories that SciProof writes itself no longer make
  the Git working tree count as "dirty" in the next capture or verification.
* Path names that mean something else on Windows (reserved device names such as `aux.txt`, a
  trailing dot or space, control characters) are refused in manifests, and the directory scan
  refuses them with the same rules, so `capture` reports the file name instead of failing late
  with an "invalid manifest" error.
* Ambiguous JSON (repeated keys) could be accepted as evidence with a different value than other
  parsers would read.
