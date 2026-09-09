#!/usr/bin/env bash
set -euo pipefail

project_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cli=${LINE6_TT_BIN:-"$project_root/target/release/line6-tt"}
agent="$project_root/evidence/derived/firmware/phase10/librarian-agent-v18/build3/librarian.bin"
agent_sha=d23bbc3b05090c406aec6cb4aa231f53e76579284a90387b7604a6b93393c7cb
symbol_map="$project_root/evidence/derived/firmware/phase6/saved-preset-symbol-map.json"
firmware_catalog="$project_root/evidence/derived/firmware/phase6/firmware-261-symbols.bin"
semantic_catalog="$project_root/evidence/derived/firmware/phase10/property-semantics-v5.json"

usage() {
    echo "usage: $0 status"
    echo "       $0 list"
    echo "       $0 select SLOT"
    echo "       $0 export SLOT OUTPUT_DIRECTORY"
    echo "       $0 import-l6p SLOT PRESET.l6p OPERATION_DIRECTORY --confirm-persistent-write"
    echo "       $0 apply-patch SLOT PATCH.json OPERATION_DIRECTORY --confirm-persistent-write"
}

require_slot() {
    case "$1" in
        ''|*[!0-9]*) echo "slot must be an integer in 0..99" >&2; exit 2 ;;
    esac
    if (( 10#$1 > 99 )); then
        echo "slot must be an integer in 0..99" >&2
        exit 2
    fi
}

ensure_agent() {
    local status
    status=$($cli agent-info)
    if grep -q '^state=3 error=0 ' <<<"$status"; then
        return
    fi
    if grep -q '^state=0 error=0 generation=0 heartbeat=0 last_fault=0$' <<<"$status"; then
        $cli agent-start "$agent" --confirm-sha256 "$agent_sha"
        return
    fi
    echo "refusing to replace or recover an uncertain loader state" >&2
    printf '%s\n' "$status" >&2
    exit 1
}

commit_candidate() {
    local slot=$1
    local candidate=$2
    local operation_directory=$3
    local backup="$operation_directory/bank-before"
    local journal="$operation_directory/commit-journal.json"
    local readback="$operation_directory/committed-readback.bin"

    $cli librarian-agent-upload-commit-active \
        "$slot" "$candidate" "$backup" "$journal" \
        --activate --confirm-persistent-write
    $cli librarian-agent-download "$slot" "$readback"
    cmp --silent "$candidate" "$readback"
    echo "exact_committed_readback=true"
    sha256sum "$candidate" "$readback"
}

command=${1:-}
case "$command" in
    status)
        test "$#" -eq 1 || { usage >&2; exit 2; }
        $cli version
        $cli agent-info
        ;;
    list)
        test "$#" -eq 1 || { usage >&2; exit 2; }
        ensure_agent
        $cli librarian-agent-list
        ;;
    select)
        test "$#" -eq 2 || { usage >&2; exit 2; }
        require_slot "$2"
        ensure_agent
        $cli librarian-agent-select-active "$2" --confirm-volatile-activation
        ;;
    export)
        test "$#" -eq 3 || { usage >&2; exit 2; }
        require_slot "$2"
        test ! -e "$3" || { echo "output directory already exists: $3" >&2; exit 2; }
        ensure_agent
        mkdir -p -- "$3"
        native="$3/preset-$(printf '%03d' "$((10#$2))").bin"
        editor_json="$3/tone.json"
        $cli librarian-agent-download "$2" "$native"
        $cli librarian-export-tone-json \
            "$native" "$editor_json" "$symbol_map" "$firmware_catalog"
        ;;
    import-l6p)
        test "$#" -eq 5 || { usage >&2; exit 2; }
        require_slot "$2"
        test -f "$3" || { echo "preset does not exist: $3" >&2; exit 2; }
        test "$5" = --confirm-persistent-write || { usage >&2; exit 2; }
        test ! -e "$4" || { echo "operation directory already exists: $4" >&2; exit 2; }
        ensure_agent
        mkdir -p -- "$4"
        $cli librarian-agent-backup "$4/bank-before"
        template="$4/bank-before/preset-$(printf '%03d' "$((10#$2))").bin"
        candidate="$4/candidate.bin"
        report="$4/candidate-report.json"
        $cli librarian-import-l6preset \
            "$template" "$3" "$candidate" \
            "$symbol_map" "$firmware_catalog" "$semantic_catalog" \
            --import-metadata
        $cli librarian-decode-raw "$candidate" \
            --validate-structure --symbol-map "$symbol_map" \
            --firmware-catalog "$firmware_catalog" --output "$report"
        commit_candidate "$2" "$candidate" "$4"
        ;;
    apply-patch)
        test "$#" -eq 5 || { usage >&2; exit 2; }
        require_slot "$2"
        test -f "$3" || { echo "patch does not exist: $3" >&2; exit 2; }
        test "$5" = --confirm-persistent-write || { usage >&2; exit 2; }
        test ! -e "$4" || { echo "operation directory already exists: $4" >&2; exit 2; }
        ensure_agent
        mkdir -p -- "$4"
        $cli librarian-agent-backup "$4/bank-before"
        template="$4/bank-before/preset-$(printf '%03d' "$((10#$2))").bin"
        candidate="$4/candidate.bin"
        report="$4/candidate-report.json"
        $cli librarian-apply-tone-patch \
            "$template" "$3" "$candidate" \
            "$symbol_map" "$firmware_catalog" "$semantic_catalog"
        $cli librarian-decode-raw "$candidate" \
            --validate-structure --symbol-map "$symbol_map" \
            --firmware-catalog "$firmware_catalog" --output "$report"
        commit_candidate "$2" "$candidate" "$4"
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac
