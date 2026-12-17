"""The integrated trace binds both runs, including exact FP-only failures."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from equilane.canonical import dump_bytes, read_canonical_json, sha256_bytes
from equilane.cases import load_case_definitions
from equilane.errors import ValidationError
from equilane.fixture import run_fixture
from equilane.generator import generate_artifact
from equilane.isa import load_isa_registry
from equilane.native_traceability import input_id_summaries
from equilane.traceability import HEADER, ROLES, _source_index, traceability

ROOT = Path(__file__).resolve().parents[1]
URL = "https://example.org/ci/runs/123"


def source_files(role):
    paths = [ROOT / HEADER, *(ROOT / "10_official_suite" / role).glob("*.c")]
    return {
        "source_root": "/build",
        "source_files": {"/build/" + path.relative_to(ROOT).as_posix(): sha256_bytes(path.read_bytes())
                         for path in paths},
    }


class TraceabilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        isa = load_isa_registry(ROOT / "contracts/isa-registry.json")
        cases = load_case_definitions(ROOT / "10_official_suite/cases/div-f32x4.py", isa_registry=isa)
        inputs = generate_artifact(cases=cases, isa_registry=isa, output=self.root / "vectors",
                                   count_per_case=8, retain_records=True)
        self.traces = {}
        self.case = next(iter(cases))
        self.input_id = self.case.data["regressions"]["fp-divide-by-zero.v1"]["input_id"]
        for role in ROLES:
            fixture = run_fixture(input_artifact=inputs, cases=cases, isa_registry=isa,
                                  output=self.root / "native" / role, role=role).as_validated_artifact()
            self.traces[role] = ({"execution": {"mode": "synthetic"}}, source_files(role), fixture)
        self.traces["openpower"][2].records[self.input_id]["observed"]["fp_exceptions"] = []
        # Exercise the join separately. Real role authentication is covered
        # in test_native_traceability, including rejection of fixture runs.
        self.enterContext(patch("equilane.traceability.load_case_definitions", return_value=cases))

    def publish(self, **options):
        with patch("equilane.traceability._validated_trace",
                   side_effect=lambda *args, role, **kwargs: self.traces[role]):
            return traceability(self.root, project=ROOT / "equilane.toml", ci_url=URL, **options)

    def test_source_mapping_covers_every_official_case_and_local_helpers(self):
        expected = {path.stem.replace("-", "_") for path in (ROOT / "10_official_suite/cases").glob("*.py")}
        for role in ROLES:
            index = _source_index(ROOT, role, source_files(role))
            self.assertEqual(set(index), expected)
        self.assertEqual(index["add_f64x2"][1], ["vec_add"])
        self.assertEqual(index["set_f32x4"][1], ["vec_splats"])

    def test_published_document_is_canonical_and_preserves_exact_mismatch(self):
        report = self.publish()
        self.assertEqual(self.publish(verify=True), report)
        document = read_canonical_json(self.root / "traceability.json")
        self.assertEqual(set(document), {"artifact_type", "schema_version", "entries"})
        self.assertEqual(document["artifact_type"], "ioitf.traceability")
        self.assertEqual(report["traceability"]["sha256"], sha256_bytes(dump_bytes(document, newline=True)))
        self.assertEqual(report, read_canonical_json(self.root / "traceability-report.json"))
        entry, = document["entries"]
        self.assertEqual(entry["intrinsic"]["intel_name"], "_mm_div_ps")
        self.assertEqual(entry["power_mapping"], {"intrinsics": ["vec_div"], "instructions": []})
        self.assertIn("FP exception flags differed on 1 input.", entry["semantic_mapping"]["differences"])
        self.assertEqual(entry["last_verified"]["ci_url"], URL)
        self.assertEqual([item["id"] for item in entry["evidence"]],
                         ["guide.v1", "intel.results.v1", "openpower.results.v1"])
        difference, = entry["known_differences"]
        self.assertEqual(difference["disposition"], "known_failure")
        row, = difference["inputs"]
        self.assertEqual(row["input_id"], self.input_id)
        expected = row["expected"]
        self.assertEqual(expected["intel"]["observed"]["fp_exceptions"], ["divide-by-zero"])
        self.assertEqual(expected["openpower"]["observed"]["fp_exceptions"], [])
        for role in ROLES:
            self.assertEqual(set(expected[role]), {"observed", "status"})
            build = entry["build"][role]
            self.assertEqual(build["build_units"], self.traces[role][2].manifest["environment"]["build_units"])
            source = entry["implementation_source"][role]
            self.assertIsNone(source["upstream"])
            self.assertEqual(source["project_header"]["path"], "/build/" + HEADER)
            self.assertEqual(difference["applies_to"][role]["implementation_ref"]["sha256"],
                             source["adapter"]["blob_sha256"])

    def test_verify_rejects_nested_unknown_field_even_with_recomputed_hash(self):
        report = self.publish()
        path = self.root / "traceability.json"
        document = json.loads(path.read_bytes())
        document["entries"][0]["build"]["intel"]["build_units"][0]["injected"] = True
        path.write_bytes(dump_bytes(document, newline=True))
        report["traceability"]["sha256"] = sha256_bytes(path.read_bytes())
        (self.root / "traceability-report.json").write_bytes(dump_bytes(report, newline=True))
        with self.assertRaisesRegex(ValidationError, "differs"):
            self.publish(verify=True)

    def test_source_drift_invalidates_completion_marker(self):
        self.publish()
        self.traces["intel"][1]["source_files"]["/build/" + HEADER] = "0" * 64
        with self.assertRaisesRegex(ValidationError, "source differs"):
            self.publish()
        self.assertFalse((self.root / "traceability-report.json").exists())
        self.assertFalse((self.root / "traceability.json").exists())

    def test_bad_intel_oracle_is_not_attributed_to_power(self):
        self.traces["intel"][2].records[self.input_id]["observed"]["fp_exceptions"] = ["invalid"]
        report = self.publish()
        self.assertEqual(report["reference_error"]["input_id"], self.input_id)
        entry, = read_canonical_json(self.root / "traceability.json")["entries"]
        self.assertEqual(entry["known_differences"], [])
        self.assertIn("reference_error", entry["semantic_mapping"]["differences"])
        self.assertEqual(report, self.publish(verify=True))

    def test_real_fixture_files_and_insecure_ci_urls_are_rejected(self):
        for url in ("http://example.org/ci/1", "https://", "https://name@example.org/ci/1", URL):
            with self.subTest(url=url):
                with self.assertRaisesRegex(ValidationError, "HTTPS" if url != URL else "native result"):
                    traceability(self.root, project=ROOT / "equilane.toml", ci_url=url)

    def test_interleaved_ids_keep_canonical_array_hash_in_one_pass(self):
        records = [{"case_id": case_id, "input_id": key} for case_id, key in (
            ("b", "2" * 64), ("a", "1" * 64), ("b", "0" * 64),
        )]
        summaries = input_id_summaries(iter(records))
        self.assertEqual(summaries["b"], {
            "inputs": 2, "input_ids_sha256": sha256_bytes(dump_bytes(["2" * 64, "0" * 64])),
        })

    @unittest.skipIf(os.name == "nt", "CI image requires a POSIX shell")
    def test_ci_checks_each_failed_attempt_even_when_the_other_role_is_missing(self):
        def check():
            return subprocess.run(
                ["sh", "docker/check_native_output.sh", str(self.root), "10_official_suite/cases",
                 "intel", "openpower"],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
                env={**os.environ, "PYTHONPATH": str(ROOT / "src"),
                     "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]},
            )

        self.assertEqual(check().returncode, 0)
        self.traces["intel"][2].manifest_path.unlink()
        failure = self.root / "native/openpower/runner-attempt.json"
        attempt = {
            "schema_version": 1, "artifact_type": "ioitf.runner-attempt", "complete": True,
            "outcome": "infrastructure_error", "failure_stage": "input_validation",
            "runner": {"role": "openpower", "abi_version": 1, "build_id": "synthetic"},
            "diagnostic": {"code": "input_validation_failed"},
            "candidate_input_sha256": sha256_bytes((self.root / "vectors/test-vectors.jsonl").read_bytes()),
        }
        failure.write_bytes(dump_bytes(attempt, newline=True))
        self.assertEqual(check().returncode, 2, "manifest and attempt must not coexist")
        self.traces["openpower"][2].manifest_path.unlink()
        result = check()
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn("Missing intel result manifest", result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "infrastructure_error")
        attempt["candidate_input_sha256"] = "0" * 64
        failure.write_bytes(dump_bytes(attempt, newline=True))
        result = check()
        self.assertEqual(result.returncode, 2)
        self.assertIn("candidate input hash mismatch", result.stderr)


if __name__ == "__main__":
    unittest.main()
