"""FP16 packed arithmetic ports using integer-based IEEE SoftFloat.

All 117 API names correspond to real Intel AVX-512 FP16 intrinsics. Native
Intel reference code is guarded; software arithmetic is never its substitute.
Only non-immediate packed arithmetic/FMA forms are implemented here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

from .simde_codegen import ABI_VERSION, STATUS, fp_wrapper_source, read_guide
from .softfloat import SOFTFLOAT_CONTEXT_SOURCE, VENDOR, validate_softfloat

BINARY_OPS = ("add", "sub", "mul", "div")
FUSED_OPS = ("fmadd", "fnmadd", "fmsub", "fnmsub", "fmaddsub", "fmsubadd")
OPS = (*BINARY_OPS, "sqrt", *FUSED_OPS)
PATTERN = re.compile(r"_mm(256|512)?_(?:(mask3|maskz|mask)_)?(" + "|".join(OPS) + r")_ph\Z")
ARTIFACT = "equilane.softfloat-fp16-candidates"


def _parameters(operation, mode):
    fused = operation in FUSED_OPS
    operands = ["a", "b", "c"] if fused else ["a"] if operation == "sqrt" else ["a", "b"]
    if mode == "mask":
        return ["a", "k", "b", "c"] if fused else ["src", "k", *operands]
    if mode == "maskz":
        return ["k", *operands]
    if mode == "mask3":
        if not fused:
            raise ValueError("mask3 requires FMA")
        return [*operands, "k"]
    return operands


def _type(ctype, size, kind):
    return {"guide_type": ctype, "intel_type": ctype, "portable_type": ctype,
            "byte_length": size, "kind": kind}


def _record(name, ordinal):
    match = PATTERN.fullmatch(name)
    if not match:
        raise ValueError("unknown FP16 arithmetic API")
    width, mode, operation = int(match[1] or 128), match[2] or "none", match[3]
    lanes = width // 16
    vector = _type(f"__m{width}h", width // 8, "vector")
    mask = _type(f"__mmask{lanes}", lanes // 8, "mask")
    arguments = []
    offset = 0
    for parameter in _parameters(operation, mode):
        layout = mask if parameter == "k" else vector
        arguments.append({"name": parameter, **layout,
                          "element_type": "MASK" if parameter == "k" else "FP16", "offset": offset})
        offset += layout["byte_length"]
    return {
        "name": name, "ordinal": ordinal, "operation": operation, "mask_mode": mode,
        "lane_count": lanes, "technology": "AVX-512",
        "cpuid": ["AVX512_FP16"] + (["AVX512VL"] if width < 512 else []),
        "intel_target_features": ["avx512fp16"] + (["avx512vl"] if width < 512 else []),
        "categories": ["Arithmetic"], "arguments": arguments, "return": vector,
        "input_byte_length": offset, "output_byte_length": width // 8,
        "status": "source_implementation_not_execution_evidence",
    }


def _catalog(names, guide):
    source = validate_softfloat()
    records = [_record(name, index) for index, name in enumerate(names)]
    return {
        "schema_version": 1, "artifact_type": ARTIFACT, "language": "en", "abi_version": ABI_VERSION,
        "scope": "117 non-immediate packed FP16 arithmetic and FMA APIs, with merge, zero and mask3 forms. Half values cross the ABI as raw bits. This is an implementation catalog, not conformance evidence.",
        "byte_order": "little", "input_layout": "Arguments concatenated in signature order without padding.",
        "intel_reference": "Actual AVX-512 FP16 intrinsic behind a CPU guard; never SoftFloat.",
        "portable_backend": "Berkeley SoftFloat integer IEEE FP16 with 8086-SSE NaN specialization.",
        "statuses": STATUS.copy(), "guide": guide, "softfloat_commit": source["commit"],
        "softfloat_manifest_sha256": hashlib.sha256((VENDOR / "provenance.json").read_bytes()).hexdigest(),
        "candidate_count": len(records), "intrinsics": records,
    }


def build_catalog(archive):
    nodes, guide = read_guide(archive)
    names = sorted({node.get("name") for node in nodes if PATTERN.fullmatch(node.get("name", ""))})
    return _catalog(names, guide)


def validate_catalog(catalog):
    if not isinstance(catalog, dict) or catalog.get("artifact_type") != ARTIFACT:
        raise ValueError("invalid FP16 catalog type")
    records = catalog.get("intrinsics")
    if not isinstance(records, list) or not records or any(
        not isinstance(record, dict) or not isinstance(record.get("name"), str) for record in records
    ):
        raise ValueError("invalid FP16 catalog records")
    names = [record["name"] for record in records]
    if names != sorted(set(names)):
        raise ValueError("FP16 catalog names are not ordered and unique")
    pinned = json.loads((Path(__file__).parent / "data/intel-intrinsics.json").read_text())["provenance"]
    guide = {key: pinned[key] for key in (
        "version", "date", "offline_archive_sha256", "data_js_sha256", "decoded_xml_sha256"
    )}
    # Compare types too: True must never stand for ordinal 1 or an ABI status.
    expected = _catalog(names, guide)
    if json.dumps(catalog, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("FP16 API contract or source identity changed")
    return {"generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "softfloat_manifest_sha256": catalog["softfloat_manifest_sha256"]}


def generate_source(catalog, names, *, role):
    validate_catalog(catalog)
    indexed = {record["name"]: record for record in catalog["intrinsics"]}
    if not names or len(names) != len(set(names)) or any(name not in indexed for name in names):
        raise ValueError("invalid FP16 selection")
    records = [indexed[name] for name in names]
    if role == "intel":
        return _native_source(records)
    if role != "portable":
        raise ValueError("invalid FP16 role")
    return "\n".join([
        "/* FP16 ports: integer IEEE arithmetic, not Intel execution evidence. */",
        "#include <string.h>", SOFTFLOAT_CONTEXT_SOURCE, _LANE_HELPERS,
        *(_portable_function(record) for record in records),
        _dispatch(records, native=False), _PORTABLE_WRAPPER,
    ])


_LANE_HELPERS = r"""
static float16_t read_half(const uint8_t *p) {
    float16_t value;
    memcpy(&value.v, p, 2);
    return value;
}

/* Negate numeric operands without rewriting propagated NaN payloads or signs. */
static float16_t negate_number(float16_t value) {
    if ((value.v & 0x7fffU) <= 0x7c00U) value.v ^= 0x8000U;
    return value;
}
"""


def _lane_expression(operation):
    if operation in BINARY_OPS:
        return f"f16_{operation}(a, b)"
    if operation == "sqrt":
        return "f16_sqrt(a)"
    product = "negate_number(a)" if operation in ("fnmadd", "fnmsub") else "a"
    addend = {
        "fmsub": "negate_number(c)",
        "fnmsub": "negate_number(c)",
        "fmaddsub": "lane & 1U ? c : negate_number(c)",
        "fmsubadd": "lane & 1U ? negate_number(c) : c",
    }.get(operation, "c")
    return f"f16_mulAdd({product}, b, {addend})"


def _portable_function(record):
    mode, lanes = record["mask_mode"], record["lane_count"]
    offsets = {argument["name"]: argument["offset"] for argument in record["arguments"]}
    lines = [f"static int port_{record['ordinal']}(const uint8_t *input, uint8_t *output) {{"]
    if mode != "none":
        lines.extend(["    uint32_t mask = 0;",
                      f"    memcpy(&mask, input + {offsets['k']}, {lanes // 8});"])
    lines.append(f"    for (unsigned lane = 0; lane < {lanes}; ++lane) {{")
    if mode != "none":
        lines.append("        if (!((mask >> lane) & 1U)) {")
        if mode == "maskz":
            lines.append("            memset(output + 2*lane, 0, 2);")
        else:
            merge = "c" if mode == "mask3" else "src" if "src" in offsets else "a"
            lines.append(f"            memcpy(output + 2*lane, input + {offsets[merge]} + 2*lane, 2);")
        lines.extend(["            continue;", "        }"])
    for parameter in ("a", "b", "c"):
        if parameter in offsets:
            lines.append(f"        float16_t {parameter} = read_half(input + {offsets[parameter]} + 2*lane);")
    lines.extend([f"        float16_t result = {_lane_expression(record['operation'])};",
                  "        memcpy(output + 2*lane, &result.v, 2);", "    }", "    return 0;", "}"])
    return "\n".join(lines)


_PORTABLE_WRAPPER = r"""
int equilane_ext_call_with_flags(uint32_t op, const uint8_t *input, uint64_t input_size,
                                 uint8_t *output, uint64_t output_size, uint32_t *flags) {
    if (!flags) return 2;
    equilane_float_context saved = begin_float(softfloat_round_near_even);
    int status = equilane_ext_invoke(op, input, input_size, output, output_size);
    uint32_t raised = end_float(saved);
    if (status == 0) *flags = raised;
    return status;
}
int equilane_ext_call(uint32_t op, const uint8_t *input, uint64_t input_size,
                      uint8_t *output, uint64_t output_size) {
    uint32_t flags;
    return equilane_ext_call_with_flags(op, input, input_size, output, output_size, &flags);
}
"""


def _dispatch(records, *, native):
    """Validate the same packed byte layout before either implementation runs."""
    prefix = "half_native" if native else "port"
    lines = ["static int equilane_ext_invoke(uint32_t operation, const uint8_t *input, uint64_t input_size,",
             "                               uint8_t *output, uint64_t output_size) {",
             "    switch (operation) {"]
    for record in records:
        lines.extend([f"    case {record['ordinal']}:",
                      f"        if (input_size != {record['input_byte_length']} || "
                      f"output_size != {record['output_byte_length']} || !input || !output) return 2;"])
        if native:
            guard = " && ".join(f'__builtin_cpu_supports("{feature}")'
                                for feature in record["intel_target_features"])
            lines.extend(["        __builtin_cpu_init();", f"        if (!({guard})) return 3;"])
        lines.append(f"        return {prefix}_{record['ordinal']}(input, output);")
    lines.extend(["    default: return 1;", "    }", "}"])
    return "\n".join(lines)


def _native_source(records):
    """Keep native FP16 instructions behind a baseline pointer-ABI guard."""
    lines = ["/* Actual Intel FP16 intrinsics; never the SoftFloat implementation. */",
             "#include <stdint.h>", "#include <stddef.h>", "#include <string.h>",
             "#include <fenv.h>", "#include <immintrin.h>", "#pragma STDC FENV_ACCESS ON"]
    for record in records:
        features = ",".join(record["intel_target_features"])
        lines.extend([f'__attribute__((target("{features}"),noinline))',
                      f"static int half_native_{record['ordinal']}(const uint8_t *input, uint8_t *output) {{"])
        for index, argument in enumerate(record["arguments"]):
            lines.extend([f"    {argument['intel_type']} a{index};",
                          f'    _Static_assert(sizeof(a{index}) == {argument["byte_length"]}, "argument width");',
                          f"    memcpy(&a{index}, input + {argument['offset']}, sizeof(a{index}));"])
        args = ", ".join(f"a{index}" for index in range(len(record["arguments"])))
        lines.extend([f"    {record['return']['intel_type']} result = {record['name']}({args});",
                      f'    _Static_assert(sizeof(result) == {record["output_byte_length"]}, "result width");',
                      "    memcpy(output, &result, sizeof(result));", "    return 0;", "}"])
    lines.extend([_dispatch(records, native=True), fp_wrapper_source()])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guide-archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(build_catalog(args.guide_archive), indent=2) + "\n")
