"""Regression tests for the independent GCC PowerPC division diagnostic."""
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

from equilane.errors import ValidationError

ROOT = Path(__file__).resolve().parents[1]
probe = runpy.run_path(str(ROOT / "tools/compare_gcc_division.py"))


def request(element, one):
    count = 4 if element == "f32" else 2
    zero = "0x0"
    return probe["encode"]({
        "case_id": f"sse2.div.{element}x{count}.default",
        "environment": {"fp_mode": "ieee", "rounding": "nearest_even"},
        "operands": {"a": {"lanes": [one] + [zero] * (count - 1)},
                     "b": {"lanes": [zero] + [one] * (count - 1)}},
    })


class GCCDivisionTests(unittest.TestCase):
    def test_decode_keeps_flag_sets_and_nan_signs(self):
        raw = bytes([1, 0, 0, 1, 1]) + bytes.fromhex("0000c0ff0000c07f") + bytes(8)
        result = probe["decode"](raw, 4)
        self.assertEqual(result["fp_exceptions"], ["invalid", "underflow", "inexact"])
        self.assertEqual(result["return"]["lanes"][:2], ["0xffc00000", "0x7fc00000"])
        for malformed in (raw[1:], bytes([2]) + raw[1:], raw + bytes(1)):
            with self.assertRaises(ValidationError):
                probe["decode"](malformed, 4)

    @unittest.skipUnless(sys.platform == "linux" and platform.machine() == "ppc64le" and shutil.which("gcc"),
                         "requires the GCC PowerPC intrinsic headers")
    def test_installed_gcc_headers_both_precisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / "probe"
            subprocess.run(["gcc", *probe["OPTIONS"], probe["SOURCE"], "-lm", "-o", executable],
                           check=True, timeout=120)
            payload = request("f32", "0x3f800000") + request("f64", "0x3ff0000000000000")
            result = subprocess.check_output([executable], input=payload, timeout=30)
            for raw, size, infinity in ((result[:21], 4, "0x7f800000"), (result[21:], 8, "0x7ff0000000000000")):
                observed = probe["decode"](raw, size)
                self.assertEqual(observed["fp_exceptions"], ["divide-by-zero"])
                self.assertEqual(observed["return"]["lanes"][0], infinity)
            self.assertEqual(subprocess.run([executable], input=payload[:-1], capture_output=True, timeout=30).returncode, 2)
