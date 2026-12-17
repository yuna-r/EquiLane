"""Exercise the public SSE caller, its build provenance, and failure paths."""
from __future__ import annotations

import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from equilane import compat_examples as examples
from equilane.canonical import dump_bytes, read_canonical_json, sha256_file
from equilane.errors import RunnerError, ValidationError
from equilane.native_codegen import BLOCKS
from equilane.targets import TARGETS

ROOT = Path(__file__).resolve().parents[1]
ROLE = next((role for role, target in TARGETS.items() if target.architecture == platform.machine()), None)
OUTPUT = """\
div_ps 01001 0x40800000 0x7f800000 0x80000000 0x3eaaaaab
shuffle_ps 00000 0x41000000 0x80000000 0x40000000 0x40400000
cmpeq_sd 00000 0xffffffffffffffff 0x7ff0000000000042
sqrt_sd 00000 0x4008000000000000 0x4059400000000000
add_epi32 00000 0x00000000 0x80000000 0x7fffffff 0x0000002f
"""


class ApplicationExamples(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.native = self.root / "native"
        self.build = self.native / "build"
        self.build.mkdir(parents=True)
        self.output = self.root / "out"

    def test_output_preserves_signed_zero_nan_payload_and_flags(self):
        rows = examples._observations(OUTPUT)
        self.assertEqual(rows["div_ps"]["bits"][2], "0x80000000")
        self.assertEqual(rows["div_ps"]["fp_exceptions"], ["divide-by-zero", "inexact"])
        self.assertEqual(rows["cmpeq_sd"]["bits"][1], "0x7ff0000000000042")
        self.assertEqual(rows["cmpeq_sd"]["fp_exceptions"], [])
        changed = examples._observations(OUTPUT.replace("cmpeq_sd 00000", "cmpeq_sd 10000"))
        self.assertEqual(changed["cmpeq_sd"]["fp_exceptions"], ["invalid"])

    def test_incomplete_or_malformed_output_fails_closed(self):
        for output in (OUTPUT.split("\n", 1)[1], OUTPUT * 2, OUTPUT.replace("01001", "02001"),
                       OUTPUT.replace("0x7ff0000000000042", "0x7ff00000"), OUTPUT + "unexpected\n"):
            with self.subTest(output=output), self.assertRaises(ValidationError):
                examples._observations(output)

    def test_failed_compile_must_specifically_reject_nonconstant_selector(self):
        for status, stderr in ((0, ""), (1, "error: missing header"), (-11, "error: expected constant")):
            result = subprocess.CompletedProcess(["clang"], status, "", stderr)
            with patch("subprocess.run", return_value=result), self.assertRaises(RunnerError):
                examples._run(["clang"], negative=True)

    def test_mixed_headers_are_rejected(self):
        path = self.root / "example.d"
        path.write_text("example: xmmintrin.h emmintrin.h /somewhere/else/immintrin.h\n")
        with self.assertRaisesRegex(ValidationError, "headers"):
            examples._headers(path, Path.cwd())

    def test_modified_link_inputs_and_stale_success_are_rejected(self):
        library = self.build / "libequilane_arm.so"
        library.write_bytes(b"application test")
        units = []
        for block in BLOCKS:
            path = self.build / f"sut.{block}.o"
            path.write_bytes(block.encode())
            units.append({"id": path.stem, "kind": "sut", "object_sha256": sha256_file(path)})
        manifest = {"artifact_type": "equilane.native-build", "schema_version": 1, "role": "arm",
                    "binary_sha256": sha256_file(library), "build_units": units}
        (self.native / "native-build-evidence.json").write_bytes(dump_bytes(manifest, newline=True))
        self.assertEqual(len(examples._native_inputs(self.native, "arm")[1]), len(BLOCKS))
        self.output.mkdir()
        marker = self.output / "examples.json"
        marker.write_text("{}\n")
        (self.build / "sut.f32x4.o").write_bytes(b"changed")
        with patch("platform.system", return_value="Linux"), patch("platform.machine", return_value="aarch64"):
            with self.assertRaisesRegex(ValidationError, "object"):
                examples.run_examples("arm", self.native, self.output)
        self.assertFalse(marker.exists())
        library.write_bytes(b"changed")
        with self.assertRaisesRegex(ValidationError, "identity"):
            examples._native_inputs(self.native, "arm")

    @unittest.skipUnless(sys.platform == "linux" and ROLE and shutil.which("clang"),
                         "requires a supported Linux architecture and Clang")
    def test_unchanged_application_at_both_optimization_levels_and_header_orders(self):
        from equilane.cases import load_case_definitions
        from equilane.isa import load_isa_registry
        from equilane.native import _load_build, build_native

        isa = load_isa_registry(ROOT / "contracts/isa-registry.json")
        cases = load_case_definitions(ROOT / "10_official_suite/cases/div-f32x4.py", isa_registry=isa)
        with patch.dict(os.environ, EQUILANE_PROJECT_ROOT=str(ROOT), EQUILANE_GIT_COMMIT="0" * 40):
            library, evidence = build_native(cases, ROLE, self.build, compat=True)
            self.assertEqual(_load_build(library, cases, ROLE, compat=True)[0], library)
            with self.assertRaisesRegex(ValidationError, "call path"):
                _load_build(library, cases, ROLE)
            (self.native / "native-build-evidence.json").write_bytes(dump_bytes(evidence, newline=True))
            examples.run_examples(ROLE, self.native, self.output)
        report = read_canonical_json(self.output / "examples.json")
        self.assertEqual(report["source_sha256"], sha256_file(ROOT / examples.SOURCE))
        self.assertEqual(report["native_binary_sha256"], sha256_file(library))
        self.assertEqual(report["header_mode"], "compiler" if ROLE == "intel" else "compat")
        self.assertEqual(len(report["linked_objects"]), 0 if ROLE == "intel" else len(BLOCKS))
        self.assertEqual([(r["optimization"], r["include_order"]) for r in report["runs"]],
                         [(opt, order) for opt in ("O0", "O2") for order in ("sse-first", "umbrella-first")])
        for run in report["runs"]:
            self.assertTrue(run["guards_intact"])
            self.assertTrue(run["rejected_dynamic_shuffle"])
            expected = examples.HEADERS if ROLE == "intel" else examples.COMPAT_HEADERS
            self.assertEqual(set(run["header_sha256"]), set(expected))
            self.assertEqual(run["observations"], examples._observations(OUTPUT))


if __name__ == "__main__":
    unittest.main()
