"""Recheck AMX artifacts without loading or executing submitted libraries."""
from __future__ import annotations

from html import escape
import re

from . import amx
from .canonical import (
    dump_bytes, iter_canonical_jsonl_bytes, read_canonical_json,
    require_exact_keys, require_int, require_object,
    require_string, sha256_bytes, sha256_file,
)
from .errors import EquiLaneError, ValidationError
from .extended import ROLES, _library_architecture
from .softfloat import validate_softfloat
from .pipeline_report import write_pipeline
from .targets import TARGETS


def _check(condition, message):
    if not condition:
        raise ValidationError(message)


def _file(directory, name):
    path = directory / name
    _check(path.is_file() and path.resolve() == path, f"missing or redirected AMX file {name}")
    return path


def _state_fields(result, reference):
    """Visit all observable bytes in a stable order, including untouched buffers."""
    require_exact_keys(require_object(result, "result"), {"status", "state", "buffers"}, location="result")
    _check(result["status"] == "ok", "invalid AMX result status")
    state = require_object(result["state"], "state")
    require_exact_keys(state, {"config", "tiles"}, location="state")
    _check(isinstance(state["tiles"], list) and len(state["tiles"]) == 8, "expected eight AMX tiles")
    yield "config", state["config"]
    for index, value in enumerate(state["tiles"]):
        yield f"tile[{index}]", value
    buffers = require_object(result["buffers"], "buffers")
    require_exact_keys(buffers, set(reference["buffers"]), location="buffers")
    for name in sorted(buffers):
        buffer = require_object(buffers[name], name)
        require_exact_keys(buffer, {"bytes"}, location=name)
        yield f"buffers.{name}", buffer["bytes"]


def _first_difference(actual, expected):
    first = None
    for (field, value), (_, reference) in zip(_state_fields(actual, expected),
                                             _state_fields(expected, expected), strict=True):
        _check(isinstance(value, str) and len(value) == len(reference)
               and re.fullmatch(r"0x[0-9a-f]*", value), f"invalid AMX bytes in {field}")
        if first is None and value != reference:
            for index in range(2, len(value), 2):
                if value[index:index + 2] != reference[index:index + 2]:
                    first = {"field": field, "byte_offset": (index - 2) // 2,
                             "python": reference[index:index + 2], "portable_c": value[index:index + 2]}
                    break
    return first


def _verify_build(root, role, source_hashes):
    """Bind an observation to its sources, role, library and Docker image if available."""
    directory = root / "native" / role
    summary = read_canonical_json(_file(directory, "summary.json"))
    _check(summary.get("artifact_type") == "equilane.amx-check" and require_int(summary["schema_version"], "schema_version") == 1
           and summary.get("status") in ("pass", "mismatch"), "incomplete AMX check")
    _check(summary["source_sha256"] == source_hashes, "AMX sources have changed")
    _check(summary["operations"] == len(amx.OPERATIONS) and summary["physical_hardware_conformance"] is False
           and summary["intel_native"]["status"] == "unsupported" and summary["intel_native"]["used_as_reference"] is False,
           "invalid AMX comparison scope")
    environment = require_object(summary["execution_environment"], "execution_environment")
    _check(environment["system"] == "Linux" and environment["machine"] in ROLES[role],
           "execution environment does not match role")
    require_string(environment["mode"], "mode")
    if (root / "images").exists():
        image = _file(root / "images", f"{role}.id").read_text().strip()
        _check(image and environment["docker_image_id"] == image, "Docker image identity differs")
    files = require_object(summary["files"], "files")
    _check(files["inputs"] == "inputs.jsonl" and files["results"] == "results.jsonl"
           and re.fullmatch(r"build/[0-9a-f]{32}/libequilane-amx\.so", files["library"]),
           "invalid AMX artifact paths")
    library = _file(directory, files["library"])
    _library_architecture(library, role)
    _check(sha256_file(library) == summary["library_sha256"], "AMX library has changed")
    return summary


def _verify_results(directory, summary, inputs, references, input_digest):
    """Recompute every verdict with the current corpus and Python model."""
    _check(sha256_file(_file(directory, "inputs.jsonl")) == summary["inputs_sha256"] == input_digest,
           "AMX inputs differ from corpus")
    data = _file(directory, "results.jsonl").read_bytes()
    _check(sha256_bytes(data) == summary["results_sha256"], "AMX result hash mismatch")
    rows = list(iter_canonical_jsonl_bytes(data, source="results.jsonl"))
    _check(len(rows) == len(inputs), "incomplete AMX results")
    differences = {}
    for row, record, expected in zip(rows, inputs, references, strict=True):
        name = record["intrinsic"]
        _check(row["input_id"] == record["input_id"] and row["intrinsic"] == name,
               f"wrong AMX input identity for {name}")
        _check(row["intel_native"] == {"status": "unsupported"} and row["python"] == expected,
               f"wrong AMX reference for {name}")
        require_int(row["duration_ns"], "duration_ns", minimum=0)
        delta = _first_difference(row["portable_c"], expected)
        _check(row["matches_python_model"] is (delta is None), f"wrong AMX verdict for {name}")
        if delta:
            differences[name] = delta
    for key, value in amx.check_summary(rows).items():
        _check(dump_bytes(summary[key]) == dump_bytes(value), f"wrong AMX summary field {key}")
    return rows, differences


def _collect(root):
    inputs = list(amx.check_records())
    input_digest = sha256_bytes(b"".join(dump_bytes(row, newline=True) for row in inputs))
    references = [amx.execute_python(row["intrinsic"], row["input"]) for row in inputs]
    validate_softfloat()
    sources = amx.source_hashes()
    results, targets, deltas = {}, {}, {}
    for role in TARGETS:
        try:
            summary = _verify_build(root, role, sources)
            results[role], deltas[role] = _verify_results(
                root / "native" / role, summary, inputs, references, input_digest)
        except (EquiLaneError, ValueError, OSError, KeyError, TypeError) as exc:
            raise ValidationError(f"{role}: {exc}") from exc
        targets[role] = {key: summary[key] for key in (
            "status", "checks", "execution_environment", "inputs_sha256", "results_sha256", "library_sha256")}
    operations = []
    for index, record in enumerate(inputs):
        name = record["intrinsic"]
        observations = [rows[index]["portable_c"] for rows in results.values()]
        operations.append({"intrinsic": name, "input_id": record["input_id"],
                           "python_differences": {role: delta[name] for role, delta in deltas.items() if name in delta},
                           "cross_role_match": all(value == observations[0] for value in observations[1:])})
    different = sum(not op["cross_role_match"] for op in operations)
    mismatches = sum(len(delta) for delta in deltas.values())
    return {"status": "mismatch" if mismatches or different else "pass",
            "exit_code": int(bool(mismatches or different)), "checks": len(inputs) * len(targets),
            "operations": operations, "targets": targets, "source_sha256": sources,
            "cross_role_mismatches": different, "python_mismatches": mismatches}


def _html(report, language):
    def tr(ja, en):
        return ja if language == "ja" else en

    title = tr("AMX のポータブル実装の検証", "AMX portable implementation checks")
    switch = tr('<a href="index.en.html" lang="en">English</a>', '<a href="index.html" lang="ja">日本語</a>')
    intro = tr("各環境で同じ入力を C と Python に渡し、設定・全タイル・バッファを比較します。"
               "Intel を含む全列がポータブル実装です。Intel AMX 実命令は未検証です。",
               "Each host compares configuration, all tiles and buffers from C and Python on identical inputs. "
               "All columns use portable implementations, including Intel. Native Intel AMX execution is unsupported.")
    parts = [f'''<!doctype html><html lang="{language}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EquiLane | {title}</title><style>
body{{margin:2rem auto;max-width:76rem;padding:0 1rem;background:#f6f9fb;color:#142c40;font:16px/1.55 system-ui}}
section{{overflow:auto}}table{{border-collapse:collapse;background:white;width:100%}}
th,td{{border-bottom:1px solid #c9dae5;padding:.65rem;text-align:left;white-space:nowrap}}
thead{{background:#173b51;color:white}}a{{color:#065c80}}strong{{color:#a1340b}}
small{{display:block}}input{{font:inherit;padding:.3rem}}
</style><main><nav>EquiLane · {switch} · <a href="pipeline-summary.json">JSON</a></nav>
<h1>{title}</h1><p>{intro}</p>''']
    if report["status"] == "incomplete":
        parts.append(f'<h2>{tr("検証未完了", "Incomplete checks")}</h2><p>{escape(report["error"])}</p>')
    else:
        checks, mismatches = report["checks"], report["python_mismatches"]
        differences = report["cross_role_mismatches"]
        headline = tr(f"C と Python の差は {checks} 件中 {mismatches} 件。環境間で C の結果が異なる操作は {differences} 件です。",
                      f"C and Python differed in {mismatches} of {checks} checks. "
                      f"Portable C results differed across hosts for {differences} operations.")
        parts.append(f'<p>{headline}</p><label>{tr("関数名で検索", "Search by intrinsic")} '
                     '<input type="search" id="query" placeholder="_tile_loadd"></label>'
                     '<section><table><thead><tr><th>Intrinsic</th>')
        for role, target in TARGETS.items():
            env = report["targets"][role]["execution_environment"]
            parts.append(f'<th>{target.label}<small>{escape(env["mode"])}</small></th>')
        parts.append(f'<th>{tr("C の環境間比較", "C across hosts")}</th></tr></thead><tbody id="operations">')
        match, mismatch = tr("一致", "Match"), tr("不一致", "Mismatch")
        for operation in report["operations"]:
            parts.append(f'<tr><th><code>{escape(operation["intrinsic"])}</code></th>')
            for role in TARGETS:
                diff = operation["python_differences"].get(role)
                verdict = (f'<strong>{mismatch}</strong><small>{escape(diff["field"])} +{diff["byte_offset"]}'
                           f' · Python {diff["python"]} / C {diff["portable_c"]}</small>') if diff else match
                parts.append(f'<td>{verdict}</td>')
            parts.append(f'<td>{match if operation["cross_role_match"] else mismatch}</td></tr>')
        parts.append('''</tbody></table></section><script>
const query = document.getElementById("query");
query.addEventListener("input", () => {
  for (const row of document.getElementById("operations").rows) {
    row.hidden = !row.cells[0].textContent.includes(query.value.toLowerCase().trim());
  }
});
</script>''')
        parts.append('<p>' + ' · '.join(f'<a href="native/{role}/summary.json">{target.label} JSON</a>'
                                         for role, target in TARGETS.items()) + '</p>')
    return "".join(parts) + "</main></html>\n"


def write_report(directory):
    """Publish a new verdict even for incomplete or inconsistent evidence."""
    return write_pipeline(directory, {
        "artifact_type": "equilane.amx-pipeline",
        "comparison_scope": "portable Python/C parity and cross-host portable C output agreement",
        "intel_native": {"status": "unsupported", "used_as_reference": False},
        "physical_hardware_conformance": False,
    }, _collect, _html)
