#!/bin/sh
# Host requirements: a POSIX shell and Docker; no host Python or C compiler.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
action=${1:-all}
case "$action" in
    masked|fp16|amx)
        shift
        exec "$root/docker/extended.sh" --backend "$action" "$@" ;;
    all|verify|compat|wrappers|intel|openpower|arm|riscv|compare|report) ;;
    -h|--help)
        echo "Usage: $0 [all|verify|compat|masked|fp16|amx|wrappers|intel|openpower|arm|riscv|compare|report] [output-directory]"
        exit 0 ;;
    *) echo "Unknown action: $action" >&2; exit 2 ;;
esac
if [ "$#" -gt 2 ]; then echo "At most two arguments are accepted" >&2; exit 2; fi
default_output="$root/artifacts/docker"
if [ "$action" = compat ]; then default_output="$root/artifacts/docker-compat"; fi
output=${2:-"$default_output"}
mkdir -p "$output"
output=$(CDPATH= cd -- "$output" && pwd)
prefix=${EQUILANE_IMAGE_PREFIX:-equilane/ubuntu26.04}
jobs=${EQUILANE_JOBS:-2}
default_count=8
if [ "${EQUILANE_PROFILE:-smoke}" = adversarial ]; then default_count=512; fi
case "$jobs" in ''|*[!0-9]*|0) echo "EQUILANE_JOBS must be a positive integer" >&2; exit 2 ;; esac
intel_qemu=${EQUILANE_INTEL_QEMU:-1}
case "$intel_qemu" in 0|1) ;; *) echo "EQUILANE_INTEL_QEMU must be 0 or 1" >&2; exit 2 ;; esac
status=0

record_error() {
    # Identifier and phase are fixed internal words, never raw shell output.
    printf '{"status":"error","stage":"%s","exit_code":%s}\n' "$2" "$3" > "$output/launcher-errors/$1.json"
    status=2
}

merge_status() {
    if [ "$1" -gt 1 ]; then status=2
    elif [ "$1" -eq 1 ] && [ "$status" -eq 0 ]; then status=1
    fi
}

archive_previous() {
    if [ -e "$output/$1" ]; then
        if [ -z "$canonical_archive" ]; then
            mkdir -p "$output/canonical/history"
            canonical_archive=$(mktemp -d "$output/canonical/history/run.XXXXXX")
        fi
        case "$1" in canonical/*) mkdir -p "$canonical_archive/canonical" ;; esac
        mv "$output/$1" "$canonical_archive/$1"
    fi
}

invalidate() {
    canonical_archive=
    case "$action" in
        all|verify|compat)
            # Keep both sides of older compatibility reports together, even if
            # Docker fails before writing the first new vector.
            if [ "$action" = compat ] || [ -d "$output/compat" ]; then
                for previous in compat vectors native pipeline-summary.json pipeline-report.html \
                        traceability.json traceability-report.json launcher-errors; do
                    archive_previous "$previous"
                done
            fi ;;
    esac
    mkdir -p "$output/launcher-errors" "$output/images"
    if [ "$action" != compat ]; then
        rm -f "$output/pipeline-summary.json" "$output/pipeline-report.html" "$output/compare-openpower.json" "$output/compare-arm.json" "$output/compare-riscv.json"
    fi
    case "$action" in
        all|verify|wrappers)
            for target in intel openpower arm riscv riscv-vlen256; do
                mkdir -p "$output/$target"
                rm -f "$output/$target/manifest.json"
            done
            rm -f "$output/launcher-errors/"*.json ;;
        intel|openpower|arm|riscv)
            mkdir -p "$output/$action"
            rm -f "$output/$action/manifest.json" "$output/launcher-errors/$action-"*.json ;;
        compare|report) rm -f "$output/launcher-errors/compare-"*.json "$output/launcher-errors/report.json" ;;
    esac
    if [ "$action" = verify ]; then
        rm -f "$output/quality/manifest.json"
        for target in intel openpower arm riscv; do rm -f "$output/native-tests/$target/manifest.json"; done
    fi
    case "$action" in
        all|verify|compat)
            rm -f "$output/vectors/test-vectors.manifest.json" "$output/traceability.json" "$output/traceability-report.json"
            if [ "$action" != compat ]; then archive_previous avx; fi
            for target in intel openpower arm riscv riscv-vlen256; do
                case "$target" in openpower) stem=power ;; *) stem=${target%-vlen256} ;; esac
                rm -f "$output/native/$target/$stem-results.manifest.json" "$output/native/$target/native-traceability.json" "$output/native/$target/runner-attempt.json"
            done
            for target in openpower arm riscv riscv-vlen256; do
                archive_previous "canonical/compare-$target"
            done ;;
    esac
}

fallback_report() {
    printf '%s\n' '{"artifact_type":"equilane.docker-pipeline","schema_version":1,"status":"error","exit_code":2,"error":"Docker could not generate the complete report; inspect launcher-errors and command logs"}' > "$output/pipeline-summary.json"
    printf '%s\n' '<!doctype html><html lang="en"><meta charset="utf-8"><title>EquiLane Docker verification</title><h1>Docker verification failed</h1><p>Docker could not generate the complete report. Inspect the launcher-errors directory and command logs.</p><a href="pipeline-summary.json">Run status</a></html>' > "$output/pipeline-report.html"
}

fallback_compat_report() {
    mkdir -p "$output/compat"
    printf '%s\n' '{"status":"error","exit_code":2,"error":"Docker could not generate the compatibility report. Inspect launcher-errors and command logs."}' > "$output/compat/summary.json"
    printf '%s\n' '<!doctype html><html lang="en"><meta charset="utf-8"><title>EquiLane compatibility</title><h1>Compatibility verification failed</h1><p>Inspect the launcher-errors directory and command logs.</p><a href="summary.json">Run status</a></html>' > "$output/compat/report.html"
}

invalidate
host_arch=$(docker info --format '{{.Architecture}}') || {
    code=$?; record_error docker connection "$code"
    case "$action" in compat|verify) fallback_compat_report ;; esac
    if [ "$action" != compat ]; then fallback_report; fi
    exit 2
}
case "$host_arch" in
    aarch64|arm64) host_arch=arm64; host_role=arm ;;
    x86_64|amd64) host_arch=amd64; host_role=intel ;;
    powerpc64le|ppc64le) host_arch=ppc64le; host_role=openpower ;;
    riscv64) host_role=riscv ;;
    *) host_role=intel ;;
esac
git_commit=${EQUILANE_GIT_COMMIT:-unknown}
if [ "$git_commit" = unknown ] && command -v git >/dev/null 2>&1; then
    git_commit=$(git -C "$root" rev-parse --verify HEAD 2>/dev/null) || git_commit=unknown
fi

configure_role() {
    active_role=$1
    active_cpu=
    explicit_qemu=0
    case "$active_role" in
        intel)
            active_arch=amd64
            if [ "$host_arch" = arm64 ]; then explicit_qemu=$intel_qemu; fi ;;
        openpower) active_arch=ppc64le; active_cpu=power9 ;;
        arm) active_arch=arm64 ;;
        riscv) active_arch=riscv64; active_cpu=${EQUILANE_RISCV_CPU:-rva23s64,vlen=128} ;;
    esac
    active_mode=docker-native
    if [ "$active_arch" != "$host_arch" ]; then active_mode=docker-emulated; else active_cpu=; fi
}

build_image() {
    configure_role "$1"
    iidfile="$output/images/$active_role.id"
    rm -f "$iidfile"
    if [ "${EQUILANE_BUILD:-1}" != 0 ]; then
        echo "Building $active_role (linux/$active_arch)" >&2
        if [ -n "$active_cpu" ]; then
            docker build --platform "linux/$active_arch" --build-arg "QEMU_CPU=$active_cpu" \
                --build-arg "EQUILANE_GIT_COMMIT=$git_commit" --iidfile "$iidfile" --tag "$prefix:$active_role" "$root" || return $?
        else
            docker build --platform "linux/$active_arch" --build-arg "EQUILANE_GIT_COMMIT=$git_commit" \
                --build-arg "EQUILANE_INTEL_QEMU=$explicit_qemu" \
                --iidfile "$iidfile" --tag "$prefix:$active_role" "$root" || return $?
        fi
    else
        docker image inspect --format '{{.Id}}' "$prefix:$active_role" > "$iidfile" || return $?
    fi
    image_id=$(cat "$iidfile")
    case "$image_id" in sha256:*) ;; *) echo "Missing Docker image identity" >&2; return 2 ;; esac
}

run_target() {
    configure_role "$1"
    shift
    image_id=$(cat "$output/images/$active_role.id") || return 2
    case "$image_id" in sha256:*) ;; *) return 2 ;; esac
    if [ "$explicit_qemu" = 1 ] && [ "$1" = equilane ] && [ "$2" = run-native ]; then
        # VirtualApple can omit SSE flags and change NaN sign bits. Keep the
        # canonical probe and forked workers on the same explicit emulator.
        shift
        echo "Intel native ABI via /usr/local/bin/qemu-x86_64 (CPU=max)" >&2
        set -- -e QEMU_CPU=max -e EQUILANE_QEMU_X86_64=1 "$image_id" \
            /usr/local/bin/qemu-x86_64 /opt/venv/bin/python -m equilane "$@"
    elif [ "$explicit_qemu" = 1 ] && { [ "${3:-}" = verify-native ] || [ "${3:-}" = equilane.compat_examples ]; }; then
        # Tests and public examples launch their own x86 executables.
        set -- -e QEMU_CPU=max -e EQUILANE_QEMU_X86_64=1 "$image_id" "$@"
    elif [ -n "$active_cpu" ]; then
        set -- -e "QEMU_CPU=$active_cpu" "$image_id" "$@"
    else
        set -- "$image_id" "$@"
    fi
    docker run --rm --platform "linux/$active_arch" --mount "type=bind,src=$output,dst=/results" \
        -e "EQUILANE_EXECUTION_MODE=$active_mode" -e "EQUILANE_IMAGE_ID=$image_id" \
        -e "EQUILANE_HOST_ARCH=$host_arch" -e "EQUILANE_DOCKER_PLATFORM=linux/$active_arch" "$@"
}

capture() {
    echo "Capturing $1" >&2
    run_target "$1" python3 /opt/equilane/docker/native_suite.py capture --target "$1" --output "/results/$1"
}

ensure_comparator() {
    if [ -s "$output/images/$host_role.id" ]; then comparator_role=$host_role
    elif [ -s "$output/images/intel.id" ]; then comparator_role=intel
    else
        comparator_role=$host_role
        build_image "$host_role" || return $?
    fi
}

compare_wrappers() {
    ensure_comparator || { code=$?; record_error compare-image image "$code"; return 2; }
    for target in openpower arm riscv; do
        code=0
        run_target "$comparator_role" python3 /opt/equilane/docker/native_suite.py compare \
            --reference /results/intel --observed "/results/$target" --output "/results/compare-$target.json" || code=$?
        merge_status "$code"
        if [ "$code" -gt 1 ]; then record_error "compare-$target" compare "$code"; fi
    done
}

run_variant() {
    if [ "$1" = riscv-vlen256 ]; then
        shift
        EQUILANE_RISCV_CPU=rva23s64,vlen=256 run_target riscv "$@"
    else
        run_target "$@"
    fi
}

run_abi_pipeline() {
    stage=$1
    case "$stage" in
        canonical) base=/results; set -- ;;
        compat) base=/results/compat; set -- --compat ;;
    esac
    targets="openpower arm riscv"
    if [ "$host_arch" != riscv64 ]; then targets="$targets riscv-vlen256"; fi
    for target in intel $targets; do
        role=${target%-vlen256}
        code=0
        run_variant "$target" equilane run-native "$@" --input /results/vectors --role "$role" \
            --output "$base/native/$target" --compiler clang --jobs "$jobs" || code=$?
        merge_status "$code"
        if [ "$code" -gt 1 ]; then record_error "$stage-$target" native "$code"; continue; fi
        if [ "$stage" = compat ]; then
            code=0
            run_variant "$target" python3 -m equilane.compat_examples --role "$role" \
                --native "$base/native/$target" --output "$base/examples/$target" || code=$?
            merge_status "$code"
            if [ "$code" -gt 1 ]; then record_error "compat-examples-$target" examples "$code"; fi
        fi
    done
    if [ "$stage" = canonical ] && [ -n "${EQUILANE_CI_URL:-}" ]; then
        code=0
        run_target "$comparator_role" python3 -m equilane.traceability --directory /results \
            --ci-url "$EQUILANE_CI_URL" || code=$?
        if [ "$code" -ne 0 ]; then record_error traceability trace "$code"; fi
    fi
    for target in $targets; do
        code=0
        run_target "$comparator_role" equilane compare-results --input /results/vectors \
            --intel "$base/native/intel" --target "$base/native/$target" --target-role "${target%-vlen256}" \
            --output "$base/canonical/compare-$target" --showcase-report || code=$?
        merge_status "$code"
        if [ "$code" -gt 1 ]; then record_error "$stage-compare-$target" compare "$code"; fi
    done
}

canonical_pipeline() {
    # Both ABIs decode precisely the same corpus, including any random inputs.
    ensure_comparator || { record_error canonical-image image "$?"; return 2; }
    run_target "$comparator_role" equilane generate-vectors --profile "${EQUILANE_PROFILE:-smoke}" \
        --count-per-case "${EQUILANE_COUNT_PER_CASE:-$default_count}" --output /results/vectors || {
        record_error canonical-vectors generate "$?"; return 2
    }
    run_abi_pipeline canonical
    case "$action" in compat|verify) run_abi_pipeline compat ;; esac
}

render_compat_report() {
    ensure_comparator || { fallback_compat_report; return 2; }
    set -- python3 -m equilane.compat_report --directory /results
    if [ "$host_arch" != riscv64 ]; then set -- "$@" --vlen256; fi
    code=0
    run_target "$comparator_role" "$@" || code=$?
    if [ ! -f "$output/compat/summary.json" ] || [ ! -f "$output/compat/report.html" ]; then
        record_error compat-report report "$code"
        fallback_compat_report
    fi
    merge_status "$code"
}

avx_pipeline() {
    # Separate ISA requirements keep the SSE2 corpus runnable without YMM state.
    ensure_comparator || return 2
    suite=/opt/equilane/10_official_suite/avx
    run_target "$comparator_role" equilane generate-vectors --cases "$suite" \
        --profile "${EQUILANE_PROFILE:-smoke}" --count-per-case "${EQUILANE_COUNT_PER_CASE:-$default_count}" \
        --output /results/avx/vectors || { record_error avx-vectors generate "$?"; return 2; }
    for target in intel openpower; do
        code=0
        run_target "$target" equilane run-native --cases "$suite" --input /results/avx/vectors \
            --role "$target" --output "/results/avx/native/$target" --compiler clang --jobs "$jobs" || code=$?
        if [ "$code" -gt 1 ]; then record_error "avx-$target" native "$code"; fi
    done
    code=0
    run_target "$comparator_role" equilane compare-results --cases "$suite" --input /results/avx/vectors \
        --intel /results/avx/native/intel --openpower /results/avx/native/openpower \
        --output /results/avx/canonical/compare-openpower --showcase-report || code=$?
    merge_status "$code"
    if [ "$code" -gt 1 ]; then record_error avx-compare compare "$code"; fi
}

render_report() {
    ensure_comparator || { fallback_report; return 2; }
    set -- python3 /opt/equilane/docker/native_suite.py report --directory /results
    case "$action" in all|verify) set -- "$@" --canonical ;; esac
    if [ "$action" = report ] && [ -f "$output/vectors/test-vectors.manifest.json" ]; then set -- "$@" --canonical; fi
    if [ "$host_arch" != riscv64 ]; then
        case "$action" in all|verify|wrappers) set -- "$@" --vlen256 ;; esac
    fi
    if [ "$action" = verify ]; then set -- "$@" --tests; fi
    code=0
    run_target "$comparator_role" "$@" || code=$?
    if [ "$code" -gt 1 ] && [ ! -f "$output/pipeline-summary.json" ]; then fallback_report; fi
    merge_status "$code"
}

case "$action" in
    all|verify|compat|wrappers)
        for target in intel openpower arm riscv; do
            code=0
            build_image "$target" || code=$?
            if [ "$code" -ne 0 ]; then
                rm -f "$output/images/$target.id"
                record_error "$target-build" build "$code"
                continue
            fi
            if [ "$action" = compat ]; then continue; fi
            if [ "$action" = verify ]; then
                code=0
                run_target "$target" python3 /opt/equilane/docker/native_suite.py verify-native \
                    --target "$target" --output "/results/native-tests/$target" --jobs "$jobs" || code=$?
                if [ "$code" -ne 0 ]; then record_error "$target-tests" tests "$code"; fi
            fi
            code=0
            capture "$target" || code=$?
            if [ "$code" -ne 0 ]; then record_error "$target-capture" capture "$code"; fi
        done
        if [ "$action" != compat ] && [ "$host_arch" != riscv64 ]; then
            code=0
            EQUILANE_RISCV_CPU=rva23s64,vlen=256 run_target riscv python3 /opt/equilane/docker/native_suite.py capture \
                --target riscv --output /results/riscv-vlen256 || code=$?
            if [ "$code" -ne 0 ]; then record_error riscv-vlen256-capture capture "$code"; fi
        fi
        if [ "$action" != wrappers ]; then canonical_pipeline || merge_status $?; fi
        case "$action" in compat|verify) render_compat_report || merge_status $? ;; esac
        if [ "$action" = compat ]; then exit "$status"; fi
        if [ "$action" != wrappers ]; then avx_pipeline || merge_status $?; fi
        if [ "$action" = verify ]; then
            code=0
            run_target "$host_role" python3 /opt/equilane/docker/native_suite.py quality --output /results/quality --jobs "$jobs" || code=$?
            merge_status "$code"
            if [ "$code" -gt 1 ]; then record_error quality tests "$code"; fi
        fi
        compare_wrappers || merge_status $?
        render_report ;;
    compare)
        compare_wrappers || merge_status $?
        render_report ;;
    report) render_report ;;
    *)
        code=0
        build_image "$action" || code=$?
        if [ "$code" -eq 0 ]; then capture "$action" || code=$?; fi
        if [ "$code" -ne 0 ]; then record_error "$action-capture" capture "$code"; fallback_report; fi ;;
esac
exit "$status"
