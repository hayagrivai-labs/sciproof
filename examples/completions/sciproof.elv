# Elvish tab completion for sciproof.
#
# Install by sourcing this file from your Elvish rc.elv:
#   source <path-to>/examples/completions/sciproof.elv
# Or load it directly in the current session:
#   eval (slurp < examples/completions/sciproof.elv)
#
# The tables below mirror the argument parser in src/sciproof/cli.py;
# tests/test_elvish_completion.py checks that they stay in sync.

var subcommands = [
    capture verify suggest-inputs sign badge record update
    calibrate diff list export pipeline check-policy inspect
    check-paper init mcp
]

var global-options = [
    -h --help --version -q --quiet
]

var options = [
    &capture=[
        -h --help --name --input --inputs --output --outputs
        --output-numeric --rtol --atol --tolerance --timeout
        --max-log-bytes --claim --note --record-hardware
        --record-env --force --allow-nonzero
    ]
    &verify=[
        -h --help --rerun --yes --strict-env --clean-env
        --pass-env --allowed-signers --timeout --json --format
        --policy --save-json -q --quiet
    ]
    &suggest-inputs=[
        -h --help --input --output --timeout
    ]
    &sign=[
        -h --help --key
    ]
    &badge=[
        -h --help -o --output --rerun --yes --clean-env
        --pass-env --strict-env --allowed-signers --policy --timeout
    ]
    &record=[
        -h --help --name --input --inputs --exclude --fast
        --timeout --max-log-bytes --note --record-hardware
        --record-env --force -q --quiet
    ]
    &update=[
        -h --help --yes --dry-run --note --timeout
    ]
    &calibrate=[
        -h --help --runs --seeds --threads --yes --timeout
        --format --json -q --quiet
    ]
    &diff=[
        -h --help --json --format -q --quiet
    ]
    &list=[
        -h --help -r --recursive --check --merkle --json --format
    ]
    &export=[
        -h --help --format --value -o --output
    ]
    &pipeline=[
        -h --help --format -q --quiet verify graph
    ]
    &check-policy=[
        -h --help
    ]
    &inspect=[
        -h --help --audit --doctor --json
    ]
    &check-paper=[
        -h --help --rtol --atol --json --format
    ]
    &init=[
        -h --help --force --dry-run
    ]
    &mcp=[
        -h --help
    ]
]

var choices = [
    &verify=[
        &--format=[text json markdown junit sarif html]
    ]
    &calibrate=[
        &--format=[text json]
    ]
    &diff=[
        &--format=[text json markdown html]
    ]
    &list=[
        &--format=[text json markdown junit html]
    ]
    &export=[
        &--format=[in-toto dsse openlineage latex typst ro-crate attestation-card zenodo bundle requirements dockerfile cff model-card]
    ]
    &pipeline=[
        &--format=[text json markdown mermaid dot]
    ]
    &check-paper=[
        &--format=[text json markdown]
    ]
]

set edit:completion:arg-completer[sciproof] = {|@args|
    var n = (count $args)
    var current = $args[-1]
    var previous = ''
    if (> $n 2) {
        set previous = $args[-2]
    }

    # Find the active subcommand, if any.
    var cmd = ''
    for word $args[1..-1] {
        if (has-value $subcommands $word) {
            set cmd = $word
            break
        }
    }

    if (==s $cmd '') {
        # No subcommand yet: complete subcommands and global options.
        if (has-prefix $current '-') {
            put $@global-options
        } else {
            put $@subcommands
        }
        return
    }

    # If the previous word is an option with fixed choices, complete them.
    if (and (has-key $choices $cmd) (has-key $choices[$cmd] $previous)) {
        put $@choices[$cmd][$previous]
        return
    }

    # Complete options for the active subcommand.
    if (has-prefix $current '-') {
        if (has-key $options $cmd) {
            put $@options[$cmd]
        }
        return
    }

    # For pipeline with no positional argument yet, offer verify.
    if (and (==s $cmd pipeline) (==s $previous pipeline)) {
        put verify
        return
    }

    # File and directory arguments.
    edit:complete-filename $current
}
