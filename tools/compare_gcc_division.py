"""Run GCC's own PowerPC SSE division headers against a completed compat corpus."""
from __future__ import annotations

import argparse
from collections import Counter
from html import escape
from itertools import permutations
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from equilane.canonical import (
    atomic_write, dump_bytes, iter_canonical_jsonl_bytes, read_canonical_json,
    remove_completion_marker, sha256_bytes, sha256_file,
)
from equilane.compat_examples import _headers
from equilane.errors import EquiLaneError, ValidationError
from equilane.records import FP_EXCEPTION_ORDER

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/compat/packed_division.c"
CASES = {"sse2.div.f32x4.default": ("_mm_div_ps", 4), "sse2.div.f64x2.default": ("_mm_div_pd", 8)}
OPTIONS = ["-O2", "-std=gnu11", "-mcpu=power8", "-maltivec", "-mvsx", "-DNO_WARN_X86_INTRINSICS",
           "-fno-fast-math", "-ffp-contract=off", "-ftrapping-math", "-frounding-math"]


def records(path, digest):
    raw = path.read_bytes()
    if sha256_bytes(raw) != digest:
        raise ValidationError(f"input or result snapshot changed: {path}")
    return {r["input_id"]: r for r in iter_canonical_jsonl_bytes(raw) if r["case_id"] in CASES}


def encode(row, order=None):
    _, size = CASES[row["case_id"]]
    if row["environment"] != {"fp_mode": "ieee", "rounding": "nearest_even"}:
        raise ValidationError("the GCC division probe requires nearest-even IEEE inputs")
    indices = range(16 // size) if order is None else order
    return bytes([size]) + b"".join(
        int(row["operands"][name]["lanes"][i], 16).to_bytes(size, "little")
        for name in ("a", "b") for i in indices)


def decode(raw, size):
    if size not in (4, 8) or len(raw) != 21 or any(bit > 1 for bit in raw[:5]):
        raise ValidationError("malformed GCC division response")
    lanes = [f"0x{int.from_bytes(raw[i:i+size], 'little'):0{2*size}x}" for i in range(5, 21, size)]
    return {"fp_exceptions": [flag for flag, bit in zip(FP_EXCEPTION_ORDER, raw[:5]) if bit],
            "return": {"element": f"f{size*8}", "lanes": lanes}}


def run(directory):
    if sys.platform != "linux" or platform.machine() != "ppc64le" or sys.byteorder != "little":
        raise ValidationError("run this diagnostic inside the OpenPOWER Linux image")
    base = directory / "compat"
    report = read_canonical_json(base / "summary.json")
    if report.get("artifact_type") != "equilane.compat-report" or report.get("status") not in ("match", "mismatch"):
        raise ValidationError("complete the compat run first")
    if report["targets"]["openpower"]["execution"]["qemu_cpu"] != os.getenv("QEMU_CPU"):
        raise ValidationError("the recorded OpenPOWER run used a different QEMU_CPU setting")
    inputs = records(directory / "vectors/test-vectors.jsonl", report["input_sha256"])
    references = {}
    for target, filename in (("intel", "intel-results.jsonl"), ("openpower", "power-results.jsonl")):
        digest = report["targets"][target]["results_sha256"]["compat"]
        references[target] = records(base / "native" / target / filename, digest)
        if (inputs.keys() != references[target].keys() or {r["case_id"] for r in inputs.values()} != CASES.keys()
                or any(r["status"] != "ok" or r["case_id"] != inputs[k]["case_id"]
                       for k, r in references[target].items())):
            raise ValidationError("incomplete division results")

    requests = [encode(row) for row in inputs.values()]
    mixed = next((r for r in inputs.values() if r["case_id"] == "sse2.div.f32x4.default"
                  and r["generation"].get("regression_id") == "fp-all.v1"), None)
    if mixed:
        requests.extend(encode(mixed, order) for order in permutations(range(4)))

    with TemporaryDirectory() as tmp:
        exe, deps = Path(tmp) / "probe", Path(tmp) / "gcc.d"
        subprocess.run(["gcc", *OPTIONS, "-MD", "-MF", deps, SOURCE, "-lm", "-o", exe], check=True, timeout=120)
        include = Path(subprocess.check_output(["gcc", "-print-file-name=include"], text=True).strip())
        headers = _headers(deps, include, ("xmmintrin.h", "emmintrin.h"))
        disassembly = {name: subprocess.check_output(
            ["objdump", "-d", "--disassemble=" + name, exe], text=True).split(f"<{name}>:")[-1].strip()
            for name in ("divide_ps", "divide_pd")}
        binary = sha256_file(exe)
        raw = subprocess.check_output([exe], input=b"".join(requests), timeout=60)
    if len(raw) != len(requests) * 21:
        raise ValidationError("GCC division probe returned the wrong number of records")
    observed = [decode(raw[i * 21:(i + 1) * 21], req[0]) for i, req in enumerate(requests)]
    rows = []
    counts = {name: {"inputs": 0, "gcc_vs_intel": 0, "equilane_vs_intel": 0, "gcc_vs_equilane": 0}
              for name, _ in CASES.values()}
    for index, (key, row) in enumerate(inputs.items()):
        name, _ = CASES[row["case_id"]]
        gcc = observed[index]
        intel, port = (references[t][key]["observed"] for t in ("intel", "openpower"))
        counts[name]["inputs"] += 1
        counts[name]["gcc_vs_intel"] += gcc != intel
        counts[name]["equilane_vs_intel"] += port != intel
        counts[name]["gcc_vs_equilane"] += gcc != port
        rows.append({"name": name, "input_id": key, "generation": row["generation"], "operands": row["operands"],
                     "intel": intel, "equilane": port, "gcc": gcc})
    extra = Counter(",".join(o["fp_exceptions"]) for o in observed[len(inputs):])
    return {"artifact_type": "equilane.gcc-division", "schema_version": 1, "input_sha256": report["input_sha256"],
            "compiler": subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
            "compile_options": OPTIONS, "qemu_cpu": os.getenv("QEMU_CPU"), "header_directory": str(include),
            "header_sha256": headers, "source_sha256": sha256_file(SOURCE), "binary_sha256": binary,
            "disassembly": disassembly, "mismatches": counts, "fp_all_ps_permutations": dict(extra), "rows": rows}


def render(data):
    html = ['''<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GCC PowerPC と EquiLane のベクトル除算</title>
<style>
body{font:16px/1.6 system-ui,sans-serif;margin:3vw;color:#183349;background:#f5f8fb}
table{border-collapse:collapse;background:white}td,th{padding:10px;border:1px solid #ccdce6;text-align:left}
th{background:#133650;color:white}section{overflow:auto}code{white-space:nowrap}a{color:#005a88}
mark{background:#ffe1bd}small{display:block;overflow-wrap:anywhere}
</style><a href="../report.html">全操作の比較</a> · <a href="summary.json">JSON</a>
<h1>GCC PowerPC と EquiLane のベクトル除算</h1>''']
    html.append(f'<p>{escape(data["compiler"])} · QEMU_CPU = {escape(data["qemu_cpu"] or "未設定")}</p>'
                '<p>同じ入力でIntelと比較した不一致件数です。戻り値の全ビットと浮動小数点例外を照合します。</p>'
                '<section><table><tr><th>関数</th><th>入力</th><th>GCC PowerPC</th><th>EquiLane OpenPOWER</th></tr>')
    for name, count in data["mismatches"].items():
        html.append(f'<tr><td>{name}</td><td>{count["inputs"]}</td><td>{count["gcc_vs_intel"]}</td>'
                    f'<td>{count["equilane_vs_intel"]}</td></tr>')
    html.append('</table></section><h2>GCC が生成した命令</h2>')
    for name, code in data["disassembly"].items():
        html.append(f'<section><pre>{escape(name)}\n{escape(code)}</pre></section>')
    if data["fp_all_ps_permutations"]:
        html.append('<h2>5種類の例外を含む単精度入力のレーン順を変更</h2>')
        for flags, n in data["fp_all_ps_permutations"].items():
            html.append(f'<p>{n} 通りで検出した例外　{escape(flags or "なし")}</p>')
    html.append('<h2>入力別の結果</h2><p>Intelと異なるビット列や例外を色で示します。</p>')
    for row in data["rows"]:
        html.append(f'<h3>{row["name"]} · {escape(row["generation"].get("regression_id", row["generation"]["class"]))}</h3>'
                    f'<small>{escape(row["input_id"])}</small><section><table>')
        for operand in ("a", "b"):
            html.append(f'<tr><th>{operand}</th><td><code>{escape(" ".join(row["operands"][operand]["lanes"]))}</code></td></tr>')
        for key, title in (("intel", "Intel"), ("gcc", "GCC PowerPC"), ("equilane", "EquiLane OpenPOWER")):
            cells = []
            for field, value in (("return", " ".join(row[key]["return"]["lanes"])),
                                 ("fp_exceptions", ", ".join(row[key]["fp_exceptions"]) or "例外なし")):
                text = escape(value)
                cells.append(f"<mark>{text}</mark>" if row[key][field] != row["intel"][field] else text)
            html.append(f'<tr><th>{title}</th><td><code>{cells[0]}</code><br>{cells[1]}</td></tr>')
        html.append('</table></section>')
    return "".join(html) + "</html>\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True, help="completed docker/run.sh compat directory")
    args = parser.parse_args()
    dest = args.directory / "compat/gcc-division"
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("summary.json", "report.html"):
        remove_completion_marker(dest / name)
    try:
        data = run(args.directory)
        atomic_write(dest / "report.html", render(data).encode())
        atomic_write(dest / "summary.json", dump_bytes(data, newline=True))
    except (EquiLaneError, OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(dest / "report.html", data["mismatches"])
    return int(any(c["gcc_vs_intel"] or c["equilane_vs_intel"] for c in data["mismatches"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
