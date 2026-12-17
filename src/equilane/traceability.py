"""Bind the two authenticated native runs to the §19 official-suite trace.

This describes source-level mappings. It never infers machine instructions or
upstream provenance from a wrapper name. Verification rebuilds the complete
closed document byte for byte, including nested build and result projections.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import hashlib
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
from urllib.parse import urlsplit

from .artifacts import validate_input_artifact
from .canonical import (
    AtomicFile, atomic_write, dump_bytes, dumps, read_canonical_json, remove_completion_marker,
    require_string, sha256_bytes,
)
from .cases import load_case_definitions
from .compare import compare_result_records
from .comparison import ComparisonContext, check_reference_oracle
from .errors import EquiLaneError, EXIT_REFERENCE, ReferenceOracleError, ValidationError
from .intrinsic_guide import catalog_provenance, intrinsic_for_case
from .isa import load_isa_registry
from .native_codegen import BLOCKS, PREFIXES
from .native_traceability import _validated_trace
from .project import load_project
from .targets import TARGETS

ROLES = ("intel", "openpower")
HEADER = "10_official_suite/shortcuts.h"
# The official blocks use two shortcut macros or column-zero definitions.
_DEFINITION = re.compile(
    r"^IOITF_(?:UNARY|BINARY)\([^,\n]+,[^,\n]+,\s*(\w+),.*(?:\n[ \t]+.*)*"
    r"|^[\w ]+\s+(\w+)\([^)]*\)\s*\{[\s\S]*?^\}", re.MULTILINE,
)


def _source_index(root, role, evidence):
    """Find declarations only in checkout bytes authenticated by the build."""
    if "compat" in evidence:
        raise ValidationError("the official source index requires the direct implementation build")
    base = require_string(evidence["source_root"], "build.source_root")
    if (not base.startswith("/") or "//" in base or ".." in PurePosixPath(base).parts
            or str(PurePosixPath(base)) != base):
        raise ValidationError("build.source_root must be an absolute canonical POSIX path")

    def source(path):
        raw = (root / path).read_bytes()
        digest = sha256_bytes(raw)
        if evidence["source_files"].get(str(PurePosixPath(base) / path)) != digest:
            raise ValidationError(f"{role} build source differs from the checkout: {path}")
        return raw, digest

    _, header_sha = source(HEADER)
    index = {}
    prefix = PREFIXES[role] + "_"
    for block in BLOCKS:
        path = f"10_official_suite/{role}/{block}.c"
        raw, digest = source(path)
        text = raw.decode("utf-8")
        if '#include "../shortcuts.h"' not in text:
            raise ValidationError(f"missing project header include in {path}")
        implementation = {
            "adapter": {"path": path, "blob_sha256": digest},
            "kind": "native_intrinsic" if role == "intel" else "independent",
            "project_header": {"path": str(PurePosixPath(base) / HEADER), "sha256": header_sha},
            "upstream": None,
        }
        definitions = {}
        for match in _DEFINITION.finditer(text):
            name = match[1] or match[2]
            if name in definitions:
                raise ValidationError(f"ambiguous wrapper source: {name}")
            definitions[name] = match[0]
        for name, body in definitions.items():
            if not name.startswith(prefix):
                continue
            # Include calls through local special-value and lane helpers.
            visited, pending, intrinsics = set(), [name], set()
            while pending:
                current = pending.pop()
                if current in visited:
                    continue
                visited.add(current)
                for called in re.findall(r"\b(\w+)\s*\(", definitions[current]):
                    if called.startswith("vec_"):
                        intrinsics.add(called)
                    elif called in definitions:
                        pending.append(called)
            operation = name[len(prefix):]
            if operation in index:
                raise ValidationError(f"duplicate native source for {name}")
            index[operation] = implementation, sorted(intrinsics), body
    return index


def _observations(context):
    """Record exact failures of this build only. They remain test failures."""
    failures, counts = defaultdict(list), defaultdict(Counter)
    for row in context.input_artifact.records:
        case_id, input_id = row["case_id"], row["input_id"]
        intel = context.intel_artifact.records[input_id]
        power = context.openpower_artifact.records[input_id]
        comparison = compare_result_records(
            context.cases.get(case_id), row, intel, power, validate=False,
        )
        counts[case_id][comparison.outcome] += 1
        if comparison.outcome == "mismatch":
            failures[case_id].append(input_id)
            # Count flag differences independently even when the first
            # differing atom was a return lane or a written memory byte.
            if (intel["status"] == power["status"] == "ok" and
                    intel["observed"].get("fp_exceptions") != power["observed"].get("fp_exceptions")):
                counts[case_id]["flags"] += 1
    return failures, counts


def _known_failure(case, failures, runs, sources, build):
    if not failures:
        return []
    applies = {}
    for role in ROLES:
        environment = runs[role].manifest["environment"]
        applies[role] = {
            "build_units": build[role]["build_units"], "endianness": environment["endianness"],
            "fp_controls": environment["fp_controls"], "isa": list(case.required_isa(role)),
            "implementation_ref": {
                "kind": "adapter", "sha256": sources[role]["adapter"]["blob_sha256"],
            },
        }
    inputs = []
    for input_id in sorted(failures):
        expected = {}
        for role in ROLES:
            result = runs[role].records[input_id]
            field = "observed" if result["status"] == "ok" else "error"
            expected[role] = {"status": result["status"], field: result[field]}
        inputs.append({"input_id": input_id, "expected": expected})
    return [{
        "id": f"observed.{case.id}.v1", "disposition": "known_failure", "applies_to": applies,
        "conditions": ["Exact input IDs, builds and FP controls of this CI run only"],
        "evidence_ids": [f"{role}.results.v1" for role in ROLES], "inputs": inputs,
    }]


def _entries(root, context, traces, ci_url, verified_on, reference_error):
    runs = {"intel": context.intel_artifact, "openpower": context.openpower_artifact}
    sources = {role: _source_index(root, role, traces[role][1]) for role in ROLES}
    units = {role: {item["id"]: item for item in runs[role].manifest["environment"]["build_units"]}
             for role in ROLES}
    provenance = catalog_provenance()
    failures, counts = ({}, {}) if reference_error else _observations(context)
    for case_id in sorted(context.input_artifact.case_ids):
        case = context.cases.get(case_id)
        binding = intrinsic_for_case(case_id)
        if binding is None or binding["intel_symbol"] != case.data["intel"]["symbol"]:
            raise ValidationError(f"no authenticated Intel Guide binding for {case_id}")
        operation = case.source_path.stem.replace("-", "_")
        intel_call = binding["name"]
        adaptation = ""
        if case_id == "sse2.set.i64x2.high-low":
            # This binding takes long long lanes rather than two __m64 values.
            intel_call = "_mm_set_epi64x"
            adaptation = "Intel uses _mm_set_epi64x for the two long long operands. "
        implementation, build = {}, {}
        evidence = [{
            "id": "guide.v1", "kind": "normative_specification",
            "locator": provenance["source_member"] + "#" + binding["name"],
            "retrieved_on": provenance["capture_date"], "sha256": provenance["data_js_sha256"],
            "url": binding["guide_url"], "version": provenance["version"],
        }]
        for role in ROLES:
            if operation not in sources[role]:
                raise ValidationError(f"missing {role} source for {case_id}")
            implementation[role], _, body = sources[role][operation]
            if role == "intel" and not re.search(r"\b" + re.escape(intel_call) + r"\s*\(", body):
                raise ValidationError(f"Intel wrapper does not call {intel_call}")
            manifest = runs[role].manifest
            unit_ids = manifest["environment"]["case_build_units"][case_id]
            build[role] = {
                "build_units": [units[role][unit_id] for unit_id in sorted(unit_ids)],
                "runner_build_id": manifest["runner"]["build_id"],
            }
            evidence.append({
                "id": f"{role}.results.v1", "kind": "empirical_observation",
                "locator": f"native/{role}/{TARGETS[role].results_file}#{case_id}",
                "retrieved_on": verified_on, "sha256": runs[role].sha256, "url": ci_url,
                "version": manifest["environment"]["git_commit"],
            })
        _, intrinsics, wrapper = sources["openpower"][operation]
        if reference_error:
            differences = "Comparison withheld due to an Intel regression oracle failure (reference_error)."
        else:
            count = counts[case_id]
            differences = (f"Under {case.comparison['mode']}, {count['match']} matched, "
                           f"{count['mismatch']} mismatched and {count['not_comparable']} were not comparable.")
            if case.environment["observe_fp_exceptions"]:
                noun = "input" if count["flags"] == 1 else "inputs"
                differences += f" FP exception flags differed on {count['flags']} {noun}."
        yield {
            "case_id": case_id,
            "intrinsic": {"intel_name": binding["name"], "reference": {
                "retrieved_on": provenance["capture_date"], "section": binding["name"],
                "url": binding["guide_url"], "version": provenance["version"],
            }},
            "implementation_source": implementation,
            "power_mapping": {"intrinsics": intrinsics, "instructions": []},
            "semantic_mapping": {
                "correction": adaptation + "POWER implements the mapping with " + " ".join(wrapper.split()),
                "differences": differences,
            },
            "profiles": ["exhaustive-small", "smoke", "standard", "stress"],
            "build": build, "instruction_evidence": [],
            "known_differences": _known_failure(case, failures.get(case_id), runs, implementation, build),
            "evidence": evidence, "last_verified": {"date": verified_on, "ci_url": ci_url},
        }


def _canonical_parts(entries):
    # §19 repeats the complete compiler macro sets for every case. Bound peak
    # memory to one entry while producing exactly the same bytes as dump_bytes.
    yield b'{"artifact_type":"ioitf.traceability","entries":['
    for index, entry in enumerate(entries):
        if index:
            yield b","
        yield dump_bytes(entry)
    yield b'],"schema_version":1}\n'


def traceability(directory, *, ci_url, project="equilane.toml", verify=False):
    """Publish or independently validate the official Intel/POWER trace."""
    directory = Path(directory)
    report_path = directory / "traceability-report.json"
    trace_path = directory / "traceability.json"
    if not verify:
        remove_completion_marker(report_path)
        remove_completion_marker(trace_path)
    try:
        url = urlsplit(ci_url)
        if (url.scheme != "https" or not url.hostname or url.username is not None or
                not url.path.strip("/") or any(c.isspace() or ord(c) < 32 for c in ci_url)):
            raise ValueError
        verified_on = datetime.now(timezone.utc).date().isoformat()
        if verify:
            saved = read_canonical_json(report_path)
            verified_on = date.fromisoformat(require_string(saved.get("date"), "report.date")).isoformat()
    except ValueError as exc:
        raise ValidationError("expected an HTTPS CI run URL and ISO verification date") from exc

    config = load_project(project)
    isa = load_isa_registry(config.isa_registry)
    cases = load_case_definitions(config.suite, isa_registry=isa)
    inputs = validate_input_artifact(directory / "vectors", cases, isa, stream=True)
    if set(inputs.case_ids) != set(cases.ids):
        raise ValidationError("traceability requires an input for every configured case")
    traces = {role: _validated_trace(
        directory / "native" / role, input_artifact=inputs, cases=cases, isa_registry=isa, role=role,
    ) for role in ROLES}
    context = ComparisonContext(cases, isa, inputs, traces["intel"][2], traces["openpower"][2])
    # Never publish a POWER finding on a bad Intel reference. Keep diagnostic
    # evidence available and avoid mutating the comparator's completion marker.
    reference_error = None
    with tempfile.TemporaryDirectory() as temporary:
        try:
            check_reference_oracle(context, Path(temporary))
        except ReferenceOracleError:
            reference_error = read_canonical_json(Path(temporary) / "reference-error.json")
    entries = _entries(config.path.resolve().parent, context, traces, ci_url, verified_on, reference_error)
    digest = hashlib.sha256()
    with trace_path.open("rb") if verify else AtomicFile(trace_path) as stream:
        for part in _canonical_parts(entries):
            digest.update(part)
            if verify:
                if stream.read(len(part)) != part:
                    raise ValidationError("traceability.json differs from authenticated sources")
            else:
                stream.write(part)
        if verify and stream.read(1):
            raise ValidationError("trailing bytes in traceability.json")
    report = {
        "artifact_type": "equilane.traceability-report", "schema_version": 1, "ci_url": ci_url,
        "date": verified_on, "case_count": len(inputs.case_ids), "profile": inputs.manifest["profile"],
        "input_sha256": inputs.sha256, "traceability": {"file": trace_path.name, "sha256": digest.hexdigest()},
        "execution": {role: traces[role][0]["execution"] for role in ROLES},
        "reference_error": reference_error,
    }
    if verify:
        if dump_bytes(saved) != dump_bytes(report):
            raise ValidationError("traceability report differs from authenticated trace")
    else:
        atomic_write(report_path, dump_bytes(report, newline=True))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--ci-url", required=True)
    parser.add_argument("--project", type=Path, default=Path("equilane.toml"))
    parser.add_argument("--verify", action="store_true")
    try:
        report = traceability(**vars(parser.parse_args(argv)))
        print(dumps(report))
        return EXIT_REFERENCE if report["reference_error"] else 0
    except (EquiLaneError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code if isinstance(exc, EquiLaneError) else 2


if __name__ == "__main__":
    raise SystemExit(main())
