"""Disk snapshots, bounded worker queues and failed invocation contracts."""
from __future__ import annotations

from contextlib import ExitStack
import copy
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))

from equilane import native
from equilane.artifacts import validate_input_artifact, validate_result_artifact, validate_runner_attempt
from equilane.canonical import dump_bytes, sha256_bytes, write_jsonl
from equilane.cases import load_case_definitions
from equilane.errors import EXIT_RUNNER, EXIT_SPECIFICATION, RunnerError, ValidationError
from equilane.fixture import run_fixture
from equilane.generator import generate_artifact
from equilane.isa import load_isa_registry
from equilane.targets import TARGETS


class StreamingRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.isa = load_isa_registry(PROJECT / "contracts/isa-registry.json")
        cls.cases = load_case_definitions(PROJECT / "10_official_suite/cases/add-i32x4.py", isa_registry=cls.isa)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.generated = generate_artifact(
            cases=self.cases, isa_registry=self.isa, output=root / "vectors", count_per_case=3,
        )
        self.output = root / "run"
        self.output.mkdir()
        self.marker = self.output / TARGETS["arm"].manifest_file
        self.data = self.output / TARGETS["arm"].results_file
        self.diagnostic = self.output / "runner-attempt.json"

    def snapshot(self):
        return validate_input_artifact(self.generated.manifest_path, self.cases, self.isa, stream=True)

    def test_streamed_snapshots_remain_authenticated_after_input_and_result_replacement(self):
        with patch("equilane.artifacts._read_bytes", side_effect=AssertionError("whole file read")):
            inputs = self.snapshot()
            initial = inputs.records[0]
            inputs.records[0]["case_id"] = "mutated"
            self.generated.vectors_path.write_bytes(b"input replacement")
            self.assertEqual(inputs.records[0], initial)
            fixture = run_fixture(input_artifact=inputs, cases=self.cases, isa_registry=self.isa,
                                  role="arm", output=self.output)
            result = validate_result_artifact(fixture.manifest_path, self.cases, self.isa,
                                              input_artifact=inputs)
            self.data.write_bytes(b"result replacement")
            self.assertEqual(len(result.records), 3)
            self.assertEqual(result.ordered_records[0], result.records[initial["input_id"]])
            self.assertEqual(list(result.records), [r["input_id"] for r in inputs.records])

    def test_duplicate_detection_reaches_back_beyond_worker_window(self):
        self.generated = generate_artifact(
            cases=self.cases, isa_registry=self.isa, output=self.generated.output_directory, count_per_case=301,
        )
        rows = list(self.snapshot().records)
        write_jsonl(self.generated.vectors_path, [*rows, rows[0]])
        with self.assertRaisesRegex(ValidationError, "duplicate input_id"):
            self.snapshot()

    def test_first_window_runs_before_end_of_input_and_progress_does_not_reset(self):
        visits = []
        windows = []
        progress = []
        def records():
            for index in range(601):
                visits.append(index)
                yield {"input_id": str(index)}
        def execute(_library, _cases, batch, _role, _timeout, _jobs, update, _unavailable):
            windows.append((len(batch), len(visits)))
            for i in range(len(batch)):
                update(i + 1)
            return batch
        invocation = native._Invocation({})
        with patch("equilane.native._execute", side_effect=execute):
            stream = native._stream_results(None, self.cases, records(), "arm", 1, 1,
                                            progress.append, set(), invocation)
            self.assertEqual(next(stream)["input_id"], "0")
            self.assertEqual(len(visits), 256)
            self.assertEqual([r["input_id"] for r in stream], [str(i) for i in range(1, 601)])
        self.assertEqual(windows, [(256, 256), (256, 512), (89, 601)])
        self.assertEqual(progress, list(range(1, 602)))
        self.assertEqual(invocation.stage, "finalization")

    def test_unavailable_isa_never_starts_worker(self):
        inputs = self.snapshot()
        with patch("equilane.native.mp.get_context") as context:
            results = native._execute(None, self.cases, inputs.records, "arm", 1, 1, None,
                                      unavailable=set(inputs.case_ids))
        context.return_value.Process.assert_not_called()
        self.assertEqual([r["status"] for r in results], ["unsupported"] * 3)
        self.assertEqual([r["input_id"] for r in results], [r["input_id"] for r in inputs.records])

    def run_case(self):
        native.run_native(input_artifact=self.generated.manifest_path, cases=self.cases,
                          isa_registry=self.isa, role="arm", output=self.output)

    def assert_attempt(self, stage):
        attempt = validate_runner_attempt(self.output, role="arm")
        self.assertEqual(attempt["failure_stage"], stage)
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.data.exists())
        self.assertFalse((self.output / "native-traceability.json").exists())
        self.assertFalse(list(self.output.glob(".native-*")))
        self.assertEqual(self.diagnostic.read_bytes(), dump_bytes(attempt, newline=True))
        return attempt

    def test_invalid_input_replaces_stale_success_and_reports_only_readable_bytes(self):
        self.marker.write_bytes(b"stale")
        self.data.write_bytes(b"stale")
        self.generated.vectors_path.write_bytes(b"truncated")
        with self.assertRaises(ValidationError):
            self.run_case()
        attempt = self.assert_attempt("input_validation")
        self.assertEqual(attempt["candidate_input_sha256"], sha256_bytes(b"truncated"))
        self.assertNotIn("input_sha256", attempt)
        self.generated.vectors_path.unlink()
        with self.assertRaises(ValidationError):
            self.run_case()
        self.assertNotIn("candidate_input_sha256", self.assert_attempt("input_validation"))

    def test_cli_recognizes_failed_attempt_and_checks_candidate_hash(self):
        from equilane.cli import main

        self.generated.vectors_path.write_bytes(b"invalid")
        with self.assertRaises(ValidationError):
            self.run_case()
        args = ["validate-artifact", "--kind", "attempt", "--manifest", str(self.diagnostic),
                "--input", str(self.generated.vectors_path)]
        with patch("sys.stdout", new_callable=StringIO) as stdout:
            self.assertEqual(main(args), EXIT_RUNNER)
        self.assertEqual(json.loads(stdout.getvalue())["status"], "infrastructure_error")
        self.generated.vectors_path.write_bytes(b"replacement")
        with patch("sys.stderr", new_callable=StringIO) as stderr:
            self.assertEqual(main(args), EXIT_SPECIFICATION)
        self.assertIn("candidate input hash mismatch", stderr.getvalue())

    def patch_runner(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch("equilane.native.platform.system", return_value="Linux"))
        stack.enter_context(patch("equilane.native.platform.machine", return_value="aarch64"))
        stack.enter_context(patch("equilane.native.build_native", return_value=(
            self.output / "library", {"binary_sha256": "a" * 64}
        )))
        expected = native._probe_report("aarch64", "passed")["probe_suite"][0]["expected"]
        return stack.enter_context(patch("equilane.native._preflight", return_value={
            **expected, "available_isa": ["neon"],
        }))

    def test_build_and_platform_failure_bind_the_authenticated_inputs(self):
        with patch("equilane.native.platform.system", return_value="Darwin"), \
                self.assertRaises(native.UnsupportedError):
            self.run_case()
        attempt = self.assert_attempt("preflight")
        self.assertEqual(attempt["diagnostic"]["code"], "platform_unsupported")
        self.assertEqual(attempt["input_sha256"], self.generated.sha256)
        self.patch_runner()
        with patch("equilane.native.build_native", side_effect=RunnerError("compiler failed")), \
                self.assertRaises(RunnerError):
            self.run_case()
        self.assertEqual(self.assert_attempt("preflight")["diagnostic"]["code"], "native_build_failed")

    def test_failed_probe_has_authenticated_suite_but_no_results(self):
        self.patch_runner().side_effect = RunnerError("probe failed")
        with patch("equilane.native._execute") as worker, self.assertRaises(RunnerError):
            self.run_case()
        worker.assert_not_called()
        attempt = self.assert_attempt("preflight")
        self.assertEqual(attempt["failure_probe_id"], attempt["preflight"]["probes"][0]["id"])
        self.assertEqual(attempt["preflight"]["status"], "failed")
        self.assertEqual(attempt["input_sha256"], self.generated.sha256)
        with self.assertRaisesRegex(ValidationError, "runner failed during preflight"):
            validate_result_artifact(self.output, self.cases, self.isa, input_artifact=self.snapshot())
        for key, value in (("failure_probe_id", "other.v1"), ("extra", True), ("input_sha256", "a" * 64)):
            changed = copy.deepcopy(attempt)
            changed[key] = value
            self.diagnostic.write_bytes(dump_bytes(changed, newline=True))
            with self.subTest(key=key), self.assertRaises(ValidationError):
                validate_runner_attempt(self.output, input_artifact=self.snapshot())

    def test_worker_exit_before_start_publishes_only_an_execution_attempt(self):
        self.patch_runner()

        def exit_immediately(library, case, records, role, connection):
            connection.close()

        with patch("equilane.native._batch", exit_immediately), \
                self.assertRaisesRegex(RunnerError, "exited with no active input"):
            self.run_case()
        attempt = self.assert_attempt("execution")
        self.assertEqual(attempt["diagnostic"]["code"], "execution_failed")

    def test_unrecoverable_execution_is_distinct_from_failed_publication(self):
        self.patch_runner()
        with patch("equilane.native._execute", side_effect=RunnerError("fatal protocol error")), \
                self.assertRaises(RunnerError):
            self.run_case()
        attempt = self.assert_attempt("execution")
        self.assertEqual(attempt["preflight"]["status"], "passed")
        self.assertNotIn("failure_probe_id", attempt)
        rows = [native._error(r, "arm", "runtime_error", "sample") for r in self.snapshot().records]
        with patch("equilane.native._execute", return_value=rows), \
                patch("equilane.native._publish", side_effect=RunnerError("cannot finalize")), \
                self.assertRaises(RunnerError):
            self.run_case()
        attempt = self.assert_attempt("finalization")
        self.assertEqual(attempt["preflight"]["status"], "passed")
        self.marker.write_bytes(b"stale")
        with self.assertRaisesRegex(ValidationError, "cannot coexist"):
            validate_runner_attempt(self.output)


if __name__ == "__main__":
    unittest.main()
