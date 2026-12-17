"""Separate same-CPU header effects from cross-CPU mismatches."""
from __future__ import annotations

import copy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from equilane import compat_report as report
from equilane.canonical import read_canonical_json
from equilane.compat_examples import COMPAT_HEADERS, OPERATIONS, ORDERS
from equilane.errors import ValidationError
from equilane.native_codegen import BLOCKS


class CompatibilityReports(unittest.TestCase):
    def test_same_target_compares_memory_and_flags_but_ignores_duration(self):
        inputs = SimpleNamespace(records=[{"case_id": "div", "input_id": "id"}])
        result = SimpleNamespace(role="arm", records={"id": {
            "status": "ok", "duration_ns": 1,
            "observed": {"return": "0x7f800000", "fp_exceptions": ["divide-by-zero"], "memory": [3]},
        }})
        other = copy.deepcopy(result)
        other.records["id"]["duration_ns"] = 2
        self.assertEqual(report._path_differences(inputs, result, other)["mismatched_inputs"], 0)
        for field, delta in (("fp_exceptions", []), ("return", "0xff800000"), ("memory", [2])):
            with self.subTest(field=field):
                other = copy.deepcopy(result)
                other.records["id"]["observed"][field] = delta
                summary = report._path_differences(inputs, result, other)
                self.assertEqual(summary["by_case"], {"div": 1})
                self.assertEqual(summary["first"]["div"]["compat"][field], delta)
        other.records["id"]["status"] = result.records["id"]["status"] = "timeout"
        with self.assertRaisesRegex(ValidationError, "execution failed"):
            report._path_differences(inputs, result, other)

    def test_example_checks_all_four_builds_and_linked_inputs(self):
        digest = "c" * 64
        objects = {"sut." + block: digest for block in BLOCKS}
        build = {"role": "arm", "binary_sha256": digest, "build_units": [
            {"kind": "sut", "id": name, "object_sha256": digest} for name in objects]}
        observations = {name: {"bits": ["0x" + "0" * (32 // count)] * count, "fp_exceptions": []}
                        for name, count in OPERATIONS.items()}
        headers = dict.fromkeys(COMPAT_HEADERS, digest)
        data = {"artifact_type": "equilane.compat-examples", "schema_version": 1, "role": "arm",
                "header_mode": "compat", "source_sha256": digest, "native_binary_sha256": digest,
                "linked_objects": objects, "runs": [
                    {"optimization": opt, "include_order": order, "observations": observations,
                     "binary_sha256": digest, "guards_intact": True, "rejected_dynamic_shuffle": True,
                     "header_sha256": headers} for opt in ("O0", "O2") for order in ORDERS]}
        self.assertEqual(len(report._examples(data, build, digest, headers)), 4)
        for field, value in (("guards_intact", False), ("rejected_dynamic_shuffle", False),
                             ("optimization", "O2"), ("observations", {}),
                             ("header_sha256", {**headers, "equilane_sse.h": "0" * 64})):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                invalid = copy.deepcopy(data)
                invalid["runs"][0][field] = value
                report._examples(invalid, build, digest, headers)
        for field, value in (("source_sha256", "0" * 64), ("linked_objects", {}), ("runs", data["runs"][:-1])):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                report._examples({**data, field: value}, build, digest, headers)

    def test_errors_replace_stale_report_and_escape_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "compat"
            directory.mkdir()
            (directory / "summary.json").write_text('{"status":"match"}')
            with patch.object(report, "collect", side_effect=ValidationError("<bad>")):
                self.assertEqual(report.main(["--directory", tmp]), 2)
            self.assertEqual(read_canonical_json(directory / "summary.json")["status"], "error")
            self.assertIn("&lt;bad&gt;", (directory / "report.html").read_text())

    def test_search_table_counts_only_header_comparisons(self):
        case = "sse2.div.f32x4.default"
        summary = {
            "operations": {case: {"name": "_mm_div_ps", "inputs": 8}},
            "targets": {"intel": {}, "arm": {"compat": {"by_case": {case: 3}, "flags_only_by_case": {case: 1}}}},
        }
        html = report._operation_table(summary)
        self.assertIn(f"_mm_div_ps</code><small>{case}", html)
        self.assertIn("<strong>3</strong> (1)", html)
        self.assertIn('id="query"', html)
