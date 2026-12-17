"""Official FP witnesses, reference errors, and flag-only reproductions."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from equilane.canonical import read_canonical_json
from equilane.cases import load_case_definitions
from equilane.comparison import ComparisonContext, compare_artifacts
from equilane.errors import ReferenceOracleError
from equilane.fixture import run_fixture
from equilane.generator import generate_artifact
from equilane.isa import load_isa_registry
from equilane.records import FP_EXCEPTION_ORDER
from equilane.replay import load_failure_bundle

ROOT = Path(__file__).resolve().parents[1]


class OfficialExceptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.isa = load_isa_registry(ROOT / "contracts/isa-registry.json")
        cls.cases = load_case_definitions(ROOT / "10_official_suite/cases", isa_registry=cls.isa)
        cls.division = load_case_definitions(ROOT / "10_official_suite/cases/div-f32x4.py", isa_registry=cls.isa)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_smoke_and_standard_materialize_all_exception_witnesses(self):
        expected = set()
        self.assertEqual(sum(c.environment["observe_fp_exceptions"] for c in self.cases), 107)
        for case in self.cases:
            op = case.id.split(".")[1]
            numeric = (op in ("add", "sub", "mul", "div", "min", "max", "sqrt", "cvt", "cvtt")
                       or op.startswith(("cmp", "comi")))
            if numeric and ("f32" in case.id or "f64" in case.id):
                self.assertTrue(case.environment["observe_fp_exceptions"], case.id)
            if case.environment["observe_fp_exceptions"]:
                regressions = case.data["regressions"]
                expected.update(r["input_id"] for r in regressions.values())
                flags = {flag for r in regressions.values()
                         for flag in r["expected_intel"]["observed"]["fp_exceptions"]}
                if op == "div":
                    self.assertEqual(flags, set(FP_EXCEPTION_ORDER))
        self.assertEqual(len(expected), 176)
        for profile, count in (("smoke", 8), ("standard", 20), ("adversarial", 8)):
            generated = generate_artifact(
                cases=self.cases, isa_registry=self.isa, output=self.root / profile,
                profile=profile, count_per_case=count, retain_records=True,
            )
            self.assertEqual({r["input_id"] for r in generated.records
                              if r["generation"]["class"] == "regression"}, expected)

    def context(self):
        inputs = generate_artifact(cases=self.division, isa_registry=self.isa, output=self.root / "inputs",
                                   count_per_case=8, retain_records=True).as_validated_artifact()
        artifacts = [run_fixture(input_artifact=inputs, cases=self.division, isa_registry=self.isa,
                                 role=role, output=self.root / role).as_validated_artifact()
                     for role in ("intel", "openpower")]
        return ComparisonContext(self.division, self.isa, inputs, *artifacts)

    def test_same_infinity_missing_divide_by_zero_is_replayable(self):
        context = self.context()
        key = context.input_artifact.records[0]["input_id"]
        observed = context.openpower_artifact.records[key]["observed"]
        self.assertEqual(observed["return"]["lanes"][0], "0x7f800000")
        self.assertEqual(observed["fp_exceptions"], ["divide-by-zero"])
        observed["fp_exceptions"] = []
        result = compare_artifacts(context, output=self.root / "report", allow_development_fixtures=True)
        self.assertEqual((result.exit_code, result.mismatched_inputs), (1, 1))
        summary = read_canonical_json(result.files.summary_path)
        flags = summary["fp_exceptions"]
        self.assertEqual((flags["compared_inputs"], flags["mismatched_inputs"], flags["flags_only_inputs"]),
                         (8, 1, 1))
        self.assertEqual(flags["missing"]["divide-by-zero"], 1)
        self.assertIn("divide-by-zero", ET.parse(result.files.junit_path).find(".//failure").text)
        bundle = load_failure_bundle(result.files.summary_path.parent / summary["failure_bundles"][0])
        self.assertEqual(bundle.failure["first_difference"], {
            "kind": "fp_exceptions", "intel": ["divide-by-zero"], "openpower": [],
        })

    def test_each_missing_and_extra_flag_is_counted_even_with_a_value_difference(self):
        context = self.context()
        rows = {r["generation"].get("regression_id"): r["input_id"] for r in context.input_artifact.records}
        target = context.openpower_artifact.records
        for flag in FP_EXCEPTION_ORDER:
            target[rows[f"fp-{flag}.v1"]]["observed"]["fp_exceptions"].remove(flag)
        exact = target[rows["fp-exact.v1"]]["observed"]
        exact["fp_exceptions"] = list(FP_EXCEPTION_ORDER)
        exact["return"]["lanes"][0] = "0x00000000"
        result = compare_artifacts(context, output=self.root / "flags", allow_development_fixtures=True)
        summary = read_canonical_json(result.files.summary_path)
        flags = summary["fp_exceptions"]
        self.assertEqual((result.mismatched_inputs, flags["mismatched_inputs"], flags["flags_only_inputs"]),
                         (6, 6, 5))
        self.assertEqual(flags["missing"], dict.fromkeys(FP_EXCEPTION_ORDER, 1))
        self.assertEqual(flags["extra"], dict.fromkeys(FP_EXCEPTION_ORDER, 1))
        self.assertEqual(len(summary["failure_bundles"]), 6)
        self.assertEqual(target[rows["fp-all.v1"]]["observed"]["fp_exceptions"], list(FP_EXCEPTION_ORDER))

    def test_wrong_intel_flags_stop_comparison_before_target_attribution(self):
        context = self.context()
        for flag in FP_EXCEPTION_ORDER:
            with self.subTest(flag=flag):
                row = next(row for row in context.input_artifact.records
                           if row["generation"].get("regression_id") == f"fp-{flag}.v1")
                key = row["input_id"]
                observed = context.intel_artifact.records[key]["observed"]
                original = observed["fp_exceptions"].copy()
                observed["fp_exceptions"].remove(flag)
                output = self.root / flag
                with self.assertRaises(ReferenceOracleError):
                    compare_artifacts(context, output=output, allow_development_fixtures=True)
                self.assertEqual(read_canonical_json(output / "reference-error.json")["input_id"], key)
                self.assertFalse((output / "failures").exists())
                observed["fp_exceptions"] = original
