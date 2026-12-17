"""Deterministic generation of canonical input artifacts."""

from __future__ import annotations

from collections import deque
from concurrent.futures import ProcessPoolExecutor
import copy
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
import re
from typing import TYPE_CHECKING, Callable, Iterable, Iterator

from .canonical import (
    JSONValue,
    atomic_write,
    dump_bytes,
    iter_canonical_jsonl,
    remove_completion_marker,
    require_int,
    require_string,
    utf16_sort_key,
    write_jsonl,
)
from .cases import CaseDefinition, CaseRegistry, resolve_case_registry
from .development import SplitMix64, load_development_case, rounding_modes
from .errors import ValidationError
from .isa import ISARegistry, UsedISAContract, project_used_isa
from .records import derive_input_id, validate_input_record

if TYPE_CHECKING:
    from .artifacts import InputArtifact


DEFAULT_SEED = "0x6a09e667f3bcc909"
PROFILE_COUNTS = {
    "smoke": 32, "standard": 1_000, "exhaustive-small": 256,
    "adversarial": 512, "stress": 100_000,
}


def case_record_count(case: CaseDefinition, requested: int) -> int:
    """Do not request more distinct inputs than a finite signature admits."""
    from .adversarial import adversarial_case_count
    return adversarial_case_count(case, requested)


@dataclass(frozen=True)
class GenerateResult:
    output_directory: Path
    vectors_path: Path
    manifest_path: Path
    record_count: int
    sha256: str
    case_definitions_sha256: str
    used_isa_contract: UsedISAContract
    manifest: dict[str, JSONValue]
    records: tuple[dict[str, JSONValue], ...] | None = None

    def as_validated_artifact(self) -> InputArtifact:
        """Return records already validated while this artifact was generated."""

        from .artifacts import InputArtifact

        if self.records is None:
            raise ValidationError("generated records were not retained")
        case_ids = tuple(
            sorted(
                {str(record["case_id"]) for record in self.records},
                key=utf16_sort_key,
            )
        )
        return InputArtifact(
            manifest_path=self.manifest_path,
            vectors_path=self.vectors_path,
            manifest=self.manifest,
            records=self.records,
            record_count=self.record_count,
            sha256=self.sha256,
            case_ids=case_ids,
            case_definitions_sha256=self.case_definitions_sha256,
            used_isa_contract=self.used_isa_contract,
            isa_registry_matches_local=True,
        )


def _candidate_records(
    case: CaseDefinition, *, seed_text: str, profile: str = "smoke",
) -> Iterator[dict[str, JSONValue]]:
    legacy = load_development_case(case).candidates(case, seed_text=seed_text)
    if profile != "adversarial":
        yield from legacy
        return
    # Keep established regression witnesses and boundary examples first.  The
    # old random stream is replaced, so it cannot consume the structured budget.
    for candidate in legacy:
        generation = candidate["generation"]
        assert isinstance(generation, dict)
        if generation["class"] == "random":
            break
        yield candidate
    from .adversarial import adversarial_candidates

    yield from adversarial_candidates(case, seed_text=seed_text)


def _all_records(
    registry: Iterable[CaseDefinition],
    *,
    count_per_case: int,
    seed_text: str,
    sequence_start: int = 0,
    profile: str = "smoke",
) -> Iterator[dict[str, JSONValue]]:
    sequence = sequence_start
    for case in registry:
        # The case ID is part of every input ID. Only this case's deduplication
        # state needs to survive while generating its records.
        seen: set[str] = set()
        target_count = case_record_count(case, count_per_case)
        raw_regressions = case.data.get("regressions", {})
        assert isinstance(raw_regressions, dict)
        regression_by_input: dict[str, str] = {}
        for regression_id, raw_regression in raw_regressions.items():
            assert isinstance(raw_regression, dict)
            regression_by_input[str(raw_regression["input_id"])] = regression_id
        found_regressions: set[str] = set()
        found_regression_modes: set[str] = set()
        emitted = 0

        def materialize(
            candidate: dict[str, JSONValue],
        ) -> dict[str, JSONValue]:
            record: dict[str, JSONValue] = {
                "case_id": case.id,
                "environment": candidate["environment"],
                "generation": candidate["generation"],
                "operands": candidate["operands"],
                "schema_version": 1,
                "sequence": 1,
            }
            if "immediates" in candidate:
                record["immediates"] = candidate["immediates"]
            if "buffers" in candidate:
                record["buffers"] = candidate["buffers"]
            record["input_id"] = derive_input_id(record)
            regression_id = regression_by_input.get(str(record["input_id"]))
            if regression_id is not None:
                record["generation"] = {
                    "class": "regression",
                    "regression_id": regression_id,
                }
                found_regressions.add(regression_id)
                environment = record["environment"]
                assert isinstance(environment, dict)
                found_regression_modes.add(str(environment["rounding"]))
            return record

        candidates = _candidate_records(case, seed_text=seed_text, profile=profile)
        if (case.id.startswith(("sse2.", "avx."))
                and case.environment["observe_fp_exceptions"]
                and any(key.startswith("fp-") for key in raw_regressions)):
            from .fp_witnesses import witnesses

            prefix = witnesses(case)
            for key, candidate in prefix.items():
                if key in raw_regressions:
                    digest = derive_input_id({"case_id": case.id, **candidate})
                    if regression_by_input.get(digest) != key:
                        raise ValidationError(f"{case.id}: changed FP witness {key}")
            selected = [item for key, item in prefix.items() if key in raw_regressions]
            # A deliberately shortened smoke sample can request even one vector.
            # Only defer verified built-in witnesses outside that sample.
            if profile == "smoke" and target_count < len(selected):
                raw_regressions = dict(raw_regressions)
                for item in selected[target_count:]:
                    digest = derive_input_id({"case_id": case.id, **item})
                    del raw_regressions[regression_by_input[digest]]
            candidates = chain(selected, candidates)
        for candidate in candidates:
            record = materialize(candidate)
            input_id = str(record["input_id"])
            if input_id in seen:
                continue

            pending = [record]
            generation = record["generation"]
            environment = record["environment"]
            assert isinstance(generation, dict) and isinstance(environment, dict)
            if (
                generation["class"] == "regression"
                and environment["rounding"] != "nearest_even"
            ):
                nearest_candidate = copy.deepcopy(candidate)
                nearest_environment = nearest_candidate["environment"]
                assert isinstance(nearest_environment, dict)
                nearest_environment["rounding"] = "nearest_even"
                nearest_record = materialize(nearest_candidate)
                nearest_id = str(nearest_record["input_id"])
                if nearest_id != input_id and nearest_id not in seen:
                    pending.append(nearest_record)

            unique_pending: list[dict[str, JSONValue]] = []
            pending_ids: set[str] = set()
            for pending_record in pending:
                pending_id = str(pending_record["input_id"])
                if pending_id not in seen and pending_id not in pending_ids:
                    pending_ids.add(pending_id)
                    unique_pending.append(pending_record)
            if emitted + len(unique_pending) > target_count:
                raise ValidationError(
                    f"count_per_case is too small to include the nearest-even pair "
                    f"for a rounding witness in {case.id}"
                )
            for pending_record in unique_pending:
                pending_id = str(pending_record["input_id"])
                seen.add(pending_id)
                sequence += 1
                pending_record["sequence"] = sequence
                validate_input_record(
                    pending_record, case, expected_sequence=sequence
                )
                yield pending_record
                emitted += 1
            if emitted == target_count:
                break
        missing_regressions = set(raw_regressions) - found_regressions
        if missing_regressions:
            raise ValidationError(
                f"generator did not materialize mandatory regressions for {case.id}: "
                + ", ".join(sorted(missing_regressions))
            )
        required_regression_modes = {
            mode for mode in rounding_modes(case) if mode != "nearest_even"
        }
        missing_modes = required_regression_modes - found_regression_modes
        if missing_modes:
            raise ValidationError(
                f"generator did not materialize rounding witnesses for {case.id}: "
                + ", ".join(sorted(missing_modes))
            )


def _case_record_batch(
    work: tuple[CaseDefinition, int, str, int, str], path: Path,
) -> tuple[Path, int]:
    case, count_per_case, seed_text, sequence_start, profile = work
    count, _, _ = write_jsonl(
        path, _all_records(
            (case,),
            count_per_case=count_per_case,
            seed_text=seed_text,
            sequence_start=sequence_start,
            profile=profile,
        )
    )
    return path, count


def _parallel_records(
    registry: CaseRegistry,
    *,
    count_per_case: int,
    seed_text: str,
    jobs: int,
    progress: Callable[[int], None] | None,
    profile: str = "smoke",
) -> Iterator[dict[str, JSONValue]]:
    work = []
    sequence_start = 0
    for case in registry:
        work.append((case, count_per_case, seed_text, sequence_start, profile))
        sequence_start += case_record_count(case, count_per_case)
    # Queue at most one file per worker. A slow first case cannot cause
    # every other case's results to pile up in the coordinator.
    workers = min(jobs, len(work))
    completed_records = 0
    with TemporaryDirectory(prefix="equilane-vectors-") as directory, ProcessPoolExecutor(max_workers=workers) as executor:
        pending = deque()
        for index in range(len(work) + workers):
            if index >= workers:
                path, count = pending.popleft().result()
                yield from iter_canonical_jsonl(path)
                path.unlink()
                completed_records += count
                if progress is not None:
                    progress(completed_records)
            if index < len(work):
                path = Path(directory) / f"{index}.jsonl"
                pending.append(executor.submit(_case_record_batch, work[index], path))


def _records_with_progress(
    records: Iterator[dict[str, JSONValue]], progress: Callable[[int], None]
) -> Iterator[dict[str, JSONValue]]:
    for count, record in enumerate(records, 1):
        yield record
        progress(count)


def generate_artifact(
    *,
    cases: str | Path | CaseRegistry,
    isa_registry: ISARegistry,
    output: str | Path,
    profile: str = "smoke",
    count_per_case: int | None = None,
    seed: str = DEFAULT_SEED,
    jobs: int = 1,
    progress: Callable[[int], None] | None = None,
    retain_records: bool = False,
) -> GenerateResult:
    registry = resolve_case_registry(cases, isa_registry=isa_registry)
    require_string(profile, "generator profile")
    if profile not in PROFILE_COUNTS:
        raise ValidationError(f"unsupported profile: {profile}")
    require_string(seed, "generator seed")
    if not re.fullmatch(r"0x[0-9a-f]{16}", seed):
        raise ValidationError("seed must be 0x followed by 16 lowercase hex digits")
    count = PROFILE_COUNTS[profile] if count_per_case is None else count_per_case
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 1_000_000:
        raise ValidationError("count_per_case must be from 1 through 1000000")
    require_int(jobs, "generator jobs", minimum=1)
    for case in registry:
        minimum = load_development_case(case).minimum_counts.get(profile, 1)
        if count < minimum:
            raise ValidationError(
                f"{profile} profile requires at least {minimum} records for {case.id}"
            )
    used = project_used_isa(isa_registry, registry)
    output_directory = Path(output)
    output_directory.mkdir(parents=True, exist_ok=True)
    vectors_path = output_directory / "test-vectors.jsonl"
    manifest_path = output_directory / "test-vectors.manifest.json"
    coverage_path = output_directory / "adversarial-coverage.json"
    contracts = output_directory / "contracts"
    contracts.mkdir(parents=True, exist_ok=True)
    remove_completion_marker(manifest_path)
    coverage_path.unlink(missing_ok=True)
    if jobs > 1 and len(registry) > 1:
        records = _parallel_records(
            registry,
            count_per_case=count,
            seed_text=seed,
            jobs=jobs,
            progress=progress,
            profile=profile,
        )
    else:
        records = _all_records(
            registry, count_per_case=count, seed_text=seed, profile=profile
        )
        if progress is not None:
            records = _records_with_progress(records, progress)
    retained = tuple(records) if retain_records else None
    record_count, byte_length, vectors_sha = write_jsonl(vectors_path, retained if retain_records else records)
    expected_count = sum(case_record_count(case, count) for case in registry)
    if record_count != expected_count:
        raise ValidationError("generator did not produce the requested unique inputs")
    case_sha = registry.projected_sha256(set(registry.ids))
    atomic_write(
        contracts / "case-definitions.json",
        dump_bytes(registry.projected_data(set(registry.ids)), newline=True),
    )
    atomic_write(contracts / "isa-used.json", dump_bytes(used.data, newline=True))
    if profile == "adversarial":
        from .adversarial import build_adversarial_coverage

        coverage = build_adversarial_coverage(
            registry,
            retained if retained is not None else iter_canonical_jsonl(vectors_path),
            vectors_sha256=vectors_sha,
        )
        atomic_write(coverage_path, dump_bytes(coverage, newline=True))
    manifest: dict[str, JSONValue] = {
        "artifact_type": "ioitf.test-vectors",
        "case_definitions_sha256": case_sha,
        "complete": True,
        "isa_registry_sha256": isa_registry.sha256,
        "profile": profile,
        "schema_version": 1,
        "test_vectors": {
            "byte_length": byte_length,
            "file": "test-vectors.jsonl",
            "record_count": record_count,
            "sha256": vectors_sha,
        },
        "used_isa_contract_sha256": used.sha256,
    }
    atomic_write(manifest_path, dump_bytes(manifest, newline=True))
    return GenerateResult(
        output_directory,
        vectors_path,
        manifest_path,
        record_count,
        vectors_sha,
        case_sha,
        used,
        manifest,
        retained,
    )
