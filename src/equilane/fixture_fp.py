"""Model nearest-even flags for the portable fixture, independent of the oracle.

This never reads host exception registers. Native results come only from C.
"""
from fractions import Fraction
import math
import operator

from .casepack_families import _float_from_bits, _signed
from .records import FP_EXCEPTION_ORDER


def _values(item):
    return [int(bits, 16) for bits in (item["lanes"] if "lanes" in item else [item["bits"]])]


def _exceptional_nan(element, bits):
    exponent, quiet = ((0x7F800000, 0x00400000) if element == "f32" else
                       (0x7FF0000000000000, 0x0008000000000000))
    return (bits & exponent) == exponent and not bits & quiet and bits & (quiet - 1)


def _rounded_flags(target, exact, result):
    rounded = _float_from_bits(target, result)
    if math.isinf(rounded):
        return {"overflow", "inexact"}
    if rounded == exact:
        return set()
    minimum = 2.0 ** (-126 if target == "f32" else -1022)
    return {"underflow", "inexact"} if abs(rounded) < minimum else {"inexact"}


def _lane_flags(op, source, target, bits, result):
    if source.startswith("i"):
        return _rounded_flags(target, _signed(bits[0], int(source[1:])), result)
    values = [_float_from_bits(source, value) for value in bits]
    x = values[0]
    if target.startswith("i") and op in ("cvt", "cvtt"):
        if not math.isfinite(x):
            return {"invalid"}
        n = math.trunc(x) if op == "cvtt" else round(x)
        limit = 1 << (int(target[1:]) - 1)
        if not -limit <= n < limit:
            return {"invalid"}
        return {"inexact"} if x != n else set()
    if any(math.isnan(value) for value in values):
        signaling = any(_exceptional_nan(source, value) for value in bits)
        quiet = op in ("cmpeq", "cmpneq", "cmpord", "cmpunord")
        if signaling or op in ("min", "max") or op.startswith("comi") or (op.startswith("cmp") and not quiet):
            return {"invalid"}
        return set()
    if op.startswith(("cmp", "comi")) or op in ("min", "max"):
        return set()
    if op == "cvt":
        return set() if math.isinf(x) else _rounded_flags(target, Fraction(x), result)
    if op == "sqrt":
        if x < 0:
            return {"invalid"}
        if math.isinf(x):
            return set()
        root = Fraction(_float_from_bits(target, result))
        return {"inexact"} if root * root != x else set()
    y = values[1]
    if op == "div" and y == 0:
        if x == 0:
            return {"invalid"}
        return set() if math.isinf(x) else {"divide-by-zero"}
    if math.isinf(x) or math.isinf(y):
        return {"invalid"} if math.isnan(_float_from_bits(target, result)) else set()
    operation = {"add": operator.add, "sub": operator.sub, "mul": operator.mul, "div": operator.truediv}[op]
    return _rounded_flags(target, operation(Fraction(x), Fraction(y)), result)


def model_flags(case, record, observed):
    op = case.id.split(".")[1]
    args = case.signature["arguments"]
    if op in ("cvt", "cvtt"):
        args = args[-1:]  # The other operand only supplies preserved lanes.
    source = args[0]["element"]
    target = observed["return"]["element"]
    operands = [_values(record["operands"][arg["name"]]) for arg in args]
    returned = _values(observed["return"])
    count = 1 if case.id.endswith(".scalar") else min(len(operands[0]), len(returned))
    flags = set()
    for i in range(count):
        flags.update(_lane_flags(op, source, target, [v[i] for v in operands], returned[i]))
    return [flag for flag in FP_EXCEPTION_ORDER if flag in flags]
