#!/bin/sh
# Run inside the comparator image. A diagnostic is a failed invocation even
# when its schema and hashes are valid. Inspect every role independently.
set -eu
root=$1
cases=$2
shift 2
status=0
for target in "$@"; do
    case "$target" in
        openpower) stem=power ;;
        riscv-vlen256) stem=riscv ;;
        intel|arm|riscv) stem=$target ;;
        *) echo "Unknown runner directory $target" >&2; exit 2 ;;
    esac
    output="$root/native/$target"
    if [ -e "$output/runner-attempt.json" ]; then
        code=0
        python3 -m equilane validate-artifact --kind attempt --cases "$cases" \
            --input "$root/vectors" --manifest "$output/runner-attempt.json" || code=$?
        # Exit 4 means a validated infrastructure failure. All other codes
        # denote an invalid diagnostic or a broken validation command.
        if [ "$code" -ne 4 ]; then status=2
        elif [ "$status" -eq 0 ]; then status=4
        fi
    elif [ ! -f "$output/$stem-results.manifest.json" ]; then
        echo "Missing $target result manifest and runner-attempt.json" >&2
        if [ "$status" -eq 0 ]; then status=4; fi
    fi
done
exit "$status"
