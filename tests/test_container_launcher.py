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
    if "capture" in args and os.environ.get("FAIL_CAPTURE") == args[args.index("--target")+1]: sys.exit(125)
    if "compare" in args: sys.exit(int(os.environ.get("COMPARE_CODE", "0")))
    if "report" in args:
        mount=args[args.index("--mount")+1]
        directory=pathlib.Path(mount.split("src=",1)[1].split(",dst=",1)[0])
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
                self.assertEqual(len(intel), 2)
                avx = [c for c in runs if "/opt/equilane/10_official_suite/avx" in c]
                self.assertEqual(len(avx), 4)
                self.assertEqual({c[c.index("--role")+1] for c in avx if "run-native" in c}, {"intel", "openpower"})
                self.assertTrue(any("generate-vectors" in c for c in avx))
                self.assertTrue(any("compare-results" in c for c in avx))
                verify = [c for c in runs if "verify-native" in c and "linux/amd64" in c]
                self.assertEqual(len(verify), 1)
                for command in runs:
                    explicit = expected and command in intel
                    self.assertEqual(emulator in command, explicit)
                    use_qemu = explicit or (expected and command in verify)
                    self.assertEqual("EQUILANE_QEMU_X86_64=1" in command, use_qemu)
                    if use_qemu:
                        self.assertIn("QEMU_CPU=max", command)
                    if explicit:
                        start = command.index(emulator)
                        self.assertEqual(command[start:start+5], [emulator, "/opt/venv/bin/python",
                                                                  "-m", "equilane", "run-native"])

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
