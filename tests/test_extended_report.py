"""FP-only mismatches, mask invariants and verified four-platform reporting."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import copy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from equilane.canonical import sha256_file
from equilane.cli import main
from equilane.extended import _inputs, _stream, compare_extended_artifacts
from equilane.extended_masks import PackedMask
from equilane.extended_report import write_report
from equilane.records import FP_EXCEPTION_ORDER, decode_fp_exceptions
from equilane.targets import TARGETS

ROOT = Path(__file__).resolve().parents[1]


def _record(catalog, name):
    data = json.loads((ROOT / "contracts" / (catalog + ".json")).read_text())
    return next(row for row in data["intrinsics"] if row["name"] == name)


class ExtendedReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.inputs = self.root / "inputs.manifest.json"
        self.inputs.write_text("{}")

    def _snapshot(self, role, rows):
        path = self.root / (role + ".json")
        path.write_text("{}")
        names = sorted({row["name"] for row in rows})
        manifest = {"runner": role, "implementation_backend": "simde-masked", "names": names,
                    "input_manifest_sha256": sha256_file(self.inputs), "input_sha256": "a" * 64,
                    "source_identity": {}, "compiled_candidates": len(names), "executed_candidates": len(names),
                    "execution_environment": {"machine": TARGETS[role].architecture}, "status_counts": {"ok": len(rows)}}
        return path, manifest, rows

    @staticmethod
    def _result(index, flags=0):
        return {"name": "_mm256_div_ps", "input_id": f"{index:064x}", "input": "0x0000",
                "rounding": "nearest_even", "status": "ok", "output": "0x0000807f", "fp_flags": flags}

    def test_same_result_different_flags_fails_for_every_class_in_both_directions(self):
        left = [self._result(i, 1 << i) for i in range(5)] + [self._result(5)]
        right = [self._result(i) for i in range(5)] + [self._result(5, 31)]
        with patch("equilane.extended._verified_result", side_effect=[
                self._snapshot("intel", left), self._snapshot("arm", right)]):
            result = compare_extended_artifacts("intel", "arm", self.root / "report")
        self.assertEqual(result["exit_code"], 1)
        self.assertEqual(result["return_mismatched_inputs"], 0)
        self.assertEqual(result["mismatched_inputs"], 6)
        summary = json.loads(Path(result["summary"]).read_text())
        flags = summary["fp_exceptions"]
        self.assertEqual(flags["flags_only_inputs"], 6)
        self.assertEqual(flags["missing"], dict.fromkeys(FP_EXCEPTION_ORDER, 1))
        self.assertEqual(flags["extra"], flags["missing"])
        differences = list(_stream(self.root / "report/differences.jsonl"))
        self.assertEqual(differences[1]["fp_exceptions"], {"extra": [], "missing": ["divide-by-zero"]})
        self.assertFalse(differences[1]["return_bytes_differ"])
        self.assertEqual(differences[-1]["fp_exceptions"]["extra"], FP_EXCEPTION_ORDER)
        self.assertEqual(summary["cases"][0]["flags_only"], 6)
        for filename, label in (("showcase.html", "例外のみ"), ("showcase.en.html", "FP only")):
            html = (self.root / "report" / filename).read_text()
            self.assertIn(label, html)
            self.assertIn("divide-by-zero", html)
            self.assertIn('type="search"', html)

    def test_count_overlapping_mismatch_once_and_skip_unavailable_flags(self):
        left = [self._result(0, 20), self._result(1, 1), self._result(2)]
        right = copy.deepcopy(left)
        right[0].update(output="0x00000000", fp_flags=24)
        right[1] = {**right[1], "status": "unsupported_cpu"}
        del right[1]["fp_flags"], right[1]["output"]
        with patch("equilane.extended._verified_result", side_effect=[
                self._snapshot("intel", left), self._snapshot("riscv", right)]):
            result = compare_extended_artifacts("intel", "riscv", self.root / "report")
        self.assertEqual(result["exit_code"], 2)
        self.assertEqual((result["matched_inputs"], result["mismatched_inputs"], result["not_comparable_inputs"]), (1, 1, 1))
        flags = result["fp_exceptions"]
        self.assertEqual((flags["compared_inputs"], flags["mismatched_inputs"], flags["flags_only_inputs"]), (2, 1, 0))
        self.assertEqual(flags["missing"]["overflow"], 1)
        self.assertEqual(flags["extra"]["underflow"], 1)
        self.assertEqual(flags["missing"]["invalid"], 0)
        self.assertNotIn("fp_exceptions", list(_stream(self.root / "report/differences.jsonl"))[-1])

    def test_portable_agreement_cannot_hide_shared_inactive_lane_error(self):
        record = _record("simde-masked", "_mm256_mask_div_ps")
        mask = PackedMask.from_record(record)
        raw = next(mask.witnesses(record))
        original = self._result(0)
        original.update(name=record["name"], input="0x" + raw.hex(), status="unsupported_cpu")
        del original["fp_flags"], original["output"]
        port = dict(original, status="ok", output="0x" + "00" * 32, fp_flags=1)
        selections = {"backend": "simde-masked", "candidate_count": 1, "inputs": {"record_count": 1}}
        with patch("equilane.extended_report._verified_input", return_value=(
                self.inputs, selections, {"intrinsics": [record]}, {})), patch(
                "equilane.extended_report._verified_result", side_effect=[
                    self._snapshot(role, [original if role == "intel" else port]) for role in TARGETS]):
            report = write_report(self.root)
        self.assertEqual(report["exit_code"], 2)
        self.assertTrue(all(row["fp_exceptions"]["compared_inputs"] == 0 for row in report["comparisons"]))
        self.assertEqual(report["portable"]["mismatched_inputs"], 0)
        self.assertFalse(report["portable"]["used_as_reference"])
        checks = report["portable"]["mask_checks"]
        self.assertEqual(checks["arm"]["wrong_lanes"], 8)
        self.assertEqual(checks["riscv"]["unexpected_flags"], 1)
        self.assertEqual(checks["intel"]["inactive_lanes"], 0)
        diff = next(_stream(self.root / "portable-differences.jsonl"))
        self.assertEqual(diff["mask_violations"]["openpower"]["unexpected_flags"], ["invalid"])
        self.assertIn("無効レーン", (self.root / "index.html").read_text())
        self.assertIn("inactive-lane", (self.root / "index.en.html").read_text())

    def test_cli_incomplete_evidence_replaces_stale_verdict_and_invalid_input_fails_cleanly(self):
        path = self.root / "pipeline-summary.json"
        path.write_text('{"status":"pass"}')
        with redirect_stdout(StringIO()):
            self.assertEqual(main(["extended-report", "--input", str(self.root)]), 2)
        self.assertEqual(json.loads(path.read_text())["status"], "incomplete")
        self.assertIn("検証未完了", (self.root / "index.html").read_text())
        with redirect_stderr(StringIO()) as errors:
            self.assertEqual(main(["extended-generate", "--output", str(self.root), "--count-per-case", "0"]), 2)
        self.assertIn("invalid extended integer", errors.getvalue())


class WitnessTests(unittest.TestCase):
    def test_unknown_flag_bits_are_rejected(self):
        for value in (True, -1, 32, 257, "0"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                decode_fp_exceptions(value)

    def test_avx_division_exercises_each_flag_then_exact_and_combined(self):
        for name, width in (("_mm256_div_ps", 4), ("_mm256_div_pd", 8)):
            op = _record("simde-pure-values", name)
            rows = [value for _, value in _inputs(op, 7, "test")]
            self.assertEqual(len(set(rows)), 7)
            one = (0x3F800000 if width == 4 else 0x3FF0000000000000).to_bytes(width, "little")
            for raw in rows[:6]:
                self.assertEqual(raw[width:32], bytes(32 - width))
                self.assertEqual(raw[32 + width:], one * (32 // width - 1))
            self.assertEqual(rows[0][:width], one)
            self.assertEqual(rows[0][32:32 + width], bytes(width))
            self.assertEqual(rows[1][:width], bytes(width))
            self.assertEqual(rows[5][:width], rows[5][32:32 + width])
            for lane, source in enumerate((1, 0, 2, 3)):
                for start in (0, 32):
                    offset = start + lane * width
                    self.assertEqual(rows[6][offset:offset + width], rows[source][start:start + width])

    def test_merge_sources_and_unused_high_mask_bits(self):
        for catalog, name, source in (("simde-masked", "_mm_maskz_div_ps", None),
                                      ("softfloat-fp16", "_mm_mask_add_ph", "src"),
                                      ("softfloat-fp16", "_mm_mask_fmadd_ph", "a"),
                                      ("softfloat-fp16", "_mm_mask3_fmadd_ph", "c")):
            record = _record(catalog, name)
            layout = PackedMask.from_record(record)
            witnesses = list(layout.witnesses(record))
            size = record["output_byte_length"]
            if source is None:
                expected = bytes(size)
                self.assertEqual(witnesses[-1][0], 0xf0)
            else:
                offset = next(arg["offset"] for arg in record["arguments"] if arg["name"] == source)
                expected = witnesses[0][offset:offset + size]
            row = {"input": "0x" + witnesses[0].hex(), "output": "0x" + expected.hex()}
            self.assertEqual(layout.check(row), (layout.lanes, []))
            row["output"] = "0x" + (expected[:-1] + bytes([expected[-1] ^ 1])).hex()
            self.assertEqual(layout.check(row), (layout.lanes, [layout.lanes - 1]))
