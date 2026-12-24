#!/bin/sh
# Use the same four Linux platforms for byte-ABI and explicit-state checks.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
backend=extended
case "${1:-}" in
    -h|--help)
        echo "Usage: $0 [--backend masked|fp16|amx] [output-directory] [extended-generate options]"
        exit 0 ;;
    --backend)
        backend=${2:-}
        case "$backend" in masked|fp16|amx) shift 2 ;; *) echo "Choose masked, fp16 or amx." >&2; exit 2 ;; esac ;;
esac
output=${1:-"$root/artifacts/$backend"}
if [ "$#" -gt 0 ]; then shift; fi
case "$backend" in
    masked) catalog=/workspace/contracts/simde-masked.json ;;
    fp16) catalog=/workspace/contracts/softfloat-fp16.json ;;
    amx)
        if [ "$#" -gt 0 ]; then echo "AMX uses a fixed input corpus." >&2; exit 2; fi ;;
    extended) catalog=${EQUILANE_EXTENDED_CATALOG:-/workspace/contracts/simde-pure-values.json} ;;
esac
count=${EQUILANE_EXTENDED_COUNT:-32}
jobs=${EQUILANE_JOBS:-2}
for number in "$count" "$jobs"; do
    case "$number" in ''|*[!0-9]*|0*) echo 'Use positive integers for input count and build jobs.' >&2; exit 2 ;; esac
done
mkdir -p "$output"
output=$(CDPATH= cd -- "$output" && pwd)
for item in vectors native compare-openpower compare-arm compare-riscv pipeline-summary.json index.html index.en.html images; do
    if [ -e "$output/$item" ] || [ -L "$output/$item" ]; then
        echo "Choose a fresh output directory. Already present: $output/$item" >&2
        exit 2
    fi
done
prefix=${EQUILANE_IMAGE_PREFIX:-equilane/ubuntu26.04}
host=$(docker info --format '{{.Architecture}}') || exit 2
case "$host" in
    aarch64|arm64) host=arm64; comparator=arm ;;
    x86_64|amd64) host=amd64; comparator=intel ;;
    ppc64le|powerpc64le) host=ppc64le; comparator=openpower ;;
    riscv64) comparator=riscv ;;
    *) echo 'Unsupported Docker host architecture' >&2; exit 2 ;;
esac
mkdir "$output/images"
configure() {
    role=$1
    cpu=
    case "$role" in
        intel) platform=amd64 ;;
        arm) platform=arm64 ;;
        openpower) platform=ppc64le; cpu=power9 ;;
        riscv) platform=riscv64; cpu=${EQUILANE_RISCV_CPU:-rva23s64,vlen=128} ;;
    esac
    mode=docker-emulated
    if [ "$platform" = "$host" ]; then cpu=; mode=docker-native; fi
}
roles="intel openpower arm riscv"
for role in $roles; do
    configure "$role"
    iidfile="$output/images/$role.id"
    if ! docker image inspect "$prefix:$role" --format '{{.Id}}' > "$iidfile" 2>/dev/null; then
        echo "Building missing $role environment" >&2
        rm -f "$iidfile"
        docker build --platform "linux/$platform" --build-arg "QEMU_CPU=$cpu" \
            --iidfile "$iidfile" --tag "$prefix:$role" "$root" || exit 2
    fi
done
run() {
    configure "$1"; shift
    image=$(cat "$output/images/$role.id")
    docker run --rm --platform "linux/$platform" \
        --mount "type=bind,src=$root,dst=/workspace,readonly" \
        --mount "type=bind,src=$output,dst=/results" -w /workspace \
        -e PYTHONPATH=/workspace/src -e PYTHONDONTWRITEBYTECODE=1 \
        -e "EQUILANE_EXECUTION_MODE=$mode" -e "EQUILANE_HOST_ARCH=$host" \
        -e "EQUILANE_IMAGE_ID=$image" -e "QEMU_CPU=$cpu" "$image" python3 -m equilane "$@"
}
if [ "$backend" != amx ]; then
    run "$comparator" extended-generate --catalog "$catalog" --output /results/vectors --count-per-case "$count" "$@" || exit 2
fi
pids=
for role in $roles; do
    if [ "$backend" = amx ]; then
        run "$role" amx-check --output "/results/native/$role" --jobs "$jobs" &
    else
        run "$role" extended-run --input /results/vectors --output "/results/native/$role" --role "$role" &
    fi
    pids="$pids $!"
done
status=0
merge_status() {
    if [ "$1" -gt 1 ]; then status=2
    elif [ "$1" -eq 1 ] && [ "$status" -eq 0 ]; then status=1
    fi
}
for pid in $pids; do
    wait "$pid" || merge_status "$?"
done
if [ "$backend" = amx ]; then
    run "$comparator" amx-report --input /results || merge_status "$?"
else
    run "$comparator" extended-report --input /results || merge_status "$?"
fi
exit "$status"
