"""Verify lane masks and suppressed exceptions in actual generated C."""

from __future__ import annotations

import copy
import ctypes
import json
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from equilane.simde_masked import _validate_packed_layout, generate_source, validate_catalog


class MaskedCodegenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((ROOT / "contracts/simde-masked.json").read_text())
        cls.records = {r["name"]: r for r in cls.catalog["intrinsics"]}

    def test_catalog_binds_masks_to_the_real_alias_and_feature_guard(self):
        row = self.records["_mm256_mask_div_ps"]
        for change in ({"base_alias_body": "bad()"}, {"cpuid": [], "intel_target_features": []},
                       {"operation": "mul", "inactive_operand_bits": ["0x00000000", "0x00000000"]}):
            changed = copy.deepcopy(self.catalog)
            changed["intrinsics"][row["ordinal"]].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_catalog(changed)

    def test_unsafe_neutralization_and_wrong_mask_modes_are_rejected(self):
        row = self.records["_mm256_mask_div_ps"]
        for change in (
            {"inactive_operand_bits": [0, 0]},
            {"inactive_operand_bits": ["0x0", "0x3f800000"]},
            {"inactive_operand_bits": ["0x00000000", "0x00000000"]},
            {"mask_mode": "zero"}, {"mask_argument_index": 100}, {"mask_argument_index": True},
            {"merge_argument_index": 2}, {"base_argument_indices": [3, 2]},
            {"base_argument_indices": [2, 2]}, {"base_argument_indices": [2]},
            {"arguments": [*row["arguments"][:2], *reversed(row["arguments"][2:])]},
            {"lane_count": 4, "lane_bits": 64},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                _validate_packed_layout(row | change)

    def test_fused_and_zero_masks_cannot_select_another_merge_source(self):
        for name, index in (("_mm256_mask_fmadd_ps", 3), ("_mm_maskz_div_pd", 1)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                _validate_packed_layout(self.records[name] | {"merge_argument_index": index})

    def compile_adapters(self, role, names):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        source = Path(temporary.name) / "masked.c"
        library = source.with_suffix(".so")
        source.write_text(generate_source(self.catalog, names, role=role))
        build = subprocess.run(["clang", "-std=c11", "-O2", "-ffp-model=strict", "-shared", "-fPIC",
            "-I", str(ROOT / "vendor/simde"), str(source), "-lm", "-o", str(library)],
            text=True, capture_output=True)
        self.assertEqual(build.returncode, 0, build.stderr)
        call = ctypes.CDLL(str(library)).equilane_ext_call_with_flags
        call.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint64,
                         ctypes.c_void_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint32)]
        call.restype = ctypes.c_int
        return call

    def execute(self, call, row, values):
        def encode(argument):
            value = values[argument["name"]]
            if argument["name"] == "k":
                return value.to_bytes(argument["byte_length"], "little")
            return b"".join(word.to_bytes(row["lane_bits"] // 8, "little") for word in value)

        raw = b"".join(encode(a) for a in row["arguments"])
        self.assertEqual(len(raw), row["input_byte_length"])
        out = ctypes.create_string_buffer(row["output_byte_length"])
        flags = ctypes.c_uint32(0xFFFFFFFF)
        status = call(row["ordinal"], raw, len(raw), out, len(out), ctypes.byref(flags))
        return status, out.raw, flags.value

    @staticmethod
    def example(row, mask):
        """Use exact active operations and lane-specific poison in inactive operands."""
        bits, lanes = row["lane_bits"], row["lane_count"]
        op = row["operation"]
        if row["name"].endswith(("_ps", "_pd")):
            def fp(value):
                return int.from_bytes(struct.pack("<f" if bits == 32 else "<d", value), "little")

            a, b = fp(4), fp(2)
            answers = {"div": fp(2), "sqrt": fp(2), "rcp14": fp(0.25), "mul": fp(8),
                       "max": a, "min": b, "sub": fp(2), "andnot": ~a & b, "or": a | b, "xor": a ^ b,
                       "fmadd": fp(10), "fmsub": fp(6), "fnmadd": fp(-6), "fnmsub": fp(-10)}
            poison = fp(float("inf")) + 1  # signaling NaN
        else:
            a, b = (1 << (bits - 2)) + 3, 5
            limit = (1 << bits) - 1
            answers = {"max": a, "min": b, "sub": a - b, "subs": a - b,
                       "mulhi": (a * b) >> bits, "mullo": (a * b) & limit,
                       "sllv": (a << b) & limit, "srlv": a >> b}
            poison = 0x80

        values = {"k": mask, "src": [poison + 64 + lane for lane in range(lanes)]}
        for key, word in (("a", a), ("b", b), ("c", b), ("count", b)):
            values[key] = [word if mask & (1 << lane) else
                           0 if op == "div" and key == "b" else poison + lane for lane in range(lanes)]
        if "_maskz_" in row["name"]:
            merge = [0] * lanes
        else:
            merge = values[row["arguments"][0]["name"]]
        expected = [answers[op] if mask & (1 << lane) else merge[lane] for lane in range(lanes)]
        return values, b"".join(word.to_bytes(bits // 8, "little") for word in expected)

    @unittest.skipUnless(shutil.which("clang"), "requires Clang")
    def test_inactive_snan_divzero_and_merge_source_are_bit_exact(self):
        self.assertEqual(len(self.records), 233)
        roles = ["portable", "intel"] if platform.machine() in {"x86_64", "AMD64"} else ["portable"]
        for role in roles:
            call = self.compile_adapters(role, list(self.records))
            for name, row in self.records.items():
                lanes = row["lane_count"]
                alternate = sum(1 << i for i in range(0, lanes, 2))
                # Include the highest valid lane and set only ignored high bits on short vectors.
                masks = [0, alternate, 1 << (lanes - 1)]
                if lanes < 8:
                    masks.append(0x100 - (1 << lanes))
                for mask in masks:
                    with self.subTest(role=role, name=name, mask=mask):
                        values, expected = self.example(row, mask)
                        status, actual, flags = self.execute(call, row, values)
                        self.assertIn(status, (0, 3) if role == "intel" else (0,))
                        if status == 0:
                            self.assertEqual(actual, expected)
                        self.assertEqual(flags, 0, "inactive lanes must not raise FP exceptions")

    @unittest.skipUnless(shutil.which("clang"), "requires Clang")
    def test_only_enabled_division_lanes_contribute_exceptions(self):
        row = self.records["_mm_maskz_div_pd"]
        call = self.compile_adapters("portable", [row["name"]])
        # The same 1/0 and 0/0 inputs must raise different exception sets solely by mask.
        for mask, expected in ((0, 0), (1, 2), (2, 1), (3, 3), (0xfc, 0)):
            with self.subTest(mask=mask):
                values = {"k": mask, "a": [0x3ff0000000000000, 0], "b": [0, 0]}
                status, _, flags = self.execute(call, row, values)
                self.assertEqual((status, flags), (0, expected))


if __name__ == "__main__":
    unittest.main()
