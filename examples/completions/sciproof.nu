# Nushell tab completion for sciproof.
#
# Install by adding this to your Nushell config (config.nu):
#   use <path-to>/examples/completions/sciproof.nu *
#
# The tables and declarations below mirror the argument parser in src/sciproof/cli.py;
# tests/test_nushell_completion.py checks that they stay in sync.

const subcommands = [
    "capture", "verify", "suggest-inputs", "sign", "badge", "record", "update",
    "calibrate", "diff", "list", "export", "pipeline", "check-policy", "inspect",
    "check-paper", "init", "mcp"
]

const global_options = [
    "-h", "--help", "--version", "-q", "--quiet"
]

const options = {
    capture: [
        "-h", "--help", "--name", "--input", "--inputs", "--output", "--outputs",
        "--output-numeric", "--rtol", "--atol", "--tolerance", "--timeout",
        "--max-log-bytes", "--claim", "--note", "--record-hardware",
        "--record-env", "--force", "--allow-nonzero"
    ],
    verify: [
        "-h", "--help", "--rerun", "--yes", "--strict-env", "--clean-env",
        "--pass-env", "--allowed-signers", "--timeout", "--json", "--format",
        "--policy", "--save-json", "-q", "--quiet"
    ],
    suggest-inputs: [
        "-h", "--help", "--input", "--output", "--timeout"
    ],
    sign: [
        "-h", "--help", "--key"
    ],
    badge: [
        "-h", "--help", "-o", "--output", "--rerun", "--yes", "--clean-env",
        "--pass-env", "--strict-env", "--allowed-signers", "--policy", "--timeout"
    ],
    record: [
        "-h", "--help", "--name", "--input", "--inputs", "--exclude", "--fast",
        "--timeout", "--max-log-bytes", "--note", "--record-hardware",
        "--record-env", "--force", "-q", "--quiet"
    ],
    update: [
        "-h", "--help", "--yes", "--dry-run", "--note", "--timeout"
    ],
    calibrate: [
        "-h", "--help", "--runs", "--seeds", "--threads", "--yes", "--timeout",
        "--format", "--json", "-q", "--quiet"
    ],
    diff: [
        "-h", "--help", "--json", "--format", "-q", "--quiet"
    ],
    list: [
        "-h", "--help", "-r", "--recursive", "--check", "--merkle", "--json", "--format"
    ],
    export: [
        "-h", "--help", "--format", "--value", "-o", "--output"
    ],
    pipeline: [
        "-h", "--help", "--format", "-q", "--quiet"
    ],
    check-policy: [
        "-h", "--help"
    ],
    inspect: [
        "-h", "--help", "--audit", "--doctor", "--json"
    ],
    check-paper: [
        "-h", "--help", "--rtol", "--atol", "--json", "--format"
    ],
    init: [
        "-h", "--help", "--force", "--dry-run"
    ],
    mcp: [
        "-h", "--help"
    ]
}

const choices = {
    verify: {
        format: ["text", "json", "markdown", "junit", "sarif", "html"]
    },
    calibrate: {
        format: ["text", "json"]
    },
    diff: {
        format: ["text", "json", "markdown", "html"]
    },
    list: {
        format: ["text", "json", "markdown", "junit", "html"]
    },
    export: {
        format: ["in-toto", "dsse", "openlineage", "latex", "typst", "ro-crate", "attestation-card", "zenodo", "bundle", "requirements", "dockerfile", "cff", "model-card"]
    },
    pipeline: {
        format: ["text", "json", "markdown", "mermaid", "dot"]
    },
    check-paper: {
        format: ["text", "json", "markdown"]
    }
}

# Completion helpers for flag values
def "nu-complete sciproof pipeline-format" [] {
    $choices.pipeline.format
}
def "nu-complete sciproof verify-format" [] {
    $choices.verify.format
}

def "nu-complete sciproof calibrate-format" [] {
    $choices.calibrate.format
}

def "nu-complete sciproof diff-format" [] {
    $choices.diff.format
}

def "nu-complete sciproof list-format" [] {
    $choices.list.format
}

def "nu-complete sciproof export-format" [] {
    $choices.export.format
}

# Command declarations for Nushell engine
export extern "sciproof" [
    --help(-h) # Show help
    --version # Show version
    --quiet(-q) # Suppress non-essential output
]

export extern "sciproof capture" [
    --help(-h) # Show help
    --name: string # Experiment name
    --input: path # Input file or directory
    --inputs: path # Deprecated alias for --input
    --output: path # Output file or directory
    --outputs: path # Deprecated alias for --output
    --output-numeric: string # Output file with numeric tolerance
    --rtol: number # Relative tolerance
    --atol: number # Absolute tolerance
    --tolerance: path # Path to numeric tolerances JSON file
    --timeout: int # Timeout in seconds
    --max-log-bytes: int # Max log bytes
    --claim: string # Scientific claim string
    --note: string # Note or description
    --record-hardware # Record CPU, GPU, and RAM hardware metadata
    --record-env # Record non-sensitive environment variables
    --force # Overwrite existing manifest
    --allow-nonzero # Allow command to exit with non-zero code
    ...cmd: string # Command and arguments to execute
]

export extern "sciproof verify" [
    manifest: path # Path to manifest or bundle (.zip)
    --help(-h) # Show help
    --rerun # Re-execute recorded command to verify outputs
    --yes # Confirm rerun without interactive prompt
    --strict-env # Fail if current environment differs from recorded
    --clean-env # Run in clean environment with minimal standard variables
    --pass-env: string # Pass environment variable through clean environment
    --allowed-signers: path # Allowed signers file for signature check
    --timeout: int # Maximum seconds to wait for rerun
    --json # Output report as JSON
    --format: string@"nu-complete sciproof verify-format" # Output format
    --policy: path # Verification policy TOML file
    --save-json: path # Save full report JSON to file
    --quiet(-q) # Suppress non-essential output
]

export extern "sciproof suggest-inputs" [
    --help(-h) # Show help
    --input: path # Declared input
    --output: path # Declared output
    --timeout: int # Timeout in seconds
    ...cmd: string # Command to run
]

export extern "sciproof sign" [
    manifest: path # Path to manifest
    --help(-h) # Show help
    --key: path # Private SSH key to sign manifest
]

export extern "sciproof badge" [
    manifest: path # Path to manifest
    --help(-h) # Show help
    --output(-o): path # Output SVG badge file
    --rerun # Re-execute recorded command
    --yes # Confirm rerun without interactive prompt
    --clean-env # Run in clean environment
    --pass-env: string # Pass environment variable
    --strict-env # Strict environment check
    --allowed-signers: path # Allowed signers file
    --policy: path # Verification policy file
    --timeout: int # Timeout in seconds
]

export extern "sciproof record" [
    --help(-h) # Show help
    --name: string # Experiment name
    --input: path # Declared input
    --inputs: path # Deprecated alias for --input
    --exclude: string # Exclude pattern from auto-detection
    --fast # Fast mode
    --timeout: int # Timeout in seconds
    --max-log-bytes: int # Max log bytes
    --note: string # Note or description
    --record-hardware # Record hardware metadata
    --record-env # Record environment variables
    --force # Overwrite existing manifest
    --quiet(-q) # Suppress non-essential output
    ...cmd: string # Command to run
]

export extern "sciproof update" [
    manifest: path # Path to manifest
    --help(-h) # Show help
    --yes # Confirm update
    --dry-run # Show changes without writing
    --note: string # Update note
    --timeout: int # Timeout in seconds
]

export extern "sciproof calibrate" [
    manifest: path # Path to manifest
    --help(-h) # Show help
    --runs: int # Number of calibration runs
    --seeds: string # Comma-separated random seeds
    --threads: int # Parallel execution threads
    --yes # Confirm calibration execution
    --timeout: int # Timeout per run
    --format: string@"nu-complete sciproof calibrate-format" # Output format
    --json # Output as JSON
    --quiet(-q) # Suppress non-essential output
]

export extern "sciproof diff" [
    old: path # Baseline manifest
    new: path # Candidate manifest
    --help(-h) # Show help
    --json # Output as JSON
    --format: string@"nu-complete sciproof diff-format" # Output format
    --quiet(-q) # Suppress non-essential output
]

export extern "sciproof list" [
    directory?: path # Directory containing manifests
    --help(-h) # Show help
    --recursive(-r) # Search subdirectories recursively
    --check # Verify integrity of every manifest
    --merkle # Compute SHA-256 Merkle root over all valid manifests
    --json # Output as JSON
    --format: string@"nu-complete sciproof list-format" # Output format
]

export extern "sciproof export" [
    manifest: path # Path to manifest
    --help(-h) # Show help
    --format: string@"nu-complete sciproof export-format" # Target format
    --value: string # Macro/variable definition NAME OUTPUT LOCATION
    --output(-o): path # Output file path
]

export extern "sciproof pipeline" [
    action: string # Pipeline action (verify, graph)
    pipeline_file: path # Pipeline TOML file
    --help(-h) # Show help
    --format: string@"nu-complete sciproof pipeline-format" # Output format
    --quiet(-q) # Suppress non-essential output
]

export extern "sciproof check-policy" [
    policy: path # Policy TOML file to check
    --help(-h) # Show help
]

export extern "sciproof inspect" [
    manifest: path # Path to manifest or bundle
    --help(-h) # Show help
    --audit # Compute Reproducibility Readiness Audit score
    --doctor # Compare recorded environment against current machine
    --json # Output audit or doctor result as JSON
]

export extern "sciproof check-paper" [
    paper: path # Path to paper (.tex, .md, .typ)
    manifest: path # Path to .sciproof.json manifest
    --help(-h) # Show help
    --rtol: number # Relative tolerance
    --atol: number # Absolute tolerance
    --json # Output as JSON
    --format: string # Output format (text, json, markdown)
]

export extern "sciproof init" [
    directory?: path # Target project directory
    --help(-h) # Show help
    --force # Overwrite existing starter files
    --dry-run # Show what would be created
]

export extern "sciproof mcp" [
    --help(-h) # Show help
]
