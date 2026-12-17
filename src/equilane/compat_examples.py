"""Build and run the same SSE application with native or compatibility headers."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import re
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory

from .canonical import (
    atomic_write, dump_bytes, read_canonical_json, remove_completion_marker, sha256_file,
)
from .errors import EquiLaneError, RunnerError, ValidationError
from .native_codegen import BLOCKS, native_compile_flags
from .records import FP_EXCEPTION_ORDER
from .targets import TARGETS

SOURCE = Path("examples/compat/intrinsics.c")
HEADERS = ("xmmintrin.h", "emmintrin.h", "immintrin.h")
COMPAT_HEADERS = (*HEADERS, "equilane_sse.h", "equilane_types.h")
OPERATIONS = {"div_ps": 4, "cmpeq_sd": 2, "shuffle_ps": 4, "add_epi32": 4, "sqrt_sd": 2}
ORDERS = {"sse-first": [], "umbrella-first": ["-include", "immintrin.h"]}
DYNAMIC_SHUFFLE = """\
#include <xmmintrin.h>
__m128 bad_shuffle(__m128 a, __m128 b, int selector) {
    return _mm_shuffle_ps(a, b, selector);
}
"""


def _observations(text: str) -> dict:
    rows = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[0] not in OPERATIONS or fields[0] in rows:
            raise ValidationError("unknown, duplicate or missing application observation")
        key, flags, *bits = fields
        count = OPERATIONS[key]
        if not re.fullmatch("[01]{5}", flags) or len(bits) != count or any(
            not re.fullmatch(rf"0x[0-9a-f]{{{32 // count}}}", value) for value in bits
        ):
            raise ValidationError(f"invalid application result for {key}")
        rows[key] = {
            "bits": bits,
            "fp_exceptions": [flag for flag, bit in zip(FP_EXCEPTION_ORDER, flags, strict=True) if bit == "1"],
        }
    if rows.keys() != OPERATIONS.keys():
        raise ValidationError("incomplete application output")
    return rows


def _native_inputs(native: Path, role: str) -> tuple[str, dict[Path, str]]:
    evidence = read_canonical_json(native / "native-build-evidence.json")
    build = native / "build"
    binary_hash = sha256_file(build / f"libequilane_{role}.so")
    if (evidence.get("artifact_type") != "equilane.native-build" or evidence.get("schema_version") != 1
            or evidence.get("role") != role or evidence.get("binary_sha256") != binary_hash):
        raise ValidationError("native build identity differs from the requested application target")
    if role == "intel":
        return binary_hash, {}  # The reference caller uses the compiler's intrinsics directly.
    units = evidence.get("build_units")
    if not isinstance(units, list) or not all(isinstance(unit, dict) for unit in units):
        raise ValidationError("missing native build units")
    objects = {}
    for block in BLOCKS:
        name = f"sut.{block}"
        matching = [unit for unit in units if unit.get("id") == name]
        path = build / f"{name}.o"
        digest = sha256_file(path)
        if len(matching) != 1 or matching[0].get("kind") != "sut" or matching[0].get("object_sha256") != digest:
            raise ValidationError(f"unauthenticated application object {name}")
        objects[path] = digest
    return binary_hash, objects


def _run(argv, *, negative=False):
    process = subprocess.run(argv, input=DYNAMIC_SHUFFLE if negative else "", capture_output=True,
                             text=True, timeout=120)
    if negative:
        if process.returncode == 1 and re.search(r"error:.*(?:constant|immediate)", process.stderr, re.I):
            return
        raise RunnerError(f"expected an immediate-operand diagnostic for _mm_shuffle_ps\n{process.stderr[-2000:]}")
    if process.returncode:
        raise RunnerError(f"{argv[0]} exited with {process.returncode}\n{process.stderr[-2000:]}")
    return process.stdout


def _headers(depfile: Path, directory: Path, expected=HEADERS) -> dict[str, str]:
    # Use the compiler's actual dependency graph to detect accidental header fallback.
    paths = shlex.split(depfile.read_text().replace("\\\n", " "))[1:]
    resolved = {Path(item).resolve() for item in paths if Path(item).name in COMPAT_HEADERS}
    if resolved != {(directory / name).resolve() for name in expected}:
        raise ValidationError("application did not include the expected SSE headers")
    return {name: sha256_file(directory / name) for name in expected}


def run_examples(role: str, native: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    marker = output / "examples.json"
    remove_completion_marker(marker)
    if platform.system() != "Linux" or platform.machine() != TARGETS[role].architecture or sys.byteorder != "little":
        raise RunnerError(f"run the {role} application on Linux/{TARGETS[role].architecture} little-endian")
    native_hash, objects = _native_inputs(native, role)
    root = Path(os.environ.get("EQUILANE_PROJECT_ROOT", Path.cwd())).resolve()
    source = root / SOURCE
    compiler = _run(["clang", "--version"]).splitlines()[0]
    common = ["clang", *(flag for flag in native_compile_flags(role) if not flag.startswith("-O"))]
    launcher = []
    if role == "intel":
        headers = Path(_run(["clang", "-print-resource-dir"]).strip()) / "include"
        if os.environ.get("EQUILANE_QEMU_X86_64") == "1":
            launcher = ["/usr/local/bin/qemu-x86_64"]
    else:
        headers = root / "include/equilane/compat"
        common += ["-I", str(headers)]
    report = {
        "artifact_type": "equilane.compat-examples", "schema_version": 1, "role": role,
        "source_sha256": sha256_file(source), "native_binary_sha256": native_hash,
        "header_mode": "compiler" if role == "intel" else "compat",
        "linked_objects": {path.stem: digest for path, digest in objects.items()},
        "compiler": compiler, "runner": launcher[0] if launcher else "direct", "runs": [],
    }
    with TemporaryDirectory(prefix="equilane-application-") as build:
        for optimization in ("O0", "O2"):
            for order, includes in ORDERS.items():
                prefix = [*common, f"-{optimization}", *includes]
                executable = Path(build) / f"{order}-{optimization}"
                deps = executable.with_suffix(".d")
                _run([*prefix, "-MD", "-MF", deps, source, *objects, "-lm", "-o", executable])
                header_hashes = _headers(deps, headers, HEADERS if role == "intel" else COMPAT_HEADERS)
                _run([*prefix, "-x", "c", "-fsyntax-only", "-"], negative=True)
                rows = _observations(_run([*launcher, executable]))
                report["runs"].append({
                    "optimization": optimization, "include_order": order,
                    "binary_sha256": sha256_file(executable), "header_sha256": header_hashes,
                    "observations": rows, "guards_intact": True, "rejected_dynamic_shuffle": True,
                })
    atomic_write(marker, dump_bytes(report, newline=True))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=TARGETS, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = run_examples(**vars(args))
    except (EquiLaneError, OSError, subprocess.TimeoutExpired) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(f"{args.role} application completed {len(report['runs'])} builds in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
