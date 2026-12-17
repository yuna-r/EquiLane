"""Compare the same source on each architecture and isolate header effects."""
from __future__ import annotations

import argparse
from collections import Counter
from html import escape
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .artifacts import validate_input_artifact
from .canonical import atomic_write, dump_bytes, read_canonical_json, sha256_file
from .cases import load_case_definitions
from .compare import compare_result_records
from .comparison import ComparisonContext, ExceptionCounts, check_reference_oracle
from .compat_examples import COMPAT_HEADERS, HEADERS, OPERATIONS, ORDERS, SOURCE
from .errors import EquiLaneError, ValidationError
from .intrinsic_guide import intrinsic_for_case
from .isa import load_isa_registry
from .native_codegen import BLOCKS, generate_native_suite
from .native_traceability import _validated_trace
from .project import load_project
from .records import FP_EXCEPTION_ORDER, require_sha256


def _check(condition, message):
    if not condition:
        raise ValidationError(message)


def _check_builds(target, pair, caller_sha, headers):
    direct, compat = pair
    _check(direct[0]["execution"] == compat[0]["execution"] and
           direct[0]["source_commit"] == compat[0]["source_commit"], f"{target}: build environments differ")
    baseline, build = direct[1], compat[1]
    role = build["role"]
    if target == "riscv-vlen256":
        _check("vlen=256" in (compat[0]["execution"]["qemu_cpu"] or ""), "missing RVV 256 configuration")
    _check(build.get("compat", {}).get("caller_sha256") == caller_sha, f"{target}: caller source differs")
    units = [{u["id"]: u for u in item["build_units"]} for item in (baseline, build)]
    original = units[0].pop("adapter.encoded", None)
    adapter = units[1].pop("adapter.compat", None)
    _check(original and adapter and units[0] == units[1], f"{target}: backends or call paths differ")
    include = Path(build["source_root"]) / "include/equilane/compat"
    flags = original["compile_options"] + ([] if role == "intel" else ["-I" + str(include)])
    _check(adapter["compile_options"] == flags and adapter["compiler"] == original["compiler"],
           f"{target}: caller compile options differ")
    if role != "intel":
        for name, digest in headers.items():
            _check(build["source_files"].get(str(include / name)) == digest, f"{target}: stale header {name}")
    return build


def _examples(data, build, source_sha, headers):
    role = build["role"]
    mode = "compiler" if role == "intel" else "compat"
    objects = {u["id"]: u["object_sha256"] for u in build["build_units"] if u["kind"] == "sut"}
    _check(set(objects) == {"sut." + block for block in BLOCKS}, f"{role}: missing implementation objects")
    _check(data["artifact_type"] == "equilane.compat-examples" and data["schema_version"] == 1 and
           data["role"] == role and data["header_mode"] == mode and data["source_sha256"] == source_sha and
           data["native_binary_sha256"] == build["binary_sha256"] and
           data["linked_objects"] == ({} if role == "intel" else objects),
           f"{role}: example source or build identity differs")
    results = {}
    for run in data["runs"]:
        key = (run["optimization"], run["include_order"])
        _check(key not in results and run["guards_intact"] is True and run["rejected_dynamic_shuffle"] is True,
               f"{role}: example run did not pass memory and immediate checks")
        require_sha256(run["binary_sha256"], "example.binary_sha256")
        for name in HEADERS if role == "intel" else COMPAT_HEADERS:
            digest = require_sha256(run["header_sha256"][name], "example.header_sha256")
            _check(role == "intel" or digest == headers[name], f"{role}: wrong example header {name}")
        observed = run["observations"]
        _check(observed.keys() == OPERATIONS.keys(), f"{role}: incomplete example observations")
        for name, count in OPERATIONS.items():
            bits = observed[name]["bits"]
            flags = observed[name]["fp_exceptions"]
            _check(isinstance(bits, list) and len(bits) == count and
                   all(re.fullmatch(rf"0x[0-9a-f]{{{32 // count}}}", value) for value in bits) and
                   [flag for flag in FP_EXCEPTION_ORDER if flag in flags] == flags,
                   f"{role}: invalid example observation for {name}")
        results[key] = observed
    _check(results.keys() == {(opt, order) for opt in ("O0", "O2") for order in ORDERS},
           f"{role}: incomplete example build matrix")
    return results


def _path_differences(inputs, direct, compat):
    """Compare every observable field exactly. Timings are deliberately excluded."""
    counts = Counter()
    first = {}
    for row in inputs.records:
        key = row["input_id"]
        left, right = direct.records[key], compat.records[key]
        _check(left["status"] == right["status"] == "ok", f"{direct.role}: execution failed on {key}")
        if left["observed"] != right["observed"]:
            case = row["case_id"]
            counts[case] += 1
            if case not in first:
                first[case] = {"input_id": key, "direct": left["observed"], "compat": right["observed"]}
    return {"mismatched_inputs": sum(counts.values()), "by_case": dict(counts), "first": first}


def _against_intel(directory, target, context):
    """Recompute counts from authenticated observations before linking the reports."""
    path = directory / "canonical" / ("compare-" + target)
    summary = read_canonical_json(path / "summary.json")
    _check((path / "showcase.html").is_file(), f"{target}: missing detailed HTML")
    flags = ExceptionCounts()
    counts = Counter()
    flag_only = Counter()
    for row in context.input_artifact.records:
        key = row["input_id"]
        intel = context.intel_artifact.records[key]
        port = context.openpower_artifact.records[key]
        verdict = compare_result_records(context.cases.get(row["case_id"]), row, intel, port,
                                         validate=False, target_role=context.target_role)
        if verdict.outcome == "mismatch":
            counts[row["case_id"]] += 1
            if verdict.first_difference and verdict.first_difference["kind"] == "fp_exceptions":
                flag_only[row["case_id"]] += 1
        flags.observe(intel, port, verdict)
    count = context.input_artifact.record_count
    mismatches = sum(counts.values())
    expected = {"record_count": count, "matched_inputs": count - mismatches,
                "mismatched_inputs": mismatches, "not_comparable_inputs": 0, **flags.summary_fields()}
    _check(summary["artifact_type"] == "ioitf.comparison-summary" and
           summary.get("target_role", "openpower") == context.target_role and
           all(dump_bytes(summary.get(k)) == dump_bytes(v) for k, v in expected.items()),
           f"{target}: comparison summary differs from results")
    return {**expected, "by_case": dict(counts), "flags_only_by_case": dict(flag_only)}


def collect(directory: Path, *, vlen256=False):
    config = load_project()
    root = config.path.resolve().parent
    isa = load_isa_registry(config.isa_registry)
    cases = load_case_definitions(config.suite, isa_registry=isa)
    inputs = validate_input_artifact(directory / "vectors", cases, isa, stream=True)
    _check(set(inputs.case_ids) == set(cases.ids), "expected coverage of the entire SSE suite")
    with TemporaryDirectory() as tmp:
        caller = generate_native_suite(cases, "intel", tmp, project_root=root, compat=True)
        caller_sha = sha256_file(caller)
    source_sha = sha256_file(root / SOURCE)
    headers = {name: sha256_file(root / "include/equilane/compat" / name) for name in COMPAT_HEADERS}
    targets = ["intel", "arm", "openpower", "riscv"] + (["riscv-vlen256"] if vlen256 else [])
    paths = (directory, directory / "compat")
    rows = {}
    operations = {case.id: {"name": intrinsic_for_case(case.id)["name"], "inputs": 0} for case in cases}
    for record in inputs.records:
        operations[record["case_id"]]["inputs"] += 1
    different = False
    for target in targets:
        role = target.removesuffix("-vlen256")
        pair = [_validated_trace(path / "native" / target, input_artifact=inputs,
                                 cases=cases, isa_registry=isa, role=role) for path in paths]
        build = _check_builds(target, pair, caller_sha, headers)
        data = read_canonical_json(directory / "compat/examples" / target / "examples.json")
        examples = _examples(data, build, source_sha, headers)
        results = [item[2] for item in pair]
        delta = _path_differences(inputs, *results)
        row = {"execution": pair[0][0]["execution"], "header_mode": build["compat"]["header_mode"],
               "paths": delta, "results_sha256": dict(zip(("direct", "compat"), (r.sha256 for r in results)))}
        if role == "intel":
            references = results
            reference_examples = examples
            for reference in references:
                check_reference_oracle(ComparisonContext(cases, isa, inputs, reference, reference))
        else:
            for mode, path, ref, port in zip(("direct", "compat"), paths, references, results, strict=True):
                context = ComparisonContext(cases, isa, inputs, ref, port, role)
                row[mode] = _against_intel(path, target, context)
                different |= bool(row[mode]["mismatched_inputs"])
        failures = []
        for key, observed in examples.items():
            # Also catch a compiler/optimization difference shared by every target.
            for operation in OPERATIONS:
                if (observed[operation] != reference_examples[key][operation] or
                        observed[operation] != examples["O0", "sse-first"][operation]):
                    failures.append({"optimization": key[0], "include_order": key[1], "operation": operation})
        row["examples"] = {"builds": len(examples), "differences": failures}
        different |= bool(failures or delta["mismatched_inputs"])
        rows[target] = row
    return {"status": "mismatch" if different else "match", "exit_code": int(different),
            "input_sha256": inputs.sha256, "record_count": inputs.record_count, "case_count": len(cases.ids),
            "caller_sha256": caller_sha, "example_sha256": source_sha, "targets": rows, "operations": operations}


def _operation_table(report):
    ports = {key: row["compat"] for key, row in report["targets"].items() if key != "intel"}
    parts = ['''<h2>Intrinsic 別の比較</h2><p>ヘッダー経由でIntelと異なった入力数です。括弧内は例外だけが異なる件数です。</p>
<p><label>関数名・ケースIDで検索 <input type="search" id="query" placeholder="_mm_div_ps"></label>
<label><input type="checkbox" id="only">不一致のみ</label></p>
<section><table><thead><tr><th>Intrinsic / ケースID</th><th>入力</th>''']
    parts.extend(f'<th>{escape(port)}</th>' for port in ports)
    parts.append('</tr></thead><tbody id="operations">')
    for case, op in sorted(report["operations"].items(), key=lambda item: item[1]["name"]):
        cells = []
        for row in ports.values():
            n = row["by_case"].get(case, 0)
            flags = row["flags_only_by_case"].get(case, 0)
            cells.append(f'<td><strong>{n}</strong> ({flags})</td>' if n else '<td>0</td>')
        parts.append(f'<tr><td><code>{escape(op["name"])}</code><small>{escape(case)}</small></td>'
                     f'<td>{op["inputs"]}</td>{"".join(cells)}</tr>')
    parts.append('''</tbody></table></section><script>
const query = document.getElementById("query"), only = document.getElementById("only");
function filterRows() {
  const term = query.value.trim().toLowerCase();
  for (const row of document.getElementById("operations").rows) {
    row.hidden = !row.cells[0].textContent.toLowerCase().includes(term) ||
                 (only.checked && !row.querySelector("strong"));
  }
}
query.addEventListener("input", filterRows);
only.addEventListener("change", filterRows);
</script>''')
    return "".join(parts)


def _html(report):
    parts = ['''<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EquiLane | SSE 互換ヘッダーの検証</title>
<style>
body{font:16px/1.65 system-ui,sans-serif;color:#162c41;background:#f5f8fb;margin:auto;max-width:72rem;padding:3vw}
h1{font-size:clamp(1.5rem,4vw,2.4rem);margin:.3em 0} h2{font-size:1.25rem;margin:1.6em 0 .5em}
a{color:#005a88;text-underline-offset:3px}table{width:100%;border-collapse:collapse;background:white}
th,td{padding:.65rem .85rem;border-bottom:1px solid #dae5ee;text-align:left;white-space:nowrap}
thead{background:#133650;color:white}td{font-variant-numeric:tabular-nums}section{overflow:auto}
code{overflow-wrap:anywhere}small{display:block;color:#546778}strong{color:#92350d}
</style><main><a href="summary.json">EquiLane / JSON</a><h1>SSE 互換ヘッダーの検証</h1>''']
    if report["status"] == "error":
        parts.append(f'<h2>検証未完了</h2><p>{escape(report["error"])}</p>')
    else:
        parts.append(f'<p>{report["case_count"]:,} 操作 × 各環境 {report["record_count"]:,} 入力。'
                     '各列は不一致の入力数です。Intelとの比較列から個別の入力と結果を検索できます。</p>'
                     '<section><table><thead><tr><th>実行環境</th><th>同じ環境での<br>呼び出し経路差</th>'
                     '<th>Intelとの差<br>直接呼び出し</th><th>Intelとの差<br>ヘッダー経由</th>'
                     '<th>うち例外のみ<br>ヘッダー経由</th><th>Cサンプル<br>一致ビルド数</th></tr></thead><tbody>')
        details = []
        for target, row in report["targets"].items():
            execution = row["execution"]
            cpu = execution["qemu_cpu"] or ""
            mode = execution["mode"]
            deltas = row["paths"]
            parts.append(f'<tr><th>{escape(target)}<small>{escape(mode)} {escape(cpu)}</small></th>'
                         f'<td>{deltas["mismatched_inputs"]:,}</td>')
            if target == "intel":
                parts.append('<td colspan="3">基準値（Clang 標準ヘッダー）</td>')
            else:
                for name, prefix in (("direct", "../"), ("compat", "")):
                    n = row[name]["mismatched_inputs"]
                    parts.append(f'<td><a href="{prefix}canonical/compare-{target}/showcase.html">{n:,}</a></td>')
                parts.append(f'<td>{row["compat"].get("fp_exceptions", {}).get("flags_only_inputs", 0):,}</td>')
            examples = row["examples"]
            failed = {(d["optimization"], d["include_order"]) for d in examples["differences"]}
            count = examples["builds"]
            parts.append(f'<td><a href="examples/{target}/examples.json">{count - len(failed)} / {count}</a></td></tr>')
            for case, n in deltas["by_case"].items():
                name = intrinsic_for_case(case)["name"]
                details.append(f'<li>{target} · <code>{escape(name)}</code> {n} 件。最初の入力 '
                               f'<code>{escape(deltas["first"][case]["input_id"])}</code></li>')
            for d in examples["differences"]:
                details.append(f'<li>{target} · {d["optimization"]} · {d["include_order"]} · _mm_{d["operation"]}</li>')
        parts.append('</tbody></table></section><p>経路差は同一環境・同一入力で、戻り値のビット、'
                     'メモリへの書き込み、観測対象の例外フラグを照合した結果です。'
                     '経路差がゼロでも、移植先とIntelの挙動が異なる場合があります。</p>'
                     '<p>Cサンプルは5操作を最適化2種類とヘッダー順2種類で実行し、Intelの対応する結果と、'
                     '各環境の最適化なしの結果に照らして確認します。docker-emulated はエミュレーションです。</p>')
        if details:
            parts.append('<h2>経路差とサンプルの不一致</h2><ul>' + "".join(details) + '</ul>')
        parts.append(_operation_table(report))
        parts.append(f'<h2>共通ソースの SHA-256</h2><p>全操作の呼び出し部<br><code>{report["caller_sha256"]}</code>'
                     f'</p><p>サンプル<br><code>{report["example_sha256"]}</code></p>')
    return "".join(parts) + "</main></html>\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--vlen256", action="store_true")
    args = parser.parse_args(argv)
    destination = args.directory / "compat"
    destination.mkdir(exist_ok=True, parents=True)
    try:
        report = collect(**vars(args))
    except (EquiLaneError, OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
        report = {"status": "error", "exit_code": 2, "error": str(exc)}
    report.update(artifact_type="equilane.compat-report", schema_version=1)
    atomic_write(destination / "report.html", _html(report).encode())
    atomic_write(destination / "summary.json", dump_bytes(report, newline=True))
    print(report.get("error", report["status"]), destination / "report.html")
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
