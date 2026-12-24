"""Portable AMX CLI and cross-architecture artifact verification.

Synthetic role metadata tests the reader. Real C arithmetic is covered by test_amx.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from equilane import amx, amx_report, cli
from equilane.canonical import (
    atomic_write, dump_bytes, iter_canonical_jsonl, read_canonical_json, sha256_file, write_jsonl,
)
from equilane.targets import TARGETS


def _invoke(*args):
    output = StringIO()
    with redirect_stdout(output):
        code = cli.main(list(map(str, args)))
    return code, json.loads(output.getvalue())


def _save(path, data):
    atomic_write(path, dump_bytes(data, newline=True))


def _build_fixture(output, **options):
    output.mkdir(parents=True)
    library = output / "libequilane-amx.so"
    library.write_bytes(b"mock library")
    return library


class AMXReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = tempfile.TemporaryDirectory()
        cls.addClassCleanup(source.cleanup)
        cls.fixture = Path(source.name)
        template = cls.fixture / "template"
        with (mock.patch.object(amx, "build_amx", side_effect=_build_fixture) as build,
              mock.patch.object(amx.ctypes, "CDLL"),
              mock.patch.object(amx, "execute_c", side_effect=lambda name, payload, _: amx.execute_python(name, payload))):
            cls.code, cls.summary = _invoke("amx-check", "--output", template, "--jobs", "3", "--compiler", "clang")
        cls.options = build.call_args.kwargs
        for role, machine in {"intel": 62, "arm": 183, "openpower": 21, "riscv": 243}.items():
            destination = cls.fixture / "native" / role
            shutil.copytree(template, destination)
            summary = read_canonical_json(destination / "summary.json")
            summary["execution_environment"].update(system="Linux", machine=TARGETS[role].architecture,
                                                    mode="docker-emulated")
            library = destination / summary["files"]["library"]
            # No fixture library may be loaded by the report process.
            library.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + machine.to_bytes(2, "little"))
            summary["library_sha256"] = sha256_file(library)
            _save(destination / "summary.json", summary)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        shutil.copytree(self.fixture / "native", self.root / "native")
        self.intel = self.root / "native/intel"

    def test_cli_keeps_native_unsupported_and_compares_all_four_roles(self):
        self.assertEqual(self.code, 0)
        self.assertEqual(self.options, {"jobs": 3, "compiler": "clang"})
        self.assertEqual(self.summary["checks"], 27)
        with mock.patch.object(amx.ctypes, "CDLL", side_effect=AssertionError("never load submitted libraries")):
            code, report = _invoke("amx-report", "--input", self.root)
        self.assertEqual((code, report["status"], report["checks"]), (0, "pass", 108))
        self.assertEqual(report["intel_native"], {"status": "unsupported", "used_as_reference": False})
        self.assertFalse(report["physical_hardware_conformance"])
        self.assertEqual(report["python_mismatches"], 0)
        self.assertEqual(report["cross_role_mismatches"], 0)
        self.assertEqual(report, read_canonical_json(self.root / "pipeline-summary.json"))
        for name, label in (("index.html", "Intel AMX 実命令は未検証"), ("index.en.html", "unsupported")):
            html = (self.root / name).read_text()
            self.assertIn(label, html)
            self.assertIn('type="search"', html)
            self.assertIn("docker-emulated", html)
            for intrinsic in amx.OPERATIONS:
                self.assertIn(f"<code>{intrinsic}</code>", html)

    def test_compiler_failure_and_incomplete_inputs_replace_stale_success(self):
        with mock.patch.object(amx, "build_amx", side_effect=RuntimeError("broken build")):
            code, summary = _invoke("amx-check", "--output", self.intel)
        self.assertEqual((code, summary["status"]), (2, "error"))
        self.assertIn("broken build", summary["error"])
        _save(self.root / "pipeline-summary.json", {"status": "pass"})
        code, report = _invoke("amx-report", "--input", self.root)
        self.assertEqual((code, report["status"]), (2, "incomplete"))
        self.assertIn("intel", report["error"])
        self.assertEqual(read_canonical_json(self.root / "pipeline-summary.json"), report)
        self.assertIn("検証未完了", (self.root / "index.html").read_text())

    def _change_result(self, directory, *, update_summary=True, field="portable_c"):
        summary = read_canonical_json(directory / "summary.json")
        rows = list(iter_canonical_jsonl(directory / "results.jsonl"))
        rows[0][field]["buffers"]["untouched"]["bytes"] = "0x00112200"
        if update_summary:
            rows[0]["matches_python_model"] = False
            summary.update(amx.check_summary(rows))
        _, _, summary["results_sha256"] = write_jsonl(directory / "results.jsonl", rows)
        _save(directory / "summary.json", summary)

    def test_first_differing_guard_byte_and_cross_role_mismatch(self):
        self._change_result(self.intel)
        code, report = _invoke("amx-report", "--input", self.root)
        self.assertEqual((code, report["status"]), (1, "mismatch"))
        self.assertEqual((report["cross_role_mismatches"], report["python_mismatches"]), (1, 1))
        row = report["operations"][0]
        self.assertFalse(row["cross_role_match"])
        self.assertEqual(row["python_differences"], {"intel": {
            "field": "buffers.untouched", "byte_offset": 3, "python": "ff", "portable_c": "00"}})
        self.assertIn("buffers.untouched +3", (self.root / "index.html").read_text())

    def test_identical_portable_bug_on_all_hosts_still_fails_python_parity(self):
        for role in TARGETS:
            self._change_result(self.root / "native" / role)
        report = amx_report.write_report(self.root)
        self.assertEqual((report["exit_code"], report["cross_role_mismatches"],
                          report["python_mismatches"]), (1, 0, 4))

    def test_changed_results_cannot_keep_old_verdict_or_replace_python_reference(self):
        self._change_result(self.intel, update_summary=False)
        self.assertIn("verdict", amx_report.write_report(self.root)["error"])
        self._change_result(self.intel, field="python")
        self.assertIn("reference", amx_report.write_report(self.root)["error"])

    def test_recomputed_digest_cannot_replace_corpus_and_image_id_must_match(self):
        inputs = self.intel / "inputs.jsonl"
        rows = list(iter_canonical_jsonl(inputs))
        rows.reverse()
        _, _, digest = write_jsonl(inputs, rows)
        path = self.intel / "summary.json"
        _save(path, dict(read_canonical_json(path), inputs_sha256=digest))
        self.assertIn("corpus", amx_report.write_report(self.root)["error"])
        images = self.root / "images"
        images.mkdir()
        (images / "intel.id").write_text("wrong-image-id\n")
        self.assertIn("image identity", amx_report.write_report(self.root)["error"])

    def test_rejects_relabelled_stale_incomplete_and_redirected_evidence(self):
        path = self.intel / "summary.json"
        for field, value in (("source_sha256", {}), ("checks", 26), ("inputs_sha256", "0" * 64),
                             ("library_sha256", "0" * 64), ("intel_native", {"status": "ok"}),
                             ("results_sha256", "0" * 64)):
            with self.subTest(field=field):
                summary = read_canonical_json(self.fixture / "native/intel/summary.json")
                summary[field] = value
                _save(path, summary)
                self.assertEqual(amx_report.write_report(self.root)["exit_code"], 2)
        shutil.copyfile(self.fixture / "native/intel/summary.json", path)
        library = self.intel / read_canonical_json(path)["files"]["library"]
        library.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + (183).to_bytes(2, "little"))
        _save(path, dict(read_canonical_json(path), library_sha256=sha256_file(library)))
        self.assertIn("ELF", amx_report.write_report(self.root)["error"])
        path.unlink()
        path.symlink_to(self.fixture / "native/intel/summary.json")
        self.assertIn("redirected", amx_report.write_report(self.root)["error"])
        path.unlink()
        self.assertIn("missing", amx_report.write_report(self.root)["error"])
