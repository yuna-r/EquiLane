"""Lane-independent packed mask adapters over audited SIMDe base kernels."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from typing import Any

from .simde_codegen import (ABI_VERSION, FEATURES, ROOT, STATUS, VENDOR, _digest, _intel_features,
                            _type, alias_index, fp_wrapper_source, read_guide, verify_vendor)


OPERATIONS = {
    "add", "adds", "sub", "subs", "mul", "mullo", "mulhi", "div", "sqrt",
    "min", "max", "and", "or", "xor", "andnot", "abs", "avg", "fmadd",
    "fmsub", "fnmadd", "fnmsub", "fmaddsub", "fmsubadd", "sllv", "srlv",
    "srav", "rolv", "rorv", "rcp14", "rsqrt14", "getexp", "scalef",
}
ELEMENTS = {"FP32": 32, "FP64": 64, **{f"{sign}I{bits}": bits
            for sign in ("S", "U") for bits in (8, 16, 32, 64)}}


def _inactive_operand_bits(operation: str, lane_bits: int, arity: int) -> list[str]:
    """Select exact, exception-free inputs for lanes discarded after the SIMDe call."""
    words = [0] * arity
    if operation in {"div", "rcp14", "rsqrt14", "getexp"}:
        # 0 / 0 would raise invalid, and taking the reciprocal of 0 can raise
        # divide-by-zero. Use 1.0 for the divisor or unary operand instead.
        if lane_bits not in (32, 64) or arity != (2 if operation == "div" else 1):
            raise ValueError("invalid masked floating-point signature")
        words[-1] = 0x3F800000 if lane_bits == 32 else 0x3FF0000000000000
    return [f"0x{word:0{lane_bits // 4}x}" for word in words]


def build_catalog(archive: str | Path, *, vendor: str | Path = VENDOR) -> dict[str, Any]:
    entries, guide = read_guide(archive)
    aliases = alias_index(vendor)
    by_name = {entry.attrib["name"]: entry for entry in entries}
    official = json.loads((ROOT / "src/equilane/data/intel-intrinsics.json").read_text())
    existing = {row["name"] for row in official["intrinsics"].values()}
    pure = json.loads((ROOT / "contracts/simde-pure-values.json").read_text())
    existing.update(row["name"] for row in pure["intrinsics"])
    accepted = []
    excluded: dict[str, list[str]] = defaultdict(list)
    for name, entry in sorted(by_name.items()):
        if name in aliases or name in existing or not re.search(r"_maskz?_", name):
            continue
        base_name = re.sub(r"_maskz?_", "_", name)
        if base_name not in aliases or base_name not in by_name:
            continue
        base = by_name[base_name]
        operation_match = re.match(r"_mm(?:256|512)?_([^_]+)_", base_name)
        if not operation_match or operation_match.group(1) not in OPERATIONS:
            excluded["not_a_whitelisted_lane_independent_operation"].append(name)
            continue
        operation = operation_match.group(1)
        parameters = entry.findall("parameter")
        base_parameters = base.findall("parameter")
        result = entry.find("return")
        assert result is not None
        output = _type(result.attrib["type"])
        element = result.get("etype")
        if output is None or output["kind"] != "vector" or element not in ELEMENTS:
            excluded["unsupported_result_type"].append(name)
            continue
        lane_bits = ELEMENTS[element]
        if entry.get("tech") == "SVML" or any(p.get("etype") == "IMM" or "*" in p.get("type", "") for p in parameters):
            excluded["pointer_immediate_or_svml"].append(name)
            continue
        parameter_types = [_type(p.attrib["type"]) for p in parameters]
        if any(value is None for value in parameter_types):
            excluded["unsupported_parameter_type"].append(name)
            continue
        if any(_type(p.attrib["type"]) is None
               or _type(p.attrib["type"])["kind"] != "vector"
               or _type(p.attrib["type"])["byte_length"] != output["byte_length"]
               or ELEMENTS.get(p.get("etype")) != lane_bits for p in base_parameters):
            excluded["nonuniform_or_cross_lane_base_signature"].append(name)
            continue
        indices = {p.get("varname"): i for i, p in enumerate(parameters)}
        masks = [i for i, value in enumerate(parameter_types) if value["kind"] == "mask"]
        if len(masks) != 1 or any(p.get("varname") not in indices for p in base_parameters):
            excluded["unsupported_mask_or_operand_mapping"].append(name)
            continue
        lane_count = output["byte_length"] * 8 // lane_bits
        if parameter_types[masks[0]]["byte_length"] * 8 < lane_count:
            excluded["mask_too_narrow"].append(name)
            continue
        operation_text = (entry.findtext("operation") or "").strip()
        else_assignments = re.findall(r"ELSE\s+dst\[i\+\d+:i\]\s*:=\s*([^\n]+)", operation_text)
        zero_mask = "_maskz_" in name
        merge_index = None
        if zero_mask:
            if not else_assignments or any(rhs.strip() != "0" for rhs in else_assignments):
                excluded["unrecognized_zero_mask_operation"].append(name)
                continue
        else:
            matches = [re.fullmatch(r"([A-Za-z_]\w*)\[i\+\d+:i\]", rhs.strip()) for rhs in else_assignments]
            sources = {match.group(1) for match in matches if match is not None}
            if not matches or any(match is None for match in matches) or len(sources) != 1:
                excluded["unrecognized_merge_operation"].append(name)
                continue
            source = next(iter(sources))
            if source not in indices or parameter_types[indices[source]] != output:
                excluded["merge_source_type_mismatch"].append(name)
                continue
            merge_index = indices[source]
        cpuid = sorted({value.text for value in entry.findall("CPUID")})
        try:
            features = _intel_features(name, cpuid)
        except KeyError:
            excluded["unmapped_intel_feature"].append(name)
            continue
        alias = sorted(aliases[base_name], key=lambda row: (len(row["header"]), row["header"]))[0]
        if len(alias["parameters"]) != len(base_parameters):
            excluded["base_alias_arity_mismatch"].append(name)
            continue
        arguments = []
        offset = 0
        for parameter, value in zip(parameters, parameter_types):
            arguments.append({**value, "name": parameter.get("varname"),
                              "element_type": parameter.get("etype"), "offset": offset})
            offset += value["byte_length"]
        base_indices = [indices[p.get("varname")] for p in base_parameters]
        accepted.append({
            "ordinal": len(accepted), "name": name, "base_name": base_name,
            "operation": operation, "simde_header": alias["header"],
            "base_alias_parameters": alias["parameters"], "base_alias_body": alias["body"],
            "cpuid": cpuid, "intel_target_features": features,
            "arguments": arguments, "return": output, "input_byte_length": offset,
            "output_byte_length": output["byte_length"], "lane_bits": lane_bits,
            "lane_count": lane_count, "mask_argument_index": masks[0],
            "base_argument_indices": base_indices, "merge_argument_index": merge_index,
            "mask_mode": "zero" if zero_mask else "merge",
            "inactive_operand_bits": _inactive_operand_bits(operation, lane_bits, len(base_indices)),
            "guide_operation_sha256": _digest(operation_text.encode()),
            "status": "generated_adapter_not_conformance_evidence",
        })
    return {
        "schema_version": 1, "artifact_type": "equilane.simde-masked-candidates",
        "language": "en", "abi_version": ABI_VERSION, "candidate_count": len(accepted),
        "scope": "Packed lane-independent merge/zero masks over a real SIMDe base kernel. Uniform vector lane widths only; no pointer/immediate, gather/compress, scalar, cross-lane, half/BF16, or explicit-rounding form.",
        "semantics": "The Guide ELSE assignment identifies merge or zero output. Inactive operands are neutralized before calling the base kernel, then inactive result bytes are copied from the original merge source or set to zero.",
        "execution_status": "Generated C adapters require native compilation and execution evidence. A catalog row alone is not implementation completion or conformance.",
        "byte_order": "little", "statuses": STATUS,
        "guide": guide, "simde": verify_vendor(vendor),
        "excluded": {reason: {"count": len(names), "names": names} for reason, names in sorted(excluded.items())},
        "intrinsics": accepted,
    }


def _validate_packed_layout(record: dict[str, Any]) -> None:
    """Bind the byte layout and mask policy to the public intrinsic and vendor alias."""
    match = re.fullmatch(r"_mm(256|512)?_(maskz?)_([a-z0-9]+)_(ps|pd|ep[iu](8|16|32|64))", record["name"])
    if not match:
        raise ValueError("invalid masked name")
    width, mask, operation, suffix, integer_bits = match.groups()
    if (operation not in OPERATIONS or record["operation"] != operation
            or record["base_name"] != record["name"].replace(f"_{mask}_", "_")):
        raise ValueError("invalid masked base operation")
    vector_bits = int(width or 128)
    lane_bits = int(integer_bits) if integer_bits else (32 if suffix == "ps" else 64)
    lanes = vector_bits // lane_bits
    vector_suffix = {"ps": "", "pd": "d"}.get(suffix, "i")
    vector_type = _type(f"__m{vector_bits}{vector_suffix}")
    if (record["return"] != vector_type or record["output_byte_length"] != vector_bits // 8
            or record["lane_bits"] != lane_bits or record["lane_count"] != lanes):
        raise ValueError("invalid masked lane shape")

    # maskz(k, a, ...) always zeroes. mask(src, k, a, ...) merges from
    # src, while three-input mask(a, k, b, c) also uses a as operand 0.
    zero = mask == "maskz"
    mask_index = 0 if zero else 1
    operands = list(record["base_alias_parameters"])
    if operation in {"sllv", "srlv", "srav"}:
        operands = ["a", "count"]  # The Guide calls SIMDe's second parameter "count".
    names = operands.copy()
    if not zero and len(operands) < 3:
        names.insert(0, "src")
    names.insert(mask_index, "k")
    if [argument.get("name") for argument in record["arguments"]] != names:
        raise ValueError("invalid masked argument order")
    merge_index = record["merge_argument_index"]
    if (record["mask_mode"] != ("zero" if zero else "merge")
            or type(record["mask_argument_index"]) is not int or record["mask_argument_index"] != mask_index
            or (zero and merge_index is not None)
            or (not zero and (type(merge_index) is not int or merge_index != 0))):
        raise ValueError("invalid mask mode or merge source")
    indices = [names.index(name) for name in operands]
    if record["base_argument_indices"] != indices or any(type(i) is not int for i in record["base_argument_indices"]):
        raise ValueError("invalid masked argument mapping")
    if record["inactive_operand_bits"] != _inactive_operand_bits(operation, lane_bits, len(operands)):
        raise ValueError("unsafe inactive-lane neutralization")

    offset = 0
    for argument in record["arguments"]:
        if argument["name"] == "k":
            expected = _type(f"__mmask{max(8, lanes)}")
            elements = {"MASK"}
        else:
            expected = vector_type
            elements = {f"SI{lane_bits}", f"UI{lane_bits}"} if integer_bits else {f"FP{lane_bits}"}
        if (any(argument.get(k) != v for k, v in expected.items()) or argument["element_type"] not in elements
                or type(argument["offset"]) is not int or argument["offset"] != offset):
            raise ValueError("invalid masked argument type or offset")
        offset += expected["byte_length"]
    if offset != record["input_byte_length"]:
        raise ValueError("invalid masked input length")


def validate_catalog(catalog: dict[str, Any], *, vendor: str | Path = VENDOR) -> dict[str, str]:
    if catalog.get("artifact_type") != "equilane.simde-masked-candidates" or catalog.get("abi_version") != ABI_VERSION:
        raise ValueError("invalid masked catalog type or ABI")
    identity = verify_vendor(vendor)
    if catalog.get("simde") != identity:
        raise ValueError("masked catalog source identity changed")
    pinned = json.loads((Path(__file__).parent / "data/intel-intrinsics.json").read_text())["provenance"]
    for field in ("offline_archive_sha256", "data_js_sha256", "decoded_xml_sha256"):
        if catalog.get("guide", {}).get(field) != pinned[field]:
            raise ValueError("masked catalog Guide identity changed")
    aliases = alias_index(vendor)
    records = catalog["intrinsics"]
    if len(records) != catalog["candidate_count"]:
        raise ValueError("masked candidate count changed")
    names = set()
    for ordinal, record in enumerate(records):
        if type(record["ordinal"]) is not int or record["ordinal"] != ordinal or record["name"] in names:
            raise ValueError("invalid masked ordinal or duplicate name")
        names.add(record["name"])
        alias = {"header": record["simde_header"], "parameters": record["base_alias_parameters"],
                 "body": record["base_alias_body"]}
        if not any(all(value.get(k) == v for k, v in alias.items()) for value in aliases.get(record["base_name"], [])):
            raise ValueError("masked base alias differs from vendor source")
        _validate_packed_layout(record)
        if (not record["cpuid"] or any(label not in FEATURES for label in record["cpuid"])
                or record["intel_target_features"] != _intel_features(record["name"], record["cpuid"])):
            raise ValueError("masked Intel features changed")
    return {"catalog_sha256": _digest(json.dumps(catalog, sort_keys=True, separators=(",", ":")).encode()),
            "vendor_header_tree_sha256": identity["header_tree_sha256"],
            "vendor_provenance_sha256": identity["provenance_sha256"]}


def generate_source(catalog: dict[str, Any], names: list[str], *, role: str,
                    vendor: str | Path = VENDOR) -> str:
    validate_catalog(catalog, vendor=vendor)
    if role not in {"intel", "portable"}:
        raise ValueError("invalid masked role")
    indexed = {record["name"]: record for record in catalog["intrinsics"]}
    if not names or len(set(names)) != len(names) or any(name not in indexed for name in names):
        raise ValueError("unknown or duplicate masked name")
    records = [indexed[name] for name in names]
    lines = ["/* Generated lane-independent masked adapters; not conformance evidence. */",
             "#include <stdint.h>", "#include <stddef.h>", "#include <string.h>", "#include <fenv.h>",
             "#pragma STDC FENV_ACCESS ON", "#if defined(__x86_64__) || defined(__i386__)",
             "#include <xmmintrin.h>", "#elif defined(__powerpc64__)", "#include <altivec.h>", "#endif",
             "#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__",
             '#error "Masked byte ABI requires little endian"', "#endif"]
    if role == "portable":
        lines += ["#define SIMDE_NO_NATIVE", "#define SIMDE_NO_FAST_MATH", "#define SIMDE_NO_FAST_NANS",
                  "#define SIMDE_NO_FAST_CONVERSION_RANGE", "#define SIMDE_NO_FAST_ROUND_MODE",
                  '#include "simde/x86/avx512/types.h"']
        lines += [f'#include "{header}"' for header in sorted({record["simde_header"] for record in records})]
    else:
        lines += ["#if !defined(__x86_64__) && !defined(__i386__)", '#error "Intel reference requires x86"',
                  "#endif", "#include <immintrin.h>"]
    for record in records:
        ordinal = record["ordinal"]
        if role == "intel":
            features = ",".join(record["intel_target_features"])
            lines.append(f'__attribute__((target("{features}"), noinline))')
        else:
            parameters = ", ".join(record["base_alias_parameters"])
            lines.append(f'#define EQUILANE_MASK_BASE_{ordinal}({parameters}) {record["base_alias_body"]}')
        lines.append(f"static int equilane_mask_{ordinal}(const uint8_t *input, uint8_t *output) {{")
        for index, argument in enumerate(record["arguments"]):
            ctype = argument["intel_type" if role == "intel" else "portable_type"]
            lines += [f"  {ctype} a{index};", f"  memcpy(&a{index}, input + {argument['offset']}, {argument['byte_length']});"]
        ctype = record["return"]["intel_type" if role == "intel" else "portable_type"]
        if role == "intel":
            args = ", ".join(f"a{i}" for i in range(len(record["arguments"])))
            lines.append(f"  {ctype} result = {record['name']}({args});")
        else:
            size = record["output_byte_length"]
            lane_bytes = record["lane_bits"] // 8
            lines.append(f"  uint64_t mask = (uint64_t)a{record['mask_argument_index']};")
            for number, (index, neutral) in enumerate(zip(record["base_argument_indices"], record["inactive_operand_bits"])):
                neutral = int(neutral, 16)
                argtype = record["arguments"][index]["portable_type"]
                lines += [f"  {argtype} safe{number};", f"  uint8_t bytes{number}[{size}];",
                          f"  memcpy(bytes{number}, &a{index}, {size});",
                          f"  uint{record['lane_bits']}_t neutral{number} = UINT{record['lane_bits']}_C({neutral});",
                          f"  for (unsigned lane = 0; lane < {record['lane_count']}; ++lane)",
                          f"    if (!(mask & (UINT64_C(1) << lane))) memcpy(bytes{number} + lane * {lane_bytes}, &neutral{number}, {lane_bytes});",
                          f"  memcpy(&safe{number}, bytes{number}, {size});"]
            args = ", ".join(f"safe{i}" for i in range(len(record["base_argument_indices"])))
            lines += [f"  {ctype} result = EQUILANE_MASK_BASE_{ordinal}({args});",
                      f"  uint8_t result_bytes[{size}];", f"  memcpy(result_bytes, &result, {size});"]
            if record["mask_mode"] == "merge":
                lines += [f"  uint8_t merge_bytes[{size}];",
                          f"  memcpy(merge_bytes, &a{record['merge_argument_index']}, {size});"]
                update = f"memcpy(result_bytes + lane * {lane_bytes}, merge_bytes + lane * {lane_bytes}, {lane_bytes})"
            else:
                update = f"memset(result_bytes + lane * {lane_bytes}, 0, {lane_bytes})"
            lines += [f"  for (unsigned lane = 0; lane < {record['lane_count']}; ++lane)",
                      f"    if (!(mask & (UINT64_C(1) << lane))) {update};",
                      f"  memcpy(&result, result_bytes, {size});"]
        lines += [f'  _Static_assert(sizeof(result) == {record["output_byte_length"]}, "masked result size");',
                  f"  memcpy(output, &result, {record['output_byte_length']});", "  return 0;", "}"]
    lines += ["static int equilane_ext_invoke(uint32_t operation, const uint8_t *input, uint64_t input_size,",
              " uint8_t *output, uint64_t output_size) {", " switch(operation) {"]
    for record in records:
        lines += [f" case {record['ordinal']}:",
                  f"  if (input_size != {record['input_byte_length']} || output_size != {record['output_byte_length']} || !input || !output) return 2;"]
        if role == "intel":
            lines += ["  __builtin_cpu_init();", "  if (!(" + " && ".join(
                f'__builtin_cpu_supports("{feature}")' for feature in record["intel_target_features"]) + ")) return 3;"]
        lines.append(f"  return equilane_mask_{record['ordinal']}(input, output);")
    lines += [" default: return 1;", " }", "}", fp_wrapper_source(), ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guide-archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build_catalog(args.guide_archive), indent=2) + "\n")


if __name__ == "__main__":
    main()
