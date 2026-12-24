"""Offline Japanese and English views of verified SIMD comparisons."""
from __future__ import annotations

from html import escape

from .canonical import atomic_write
from .records import FP_EXCEPTION_ORDER
from .targets import TARGETS


_STYLE = """
:root{font:16px/1.65 system-ui,sans-serif;color:#17263a;background:#f3f6fa}
body{max-width:1120px;margin:auto;padding:1.5rem}nav,footer{padding:1rem 0}a{color:#095c82}
h1{font-size:1.7rem;line-height:1.3}h2{margin-top:1.8rem;font-size:1.2rem}
section{background:white;border:1px solid #d9e2ec;border-radius:10px;overflow:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;white-space:nowrap}
th,td{padding:.55rem .9rem;text-align:right;border-bottom:1px solid #e5edf5}
th{color:#365670;background:#e8f0f7;font-size:.9rem}th:first-child,td:first-child{text-align:left}
tbody tr:hover{background:#f7fbfd}b{color:#a33819}input{padding:.6rem;font:inherit;border:1px solid #8193a5;
border-radius:.4rem;margin:.5rem 0;max-width:90%}code{overflow-wrap:anywhere}small{color:#41596c}
summary{cursor:pointer}details[open]{width:min(26rem,65vw);white-space:normal;text-align:left}
"""


def _page(language, title, base, body):
    return f"""<!doctype html><html lang="{language}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)}</title>
<style>{_STYLE}</style><body><nav>EquiLane　<a href="{base}.html">日本語</a> · <a href="{base}.en.html">English</a></nav>
<main><h1>{escape(title)}</h1>{body}</main></body></html>"""


def _table(columns, rows, *, searchable=False):
    head = "".join(f"<th>{escape(column)}</th>" for column in columns)
    data = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    ident = ' id="cases"' if searchable else ""
    return f"<section><table><thead><tr>{head}</tr></thead><tbody{ident}>{data}</tbody></table></section>"


def _finding(count):
    return f"<b>{count:,}</b>" if count else "0"


def _totals(row):
    flags = row["fp_exceptions"]
    return [f'{row["matched_inputs"]:,}', _finding(row["mismatched_inputs"]),
            _finding(row["return_mismatched_inputs"]), _finding(flags["mismatched_inputs"]),
            _finding(flags["flags_only_inputs"]), f'{row["not_comparable_inputs"]:,}']


def _labels(ja):
    return (["一致", "不一致", "戻り値の差", "例外の差", "例外のみ", "比較不能"] if ja else
            ["Match", "Mismatch", "Byte differences", "FP differences", "FP only", "Not comparable"])


def _scope(ja):
    return ("戻り値のバイト列と5種類の浮動小数点例外を比較します。両方に差がある入力も不一致は1件です。"
            "Intel または移植先で実行できなかった入力は比較不能です。実機での適合性は保証しません。" if ja else
            "The comparison covers return bytes and five floating-point exceptions. Each differing input counts once. "
            "If either execution failed or was unsupported, the input is not comparable. Physical hardware conformance remains unverified.")


def _flag_cell(row, examples, target, ja):
    example = examples.get(row["name"])
    if not example:
        return "0"
    empty = "なし" if ja else "none"
    intel_flags = ", ".join(example["intel"]) or empty
    port_flags = ", ".join(example["target"]) or empty
    label = "最初の例外差" if ja else "First FP difference"
    return (f'<details><summary>{_finding(row["fp_mismatched"])}</summary>'
            f'<small>{label}</small><br>Intel　{escape(intel_flags)}<br>{target}　{escape(port_flags)}'
            f'<br>ID　<code>{escape(example["input_id"])}</code><br>'
            f'{"入力" if ja else "Input"}　<code>{escape(example["input"])}</code></details>')


def comparison_html(directory, summary, examples):
    flags = summary["fp_exceptions"]
    for language, filename in (("ja", "showcase.html"), ("en", "showcase.en.html")):
        ja = language == "ja"
        title = f'{summary["backend"]} · Intel / {TARGETS[summary["target"]].label}'
        body = [f"<p>{_scope(ja)}</p>", _table(_labels(ja), [_totals(summary)])]
        body.append(f'<h2>{"浮動小数点例外の内訳" if ja else "Floating-point exceptions"}'
                    f' · {flags["compared_inputs"]:,} {"入力を比較" if ja else "inputs compared"}</h2>')
        body.append(_table(["例外", "移植先で不足", "移植先で追加"] if ja else ["Exception", "Missing on port", "Extra on port"],
                           [[name, _finding(flags["missing"][name]), _finding(flags["extra"][name])]
                            for name in FP_EXCEPTION_ORDER]))
        query = "関数名を検索" if ja else "Search intrinsics"
        body.append(f'<h2>{"関数別の結果" if ja else "Results by intrinsic"}</h2>'
                    f'<label>{query}　<input id="query" type="search" placeholder="_mm"></label>')
        target = TARGETS[summary["target"]].label
        body.append(_table(["Intrinsic", *_labels(ja)],
                           [[f'<code>{escape(row["name"])}</code>', row["matched"], _finding(row["mismatched"]),
                             _finding(row["return_mismatched"]), _flag_cell(row, examples, target, ja),
                             _finding(row["flags_only"]), row["not_comparable"]] for row in summary["cases"]],
                           searchable=True))
        body.append("""<script>
document.getElementById('query').addEventListener('input', function () {
  const q = this.value.trim().toLowerCase();
  for (const row of document.getElementById('cases').rows)
    row.hidden = !row.cells[0].textContent.toLowerCase().includes(q);
});
</script>""")
        body.append(f'<footer><a href="differences.jsonl">{"差分と比較不能" if ja else "Differences and unavailable inputs"}'
                    ' (JSONL)</a> · <a href="summary.json">JSON</a></footer>')
        atomic_write(directory / filename, _page(language, title, "showcase", "".join(body)).encode())


def index_html(report, language):
    ja = language == "ja"
    title = "拡張スイートの実行結果" if ja else "Extended suite results"
    if "error" in report:
        message = "検証未完了" if ja else "Incomplete verification"
        return _page(language, title, "index", f'<h2>{message}</h2><p>{escape(report["error"])}</p>')
    title = f'{report["backend"]} · {title}'
    suffix = "" if ja else ".en"
    body = [f'<p>{report["candidate_count"]:,} {"候補" if ja else "candidates"} · '
            f'{report["record_count"]:,} {"入力 / 環境" if ja else "inputs per platform"}</p>']
    rows = []
    for role, data in report["roles"].items():
        env = data["execution_environment"]
        counts = data["status_counts"]
        errors = sum(count for status, count in counts.items() if status not in {"ok", "unsupported_cpu"})
        rows.append([TARGETS[role].label, escape(env.get("mode", env["machine"])),
                     data["compiled_candidates"], data["executed_candidates"], f'{counts.get("ok", 0):,}',
                     f'{counts.get("unsupported_cpu", 0):,}', _finding(errors)])
    body.append(_table(["環境", "実行方法", "ビルド済", "実行済", "成功入力", "CPU未対応", "エラー"] if ja else
                       ["Platform", "Execution", "Compiled", "Executed", "OK inputs", "Unsupported CPU", "Errors"], rows))
    body.append(f'<h2>{"Intel との比較" if ja else "Intel comparison"}</h2><p>{_scope(ja)}</p>')
    rows = []
    for row in report["comparisons"]:
        role = row["target"]
        link = f'<a href="compare-{role}/showcase{suffix}.html">{TARGETS[role].label}</a>'
        rows.append([link, *_totals(row)])
    body.append(_table(["移植先" if ja else "Port", *_labels(ja)], rows))
    body.append("<small>" + ("移植先の名前を選ぶと例外の過不足や関数別の結果を検索できます。" if ja else
                             "Select a port for per-flag counts and searchable results by intrinsic.") + "</small>")
    check = report["portable"]
    body.append(f'<h2>{"移植先3環境の相互比較" if ja else "Agreement across the three ports"}</h2>')
    body.append("<p>" + ("3環境すべてで成功した入力が対象です。ここでの一致は Intel との一致を意味しません。" if ja else
                         "Only successful observations on all three ports are compared. Agreement provides no Intel reference.") + "</p>")
    body.append(_table(["比較入力", "戻り値の差", "例外の差", "比較不能"] if ja else
                       ["Compared", "Byte differences", "FP differences", "Not comparable"],
                       [[f'{check["compared_inputs"]:,}', _finding(check["return_mismatched_inputs"]),
                         _finding(check["fp_mismatched_inputs"]), f'{check["not_comparable_inputs"]:,}']]))
    if any(row["inactive_lanes"] for row in check["mask_checks"].values()):
        body.append(f'<h2>{"無効レーンの独立検査" if ja else "Independent inactive-lane checks"}</h2>')
        body.append(_table(["環境", "無効レーン数", "値が不正", "全レーン無効の入力", "そのうち例外あり"] if ja else
                           ["Platform", "Inactive lanes", "Wrong values", "Fully masked inputs", "Unexpected flags"],
                           [[TARGETS[role].label, f'{row["inactive_lanes"]:,}', _finding(row["wrong_lanes"]),
                             f'{row["fully_masked_inputs"]:,}', _finding(row["unexpected_flags"])]
                            for role, row in check["mask_checks"].items()]))
    body.append(f'<footer><a href="portable-differences.jsonl">{"相互比較とマスク検査の差分" if ja else "Port and mask differences"}'
                ' (JSONL)</a> · <a href="pipeline-summary.json">JSON</a></footer>')
    return _page(language, title, "index", "".join(body))
