"""Failure and image-identity checks for the Docker-only host launcher."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from equilane.errors import RunnerError
from equilane.native import _preflight

ROOT = Path(__file__).resolve().parents[1]
FAKE_DOCKER = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
with open(os.environ["DOCKER_CALLS"], "a") as stream:
    stream.write(json.dumps(args) + "\n")
if args[0] == "info":
    if os.environ.get("FAIL_INFO"): sys.exit(125)
    print(os.environ.get("DOCKER_HOST_ARCH", "aarch64"))
elif args[0] == "build":
    role = args[args.index("--tag")+1].rsplit(":", 1)[1]
    if os.environ.get("FAIL_BUILD") == role: sys.exit(125)
    pathlib.Path(args[args.index("--iidfile")+1]).write_text("sha256:built-"+role)
elif args[:2] == ["image", "inspect"]:
    print("sha256:mutated-tag")
elif args[0] == "run":
    mount = args[args.index("--mount")+1]
    directory = pathlib.Path(mount.split("src=",1)[1].split(",dst=",1)[0])
    if "capture" in args and os.environ.get("FAIL_CAPTURE") == args[args.index("--target")+1]: sys.exit(125)
    if "compare" in args: sys.exit(int(os.environ.get("COMPARE_CODE", "0")))
    if "extended-run" in args and os.environ.get("FAIL_EXTENDED") == args[args.index("--role")+1]:
        sys.exit(125)
    if "extended-report" in args or "amx-report" in args:
        sys.exit(int(os.environ.get("EXTENSION_CODE", "0")))
    if "generate-vectors" in args and os.environ.get("FAIL_GENERATE"): sys.exit(2)
    if "--compat" in args and os.environ.get("FAIL_COMPAT") == args[args.index("--role")+1]: sys.exit(2)
    if "compare-results" in args:
        header = "/results/compat/native/intel" in args
        sys.exit(int(os.environ.get("HEADER_CODE" if header else "CLASSIC_CODE", "0")))
    if "equilane.compat_examples" in args: sys.exit(int(os.environ.get("EXAMPLE_CODE", "0")))
    if "equilane.compat_report" in args:
        code = int(os.environ.get("HEADER_REPORT_CODE", "0"))
        if code <= 2:
            (directory/"compat").mkdir(exist_ok=True)
            (directory/"compat/summary.json").write_text(json.dumps({"exit_code":code}))
            (directory/"compat/report.html").write_text("compatibility report")
        sys.exit(code)
    if "report" in args:
        (directory/"pipeline-summary.json").write_text('{"status":"pass"}')
else:
    sys.exit(2)
'''


class ContainerLauncherTests(unittest.TestCase):
    def _run(self, directory, action, **variables):
        binary = directory / "bin"
        binary.mkdir(exist_ok=True)
        docker = binary / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o755)
        calls = directory / "calls.jsonl"
        calls.write_text("")
        environment = {**os.environ, "PATH": str(binary) + os.pathsep + os.environ["PATH"],
                       "DOCKER_CALLS": str(calls), "EQUILANE_BUILD": "1", **variables}
        completed = subprocess.run([str(ROOT / "docker/run.sh"), action, str(directory / "results")],
                                   env=environment, capture_output=True, text=True, timeout=10)
        return completed, [json.loads(row) for row in calls.read_text().splitlines()]

    def test_extensions_execute_four_roles_and_aggregate_on_host(self):
        for action, catalog in (("masked", "simde-masked"), ("fp16", "softfloat-fp16"), ("amx", None)):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as temporary:
                completed, calls = self._run(Path(temporary), action, EQUILANE_EXTENDED_COUNT="7",
                                             EQUILANE_JOBS="3", EXTENSION_CODE="1")
                self.assertEqual(completed.returncode, 1, completed.stderr)
                runs = [cmd for cmd in calls if cmd[0] == "run"]
                if catalog:
                    self.assertIn("extended-generate", runs[0])
                    self.assertIn(f"/workspace/contracts/{catalog}.json", runs[0])
                    self.assertEqual(runs[0][-2:], ["--count-per-case", "7"])
                    self.assertIn("extended-report", runs[-1])
                else:
                    self.assertIn("amx-report", runs[-1])
                    self.assertFalse(any("extended-generate" in cmd for cmd in runs))
                self.assertIn("linux/arm64", runs[-1])
                workers = [cmd for cmd in runs if "extended-run" in cmd or "amx-check" in cmd]
                self.assertEqual(len(workers), 4)
                for role, platform in (("arm", "arm64"), ("intel", "amd64"), ("openpower", "ppc64le"), ("riscv", "riscv64")):
                    cmd = next(cmd for cmd in workers if f"/results/native/{role}" in cmd)
                    self.assertIn(f"linux/{platform}", cmd)
                    self.assertIn("EQUILANE_EXECUTION_MODE=" + ("docker-native" if role == "arm" else "docker-emulated"), cmd)
                    if catalog:
                        self.assertEqual(cmd[cmd.index("--role") + 1], role)
                        self.assertIn("/results/vectors", cmd)
                    else:
                        self.assertEqual(cmd[-2:], ["--jobs", "3"])

    def test_extension_failures_are_retained_and_existing_results_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            completed, calls = self._run(directory, "masked", FAIL_EXTENDED="intel", EXTENSION_CODE="1")
            self.assertEqual(completed.returncode, 2)
            self.assertIn("extended-report", calls[-1])
            result = directory / "results" / "pipeline-summary.json"
            result.write_text("previous observations")
            completed, calls = self._run(directory, "masked")
            self.assertEqual(completed.returncode, 2)
            self.assertEqual(calls, [])
            self.assertEqual(result.read_text(), "previous observations")

    def test_build_failure_invalidates_previous_success_before_docker_runs(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            output = directory / "results"
            (output / "arm").mkdir(parents=True)
            (output / "arm/manifest.json").write_text('{"status":"captured"}')
            (output / "compare-arm.json").write_text('{"status":"pass"}')
            (output / "pipeline-report.html").write_text("old success")
            completed, _ = self._run(directory, "arm", FAIL_BUILD="arm")
            self.assertEqual(completed.returncode, 2, completed.stderr)
            self.assertFalse((output / "arm/manifest.json").exists())
            self.assertFalse((output / "compare-arm.json").exists())
            self.assertIn("failed", (output / "pipeline-report.html").read_text())

    def test_capture_runs_the_built_image_id_without_resolving_mutable_tag(self):
        with tempfile.TemporaryDirectory() as temporary:
            completed, calls = self._run(Path(temporary), "arm")
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(any("--iidfile" in call for call in calls if call[0] == "build"))
            self.assertFalse(any(call[:2] == ["image", "inspect"] for call in calls))
            run = next(call for call in calls if call[0] == "run")
            self.assertIn("sha256:built-arm", run)
            self.assertNotIn("equilane/ubuntu26.04:arm", run)

    def test_explicit_qemu_only_wraps_intel_abi_on_arm64_and_can_be_disabled(self):
        emulator = "/usr/local/bin/qemu-x86_64"
        for architecture, enabled, expected in (("aarch64", "1", True), ("arm64", "0", False),
                                                 ("x86_64", "1", False)):
            with self.subTest(host=architecture, enabled=enabled), tempfile.TemporaryDirectory() as temporary:
                completed, calls = self._run(Path(temporary), "verify", DOCKER_HOST_ARCH=architecture,
                                             EQUILANE_INTEL_QEMU=enabled)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                build = next(c for c in calls if c[0] == "build" and "linux/amd64" in c)
                self.assertIn(f"EQUILANE_INTEL_QEMU={int(expected)}", build)
                runs = [c for c in calls if c[0] == "run"]
                intel = [c for c in runs if "run-native" in c and "linux/amd64" in c]
                self.assertEqual(len(intel), 3)
                self.assertEqual(sum("--compat" in c for c in intel), 1)
                avx = [c for c in runs if "/opt/equilane/10_official_suite/avx" in c]
                self.assertEqual(len(avx), 4)
                self.assertEqual({c[c.index("--role")+1] for c in avx if "run-native" in c}, {"intel", "openpower"})
                self.assertTrue(any("generate-vectors" in c for c in avx))
                self.assertTrue(any("compare-results" in c for c in avx))
                verify = [c for c in runs if "verify-native" in c and "linux/amd64" in c]
                self.assertEqual(len(verify), 1)
                examples = [c for c in runs if "equilane.compat_examples" in c and "linux/amd64" in c]
                self.assertEqual(len(examples), 1)
                self.assertEqual(sum("equilane.compat_report" in c for c in runs), 1)
                for command in runs:
                    explicit = expected and command in intel
                    self.assertEqual(emulator in command, explicit)
                    use_qemu = explicit or (expected and (command in verify or command in examples))
                    self.assertEqual("EQUILANE_QEMU_X86_64=1" in command, use_qemu)
                    if use_qemu:
                        self.assertIn("QEMU_CPU=max", command)
                    if explicit:
                        start = command.index(emulator)
                        self.assertEqual(command[start:start+5], [emulator, "/opt/venv/bin/python",
                                                                  "-m", "equilane", "run-native"])

    def test_compat_runs_both_abis_and_applications_with_one_corpus(self):
        for host in ("aarch64", "riscv64"):
            with self.subTest(host=host), tempfile.TemporaryDirectory() as temporary:
                completed, calls = self._run(Path(temporary), "compat", DOCKER_HOST_ARCH=host,
                                             EQUILANE_COUNT_PER_CASE="47", EQUILANE_CI_URL="")
                self.assertEqual(completed.returncode, 0, completed.stderr)
                runs = [c for c in calls if c[0] == "run"]
                targets = ["intel", "openpower", "arm", "riscv"]
                if host != "riscv64":
                    targets.append("riscv-vlen256")
                self.assertEqual(sum("generate-vectors" in c for c in runs), 1)
                self.assertEqual(runs[0][-4:], ["--count-per-case", "47", "--output", "/results/vectors"])
                self.assertEqual(sum("run-native" in c for c in runs), 2 * len(targets))
                self.assertEqual(sum("equilane.compat_examples" in c for c in runs), len(targets))
                self.assertEqual(sum("compare-results" in c for c in runs), 2 * (len(targets) - 1))
                self.assertFalse(any("capture" in c or "report" in c or "--cases" in c for c in runs))
                for target in targets:
                    role = target.removesuffix("-vlen256")
                    for base in ("/results", "/results/compat"):
                        native = f"{base}/native/{target}"
                        run = next(c for c in runs if "run-native" in c and native in c)
                        self.assertEqual("--compat" in run, base.endswith("/compat"))
                        self.assertEqual(run[run.index("--role")+1], role)
                        self.assertEqual(run[run.index("--input")+1], "/results/vectors")
                        self.assertIn(f"sha256:built-{role}", run)
                        if role != "intel":
                            compare = next(c for c in runs if "compare-results" in c and native in c)
                            self.assertEqual(compare[compare.index("--input"):], [
                                "--input", "/results/vectors", "--intel", f"{base}/native/intel",
                                "--target", native, "--target-role", role,
                                "--output", f"{base}/canonical/compare-{target}", "--showcase-report",
                            ])
                    example = next(c for c in runs if f"/results/compat/examples/{target}" in c)
                    self.assertEqual(example[example.index("--role"):], [
                        "--role", role, "--native", f"/results/compat/native/{target}",
                        "--output", f"/results/compat/examples/{target}",
                    ])
                    self.assertIn(f"sha256:built-{role}", example)
                    for call in (run, example):
                        if role == "riscv" and host == "riscv64":
                            self.assertFalse(any(c.startswith("QEMU_CPU=") for c in call))
                        elif role == "riscv":
                            width = "256" if target.endswith("256") else "128"
                            self.assertIn(f"QEMU_CPU=rva23s64,vlen={width}", call)
                        elif role == "openpower":
                            self.assertIn("QEMU_CPU=power9", call)
                self.assertIn("equilane.compat_report", runs[-1])
                self.assertEqual("--vlen256" in runs[-1], host != "riscv64")

    def test_all_remains_the_standard_abi_pipeline(self):
        with tempfile.TemporaryDirectory() as temporary:
            completed, calls = self._run(Path(temporary), "all")
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertFalse(any("--compat" in c or "equilane.compat_examples" in c
                                 or "equilane.compat_report" in c for c in calls))
            self.assertTrue(any("report" in c and "--canonical" in c for c in calls))

    def test_compat_reports_findings_and_prioritizes_runner_errors(self):
        for variables, expected in (({"CLASSIC_CODE": "1"}, 1), ({"HEADER_CODE": "1"}, 1),
                                    ({"HEADER_REPORT_CODE": "1"}, 1),
                                    ({"HEADER_CODE": "1", "EXAMPLE_CODE": "125"}, 2),
                                    ({"FAIL_COMPAT": "openpower", "CLASSIC_CODE": "1"}, 2),
                                    ({"HEADER_REPORT_CODE": "125"}, 2)):
            with self.subTest(**variables), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                completed, calls = self._run(directory, "compat", **variables)
                self.assertEqual(completed.returncode, expected, completed.stderr)
                self.assertIn("equilane.compat_report", calls[-1])
                self.assertTrue((directory / "results/compat/report.html").is_file())
                errors = directory / "results/launcher-errors"
                self.assertEqual(any(errors.glob("*.json")), expected == 2)
                if "FAIL_COMPAT" in variables:
                    self.assertTrue((errors / "compat-openpower.json").is_file())
                    self.assertFalse(any("/results/compat/examples/openpower" in c for c in calls))

    def test_failed_compat_attempt_preserves_old_evidence_outside_the_active_run(self):
        for failure in ("FAIL_INFO", "FAIL_GENERATE"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                output = directory / "results"
                files = ["compat/report.html", "compat/summary.json", "compat/examples/intel/examples.json",
                         "native/intel/intel-results.manifest.json", "vectors/test-vectors.manifest.json"]
                for name in files + ["avx/keep", "arm/manifest.json"]:
                    path = output / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("old success")
                completed, calls = self._run(directory, "compat", **{failure: "1"}, HEADER_REPORT_CODE="2")
                self.assertEqual(completed.returncode, 2)
                self.assertFalse(any("run-native" in c for c in calls))
                self.assertEqual(json.loads((output / "compat/summary.json").read_text())["exit_code"], 2)
                archive, = (output / "canonical/history").glob("run.*")
                for name in files:
                    self.assertEqual((archive / name).read_text(), "old success")
                    self.assertTrue(not (output / name).exists() or (output / name).read_text() != "old success")
                for name in ("avx/keep", "arm/manifest.json"):
                    self.assertEqual((output / name).read_text(), "old success")

    def test_verify_native_uses_selected_emulator_for_both_abi_test_processes(self):
        spec = importlib.util.spec_from_file_location("native_suite", ROOT / "docker/native_suite.py")
        suite = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(suite)
        for enabled in ("0", "1"):
            with self.subTest(qemu=enabled), tempfile.TemporaryDirectory() as directory, \
                    patch.dict(os.environ, EQUILANE_QEMU_X86_64=enabled), \
                    patch.object(suite.platform, "machine", return_value="x86_64"), \
                    patch.object(suite, "command_run") as execute, patch("builtins.print"):
                self.assertEqual(suite.main(["verify-native", "--target", "intel", "--output", directory]), 0)
                tests = [call.args[0] for call in execute.call_args_list if "unittest" in call.args[0]]
                self.assertEqual([c[c.index("-p") + 1] for c in tests],
                                 ["test_native_codegen.py", "test_native_adversarial.py"])
                for command in tests:
                    self.assertEqual(command[0] == "/usr/local/bin/qemu-x86_64", enabled == "1")

    def test_explicit_qemu_probe_fails_closed_if_the_emulator_is_missing(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, EQUILANE_QEMU_X86_64="1"), \
                patch("equilane.native.subprocess.run", side_effect=FileNotFoundError("missing")) as run:
            with self.assertRaisesRegex(RunnerError, "preflight worker failed"):
                _preflight("lib.so", Path(directory), 2)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][0], "/usr/local/bin/qemu-x86_64")
            self.assertEqual(run.call_args.args[0][2:], ["-m", "equilane.native", "--probe", "lib.so"])

    def test_all_attempts_remaining_targets_after_one_build_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            completed, calls = self._run(Path(temporary), "wrappers", FAIL_BUILD="openpower")
            self.assertEqual(completed.returncode, 2, completed.stderr)
            built = [call[call.index("--tag")+1].rsplit(":",1)[1] for call in calls if call[0] == "build"]
            self.assertEqual(built, ["intel", "openpower", "arm", "riscv"])
            self.assertTrue(any("capture" in call and "riscv" in call for call in calls if call[0] == "run"))

    def test_semantic_mismatch_and_runner_failure_have_distinct_exit_codes(self):
        for code in ("1", "2", "125"):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as temporary:
                completed, _ = self._run(Path(temporary), "wrappers", COMPARE_CODE=code)
                self.assertEqual(completed.returncode, 1 if code == "1" else 2, completed.stderr)

    def test_disconnected_docker_still_emits_an_error_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            markers = []
            for role in ("intel", "openpower", "arm", "riscv", "riscv-vlen256"):
                previous = directory / "results" / "native" / role
                previous.mkdir(parents=True)
                stem = "power" if role == "openpower" else "riscv" if role == "riscv-vlen256" else role
                for name in (f"{stem}-results.manifest.json", "native-traceability.json"):
                    marker = previous / name
                    marker.write_text('{"complete":true}')
                    markers.append(marker)
            completed, _ = self._run(directory, "all", FAIL_INFO="1")
            self.assertEqual(completed.returncode, 2)
            self.assertTrue(all(not marker.exists() for marker in markers))
            summary = json.loads((directory / "results/pipeline-summary.json").read_text())
            self.assertEqual(summary["status"], "error")


if __name__ == "__main__":
    unittest.main()
