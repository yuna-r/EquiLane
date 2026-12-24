"""EquiLane command-line entry point."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys
from typing import Sequence

from .branding import COMMAND, DESCRIPTION, NAME, OUTPUT_DIRECTORY
from .canonical import JSONValue, atomic_write, dump_bytes, dumps, read_canonical_json
from .cases import CaseRegistry, load_case_definitions
from .comparison import ComparisonContext, compare_artifacts, load_comparison_context
from .console import (
    CheckProgress,
    QualityGateProgress,
    print_quality_metrics,
    print_verification_metrics,
)
from .errors import (
    EXIT_MATCH,
    EXIT_MISMATCH,
    EXIT_RUNNER,
    EXIT_SPECIFICATION,
    EXIT_UNSUPPORTED,
    EquiLaneError,
    RunnerError,
    UnsupportedError,
    ValidationError,
)
from .generator import DEFAULT_SEED, PROFILE_COUNTS, generate_artifact
from .isa import ISARegistry, load_isa_registry
from .metrics import collect_verification_metrics
from .project import load_project
from .quality import (
    QualityRun,
    collect_quality_metrics,
    run_quality_gates,
)
from .targets import TARGETS, TARGET_ROLES, TARGET_TARGETS


def _parse_jobs(value: str) -> int:
    if value == "auto":
        return max(1, os.cpu_count() or 1)
    try:
        jobs = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("jobs must be a positive integer or 'auto'") from exc
    if jobs < 1:
        raise argparse.ArgumentTypeError("jobs must be at least 1")
    return jobs


def _contract_paths(args: argparse.Namespace) -> tuple[Path, Path]:
    cases_path = args.cases
    isa_path = args.isa_registry
    if cases_path is None or isa_path is None:
        project = load_project(args.project)
        cases_path = project.suite if cases_path is None else cases_path
        isa_path = project.isa_registry if isa_path is None else isa_path
    return cases_path, isa_path


def _contracts(args: argparse.Namespace) -> tuple[CaseRegistry, ISARegistry]:
    cases_path, isa_path = _contract_paths(args)
    isa = load_isa_registry(isa_path)
    cases = load_case_definitions(cases_path, isa_registry=isa)
    return cases, isa


def _print(value: JSONValue) -> None:
    print(dumps(value))


def _selected_targets(values: Sequence[str] | None) -> tuple[str, ...]:
    requested = set(values or ("openpower",))
    if "all" in requested:
        return TARGET_TARGETS
    return tuple(role for role in TARGET_TARGETS if role in requested)


def _target_manifest(args: argparse.Namespace) -> Path:
    if args.openpower is not None:
        if args.target_role not in (None, "openpower"):
            raise ValidationError("--openpower requires --target-role openpower; use --target")
        return args.openpower
    return args.target


def _validate_cases(args: argparse.Namespace) -> int:
    cases_path, isa_path = _contract_paths(args)
    isa = load_isa_registry(isa_path)
    cases = load_case_definitions(cases_path, isa_registry=isa)
    _print(
        {
            "case_count": len(cases),
            "case_definitions_sha256": cases.sha256,
            "case_ids": list(cases.ids),
            "isa_registry_sha256": isa.sha256,
            "status": "valid",
        }
    )
    return EXIT_MATCH


def _generate_vectors(args: argparse.Namespace) -> int:
    cases_path, isa_path = _contract_paths(args)
    isa = load_isa_registry(isa_path)
    cases = load_case_definitions(cases_path, isa_registry=isa)
    result = generate_artifact(
        cases=cases,
        isa_registry=isa,
        output=args.output,
        profile=args.profile,
        count_per_case=args.count_per_case,
        seed=args.seed,
        jobs=args.jobs,
    )
    _print(
        {
            "case_definitions_sha256": result.case_definitions_sha256,
            "manifest": str(result.manifest_path),
            "record_count": result.record_count,
            "sha256": result.sha256,
            "status": "generated",
            "used_isa_contract_sha256": result.used_isa_contract.sha256,
        }
    )
    return EXIT_MATCH


def _validate_artifact(args: argparse.Namespace) -> int:
    from .artifacts import validate_input_artifact, validate_result_artifact, validate_runner_attempt

    if args.kind == "attempt":
        attempt = validate_runner_attempt(args.manifest)
        if args.input is not None:
            if attempt["failure_stage"] == "input_validation":
                from .canonical import sha256_file
                directory = args.input if args.input.is_dir() else args.input.parent
                try:
                    digest = sha256_file(directory / "test-vectors.jsonl")
                except ValidationError:
                    digest = None
                if digest != attempt.get("candidate_input_sha256"):
                    raise ValidationError("runner attempt candidate input hash mismatch")
            else:
                cases, isa = _contracts(args)
                inputs = validate_input_artifact(args.input, cases, isa, stream=True)
                attempt = validate_runner_attempt(args.manifest, input_artifact=inputs)
        _print({"kind": "attempt", "manifest": str(args.manifest), "role": attempt["runner"]["role"],
                "status": attempt["outcome"], "failure_stage": attempt["failure_stage"],
                "diagnostic": attempt["diagnostic"]})
        return EXIT_RUNNER

    cases, isa = _contracts(args)
    if args.kind == "input":
        artifact = validate_input_artifact(args.manifest, cases, isa, stream=True)
        _print(
            {
                "kind": "input",
                "manifest": str(artifact.manifest_path),
                "record_count": len(artifact.records),
                "status": "valid",
            }
        )
        return EXIT_MATCH
    if args.input is None:
        raise ValidationError("--input is required when validating a result artifact")
    input_artifact = validate_input_artifact(args.input, cases, isa, stream=True)
    try:
        artifact = validate_result_artifact(
            args.manifest, cases, isa, input_artifact=input_artifact
        )
    except ValidationError as exc:
        raise RunnerError(f"invalid runner result artifact: {exc}") from exc
    _print(
        {
            "development_fixture": artifact.development_fixture,
            "kind": "result",
            "manifest": str(artifact.manifest_path),
            "record_count": len(artifact.records),
            "role": artifact.role,
            "status": "valid",
        }
    )
    return EXIT_MATCH


def _fixture_run(args: argparse.Namespace) -> int:
    from .artifacts import validate_input_artifact, validate_result_artifact
    from .fixture import run_fixture

    if not args.i_understand_this_is_not_native_evidence:
        raise UnsupportedError(
            "fixture-run requires --i-understand-this-is-not-native-evidence"
        )
    cases, isa = _contracts(args)
    input_artifact = validate_input_artifact(args.input, cases, isa)
    result = run_fixture(
        input_artifact=input_artifact,
        cases=cases,
        isa_registry=isa,
        role=args.role,
        output=args.output,
        jobs=args.jobs,
    )
    try:
        validated = validate_result_artifact(
            result.manifest_path,
            cases,
            isa,
            input_artifact=input_artifact,
        )
    except ValidationError as exc:
        raise RunnerError(f"fixture produced an invalid result artifact: {exc}") from exc
    if not validated.development_fixture:
        raise ValidationError("fixture output did not retain its development marker")
    _print(
        {
            "manifest": str(result.manifest_path),
            "native_evidence": False,
            "record_count": result.record_count,
            "role": args.role,
            "sha256": result.sha256,
            "status": "fixture_complete",
        }
    )
    return EXIT_MATCH


def _compare_results(args: argparse.Namespace) -> int:
    cases, isa = _contracts(args)
    context = load_comparison_context(
        cases=cases,
        isa_registry=isa,
        input_manifest=args.input,
        stream=True,
        intel_manifest=args.intel,
        openpower_manifest=_target_manifest(args),
        target_role=args.target_role,
    )
    result = compare_artifacts(
        context,
        output=args.output,
        allow_development_fixtures=args.allow_development_fixtures,
        jobs=args.jobs,
        failure_limit=args.failure_limit,
    )
    value = result.as_json()
    if args.showcase_report:
        from .showcase import write_showcase_report
        inputs = context.input_artifact
        report_summary = dict(read_canonical_json(result.files.summary_path))
        report_summary["case_input_counts"] = dict(Counter(str(r["case_id"]) for r in inputs.records))
        execution_counts = {"execution_errors": 0, "unsupported": 0, "invalid_inputs": 0}
        native_findings = []
        native_findings_total = 0
        detail_limit = args.failure_limit
        if detail_limit is None and inputs.manifest["profile"] == "adversarial":
            detail_limit = 128
        for record in inputs.records:
            input_id = str(record["input_id"])
            intel = context.intel_artifact.records[input_id]
            target = context.openpower_artifact.records[input_id]
            statuses = {intel["status"], target["status"]}
            if statuses & {"runtime_error", "signal", "infrastructure_error"}:
                execution_counts["execution_errors"] += 1
            elif "unsupported" in statuses:
                execution_counts["unsupported"] += 1
            elif "invalid_input" in statuses:
                execution_counts["invalid_inputs"] += 1
            if statuses != {"ok"} or intel.get("observed") != target.get("observed"):
                native_findings_total += 1
                if detail_limit is None or len(native_findings) < detail_limit:
                    native_findings.append({"case_id": record["case_id"], "input_id": input_id,
                                            "target_role": args.target_role, "input": record,
                                            "intel": intel, "target": target})
        report_summary["execution_counts"] = execution_counts
        report_summary["native_findings"] = native_findings
        report_summary["native_findings_total"] = native_findings_total
        report = write_showcase_report(
            args.output / "showcase.html", cases=[cases.get(key) for key in inputs.case_ids],
            summary=report_summary,
            profile=str(inputs.manifest["profile"]),
            seed=str(inputs.manifest.get("seed", next((r["generation"]["seed"] for r in inputs.records
                                                      if "seed" in r["generation"]), "not-recorded"))),
            vector_sha256=inputs.sha256, case_definitions_sha256=inputs.case_definitions_sha256,
            isa_contract_sha256=inputs.used_isa_contract.sha256,
            generated_at=datetime.now(timezone.utc),
            native_evidence=not (context.intel_artifact.development_fixture or context.openpower_artifact.development_fixture),
            target_roles=(args.target_role,),
        )
        value["showcase_report"] = str(report)
    _print(value)
    return result.exit_code


def _verify_replay(args: argparse.Namespace) -> int:
    from .replay import load_failure_bundle, verify_replay_artifacts

    try:
        bundle = load_failure_bundle(args.failure)
    except ValidationError as exc:
        _print(
            {
                "reason": str(exc),
                "stage": "bundle_validation",
                "status": "invalid_bundle",
            }
        )
        return EXIT_SPECIFICATION

    try:
        target_role = args.target_role or ("openpower" if args.openpower is not None else bundle.target_role)
        intel_manifest = (
            args.intel
            if args.intel.is_absolute()
            else bundle.root / args.intel
        )
        selected_manifest = _target_manifest(args)
        openpower_manifest = (
            selected_manifest
            if selected_manifest.is_absolute()
            else bundle.root / selected_manifest
        )
        verification, intel, power = verify_replay_artifacts(
            bundle,
            intel_manifest=intel_manifest,
            openpower_manifest=openpower_manifest,
            target_role=target_role,
        )
    except ValidationError as exc:
        _print(
            {
                "input_id": bundle.failure["input_id"],
                "reason": str(exc),
                "stage": "replay_result_validation",
                "status": "runner_error",
            }
        )
        return EXIT_RUNNER

    development_artifacts = (
        bundle.baseline_intel.development_fixture,
        bundle.baseline_openpower.development_fixture,
        intel.development_fixture,
        power.development_fixture,
    )
    if any(development_artifacts) and not args.allow_development_fixtures:
        _print(
            {
                "input_id": bundle.failure["input_id"],
                "reason": "development fixtures require --allow-development-fixtures",
                "status": "unsupported",
            }
        )
        return EXIT_UNSUPPORTED

    result: dict[str, JSONValue] = {
        "environment_differences": verification.environment_differences,
        "input_id": bundle.failure["input_id"],
        "replay_comparison": verification.replay_comparison,
        "result_differences": verification.result_differences,
        "status": "reproduced" if verification.reproduced else "not_reproduced",
    }
    _print(result)
    return EXIT_MATCH if verification.reproduced else EXIT_MISMATCH


def _native_run(args: argparse.Namespace) -> int:
    from .native import run_native

    cases, isa = _contract_paths(args)
    result = run_native(input_artifact=args.input, cases=cases, isa_registry=isa,
                        role=args.role, output=args.output, library=args.library,
                        compiler=args.compiler, timeout=args.timeout, jobs=args.jobs, compat=args.compat)
    errors = sum(record["status"] != "ok" for record in result.records)
    _print({"status": "native_complete" if not errors else "native_execution_failed",
            "role": args.role, "manifest": str(result.manifest_path),
            "record_count": result.record_count, "execution_errors": errors,
            "native_evidence": True, "sha256": result.sha256})
    return EXIT_RUNNER if errors else EXIT_MATCH


def _validate_native_trace(args: argparse.Namespace) -> int:
    from .artifacts import validate_input_artifact
    from .native_traceability import validate_traceability
    cases,isa=_contracts(args)
    inputs=validate_input_artifact(args.input,cases,isa,stream=True)
    trace=validate_traceability(args.output,input_artifact=inputs,cases=cases,isa_registry=isa,role=args.role)
    _print({"status":"valid","role":args.role,"case_count":len(trace["cases"]),
            "result_sha256":trace["result_sha256"]})
    return EXIT_MATCH


def _fixture_replay(args: argparse.Namespace) -> int:
    """Replay an embedded input with explicitly opted-in local Python models."""

    from .artifacts import validate_result_artifact
    from dataclasses import replace
    from .development import load_development_case
    from .fixture import run_fixture
    from .replay import load_failure_bundle

    from .native_replay import project_replay_cases, replay_native, validate_local_isa

    suite, isa_path = _contract_paths(args)
    local_isa = load_isa_registry(isa_path)
    # An explicit --cases selection always takes priority over project packs.
    local_cases = load_case_definitions(suite, isa_registry=local_isa) if args.cases else suite
    if not args.i_understand_this_is_not_native_evidence:
        result = replay_native(failure=args.failure, role=args.role, output=args.output,
                               local_cases=local_cases, local_isa=local_isa, library=args.library,
                               compiler=args.compiler, timeout=args.timeout, jobs=args.jobs)
        errors = sum(record["status"] != "ok" for record in result.records)
        _print({"status": "native_replay_complete" if not errors else "native_replay_failed",
                "manifest": str(result.manifest_path), "record_count": result.record_count,
                "role": args.role, "native_evidence": True})
        return EXIT_RUNNER if errors else EXIT_MATCH
    bundle = load_failure_bundle(args.failure)
    if args.role not in ("intel", bundle.target_role):
        raise ValidationError("replay role must be Intel or the failure bundle's target")
    output = Path(args.output)
    if any((output / target.manifest_file).exists() for target in TARGETS.values()):
        raise ValidationError("replay output already contains a result manifest; use a fresh directory")
    validate_local_isa(bundle, local_isa)
    if isinstance(local_cases, Path):
        local_cases = project_replay_cases(bundle, local_cases, local_isa)
    models = {}
    for embedded in bundle.cases:
        local = local_cases.get(embedded.id)
        local_data = dict(local.data)
        for optional in ("arm", "riscv"):
            if optional not in embedded.data:
                local_data.pop(optional, None)
        if local_data != embedded.data:
            raise ValidationError(f"replay local model contract differs from the failure bundle: {embedded.id}")
        load_development_case(local)
        # Keep the authenticated embedded contract, but use the explicitly
        # configured local model source. Extra files in a bundle are not code.
        models[embedded.id] = replace(embedded, source_path=local.source_path)
    replay_cases = CaseRegistry(models, bundle.cases.sha256)
    result = run_fixture(
        input_artifact=bundle.input_artifact,
        cases=replay_cases,
        isa_registry=local_isa,
        role=args.role,
        output=output,
        jobs=args.jobs,
    )
    validated = validate_result_artifact(
        result.manifest_path, bundle.cases, local_isa,
        input_artifact=bundle.input_artifact,
    )
    if not validated.development_fixture:
        raise RunnerError("development replay lost its fixture marker")
    _print({"status": "fixture_replay_complete", "manifest": str(result.manifest_path),
            "record_count": result.record_count, "role": args.role,
            "native_evidence": False})
    return EXIT_MATCH


def _development_check(args: argparse.Namespace) -> int:
    """Run the complete non-native authoring loop with one command."""

    from .fixture import run_fixture

    if args.coverage and not args.quality:
        raise ValidationError("--coverage requires --quality")
    started_at = datetime.now(timezone.utc)
    target_roles = _selected_targets(args.target)
    total_steps = 5 + 2 * len(target_roles) + int(args.quality)
    progress = CheckProgress(enabled=not args.quiet, steps=total_steps)
    with progress.stage(1, "Prepare suite"):
        cases_path, isa_path = _contract_paths(args)
        isa = load_isa_registry(isa_path)
        cases = load_case_definitions(cases_path, isa_registry=isa)
        if args.output is None:
            stamp = started_at.strftime("%Y%m%dT%H%M%S%fZ")
            output = Path(OUTPUT_DIRECTORY) / "checks" / stamp
        else:
            output = args.output
        if output.exists():
            raise ValidationError(
                f"check output already exists; choose a fresh path: {output}"
            )

    requested_count = (
        (PROFILE_COUNTS[args.profile] if args.profile == "adversarial" else 8)
        if args.count_per_case is None
        else args.count_per_case
    )
    from .generator import case_record_count
    expected_records = (sum(case_record_count(case, requested_count) for case in cases)
                        if requested_count > 0 else None)
    with progress.stage(
        2, "Generate test vectors", total=expected_records
    ) as update:
        generated = generate_artifact(
            cases=cases,
            isa_registry=isa,
            output=output / "vectors",
            profile=args.profile,
            count_per_case=requested_count,
            seed=args.seed,
            jobs=args.jobs,
            progress=update,
            retain_records=True,
        )
        inputs = generated.as_validated_artifact()

    with progress.stage(
        3, "Run Intel fixture", total=generated.record_count
    ) as update:
        intel = run_fixture(
            input_artifact=inputs,
            cases=cases,
            isa_registry=isa,
            role="intel",
            output=output / "intel",
            jobs=args.jobs,
            progress=update,
        )
        intel_artifact = intel.as_validated_artifact()

    target_artifacts = {}
    next_step = 4
    for role in target_roles:
        with progress.stage(
            next_step, f"Run {TARGETS[role].label} fixture", total=generated.record_count
        ) as update:
            fixture = run_fixture(
                input_artifact=inputs,
                cases=cases,
                isa_registry=isa,
                role=role,
                output=output / role,
                jobs=args.jobs,
                progress=update,
            )
            target_artifacts[role] = fixture.as_validated_artifact()
        next_step += 1

    comparison = output / "comparison"
    summaries: dict[str, JSONValue] = {}
    verdicts = []
    for role in target_roles:
        label = "Validate + compare results" if len(target_roles) == 1 else f"Compare Intel / {TARGETS[role].label}"
        destination = comparison if len(target_roles) == 1 else comparison / role
        with progress.stage(next_step, label, total=generated.record_count) as update:
            compared = compare_artifacts(
                ComparisonContext(cases, isa, inputs, intel_artifact, target_artifacts[role], target_role=role),
                output=destination,
                allow_development_fixtures=True,
                progress=update,
                jobs=args.jobs,
            )
            verdicts.append(compared.exit_code)
            summaries[role] = read_canonical_json(compared.files.summary_path)
        next_step += 1
    exit_code = next((code for code in (EXIT_UNSUPPORTED, EXIT_RUNNER, EXIT_MISMATCH) if code in verdicts), EXIT_MATCH)
    if len(target_roles) > 1:
        counters = ("record_count", "matched_inputs", "mismatched_inputs", "not_comparable_inputs", "mismatch_atoms")
        aggregate: dict[str, JSONValue] = {
            "artifact_type": "ioitf.comparison-summary",
            "schema_version": 1,
            "targets": summaries,
            **{key: sum(int(value[key]) for value in summaries.values()) for key in counters},
            "failure_bundles": [f"{role}/{bundle}" for role, value in summaries.items()
                                for bundle in value["failure_bundles"]],
        }
        aggregate["outcome"] = ("not_comparable" if aggregate["not_comparable_inputs"] else
                                "mismatch" if aggregate["mismatched_inputs"] else "pass")
        atomic_write(comparison / "summary.json", dump_bytes(aggregate, newline=True))

    report_label = (
        "Build showcase report" if args.showcase_report and not args.quality else "Finalize artifacts"
    )
    with progress.stage(next_step, report_label):
        summary = read_canonical_json(comparison / "summary.json")
        assert isinstance(summary, dict)
        summary["case_input_counts"] = dict(Counter(str(r["case_id"]) for r in inputs.records))
        metrics = collect_verification_metrics(cases, summary)
        result: dict[str, JSONValue] = {
            "artifacts": str(output),
            "case_count": len(cases),
            "development_fixture": True,
            "jobs": args.jobs,
            "native_evidence": False,
            "record_count": generated.record_count,
            "comparison_record_count": summary["record_count"],
            "target_roles": list(target_roles),
            "status": summary["outcome"],
        }
        def build_showcase(quality: dict[str, JSONValue] | None = None) -> None:
            from .showcase import write_showcase_report

            showcase = write_showcase_report(
                output / "showcase.html",
                cases=cases,
                summary=summary,
                profile=args.profile,
                seed=args.seed,
                vector_sha256=generated.sha256,
                case_definitions_sha256=generated.case_definitions_sha256,
                isa_contract_sha256=generated.used_isa_contract.sha256,
                generated_at=started_at,
                native_evidence=False,
                quality=quality,
                target_roles=target_roles,
            )
            result["showcase_report"] = str(showcase)

        if args.showcase_report and not args.quality:
            build_showcase()

    quality_metrics = collect_quality_metrics(cases)
    quality_run: QualityRun | None = None
    if args.quality:
        with progress.stage(next_step + 1, "Run quality gates"):
            project_root = (load_project().path.resolve().parent if args.project is None
                            else args.project.resolve().parent)
            progress.open_details()
            gate_progress = QualityGateProgress(
                enabled=progress.enabled,
                interactive=progress.interactive,
                stream=progress.stream,
            )
            try:
                quality_run = run_quality_gates(
                    project_root,
                    output / "quality",
                    jobs=args.jobs,
                    progress=gate_progress.update,
                    coverage=args.coverage,
                )
            finally:
                gate_progress.close()
            result["quality_report"] = str(quality_run.report_path)
            result["quality_status"] = quality_run.status
            if quality_run.status != "pass":
                result["status"] = "quality_failed"

    status = str(summary["outcome"]).upper()
    if quality_run is not None and quality_run.status != "pass":
        status = "QUALITY FAILED"
    final_step = total_steps
    with progress.stage(final_step, f"{status} - {generated.record_count:,} trials"):
        if args.showcase_report and quality_run is not None:
            quality_summary = read_canonical_json(quality_run.report_path)
            assert isinstance(quality_summary, dict)
            build_showcase(quality_summary)
    if not args.quiet:
        print_verification_metrics(metrics)
        print_quality_metrics(quality_metrics, deep=quality_run)
    _print(result)
    if quality_run is not None and quality_run.status != "pass" and exit_code == EXIT_MATCH:
        return EXIT_MISMATCH
    return exit_code


def _add_contract_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--project",
        type=Path,
        help="project file (default: equilane.toml, falling back to ioitf.toml)",
    )
    parser.add_argument("--cases", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--isa-registry", type=Path, help=argparse.SUPPRESS)


def _serve_dashboard(args: argparse.Namespace) -> int:
    from .server import serve

    project = load_project(args.project)
    try:
        serve(
            host=args.host,
            port=args.port,
            project=project.path.resolve(),
            reports_root=args.reports.resolve(),
        )
    except KeyboardInterrupt:
        return EXIT_MATCH
    return EXIT_MATCH


def _parse_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def _mismatch_report(args: argparse.Namespace) -> int:
    from .canonical import load_file
    from .mismatch_report import python_summary, write_mismatch_report

    sources = [args.quality]
    if args.observations is not None:
        sources.append(args.observations)
    if any(args.output.resolve() == source.resolve() for source in sources):
        raise ValidationError("mismatch report output must differ from its evidence files")
    summary = load_file(args.quality)
    if not isinstance(summary, dict):
        raise ValidationError("mismatch report requires a quality summary object")
    observations = None
    if args.observations is not None:
        observations = load_file(args.observations)
        if not isinstance(observations, dict):
            raise ValidationError("mismatch report observations must be an object")
    python = python_summary(summary)
    report = write_mismatch_report(args.output, summary=summary, observations=observations)
    _print({
        "status": "report_written",
        "report": str(report),
        "model_finding_count": len(python["model_output_mismatches"]),
        "native_observations_attached": observations is not None,
        "verification_rerun": False,
    })
    return EXIT_MATCH


def _run_extension(function, *args, **kwargs) -> int:
    """Keep validation failures distinct from observed differences in every backend."""
    try:
        result = function(*args, **kwargs)
    except (KeyError, ValueError) as exc:
        raise ValidationError(f"invalid extension request or artifact: {exc}") from exc
    except RuntimeError as exc:
        raise RunnerError(str(exc)) from exc
    _print(result)
    return result["exit_code"]


def _amx_check(args: argparse.Namespace) -> int:
    from .amx import run_check
    return _run_extension(run_check, args.output, compiler=args.compiler, jobs=args.jobs)


def _amx_report(args: argparse.Namespace) -> int:
    from .amx_report import write_report
    return _run_extension(write_report, args.input)


def _extended_generate(args: argparse.Namespace) -> int:
    from .extended import generate_extended_artifact
    return _run_extension(generate_extended_artifact, args.catalog, args.output, names=args.name,
                          count_per_case=args.count_per_case, seed=args.seed)


def _extended_run(args: argparse.Namespace) -> int:
    from .extended import run_extended_native
    return _run_extension(run_extended_native, args.input, args.output, role=args.role,
                          compiler=args.compiler, timeout=args.timeout)


def _extended_compare(args: argparse.Namespace) -> int:
    from .extended import compare_extended_artifacts
    return _run_extension(compare_extended_artifacts, args.intel, args.target, args.output)


def _extended_report(args: argparse.Namespace) -> int:
    from .extended_report import write_report
    return _run_extension(write_report, args.input)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=COMMAND,
        description=f"{NAME} — {DESCRIPTION}",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    from .amx import add_check_arguments

    amx_check = subcommands.add_parser("amx-check", help="compare portable C and Python AMX state and buffers")
    add_check_arguments(amx_check, _parse_jobs)
    amx_check.set_defaults(handler=_amx_check)

    amx_report = subcommands.add_parser("amx-report", help="verify portable AMX checks across four Linux architectures")
    amx_report.add_argument("--input", type=Path, required=True, help="directory containing native/<role>/summary.json")
    amx_report.set_defaults(handler=_amx_report)

    extended_generate = subcommands.add_parser("extended-generate", help="generate shared inputs for expanded SIMD APIs")
    extended_generate.add_argument("--catalog", type=Path, default=Path("contracts/simde-pure-values.json"))
    extended_generate.add_argument("--output", type=Path, required=True)
    extended_generate.add_argument("--name", action="append")
    extended_generate.add_argument("--count-per-case", type=int, default=32)
    extended_generate.add_argument("--seed", default=DEFAULT_SEED)
    extended_generate.set_defaults(handler=_extended_generate)

    extended_run = subcommands.add_parser("extended-run", help="execute expanded SIMD inputs through real C implementations")
    extended_run.add_argument("--input", type=Path, required=True)
    extended_run.add_argument("--output", type=Path, required=True)
    extended_run.add_argument("--role", choices=tuple(TARGETS), required=True)
    extended_run.add_argument("--compiler", default="clang")
    extended_run.add_argument("--timeout", type=float, default=5.0)
    extended_run.set_defaults(handler=_extended_run)

    extended_compare = subcommands.add_parser("extended-compare", help="compare expanded SIMD results against actual Intel intrinsics")
    extended_compare.add_argument("--intel", type=Path, required=True)
    extended_compare.add_argument("--target", type=Path, required=True)
    extended_compare.add_argument("--output", type=Path, required=True)
    extended_compare.set_defaults(handler=_extended_compare)

    extended_report = subcommands.add_parser("extended-report", help="verify four extended runs and compare bytes and FP flags")
    extended_report.add_argument("--input", type=Path, required=True, help="directory containing vectors and native/<role>")
    extended_report.set_defaults(handler=_extended_report)

    dashboard = subcommands.add_parser("serve", help="serve the local report dashboard")
    dashboard.add_argument("--project", type=Path, help="suite project file")
    dashboard.add_argument(
        "--host", choices=("127.0.0.1", "localhost", "::1", "0.0.0.0"),
        default="127.0.0.1",
        help="bind address (use 0.0.0.0 inside Docker with a localhost port mapping)",
    )
    dashboard.add_argument("--port", type=_parse_port, default=8765)
    dashboard.add_argument(
        "--reports", type=Path, default=Path(OUTPUT_DIRECTORY) / "checks",
        help="directory containing generated reports",
    )
    dashboard.set_defaults(handler=_serve_dashboard)

    check = subcommands.add_parser(
        "check",
        help="run the complete development-only authoring loop",
    )
    _add_contract_arguments(check)
    check.add_argument("--output", type=Path)
    check.add_argument(
        "--target", action="append", choices=(*TARGET_TARGETS, "all"),
        help="target compared with Intel (repeatable; default: openpower)",
    )
    check.add_argument(
        "--profile",
        choices=("smoke", "standard", "exhaustive-small", "stress", "adversarial"),
        default="smoke",
    )
    check.add_argument("--count-per-case", type=int,
                       help="inputs per case (default: 8, or 512 for adversarial)")
    check.add_argument("--seed", default=DEFAULT_SEED)
    check.add_argument(
        "-j",
        "--jobs",
        default=1,
        type=_parse_jobs,
        help="case-level worker processes (positive integer or 'auto')",
    )
    check.add_argument(
        "--showcase-report",
        action="store_true",
        help="write a self-contained presentation-style HTML report",
    )
    check.add_argument(
        "--quality",
        action="store_true",
        help="run independent tests, sanitizer, and cross-build quality gates",
    )
    check.add_argument(
        "--coverage",
        action="store_true",
        help="collect source line coverage while running --quality",
    )
    check.add_argument(
        "--quiet",
        action="store_true",
        help="suppress progress on stderr; final JSON still goes to stdout",
    )
    check.set_defaults(handler=_development_check)

    mismatch_report = subcommands.add_parser(
        "mismatch-report", help="write a detailed HTML view of recorded mismatch evidence",
    )
    mismatch_report.add_argument("--quality", required=True, type=Path,
                                 help="quality/summary.json or standalone quality_runner summary")
    mismatch_report.add_argument("--observations", type=Path,
                                 help="optional, separately recorded native observation snapshot")
    mismatch_report.add_argument("--output", required=True, type=Path, help="self-contained HTML output")
    mismatch_report.set_defaults(handler=_mismatch_report)

    validate_cases = subcommands.add_parser("validate-cases")
    _add_contract_arguments(validate_cases)
    validate_cases.set_defaults(handler=_validate_cases)

    generate = subcommands.add_parser("generate-vectors")
    _add_contract_arguments(generate)
    generate.add_argument("--output", required=True, type=Path)
    generate.add_argument(
        "--profile",
        choices=("smoke", "standard", "exhaustive-small", "stress", "adversarial"),
        default="smoke",
    )
    generate.add_argument("--count-per-case", type=int)
    generate.add_argument("--seed", default=DEFAULT_SEED)
    generate.add_argument(
        "-j", "--jobs", default=1, type=_parse_jobs,
        help="case-level worker processes (positive integer or 'auto')",
    )
    generate.set_defaults(handler=_generate_vectors)

    validate = subcommands.add_parser("validate-artifact")
    _add_contract_arguments(validate)
    validate.add_argument("--kind", choices=("input", "result", "attempt"), required=True)
    validate.add_argument("--manifest", required=True, type=Path)
    validate.add_argument("--input", type=Path)
    validate.set_defaults(handler=_validate_artifact)

    fixture = subcommands.add_parser("fixture-run")
    _add_contract_arguments(fixture)
    fixture.add_argument("--input", required=True, type=Path)
    fixture.add_argument("--role", choices=TARGET_ROLES, required=True)
    fixture.add_argument("--output", required=True, type=Path)
    fixture.add_argument(
        "-j", "--jobs", default=1, type=_parse_jobs,
        help="case-level worker processes (positive integer or 'auto')",
    )
    fixture.add_argument(
        "--i-understand-this-is-not-native-evidence",
        action="store_true",
        dest="i_understand_this_is_not_native_evidence",
    )
    fixture.set_defaults(handler=_fixture_run)

    native = subcommands.add_parser("run-native", help="compile and run real C ABI cases in isolated Linux workers")
    _add_contract_arguments(native)
    native.add_argument("--input", "--vectors", required=True, type=Path)
    native.add_argument("--role", choices=TARGET_ROLES, required=True)
    native.add_argument("--output", required=True, type=Path)
    native.add_argument("--compiler", default="clang")
    native.add_argument("--library", type=Path, help="existing library with authenticated build-evidence.json")
    native.add_argument("--compat", action="store_true",
                        help="invoke SSE/SSE2 through the public intrinsic headers")
    native.add_argument("--timeout", type=float, default=5.0, help="per-call worker deadline in seconds")
    native.add_argument("-j", "--jobs", type=_parse_jobs, default=1)
    native.set_defaults(handler=_native_run)

    trace = subcommands.add_parser("validate-native-trace", help="verify native traceability, case bindings and retained build artifacts")
    _add_contract_arguments(trace)
    trace.add_argument("--input", required=True, type=Path)
    trace.add_argument("--role", choices=TARGET_ROLES, required=True)
    trace.add_argument("--output", required=True, type=Path, help="native result directory")
    trace.set_defaults(handler=_validate_native_trace)

    compare = subcommands.add_parser("compare-results")
    _add_contract_arguments(compare)
    compare.add_argument("--input", required=True, type=Path)
    compare.add_argument("--intel", required=True, type=Path)
    compare_target = compare.add_mutually_exclusive_group(required=True)
    compare_target.add_argument("--openpower", type=Path)
    compare_target.add_argument("--target", type=Path, help="result manifest for --target-role")
    compare.add_argument("--target-role", choices=TARGET_TARGETS, default="openpower")
    compare.add_argument("--output", required=True, type=Path)
    compare.add_argument(
        "-j", "--jobs", default=1, type=_parse_jobs,
        help="case-level worker processes (positive integer or 'auto')",
    )
    compare.add_argument("--allow-development-fixtures", action="store_true")
    compare.add_argument("--failure-limit", type=int,
                         help="maximum standalone replay bundles; all differences remain in JSONL (default: unlimited)")
    compare.add_argument("--showcase-report", action="store_true", help="write the searchable HTML report from these validated artifacts")
    compare.set_defaults(handler=_compare_results)

    replay = subcommands.add_parser("replay", help="replay a failure with native C, or explicitly opt into development models")
    _add_contract_arguments(replay)
    replay.add_argument("--failure", required=True, type=Path)
    replay.add_argument("--role", choices=TARGET_ROLES, required=True)
    replay.add_argument("--output", required=True, type=Path)
    replay.add_argument("-j", "--jobs", default=1, type=_parse_jobs)
    replay.add_argument("--compiler", default="clang")
    replay.add_argument("--library", type=Path)
    replay.add_argument("--timeout", type=float, default=5.0)
    replay.add_argument("--i-understand-this-is-not-native-evidence", action="store_true")
    replay.set_defaults(handler=_fixture_replay)

    verify_replay = subcommands.add_parser("verify-replay")
    verify_replay.add_argument("--failure", required=True, type=Path)
    verify_replay.add_argument("--intel", required=True, type=Path)
    replay_target = verify_replay.add_mutually_exclusive_group(required=True)
    replay_target.add_argument("--openpower", type=Path)
    replay_target.add_argument("--target", type=Path, help="replay result manifest for --target-role")
    verify_replay.add_argument("--target-role", choices=TARGET_TARGETS)
    verify_replay.add_argument("--allow-development-fixtures", action="store_true")
    verify_replay.set_defaults(handler=_verify_replay)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        return int(args.handler(args))
    except EquiLaneError as exc:
        print(f"{COMMAND}: {exc}", file=sys.stderr)
        return exc.exit_code
    except sqlite3.Error as exc:
        print(f"{COMMAND}: artifact snapshot error: {exc}", file=sys.stderr)
        return EXIT_RUNNER
    except OSError as exc:
        print(f"{COMMAND}: operating-system error: {exc}", file=sys.stderr)
        return EXIT_RUNNER


if __name__ == "__main__":
    raise SystemExit(main())
