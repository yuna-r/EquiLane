"""Seed-independent inputs for the official nearest-even FP regressions.

The expected bits and flags live in each static CASE_YAML. These inputs go
through the same case ABI as the rest of the vectors.
"""
from __future__ import annotations

from .cases import CaseDefinition
from .development import scalar, vector


def division_operands(width: int) -> dict[str, tuple[int, int]]:
    """Low-lane witnesses shared by the official and extended packed divisions."""
    one, two, three, half, largest = {
        32: (0x3F800000, 0x40000000, 0x40400000, 0x3F000000, 0x7F7FFFFF),
        64: (0x3FF0000000000000, 0x4000000000000000, 0x4008000000000000,
             0x3FE0000000000000, 0x7FEFFFFFFFFFFFFF),
    }[width]
    return {"divide-by-zero": (one, 0), "invalid": (0, 0),
            "overflow": (largest, half), "underflow": (1, two),
            "inexact": (one, three), "exact": (one, one)}


def packed_division_inputs(width: int, lanes: int):
    """Other lanes compute 0/1. The last vector combines all five sticky flags."""
    operands = division_operands(width)
    one = operands["exact"][0]
    combined = ("invalid", "divide-by-zero", "overflow", "underflow")
    if lanes < len(combined):
        raise ValueError("packed division requires at least four lanes")
    vectors = [[pair] for pair in operands.values()]
    vectors.append([operands[name] for name in combined])
    for active in vectors:
        padded = active + [(0, one)] * (lanes - len(active))
        yield b"".join(bits.to_bytes(width // 8, "little") for vector in zip(*padded) for bits in vector)


def witnesses(case: CaseDefinition) -> dict[str, dict]:
    """Use one active lane. Extra divisor lanes are 1 to avoid accidental 0/0."""
    op = case.id.split(".")[1]
    args = case.signature["arguments"]
    target = case.signature["return"]["element"]
    source = args[-1]["element"]
    binary32 = source == "f32"
    one = 0x3F800000 if binary32 else 0x3FF0000000000000
    two = 0x40000000 if binary32 else 0x4000000000000000
    inf = 0x7F800000 if binary32 else 0x7FF0000000000000
    sign = 1 << (31 if binary32 else 63)
    half = 0x3F000000 if binary32 else 0x3FE0000000000000
    largest = inf - 1
    snan = inf + 1
    values: dict[str, tuple[int, ...]] = {}

    if op in ("add", "sub"):
        negate = sign if op == "sub" else 0
        values = {
            "invalid": (snan, one),
            "overflow": (largest, largest ^ negate),
            "inexact": (one, (0x33C00000 if binary32 else 0x3CA8000000000000) ^ negate),
        }
    elif op == "mul":
        values = {"invalid": (snan, one), "overflow": (largest, two),
                  "underflow": (1, half),
                  "inexact": (one + 1, one + 1)}
    elif op == "div":
        values = division_operands(32 if binary32 else 64)
    elif op == "sqrt":
        values = {"invalid": (sign | one,), "inexact": (two,)}
    elif op.startswith(("cmp", "comi")) or op in ("max", "min"):
        values = {"invalid": (snan, one)}
    elif op in ("cvt", "cvtt"):
        if source.startswith("i"):
            # All signed 32-bit integers are representable in binary64.
            values = ({"exact": (0x7FFFFFFF,)} if source == "i32" and target == "f64"
                      else {"inexact": ((1 << (24 if target == "f32" else 53)) + 1,)})
        elif target.startswith("i"):
            values = {"invalid": (inf,), "inexact": (one + (1 << (22 if binary32 else 51)),)}
        elif target == "f32":
            values = {"invalid": (snan,), "overflow": (largest,), "underflow": (1,),
                      "inexact": (one + 1,)}
        else:
            values = {"invalid": (snan,)}

    records = {}
    for label, inputs in values.items():
        if len(inputs) < len(args):
            # Scalar conversion preserves the high lanes of the destination.
            inputs = (0, *inputs)
        operands = {}
        for arg, low in zip(args, inputs, strict=True):
            name = arg["name"]
            if arg["type"] == "scalar":
                operands[name] = scalar(arg["element"], low)
            else:
                fill = one if op == "div" and name == "b" else 0
                operands[name] = vector(arg["element"], (low,) + (fill,) * (arg["lanes"] - 1))
        records[f"fp-{label}.v1"] = {
            "environment": {"rounding": "nearest_even", "fp_mode": "ieee"},
            "operands": operands,
            "generation": {"class": "boundary"},
        }
    if case.id == "sse2.div.f32x4.default":
        # Each lane contributes a different exception. The two range errors
        # also raise inexact. All five sticky flags must survive the vector.
        records["fp-all.v1"] = {
            "environment": {"rounding": "nearest_even", "fp_mode": "ieee"},
            "operands": {"a": vector("f32", (0, one, largest, 1)),
                         "b": vector("f32", (0, 0, half, two))},
            "generation": {"class": "boundary"},
        }
    return records
