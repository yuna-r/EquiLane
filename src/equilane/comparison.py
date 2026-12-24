"""Artifact comparison workflows independent of command-line output."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .artifacts import (
    InputArtifact,
    ResultArtifact,
    validate_input_artifact,
    validate_result_artifact,
)
from .canonical import JSONValue, atomic_write, dump_bytes, write_jsonl
from .cases import CaseRegistry
from .compare import ComparisonResult, compare_result_record_set
from .errors import (
    EXIT_MATCH,
    EXIT_MISMATCH,
    EXIT_RUNNER,
    EXIT_UNSUPPORTED,
    ReferenceOracleError,
    RunnerError,
    UnsupportedError,
    ValidationError,
)
from .isa import ISARegistry
from .records import FP_EXCEPTION_ORDER, derive_input_id
from ._snapshot import IndexedRecords
from .report import RecordReport, ReportFiles, write_failure_bundle, write_reports
from .targets import TARGETS, TARGET_TARGETS


@dataclass(frozen=True)
class ComparisonContext:
    """Validated contract and artifact snapshots for one comparison."""

    cases: CaseRegistry
    isa_registry: ISARegistry
    input_artifact: InputArtifact
    intel_artifact: ResultArtifact
    openpower_artifact: ResultArtifact
    target_role: str = "openpower"


@dataclass(frozen=True)
class ComparisonRun:
    """Completed reports and the same verdict used by the CLI."""

    files: ReportFiles
    record_count: int
    mismatched_inputs: int
    not_comparable_inputs: int
    exit_code: int

    def as_json(self) -> dict[str, JSONValue]:
        return {
            "junit": str(self.files.junit_path),
            "mismatched_inputs": self.mismatched_inputs,
            "not_comparable_inputs": self.not_comparable_inputs,
            "record_count": self.record_count,
            "status": (
                "not_comparable"
                if self.not_comparable_inputs
                else "mismatch" if self.mismatched_inputs else "match"
            ),
            "summary": str(self.files.summary_path),
        }


def load_comparison_context(
    *,
    cases: CaseRegistry,
    isa_registry: ISARegistry,
    input_manifest: str | Path,
    intel_manifest: str | Path,
    openpower_manifest: str | Path,
    target_role: str = "openpower",
    stream: bool = False,
) -> ComparisonContext:
    """Validate completed artifacts, classifying bad runner output separately."""

    if target_role not in TARGET_TARGETS:
        raise ValidationError("unknown comparison target role")
    inputs = validate_input_artifact(input_manifest, cases, isa_registry, stream=stream)

    def load_result(manifest: str | Path, label: str) -> ResultArtifact:
        try:
            return validate_result_artifact(
                manifest, cases, isa_registry, input_artifact=inputs
            )
        except ValidationError as exc:
            raise RunnerError(f"invalid {label} result artifact: {exc}") from exc

    return ComparisonContext(
        cases,
        isa_registry,
        inputs,
        load_result(intel_manifest, "Intel"),
        load_result(openpower_manifest, TARGETS[target_role].label),
        target_role,
    )


@dataclass
class ExceptionCounts:
    """Accumulate target flags relative to Intel for successfully observed pairs."""

    compared_inputs: int = 0
    mismatched_inputs: int = 0
    flags_only_inputs: int = 0
    missing: dict[str, int] = field(default_factory=lambda: dict.fromkeys(FP_EXCEPTION_ORDER, 0))
    extra: dict[str, int] = field(default_factory=lambda: dict.fromkeys(FP_EXCEPTION_ORDER, 0))

    def observe(self, intel: dict, target: dict, comparison: ComparisonResult) -> None:
        if intel["status"] != "ok" or target["status"] != "ok":
            return
        baseline = intel["observed"].get("fp_exceptions")
        if baseline is None:  # validated records omit flags for non-observing cases
            return
        # Section 15.1 gives every other difference priority over flags.
        first = comparison.first_difference
        self.observe_flags(baseline, target["observed"]["fp_exceptions"],
                           other_difference=bool(first and first["kind"] != "fp_exceptions"))

    def observe_flags(self, baseline: list[str], actual: list[str], *, other_difference: bool) -> dict | None:
        """Count each differing input once and each missing or extra flag separately."""
        self.compared_inputs += 1
        if baseline == actual:
            return None
        self.mismatched_inputs += 1
        if not other_difference:
            self.flags_only_inputs += 1
        missing = [flag for flag in baseline if flag not in actual]
        extra = [flag for flag in actual if flag not in baseline]
        for flag in missing:
            self.missing[flag] += 1
        for flag in extra:
            self.extra[flag] += 1
        return {"missing": missing, "extra": extra}

    def summary_fields(self) -> dict:
        return {"fp_exceptions": vars(self).copy()} if self.compared_inputs else {}


def check_reference_oracle(context: ComparisonContext, output: Path | None = None) -> None:
    inputs = context.input_artifact
    intel = context.intel_artifact
    inputs_by_id = (inputs.records.by_id if isinstance(inputs.records, IndexedRecords)
                    else {str(record["input_id"]): record for record in inputs.records})

    def fail(input_record: dict[str, JSONValue], regression_id: str, reason: str) -> None:
        vectors = inputs.manifest["test_vectors"]
        results = intel.manifest["results"]
        assert isinstance(vectors, dict) and isinstance(results, dict)
        reference_error: dict[str, JSONValue] = {
            "artifact_type": "ioitf.reference-error",
            "case_definitions_sha256": inputs.manifest["case_definitions_sha256"],
            "input_id": input_record["input_id"],
            "input_sha256": vectors["sha256"],
            "intel_results_sha256": results["sha256"],
            "regression_id": regression_id,
            "schema_version": 1,
        }
        if output is not None:
            output.mkdir(parents=True, exist_ok=True)
            atomic_write(output / "reference-error.json", dump_bytes(reference_error, newline=True))
        raise ReferenceOracleError(reason)

    for input_record in inputs.records:
        generation = input_record["generation"]
        assert isinstance(generation, dict)
        if generation["class"] != "regression":
            continue
        regression_id = str(generation["regression_id"])
        case = context.cases.get(str(input_record["case_id"]))
        regressions = case.data["regressions"]
        assert isinstance(regressions, dict)
        regression = regressions[regression_id]
        assert isinstance(regression, dict)
        expected = regression["expected_intel"]
        actual_record = intel.records[str(input_record["input_id"])]
        actual: dict[str, JSONValue] = {"status": actual_record["status"]}
        if actual_record["status"] == "ok":
            actual["observed"] = actual_record["observed"]
        if actual == expected:
            environment = input_record["environment"]
            assert isinstance(environment, dict)
            if environment["rounding"] == "nearest_even":
                continue

            nearest_record = copy.deepcopy(input_record)
            nearest_environment = nearest_record["environment"]
            assert isinstance(nearest_environment, dict)
            nearest_environment["rounding"] = "nearest_even"
            nearest_id = derive_input_id(nearest_record)
            nearest_input = inputs_by_id.get(nearest_id)
            if nearest_input is None:
                fail(
                    input_record,
                    regression_id,
                    f"rounding witness {input_record['input_id']} has no nearest-even pair",
                )
            nearest_result = intel.records[nearest_id]
            if nearest_result["status"] != "ok":
                fail(
                    input_record,
                    regression_id,
                    f"nearest-even baseline {nearest_id} did not produce an Intel value",
                )
            expected_observed = expected["observed"]
            nearest_observed = nearest_result["observed"]
            assert isinstance(expected_observed, dict) and isinstance(nearest_observed, dict)
            expected_value = {
                key: expected_observed[key]
                for key in ("buffers", "return")
                if key in expected_observed
            }
            nearest_value = {
                key: nearest_observed[key]
                for key in ("buffers", "return")
                if key in nearest_observed
            }
            if expected_value == nearest_value:
                fail(
                    input_record,
                    regression_id,
                    f"rounding witness {input_record['input_id']} does not differ "
                    "from its nearest-even Intel baseline",
                )
            continue
        fail(
            input_record,
            regression_id,
            f"Intel regression oracle failed for {input_record['input_id']}",
        )


def compare_artifacts(
    context: ComparisonContext,
    *,
    output: str | Path,
    allow_development_fixtures: bool = False,
    jobs: int = 1,
    progress: Callable[[int], None] | None = None,
    failure_limit: int | None = None,
) -> ComparisonRun:
    """Compare validated snapshots and write reports without terminal output.

    Artifact validation happens in ``load_comparison_context`` or in the
    generator/fixture that supplies the snapshots. Completed comparison paths
    cannot be reused, including paths containing a failed reference oracle.
    """

    inputs = context.input_artifact
    if failure_limit is not None and (type(failure_limit) is not int or failure_limit < 0):
        raise ValidationError("failure limit must be a nonnegative integer")
    archive_differences = failure_limit is not None or inputs.manifest["profile"] == "adversarial"
    intel = context.intel_artifact
    openpower = context.openpower_artifact
    if context.target_role not in TARGET_TARGETS:
        raise ValidationError("unknown comparison target role")
    if intel.role != "intel" or openpower.role != context.target_role:
        raise ValidationError("result artifact roles do not match their command arguments")
    if (
        intel.development_fixture or openpower.development_fixture
    ) and not allow_development_fixtures:
        raise UnsupportedError(
            "development fixture artifacts require --allow-development-fixtures"
        )

    destination = Path(output)
    for completion_marker in ("reference-error.json", "summary.json"):
        if (destination / completion_marker).exists():
            raise ValidationError(
                f"comparison output already contains {completion_marker}; use a fresh directory"
            )
    check_reference_oracle(context, destination)
    reports: list[RecordReport] = []
    flags = ExceptionCounts()
    saved_bundles = 0
    saw_unsupported = False
    comparisons = compare_result_record_set(
        cases=context.cases,
        input_records=inputs.records,
        intel_records=intel.records,
        openpower_records=openpower.records,
        jobs=jobs,
        progress=progress,
        target_role=context.target_role,
    )
    for input_record, comparison in zip(inputs.records, comparisons):
        input_id = str(input_record["input_id"])
        intel_record = intel.records[input_id]
        power_record = openpower.records[input_id]
        saw_unsupported = saw_unsupported or (
            intel_record["status"] == "unsupported"
            or power_record["status"] == "unsupported"
        )
        case = context.cases.get(str(input_record["case_id"]))
        failure_path: str | None = None
        flags.observe(intel_record, power_record, comparison)
        if comparison.outcome == "mismatch" and (failure_limit is None or saved_bundles < failure_limit):
            bundle = write_failure_bundle(
                output=destination,
                input_artifact=inputs,
                intel_artifact=intel,
                openpower_artifact=openpower,
                cases=context.cases,
                isa_registry=context.isa_registry,
                input_record=input_record,
                comparison=comparison,
                target_role=context.target_role,
            )
            failure_path = str(bundle.relative_to(destination) / "failure.json")
            saved_bundles += 1
        reports.append(RecordReport(case.id, input_id, comparison, failure_path))

    extra: dict[str, JSONValue] = flags.summary_fields()
    if archive_differences:
        def differences():
            for record, comparison in zip(inputs.records, comparisons, strict=True):
                if comparison.outcome == "match":
                    continue
                key = str(record["input_id"])
                yield {
                    "case_id": record["case_id"], "input_id": key, "target_role": context.target_role,
                    "input": record, "intel": intel.records[key], "target": openpower.records[key],
                    "comparison": {"outcome": comparison.outcome,
                                   "mismatch_count": comparison.mismatch_count,
                                   "first_difference": comparison.first_difference,
                                   "reason": comparison.reason},
                }

        count, length, digest = write_jsonl(destination / "differences.jsonl", differences())
        extra["differences"] = {"file": "differences.jsonl", "record_count": count,
                                "byte_length": length, "sha256": digest}
        extra["failure_bundle_limit"] = failure_limit
        extra["failure_bundles_saved"] = saved_bundles
        extra["failure_bundles_omitted"] = sum(item.comparison.outcome == "mismatch" for item in reports) - saved_bundles
    if context.target_role != "openpower":
        extra["target_role"] = context.target_role
    files = write_reports(destination, reports, summary_metadata=extra)
    mismatch_count = sum(item.comparison.outcome == "mismatch" for item in reports)
    not_comparable = sum(
        item.comparison.outcome == "not_comparable" for item in reports
    )
    if saw_unsupported:
        exit_code = EXIT_UNSUPPORTED
    elif not_comparable:
        exit_code = EXIT_RUNNER
    else:
        exit_code = EXIT_MISMATCH if mismatch_count else EXIT_MATCH
    return ComparisonRun(files, len(reports), mismatch_count, not_comparable, exit_code)
