"""Replay an authenticated failure input through the native C ABI.

The bundle supplies data and contracts only.  Executable implementations come
from the configured local project (or its authenticated native build evidence),
never from Python or shared libraries found inside a failure bundle.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from .artifacts import validate_result_artifact
from .cases import CaseRegistry, load_case_definitions
from .errors import RunnerError, ValidationError
from .isa import ISARegistry, load_isa_registry, validate_used_isa_contract
from .project import load_project
from .replay import FailureBundle, load_failure_bundle
from .targets import TARGETS


def validate_local_isa(bundle: FailureBundle, registry: ISARegistry) -> None:
    """Compare the authenticated transitive projection before loading any code."""
    used = validate_used_isa_contract(
        bundle.used_isa_contract.data, registry=registry, cases=bundle.cases,
        source="replay used ISA contract",
    )
    if used.sha256 != bundle.used_isa_contract.sha256:
        raise ValidationError("replay local used ISA hash differs from the failure bundle")


def project_replay_cases(bundle: FailureBundle, suite: Path, registry: ISARegistry) -> CaseRegistry:
    """Select a local project pack without deriving paths from bundle strings."""
    if (suite.parts[-2:] == ("10_official_suite", "cases")
            and bundle.cases.ids[0].startswith(("avx.", "avx2."))):
        suite = suite.with_name("avx")
    return load_case_definitions(suite, isa_registry=registry)


def local_replay_cases(bundle: FailureBundle, local_cases: CaseRegistry) -> CaseRegistry:
    """Bind authenticated contracts to matching, explicitly selected local code."""

    selected = {}
    for embedded in bundle.cases:
        local = local_cases.get(embedded.id)
        local_data = dict(local.data)
        # Older schema-v1 bundles may predate the optional ARM/RISC-V bindings.
        # Keep their authenticated projection rather than silently upgrading it.
        for optional in ("arm", "riscv"):
            if optional not in embedded.data:
                local_data.pop(optional, None)
        if local_data != embedded.data:
            raise ValidationError(
                f"native replay local contract differs from the failure bundle: {embedded.id}"
            )
        selected[embedded.id] = replace(embedded, source_path=local.source_path)
    return CaseRegistry(selected, bundle.cases.sha256)


def _execute_native(**kwargs: Any) -> Any:
    # Import lazily: bundle inspection remains usable without building/loading C.
    from .native import run_native

    return run_native(**kwargs)


def replay_native(
    *,
    failure: str | Path,
    role: str,
    output: str | Path,
    local_cases: CaseRegistry | Path,
    local_isa: ISARegistry | None = None,
    library: str | Path | None = None,
    compiler: str = "clang",
    timeout: float = 5.0,
    jobs: int = 1,
) -> Any:
    """Execute the bundle's single input, preserving its contract/input hashes.

    A supplied ``library`` is still checked by the native coordinator against its
    build-evidence sidecar.  This wrapper never relaxes native artifact checks.
    """

    bundle = load_failure_bundle(failure)
    if role not in ("intel", bundle.target_role):
        raise ValidationError("replay role must be Intel or the failure bundle's target")
    destination = Path(output)
    if any((destination / target.manifest_file).exists() for target in TARGETS.values()):
        raise ValidationError(
            "replay output already contains a result manifest; use a fresh directory"
        )
    if local_isa is None:
        local_isa = load_isa_registry(load_project().isa_registry)
    validate_local_isa(bundle, local_isa)
    if isinstance(local_cases, Path):
        local_cases = project_replay_cases(bundle, local_cases, local_isa)
    cases = local_replay_cases(bundle, local_cases)
    baseline = bundle.baseline_intel if role == "intel" else bundle.baseline_openpower
    units = baseline.manifest["environment"]["build_units"]
    result = _execute_native(
        input_artifact=bundle.input_artifact,
        cases=cases,
        isa_registry=local_isa,
        role=role,
        output=destination,
        library=None if library is None else Path(library),
        compiler=compiler,
        timeout=timeout,
        jobs=jobs,
        compat=any(unit["id"] == "adapter.compat" for unit in units),
    )
    validated = validate_result_artifact(
        result.manifest_path,
        bundle.cases,
        local_isa,
        input_artifact=bundle.input_artifact,
    )
    if validated.development_fixture:
        raise RunnerError("native replay returned a development fixture")
    if validated.role != role:
        raise RunnerError("native replay returned a different runner role")
    return result


__all__ = ["local_replay_cases", "replay_native", "validate_local_isa", "project_replay_cases"]
