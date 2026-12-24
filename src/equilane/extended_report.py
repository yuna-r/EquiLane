"""Four-role extended comparisons and bilingual, offline reports."""
from __future__ import annotations

from collections import Counter

from .canonical import remove_completion_marker, sha256_file, write_jsonl
from .extended import _verified_input, _verified_result, compare_verified
from .extended_masks import PackedMask
from .extended_html import index_html
from .pipeline_report import write_pipeline
from .records import decode_fp_exceptions
from .targets import TARGETS, TARGET_TARGETS


def _portable_checks(root, snapshots, catalog):
    """Keep agreement between ports and mask invariants separate from Intel evidence."""
    masks = {row["name"]: PackedMask.from_record(row) for row in catalog["intrinsics"]}
    counts = Counter(compared_inputs=0, mismatched_inputs=0, return_mismatched_inputs=0,
                     fp_mismatched_inputs=0, not_comparable_inputs=0)
    checks = {role: Counter(inactive_lanes=0, wrong_lanes=0, fully_masked_inputs=0,
                            unexpected_flags=0) for role in snapshots}

    def differences():
        rows = (snapshots[role][2] for role in TARGETS)
        for group in zip(*rows, strict=True):
            by_role = dict(zip(TARGETS, group, strict=True))
            first = by_role["intel"]
            mask = masks[first["name"]]
            violations = {}
            for role, row in by_role.items():
                if not mask or row["status"] != "ok":
                    continue
                checked, wrong = mask.check(row)
                totals = checks[role]
                totals["inactive_lanes"] += checked
                totals["wrong_lanes"] += len(wrong)
                raised = []
                if checked == mask.lanes:
                    totals["fully_masked_inputs"] += 1
                    raised = decode_fp_exceptions(row["fp_flags"])
                    totals["unexpected_flags"] += int(bool(raised))
                if wrong or raised:
                    violations[role] = {"wrong_lanes": wrong, "unexpected_flags": raised}
            ports = [by_role[role] for role in TARGET_TARGETS]
            value_diff = flags_diff = False
            if all(row["status"] == "ok" for row in ports):
                counts["compared_inputs"] += 1
                value_diff = len({row["output"] for row in ports}) > 1
                flags_diff = len({row["fp_flags"] for row in ports}) > 1
                counts["return_mismatched_inputs"] += int(value_diff)
                counts["fp_mismatched_inputs"] += int(flags_diff)
                counts["mismatched_inputs"] += int(value_diff or flags_diff)
            else:
                counts["not_comparable_inputs"] += 1
            if violations or value_diff or flags_diff:
                yield {"name": first["name"], "input_id": first["input_id"], "mask_violations": violations,
                       "portable_bytes_differ": value_diff, "portable_flags_differ": flags_diff, "results": by_role}

    name = "portable-differences.jsonl"
    count, size, digest = write_jsonl(root / name, differences())
    return {"roles": list(TARGET_TARGETS), "used_as_reference": False, **counts, "mask_checks": checks,
            "differences": {"file": name, "record_count": count, "byte_length": size, "sha256": digest}}


def _collect(root):
    vector_path, vectors, catalog, _ = _verified_input(root / "vectors")
    digest = sha256_file(vector_path)
    snapshots, roles, comparisons = {}, {}, []
    for role in TARGETS:
        snapshot = _verified_result(root / "native" / role)
        path, manifest, _rows = snapshot
        if manifest["runner"] != role or manifest["input_manifest_sha256"] != digest:
            raise ValueError(f"{role} does not match the requested platform or shared inputs")
        snapshots[role] = snapshot
        roles[role] = {key: manifest[key] for key in (
            "compiled_candidates", "executed_candidates", "status_counts", "execution_environment")}
        roles[role]["manifest_sha256"] = sha256_file(path)
    for role in TARGET_TARGETS:
        output = root / f"compare-{role}"
        if output.is_symlink():
            raise ValueError("extended comparison directory cannot be a symlink")
        output.mkdir(exist_ok=True)
        remove_completion_marker(output / "summary.json")
        result = compare_verified(snapshots["intel"], snapshots[role], output)
        comparisons.append({"target": role, **{k: v for k, v in result.items() if k not in ("summary", "showcase_report")}})
    portable = _portable_checks(root, snapshots, catalog)
    code = max(row["exit_code"] for row in comparisons)
    if portable["differences"]["record_count"]:
        code = max(code, 1)
    return {"backend": vectors["backend"], "candidate_count": vectors["candidate_count"],
            "record_count": vectors["inputs"]["record_count"], "input_manifest_sha256": digest,
            "roles": roles, "comparisons": comparisons, "portable": portable, "exit_code": code,
            "status": ("pass", "mismatch", "not_comparable")[code]}


def write_report(directory):
    """Rebuild the index from the underlying artifacts, never from cached verdicts."""
    return write_pipeline(directory, {
        "artifact_type": "equilane.extended-pipeline", "physical_hardware_evidence": False,
    }, _collect, index_html)
