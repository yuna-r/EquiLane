"""Self-contained, non-normative HTML showcase report."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Iterable, Mapping

from .canonical import JSONValue, atomic_write, dumps
from .cases import CaseDefinition
from .mascot import mascot_markup
from .metrics import collect_verification_metrics
from .intrinsic_guide import intrinsic_for_case
from .mismatch_details import _intrinsic_markup, lane_diff, render_mismatch_details
from .records import FP_EXCEPTION_ORDER
from .targets import TARGETS


_STYLES = """
    :root {
      --paper: #faf7f0;
      --panel: #fffdf9;
      --line: #e6dfec;
      --violet: #70538f;
      --mint: #e5f2e9;
      --rose: #f8e5e9;
      --text: #393244;
      --muted: #696273;
      --ok: #27664e;
      --amber: #815915;
      --red: #a83049;
      --display: "Avenir Next", "Hiragino Sans", "Yu Gothic", system-ui, sans-serif;
      --mono: "SFMono-Regular", "Cascadia Code", Consolas, monospace;
    }
    * { box-sizing: border-box; }
    [hidden] { display: none !important; }
    [id] { scroll-margin-top: 84px; }
    html { background: var(--paper); scroll-behavior: smooth; }
    body {
      margin: 0;
      min-width: 320px;
      color: var(--text);
      background: radial-gradient(ellipse at 9% 4%, #f3e8f2 0, transparent 38rem), var(--paper);
      font: 14px/1.65 var(--display);
    }
    .shell { width: min(1160px, calc(100% - 48px)); margin: 0 auto; padding: 30px 0 40px; }
    .chrome { display: flex; align-items: center; justify-content: space-between; gap: 20px; padding: 0 5px 22px; color: var(--muted); font: 10px/1.6 var(--mono); }
    .chrome-left { display: flex; align-items: center; gap: 10px; }
    .brand-mark { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 12px; background: #e9def3; color: var(--violet); font: 800 25px/1 var(--display); }
    .brand-name { font: 750 17px/1 var(--display); color: var(--text); }
    .report-nav { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; position: sticky; top: 10px; z-index: 5; margin: 0 0 18px; padding: 10px; border: 1px solid var(--line); border-radius: 18px; background: #fffdf9f5; }
    .report-nav a { padding: 6px 12px; border-radius: 10px; color: var(--violet); text-decoration: none; font-size: 11px; font-weight: 650; }
    .report-nav a:hover { background: #f1eaf8; }
    .report-nav a:focus-visible, input:focus-visible, select:focus-visible, button:focus-visible { outline: 3px solid var(--violet); outline-offset: 3px; }
    .report-nav .nav-quality { margin-left: auto; background: #f8e5e9; color: var(--red); }
    .report-nav .nav-quality[data-status="pass"] { background: var(--mint); color: var(--ok); }
    .report-nav .nav-quality[data-status="unrecorded"] { background: #fcf2df; color: var(--amber); }
    .hero { position: relative; display: grid; grid-template-columns: 1.2fr .8fr; align-items: center; gap: 28px; min-height: 360px; padding: 44px 50px; background: var(--panel); border: 1px solid var(--line); border-radius: 30px; overflow: hidden; }
    .hero::before { content: ""; position: absolute; width: 330px; height: 330px; right: -100px; top: -110px; border-radius: 50%; background: #eef3e8; }
    .hero > * { position: relative; }
    .eyebrow, .kicker { color: var(--violet); font-size: 11px; font-weight: 750; letter-spacing: .13em; text-transform: uppercase; }
    h1 { margin: 12px 0 16px; font: 800 clamp(48px, 6.7vw, 82px)/1.03 var(--display); letter-spacing: -.055em; }
    h1 span { display: block; margin-top: 14px; color: var(--violet); font-size: clamp(17px, 2.1vw, 23px); font-weight: 650; letter-spacing: -.025em; }
    .lede { max-width: 570px; margin: 0; color: var(--muted); font-size: 14px; line-height: 1.8; }
    .status-line { display: inline-flex; align-items: center; gap: 9px; flex-wrap: wrap; margin-top: 24px; padding: 10px 14px; border: 1px solid #bddac9; border-radius: 12px; background: var(--mint); color: var(--ok); font: 700 11px/1.6 var(--mono); }
    .status-line::before { content: "✓"; font: 800 16px/1 var(--display); }
    .mismatch .status-line { border-color: #edb9c3; background: var(--rose); color: var(--red); }
    .mismatch .status-line::before { content: "!"; }
    .incomplete .status-line { border-color: #e5d0a4; background: #fbefd6; color: var(--amber); }
    .incomplete .status-line::before { content: "?"; }
    .core-wrap { position: relative; display: grid; justify-items: center; gap: 5px; padding: 8px; }
    .mascot { width: min(270px, 100%); height: auto; animation: float 6s ease-in-out infinite; }
    @keyframes float { 50% { transform: translateY(-5px) rotate(1deg); } }
    .core-label { display: flex; align-items: center; gap: 13px; padding: 12px 20px; border: 1px solid #d8c8e8; border-radius: 18px; background: #f1eaf8; color: var(--violet); }
    .core-label strong { font: 800 34px/1 var(--display); letter-spacing: -.04em; }
    .core-label span { max-width: 90px; font: 650 9px/1.55 var(--mono); }
    .core-note { margin: 8px 0 0; color: var(--muted); font-size: 10px; }
    .metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 18px; }
    .metric { padding: 20px 24px; border: 1px solid var(--line); border-radius: 20px; background: var(--panel); }
    .metric:nth-child(2) { background: #f0eaf7; }
    .metric:nth-child(3) { background: #eaf4ee; }
    .metric:nth-child(4) { background: #fff0e2; }
    .metric strong { display: block; font: 800 clamp(27px, 3.5vw, 38px)/1.2 var(--display); letter-spacing: -.03em; }
    .metric span { display: block; margin-top: 7px; color: var(--muted); font-size: 11px; }
    .metrics[data-status="mismatch"] .metric:last-child { border-color: #edb9c3; background: var(--rose); }
    .load-spectrum-section { margin-top: 28px; border: 1px solid var(--line); border-radius: 26px; background: var(--panel); overflow: hidden; }
    .load-spectrum-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(260px, .46fr); }
    .density-ledger { padding: 30px; }
    h2 { margin: 8px 0 0; font: 750 clamp(23px, 3.2vw, 34px)/1.25 var(--display); letter-spacing: -.035em; }
    .density-copy { max-width: 630px; margin: 14px 0 18px; color: var(--muted); font-size: 12px; line-height: 1.8; }
    .density-evidence { display: inline-block; margin-bottom: 18px; padding: 6px 10px; border: 1px solid #e5d0a4; border-radius: 8px; color: var(--amber); background: #fcf2df; font: 650 9px/1.4 var(--mono); }
    .load-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .load-cell { padding: 16px; border: 1px solid #ded6e8; border-radius: 15px; background: #f3edf8; }
    .load-cell:nth-child(2), .load-cell:nth-child(6) { background: #edf4ee; border-color: #d1e2d5; }
    .load-cell:nth-child(4) { background: #fcf0e4; border-color: #ecdbc7; }
    .load-cell:nth-child(5) { background: #eef0f8; }
    .load-cell.primary { grid-column: 1 / -1; background: #edf4ee; border-color: #d1e2d5; }
    .load-cell strong { display: block; margin-top: 8px; font: 800 clamp(25px, 3vw, 35px)/1.2 var(--display); letter-spacing: -.035em; }
    .load-cell.primary strong { color: var(--ok); font-size: 44px; }
    .load-cell span { color: #5f4a79; font: 650 9px/1.6 var(--mono); }
    .load-cell small { display: block; margin-top: 7px; color: var(--muted); font-size: 10px; line-height: 1.6; }
    .load-cell.divergence[data-status="mismatch"] { background: var(--rose); border-color: #edb9c3; }
    .load-cell.divergence[data-status="mismatch"] strong { color: var(--red); }
    .density-note { margin: 18px 0 0; padding-left: 12px; border-left: 3px solid #dac9a6; color: var(--muted); font-size: 10px; line-height: 1.75; }
    .load-chart-panel { display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 30px 24px; background: #f0eaf6; border-left: 1px solid var(--line); }
    .load-chart-label { color: #5f4a79; font-size: 11px; font-weight: 650; text-align: center; }
    .load-profile { padding: 5px 11px; border: 1px solid #d7c5e8; border-radius: 20px; background: #fffdf9; color: var(--violet); font: 10px/1.5 var(--mono); }
    .load-chart { --load-level: 0%; width: min(300px, 100%); margin: 15px auto 0; }
    .load-chart-frame { --plot-height: 300px; height: var(--plot-height); display: grid; grid-template-columns: 44px minmax(0, 1fr); }
    .load-y-axis { position: relative; border-right: 1px solid #a590bc; }
    .load-axis-label { position: absolute; right: 9px; bottom: var(--level); transform: translateY(50%); color: #695579; font: 9px/1 var(--mono); }
    .load-plot { position: relative; border-bottom: 1px solid #a590bc; overflow: hidden; background: #faf6fc; border-radius: 14px 14px 0 0; }
    .load-gridline { position: absolute; right: 0; bottom: var(--level); left: 0; border-top: 1px dashed #d9cee3; }
    .load-bar { position: absolute; bottom: 0; left: 23%; width: 42%; height: var(--load-level); border-radius: 10px 10px 0 0; background: linear-gradient(to top, #a7d1cb 0%, #bdddbb 38%, #efdba5 70%, #e7b590 100%); background-position: bottom; background-size: 100% var(--plot-height); }
    .load-marker { position: absolute; right: 0; bottom: var(--load-level); left: 0; border-top: 2px solid #70538f; }
    .load-marker span { position: absolute; top: 7px; right: 4px; padding: 3px 6px; border-radius: 5px; background: #eee4f6; color: #5f4a79; font: 9px/1.5 var(--mono); }
    .load-x-label { margin-top: 12px; color: var(--muted); font: 9px/1.5 var(--mono); text-align: center; }
    .load-readout { text-align: center; }
    .load-readout strong { display: block; color: var(--violet); font: 800 35px/1.3 var(--display); }
    .load-readout span { display: block; color: var(--muted); font: 9px/1.5 var(--mono); }
    .load-baseline { color: #695579; font-size: 10px; line-height: 1.7; text-align: center; }
    .load-spectrum-key { width: min(190px, 100%); height: 7px; margin-top: auto; border-radius: 5px; background: linear-gradient(90deg, #a7d1cb, #bdddbb, #efdba5, #e7b590); }
    section { margin-top: 32px; }
    .section-head { display: flex; align-items: end; justify-content: space-between; gap: 20px; margin: 0 4px 16px; }
    .section-code { color: var(--muted); font: 9px/1.7 var(--mono); text-align: right; overflow-wrap: anywhere; }
    .split { display: grid; grid-template-columns: 1.15fr .85fr; gap: 14px; }
    .panel { padding: 26px; border: 1px solid var(--line); border-radius: 22px; background: var(--panel); min-width: 0; }
    .panel-label { color: var(--violet); font: 650 10px/1.5 var(--mono); }
    .routes { display: grid; grid-template-columns: minmax(0, 1fr) 42px minmax(0, 1fr); align-items: center; gap: 10px; }
    .routes.multi { grid-template-columns: 1fr; gap: 5px; }
    .routes.multi .route-node { padding: 12px 16px; }
    .routes.multi .route-beam::after { width: 26px; height: 26px; font-size: 20px; }
    .route-node { padding: 20px 16px; border: 1px solid #d1e2d5; border-radius: 16px; background: #edf4ee; }
    .route-node:last-child { background: #f3edf8; border-color: #ded6e8; }
    .route-node b { display: block; margin-bottom: 7px; font-size: 18px; }
    .route-node small { color: var(--muted); font: 9px/1.7 var(--mono); overflow-wrap: anywhere; }
    .route-beam { display: grid; place-items: center; }
    .route-beam::after { content: "≡"; display: grid; place-items: center; width: 35px; height: 35px; border: 1px dashed #b8a3cc; border-radius: 50%; color: var(--violet); font-size: 24px; }
    .matrix { display: grid; gap: 10px; margin-top: 18px; }
    .matrix-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: 14px; padding-bottom: 10px; border-bottom: 1px dashed #e6dfec; font-size: 11px; }
    .matrix-row span { color: var(--muted); overflow-wrap: anywhere; }
    .matrix-row b { color: var(--text); font-family: var(--mono); overflow-wrap: anywhere; }
    .matrix-row[data-status="pass"] b { color: var(--ok); }
    .matrix-row[data-status="fail"] b, .matrix-row[data-status="mismatch"] b { color: var(--red); }
    .case-filters { display: grid; grid-template-columns: 1.7fr .8fr 1fr 1fr auto; gap: 10px; align-items: end; margin-bottom: 12px; padding: 18px; border: 1px solid var(--line); border-radius: 18px; background: var(--panel); }
    .filter-field { display: grid; gap: 6px; min-width: 0; }
    .filter-field label { color: var(--muted); font-size: 10px; font-weight: 650; }
    input, select, button { min-height: 40px; width: 100%; border: 1px solid #d7c9e3; border-radius: 10px; background: #fff; color: var(--text); font: 12px/1.5 var(--display); padding: 8px 10px; }
    input::placeholder { color: #77717e; }
    select { padding-right: 20px; }
    button { width: auto; cursor: pointer; background: #f1eaf8; color: #5f4a79; font-weight: 650; }
    button:hover { background: #e9def3; }
    .catalog-note { margin: 0 4px 15px; color: var(--muted); font-size: 11px; }
    .case-count { color: var(--violet); font: 650 12px/1.5 var(--mono); }
    .empty-state { padding: 30px; border: 1px dashed #bda7d0; border-radius: 20px; background: #f3edf8; color: #5f4a79; text-align: center; }
    .case-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
    .case-card { padding: 24px; border: 1px solid var(--line); border-radius: 22px; background: var(--panel); min-width: 0; }
    .case-card:nth-child(4n+2), .case-card:nth-child(4n+3) { background: #f7f2fb; }
    .case-index { display: inline-block; padding: 4px 9px; border-radius: 20px; background: #eae0f4; color: var(--violet); font: 650 9px/1.5 var(--mono); }
    .case-card h3 { margin: 14px 0 8px; font: 750 20px/1.25 var(--display); letter-spacing: -.02em; overflow-wrap: anywhere; }
    .case-card p { margin: 0; color: var(--muted); font-size: 12px; line-height: 1.7; overflow-wrap: anywhere; }
    .case-card .case-guide { margin-top:12px; font-size:11px; }
    .case-guide a { color:var(--violet); }
    .case-card .case-id { margin-top: 6px; font: 10px/1.6 var(--mono); }
    .case-card .signature { white-space: pre-wrap; font-size: 11px; }
    .case-card details { margin-top: 12px; padding: 12px; }
    .case-card details p { margin-top: 10px; }
    .case-card pre, .native-comparison pre { overflow-wrap: anywhere; white-space: pre-wrap; font: 11px/1.7 var(--mono); padding: 12px; background: #f3eef7; border-radius: 10px; }
    .run-reading { padding: 26px; border: 1px solid var(--line); border-radius: 24px; background: var(--panel); }
    .run-reading > p { margin-bottom: 0; color: var(--muted); font-size: 12px; }
    .run-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-top: 20px; }
    .run-step { padding: 17px; border-radius: 15px; background: #f4eef9; min-width: 0; }
    .run-step h3 { margin: 8px 0; font-size: 16px; }
    .run-step p { margin: 0; font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }
    .run-step[data-state="pass"] { background: var(--mint); }
    .run-step[data-state="fail"] { background: var(--rose); }
    .run-step[data-state="unknown"] { background: #fcf2df; }
    .reading-next { margin-top: 18px; padding: 14px 17px; border-left: 3px solid #b6a0cb; background: #faf6fc; font-size: 12px; }
    .reading-next a { color: var(--violet); font-weight: 700; }
    .reading-legend { margin: 12px 0 0; padding-left: 18px; color: var(--muted); font-size: 12px; }
    .reading-legend li { margin-top: 6px; }
    .workload-details { margin: 0; padding: 0; border: 0; border-radius: 0; background: none; }
    .workload-details > summary { padding: 20px 26px; font-size: 14px; }
    .native-comparison { padding: 26px; border: 1px solid var(--line); border-radius: 22px; background: var(--panel); }
    .native-comparison > p { font-size: 12px; color: var(--muted); }
    .native-comparison .finding-table { overflow-x: auto; margin-top: 14px; }
    .native-comparison table { width: 100%; border-collapse: collapse; font-size: 11px; }
    .native-comparison th, .native-comparison td { padding: 10px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--line); }
    .native-comparison tr.changed { background: #fff1f3; }
    .native-comparison .native-prototype { font-size: 12px; }
    .signature { margin-top: 16px; padding: 10px 12px; border: 1px solid #d1e2d5; border-radius: 10px; background: #edf4ee; color: #355b49; font: 10px/1.7 var(--mono); overflow-wrap: anywhere; }
    .case-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
    .case-meta span { padding: 4px 7px; border: 1px solid #e1d9e8; border-radius: 7px; background: #fffdf9; color: #625570; font: 8px/1.5 var(--mono); }
    .evidence { display: grid; grid-template-columns: .8fr 1.2fr; gap: 14px; }
    .evidence-state { display: flex; flex-direction: column; justify-content: space-between; gap: 18px; background: #fcf2df; border-color: #e8d8b6; }
    .evidence-state strong { display: block; margin: 13px 0 10px; font: 750 24px/1.25 var(--display); color: var(--amber); }
    .evidence-state p { margin: 0; color: #745d39; font-size: 12px; line-height: 1.75; }
    .stamp { align-self: flex-start; padding: 6px 9px; border: 1px dashed #bda071; border-radius: 8px; color: #745d39; font: 9px/1.5 var(--mono); }
    .hashes { display: grid; gap: 16px; }
    .hash { padding-bottom: 14px; border-bottom: 1px dashed var(--line); }
    .hash:last-child { border: 0; padding-bottom: 0; }
    .hash span { display: block; margin-bottom: 6px; color: var(--violet); font: 650 9px/1.5 var(--mono); }
    .hash code { display: block; color: var(--muted); font: 10px/1.7 var(--mono); overflow-wrap: anywhere; }
    footer { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 15px 26px; margin-top: 34px; padding: 20px 4px 0; border-top: 1px dashed #d6cbdc; color: var(--muted); font: 9px/1.7 var(--mono); }
    footer span:nth-child(2) { max-width: 420px; }
    .oracle-report { margin-top: 22px; border-color: #e8d8b6; background: #fffaf0; }
    .oracle-report[data-status="fail"] { border-color: #edb9c3; background: #fff5f6; }
    .oracle-report[data-status="fail"] > .kicker, .oracle-report[data-status="fail"] > h2 { color: var(--red); }
    .oracle-report p { font-size: 12px; line-height: 1.85; overflow-wrap: anywhere; }
    .oracle-report h3 { font-size: 17px; line-height: 1.6; }
    .oracle-report .matrix { max-width: 780px; }
    details { margin-top: 16px; padding: 14px 16px; border: 1px solid #e6d4dc; border-radius: 12px; background: var(--panel); }
    summary { cursor: pointer; font-size: 12px; font-weight: 700; overflow-wrap: anywhere; }
    summary:focus-visible { outline: 3px solid #70538f; outline-offset: 5px; border-radius: 3px; }
    .oracle-report pre { padding: 12px; border-radius: 9px; background: #f4eef5; white-space: pre-wrap; overflow-wrap: anywhere; font: 11px/1.7 var(--mono); }
    .oracle-report small, code { font-family: var(--mono); overflow-wrap: anywhere; }
    @media (max-width: 820px) {
      .hero { padding: 30px; gap: 18px; }
      .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .load-spectrum-layout, .split, .evidence { grid-template-columns: 1fr; }
      .run-steps { grid-template-columns: 1fr; }
      .load-chart-panel { border-top: 1px solid var(--line); border-left: 0; }
      .load-chart { width: min(280px, 100%); }
      .case-filters { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 580px) {
      .shell { width: min(1160px, calc(100% - 24px)); padding-top: 18px; }
      .chrome { align-items: flex-start; flex-direction: column; gap: 9px; }
      .chrome-left { flex-wrap: wrap; }
      .hero { grid-template-columns: 1fr; padding: 28px 22px; border-radius: 22px; gap: 16px; }
      .core-wrap { padding-top: 0; }
      .mascot { width: 190px; }
      .metric { padding: 17px; }
      .density-ledger, .panel, .case-card { padding: 22px; }
      .case-grid { grid-template-columns: 1fr; }
      .report-nav { position: static; padding: 7px; gap: 2px; }
      .report-nav a { padding: 6px 9px; }
      .report-nav .nav-quality { margin-left: 0; }
      .case-filters { grid-template-columns: 1fr; }
      .case-filters button { justify-self: start; }
      .load-chart-frame { --plot-height: 250px; }
      .section-head { align-items: flex-start; flex-direction: column; gap: 10px; }
      .section-code { text-align: left; }
      .routes { grid-template-columns: 1fr; justify-items: stretch; }
      .route-beam { height: 34px; }
      .matrix-row { gap: 9px; }
      .matrix-row b { max-width: 120px; }
      footer { flex-direction: column; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { animation: none !important; scroll-behavior: auto !important; }
    }
    @media print {
      body { background: white; }
      .shell { width: 100%; padding: 0; }
      .hero, .panel, .case-card, .metric, .load-cell { break-inside: avoid; box-shadow: none; }
      .mascot { animation: none; }
      .report-nav { position: static; }
      .case-filters { display: none; }
      .load-spectrum-layout { grid-template-columns: 1fr 260px; }
      details { break-inside: avoid; }
    }
"""





_CATALOG_SCRIPT = """
(() => {
  const form = document.getElementById("case-filters");
  const search = document.getElementById("case-search");
  const type = document.getElementById("case-type");
  const mode = document.getElementById("case-mode");
  const isa = document.getElementById("case-isa");
  const count = document.getElementById("case-count");
  const empty = document.getElementById("case-empty");
  const reset = document.getElementById("case-reset");
  const cards = Array.from(document.querySelectorAll(".case-card"));
  const normalize = text => text.normalize("NFKC").toLowerCase();
  const searchable = cards.map(card => normalize(card.dataset.search));
  const update = () => {
    const terms = normalize(search.value).trim().split(/\\s+/).filter(Boolean);
    let visible = 0;
    cards.forEach((card, index) => {
      const matches = terms.every(term => searchable[index].includes(term)) &&
        (!type.value || card.dataset.element === type.value) &&
        (!mode.value || card.dataset.mode === mode.value) &&
        (!isa || !isa.value || searchable[index].includes(normalize(`guide-isa=${isa.value};`)));
      card.hidden = !matches;
      if (matches) visible += 1;
    });
    count.textContent = `${visible} / ${cards.length} cases`;
    empty.hidden = visible !== 0;
  };
  form.addEventListener("submit", event => event.preventDefault());
  search.addEventListener("input", update);
  type.addEventListener("change", update);
  mode.addEventListener("change", update);
  if (isa) isa.addEventListener("change", update);
  reset.addEventListener("click", () => {
    search.value = "";
    type.value = "";
    mode.value = "";
    if (isa) isa.value = "";
    update();
    search.focus();
  });
  update();
})();
"""


def _text(value: object) -> str:
    return escape(str(value), quote=True)


def _shape(value: object) -> str:
    if not isinstance(value, dict):
        return "unknown"
    kind = str(value.get("type", "unknown"))
    element = str(value.get("element", ""))
    if kind == "vector":
        return f"{element} × {value.get('lanes', '?')}"
    if element:
        return f"{kind} / {element}"
    return kind


def _signature(case: CaseDefinition) -> str:
    signature = case.signature
    arguments = signature["arguments"]
    assert isinstance(arguments, list)
    argument_shapes = []
    for argument in arguments:
        assert isinstance(argument, dict)
        argument_shapes.append(f"{argument['name']}: {_shape(argument)}")
    return f"{' · '.join(argument_shapes)} → {_shape(signature['return'])}"


def _case_element(case: CaseDefinition) -> str:
    result = case.signature["return"]
    assert isinstance(result, dict)
    return str(result.get("element", result.get("type", "unknown")))


def _filter_options(values: Iterable[str]) -> str:
    return "".join(
        f'<option value="{_text(value)}">{_text(value)}</option>'
        for value in sorted(set(values))
    )


def _case_cards(
    cases: tuple[CaseDefinition, ...], vectors_each: int,
    target_roles: tuple[str, ...] | None = None,
    *, case_input_counts: Mapping[str, int] | None = None,
) -> str:
    cards: list[str] = []
    for index, case in enumerate(cases, start=1):
        count = vectors_each if case_input_counts is None else case_input_counts[case.id]
        description = case.data["description"]
        comparison = case.comparison["mode"]
        tokens = []
        for role in ("intel", *target_roles):
            binding = case.data.get(role)
            if isinstance(binding, dict):
                tokens.extend(binding["required_isa"])
        isa = " / ".join(str(item).upper() for item in dict.fromkeys(tokens))
        searchable = f"{case.id} {description} {_signature(case)} {comparison} {isa}"
        intrinsic = intrinsic_for_case(case.id)
        guide = ""
        title = _text(case.id)
        contract_details = ""
        signature = _text(_signature(case))
        if intrinsic is not None:
            searchable += f" {intrinsic['name']} {intrinsic['isa']} {intrinsic['prototype']} {' '.join(intrinsic['instructions'])} guide-isa={intrinsic['isa']};"
            # Presentation helpers also accept partial CaseDefinition previews;
            # a catalog lookup does not supply missing executable bindings.
            intel_binding = case.data.get("intel", {})
            if isinstance(intel_binding, dict) and isinstance(intel_binding.get("symbol"), str):
                title = f'<code>{_text(intrinsic["name"])}</code>'
            description = intrinsic["summary_ja"]
            signature = _text(intrinsic["prototype"])
            guide = f'<p class="case-guide">Intel Intrinsics Guide: {_intrinsic_markup(intrinsic, compact=True)}</p>'
            note = intrinsic.get("binding_note")
            if isinstance(note, str) and note:
                guide += f'<p class="case-guide">{_text(note)}</p>'
            bindings = "".join(
                _matrix_row(TARGETS[role].label,
                            str(case.data[role].get("symbol", "未記録")) + " // " + ", ".join(str(value) for value in case.required_isa(role)))
                for role in ("intel", *target_roles) if role in case.target_roles
            )
            environment = case.data.get("environment", {})
            environment = environment if isinstance(environment, dict) else {}
            rounding = ", ".join(str(mode) for mode in environment.get("fp_rounding_modes", [])) or "未記録"
            flags = ("採取する" if environment.get("observe_fp_exceptions") is True else
                     "比較契約に含めない" if environment.get("observe_fp_exceptions") is False else "未記録")
            extra = "".join(
                f'<p>{label}</p><pre>{_text(dumps(case.data[key]))}</pre>'
                for key, label in (("immediates", "Immediate の許可値"), ("memory_contract", "Memory contract"))
                if key in case.data
            )
            contract_details = f'''<details class="case-contract"><summary>EquiLane の契約・各アーキテクチャの binding</summary>
              <p>Case ID: <code>{_text(case.id)}</code></p><p>論理シグネチャ：{_text(_signature(case))}</p>
              <p>このケースの呼び出し：<code>{_text(intrinsic['case_call'])}</code>。</p>
              <p>Guide ISA とフレームワークの required_isa は区別します。</p>
              <div class="matrix">{bindings}</div><p>丸め：<code>{_text(rounding)}</code>。FP exceptions：{flags}。</p>{extra}</details>'''
        cards.append(
            f"""
            <article class="case-card" data-search="{_text(searchable)}" data-mode="{_text(comparison)}" data-element="{_text(_case_element(case))}">
              <div class="case-index">CASE // {index:02d}</div>
              <h3>{title}</h3>
              <p>{_text(description)}</p>
              <pre class="signature">{signature}</pre>
              <div class="case-meta">
                <span>{_text(str(comparison).upper())}</span>
                <span>{count} {"VECTOR" if count == 1 else "VECTORS"}</span>
                <span>{_text(isa)}</span>
              </div>
              {guide}
              {contract_details}
            </article>"""
        )
    return "".join(cards)


def _matrix_row(label: object, value: object, status: object = "") -> str:
    return (
        f'<div class="matrix-row" data-status="{_text(status)}">'
        f'<span>{_text(label)}</span><b>{_text(value)}</b></div>'
    )


def _finding_status(value: object) -> str:
    if isinstance(value, int):
        return "fail" if value else "pass"
    return "unrecorded"


def _run_reading(summary: Mapping[str, JSONValue], *, native_evidence: bool, case_count: int,
                 target_roles: tuple[str, ...], inputs: int, quality_failed: bool = False) -> str:
    """Explain the EquiLane result contract without inventing execution evidence."""
    target_names = "・".join(TARGETS[role].label for role in target_roles)
    if native_evidence:
        scope = f"Intel Intrinsics を {target_names} に移植した C 実装が、Intel を基準とするケース契約を満たすか検証しています。"
        boundary = "Docker / QEMU を使った場合はその実行環境の観測です。物理CPU間での検証と区別して読みます。"
    else:
        scope = "共通の Python モデルを使う development fixture の比較です。各CPUの C 実装を実行した結果ではありません。"
        boundary = "fixture の一致は、入力生成・比較・集計の動作確認です。CPUごとの実装やモデル自体の正しさは、この一致だけでは確認できません。"
    execution = summary.get("execution_counts")
    execution_state, execution_title = "unknown", "実行の内訳は未集計"
    execution_copy = "集計に実行ステータスの内訳がありません。比較不能の件数と元の result record を確認してください。"
    if isinstance(execution, dict):
        values = [execution.get(key) for key in ("execution_errors", "unsupported", "invalid_inputs")]
        if all(type(value) is int and value >= 0 for value in values):
            errors, unsupported, invalid = values
            execution_state = "fail" if errors or invalid else "unknown" if unsupported else "pass"
            execution_title = "実行エラーなし" if not errors and not invalid else "実行ステータスを確認"
            execution_copy = f"実行エラー {errors:,}件 ／ unsupported {unsupported:,}件 ／ invalid input {invalid:,}件。結果の一致・不一致とは分けて集計しています。"
    outcome = str(summary.get("outcome", "unknown"))
    matched, different, unavailable = (int(summary.get(key, 0)) for key in
                                      ("matched_inputs", "mismatched_inputs", "not_comparable_inputs"))
    if not int(summary.get("record_count", 0)):
        comparison_title, comparison_state = "比較対象の入力なし", "unknown"
        next_step = "入力を生成して実行し、結果が揃ってから比較します。空の実行を、検証済みの一致として扱いません。"
    elif outcome == "pass":
        comparison_title, comparison_state = ("今回の入力では移植契約に適合" if native_evidence else "今回の入力ではすべて一致"), "pass"
        next_step = "必要な境界値・immediate・丸めモードをケース契約に含めて入力を増やし、同じ経路で再比較できます。一致率100%は今回観測した範囲の結果です。"
    elif outcome == "mismatch":
        comparison_title, comparison_state = ("ポートの適合性：未適合あり" if native_evidence else "モデル比較：不一致あり"), "fail"
        next_step = "未適合の intrinsic と入力を選び、Intel の要求に対して移植実装の戻り値・丸め・FP flags・メモリ効果のどこが合っていないか確認します。保存した failure bundle から同じ入力を replay できます。" if native_evidence else "不一致の intrinsic と入力を選び、保存した期待値・モデル出力・比較契約を確認します。"
        if native_evidence and summary.get("failure_bundles_saved") == 0 and summary.get("differences"):
            next_step = "未適合の intrinsic と入力を選び、全差分の JSONL に保存された Intel の期待値と移植実装の実測値を確認します。この実行では standalone replay bundle の保存件数は0です。"
    else:
        comparison_title, comparison_state = "比較を完了できない入力あり", "unknown"
        next_step = "まず unsupported・invalid input・signal・runtime error などの実行ステータスを確認し、比較できる結果を揃えます。"
    if native_evidence:
        next_step += " NaN の payload、signed zero、変換時の丸めもケース契約に従って判定します。要求を満たさない結果は移植の未適合として確認します。Intel 側や入力の前提も保存データで切り分けます。"
    if quality_failed:
        next_step = "独立したモデル検証または品質ゲートに失敗があります。比較結果とは別に、下の『独立したモデル検証と失敗箇所』で失敗分類を確認してください。 " + next_step
    return f'''<section class="run-reading" id="read-first" aria-labelledby="reading-title">
      <div class="kicker">Intel Intrinsics port conformance</div><h2 id="reading-title">移植の適合性を、この実行でどこまで確認したか</h2>
      <div class="run-steps">
        <div class="run-step" data-state="{'pass' if native_evidence else 'unknown'}"><span class="panel-label">01 / Intrinsic → case contract</span>
          <h3>{case_count:,} ケース / 合計 {inputs:,} 入力</h3><p>{_text(scope)}</p></div>
        <div class="run-step" data-state="{execution_state}"><span class="panel-label">02 / Execute</span>
          <h3>{execution_title}</h3><p>{_text(execution_copy)}</p></div>
        <div class="run-step" data-state="{comparison_state}"><span class="panel-label">03 / Conform to the Intel contract</span>
          <h3>{comparison_title}</h3><p>一致 {matched:,}件 ／ 不一致 {different:,}件 ／ 比較不能 {unavailable:,}件。
          不一致には出力値の差と実行ステータスの差が含まれます。</p></div>
      </div>
      <p>{_text(boundary)}</p>
      <div class="reading-next"><strong>次に確認すること</strong><br>{_text(next_step)}<br>
        <a href="#cases">intrinsic・ISA からケースを探す</a> ／ <a href="#native-results">保存した比較詳細を見る</a></div>
      <details><summary>一致・不一致・比較不能の区別</summary><ul class="reading-legend">
        <li><strong>一致：</strong>その入力に対する両実装の結果が、ケースの比較規則を満たしました。未実行の入力や別のFP modeの保証には広げません。</li>
        <li><strong>不一致：</strong>戻り値、許可されたメモリ効果、FP exceptions、または実行ステータスがケース契約を満たしていません。CPU固有の挙動も、移植契約への適合が必要です。</li>
        <li><strong>比較不能：</strong>両経路が unsupported などの同じ非正常ステータスで、値の比較を実施できませんでした。</li>
      </ul></details></section>'''


def _fp_exception_summary(summary: Mapping[str, JSONValue]) -> str:
    """Present aggregate counts even when the saved detail list was limited."""
    flags = summary.get("fp_exceptions")
    if not isinstance(flags, dict):
        return ""
    missing, extra = flags.get("missing"), flags.get("extra")
    if not isinstance(missing, dict) or not isinstance(extra, dict):
        return ""
    counts = [flags.get(key) for key in ("compared_inputs", "mismatched_inputs", "flags_only_inputs")]
    if not all(type(n) is int and n >= 0 for n in counts):
        return ""
    compared, different, only = counts
    rows = []
    for flag in FP_EXCEPTION_ORDER:
        left, right = missing.get(flag), extra.get(flag)
        if not all(type(n) is int and n >= 0 for n in (left, right)):
            return ""
        style = ' class="changed"' if left or right else ""
        rows.append(f'<tr{style}><th scope="row"><code>{flag}</code></th><td>{left:,}</td><td>{right:,}</td></tr>')
    return f"""<section class="native-comparison" id="fp-exceptions">
      <h2>浮動小数点例外の比較</h2>
      <p>比較した入力 <b>{compared:,}</b> ／ 例外が異なる入力 <b>{different:,}</b> ／ 例外のみ異なる入力 <b>{only:,}</b></p>
      <div class="finding-table"><table><thead><tr>
        <th>例外の種類</th><th>移植先で不足</th><th>移植先で追加</th>
      </tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>"""


def _native_result_details(summary: Mapping[str, JSONValue], *, native_evidence: bool) -> str:
    rows = summary.get("native_findings")
    rows = rows if native_evidence and isinstance(rows, list) else []
    cards = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            continue
        role = str(row.get("target_role", ""))
        if role not in TARGETS or role == "intel":
            continue
        record = row.get("input")
        record = record if isinstance(record, dict) else {}
        intel, target = row.get("intel"), row.get("target")
        intel = intel if isinstance(intel, dict) else {}
        target = target if isinstance(target, dict) else {}
        expected, observed = intel.get("observed", {}), target.get("observed", {})
        intrinsic = intrinsic_for_case(row.get("case_id", record.get("case_id")))
        name = intrinsic["name"] if intrinsic else str(row.get("case_id", record.get("case_id", "未記録")))
        prototype = f'<pre class="native-prototype">{_text(intrinsic["prototype"])}</pre>' if intrinsic else ""
        environment = record.get("environment")
        environment = environment if isinstance(environment, dict) else {}
        lanes = lane_diff({"expected": expected, "actual": observed})
        lane_rows = "".join(f'<tr class="{"changed" if lane["expected"] != lane["actual"] else ""}">'
            f'<th scope="row"><code>{_text(lane["path"])}</code></th><td><code>{_text(lane["expected"])}</code><br>{_text(lane["expected_class"])}</td>'
            f'<td><code>{_text(lane["actual"])}</code><br>{_text(lane["actual_class"])}</td>'
            f'<td><code>{_text(lane.get("xor", "算出不可"))}</code></td></tr>' for lane in lanes)
        table = ('<div class="finding-table"><table><thead><tr><th>Lane / memory / flag</th><th>Intel baseline</th>'
                 f'<th>{_text(TARGETS[role].label)}</th><th>XOR</th></tr></thead><tbody>{lane_rows}</tbody></table></div>') if lanes else ""
        saved = {"input": record, "intel": intel, "target": target, "first_difference": row.get("first_difference")}
        cards.append(f'''<details class="native-finding"><summary>{_text(name)} → {_text(TARGETS[role].label)} ／ {_text(row.get('input_id', record.get('input_id', '未記録')))}</summary>
          {prototype}{_intrinsic_markup(intrinsic, compact=True)}
          <p>丸め：<code>{_text(environment.get('rounding', '未記録'))}</code> ／ FP mode：<code>{_text(environment.get('fp_mode', '未記録'))}</code>。
          実行ステータス：Intel <code>{_text(intel.get('status', '未記録'))}</code> ／ {_text(TARGETS[role].label)} <code>{_text(target.get('status', '未記録'))}</code>。</p>
          {table}<details><summary>入力・Intel / 対象の結果・メモリ効果をJSONで確認</summary><pre>{_text(dumps(saved))}</pre></details></details>''')
    if cards:
        note = f"保存した比較詳細 {len(cards):,}件。Intel baseline と対象の実測値をそのまま表示します。"
        total = summary.get("native_findings_total", len(cards))
        if isinstance(total, int) and total > len(cards):
            note = f"観測値に差がある全 {total:,}件のうち先頭 {len(cards):,}件を表示します。契約による許容差を含み、未適合の総数は集計欄に表示します。"
    elif native_evidence:
        note = "このHTMLに入力ごとの比較詳細は添付されていません。不一致がある場合は comparison の failure bundle に保存した入力と各結果を確認してください。"
        if summary.get("differences"):
            note = "このHTMLでは入力ごとの比較詳細を省略しています。入力と実測値は下の全差分 JSONL で確認できます。"
    else:
        note = "この実行は development fixture です。CPU別C実装の実測値は記録されていません。独立したモデル検証の詳細は別の欄に表示します。"
    archive = summary.get("differences")
    download = ""
    if native_evidence and isinstance(archive, dict) and archive.get("file") == "differences.jsonl":
        download = f'<p><a href="differences.jsonl" download>全 {_text(archive.get("record_count", 0))}件の未適合・比較不能な入力と実測値をダウンロード（JSONL）</a>。HTMLの表示件数や replay bundle の保存上限によって、判定数を減らすことはありません。</p>'
    return f'''<section class="native-comparison" id="native-results"><div class="kicker">Recorded comparison details</div>
      <h2>{'Intel reference と移植実装の結果' if native_evidence else 'Development fixture の結果記録'}</h2><p>{_text(note)}</p>{download}{''.join(cards)}</section>'''


def _quality_section(quality: Mapping[str, JSONValue] | None, *, native_evidence: bool = False) -> str:
    if quality is None:
        if native_evidence:
            return '''<section class="panel oracle-report" id="model-oracle" data-status="unrecorded">
              <div class="kicker">Independent model check / not run</div><h2>独立したモデル検証：未実施</h2>
              <p>Intel baseline と各対象の C 実装を比較する工程とは別に、Python モデルを独立した期待値と照合する工程があります。
              この実行にはモデル検証の結果を添付していません。C 実装の比較結果とモデル検証の成否は分けて扱います。</p></section>'''
        return '''<section class="panel oracle-report" id="model-oracle" data-status="unrecorded">
          <div class="kicker">Independent model check / not run</div>
          <h2>独立したモデル検証：未実施</h2>
          <p>このレポートの一致率は両経路の比較結果です。同じ Python モデルを使う
          fixture 同士の一致だけでは、モデルの正しさは確認できません。
          <code>--quality --showcase-report</code> で独立した期待値との照合結果を表示できます。</p></section>'''
    gates = quality.get("gates", {})
    if not isinstance(gates, dict):
        gates = {}
    python = gates.get("python_coverage", {})
    if not isinstance(python, dict):
        python = {}
    classification = python.get("failure_classification", {})
    if not isinstance(classification, dict):
        classification = {}
    rows = python.get("model_output_mismatches", [])
    if not isinstance(rows, list):
        rows = []
    environment = python.get("execution_environment", {})
    scopes = python.get("model_findings_by_contract_scope", {})
    if not isinstance(scopes, dict):
        scopes = {}
    oracle_reference = python.get("model_oracle_reference") or {}
    oracle_references = python.get("model_oracle_references") or [oracle_reference]
    if not isinstance(oracle_references, list):
        oracle_references = [oracle_reference]
    coverage_label = (
        f'{python.get("coverage_percent", "未記録")}%'
        if python.get("coverage_collected") is True else
        "未計測（既定）" if python.get("coverage_collected") is False else "未記録"
    )
    reference_details = "".join(
        f'<details><summary>{_text(reference.get("oracle", "独立した期待値"))}</summary>'
        f'<pre>{_text(dumps(reference))}</pre></details>'
        for reference in oracle_references if isinstance(reference, dict) and reference
    )
    family_labels = {
        "nan_indefinite_sign": "NaN の符号",
        "nan_payload_priority": "NaN payload の選択",
        "rounding_arithmetic": "丸めモード未反映：算術",
        "rounding_sqrt": "丸めモード未反映：平方根",
        "rounding_float_to_integer": "丸めモード未反映：浮動小数点 → 整数",
        "rounding_narrowing": "丸めモード未反映：f64 → f32",
        "rounding_integer_to_float": "丸めモード未反映：整数 → 浮動小数点",
        "fp_boundary_float_to_integer": "浮動小数点 → 整数の境界",
        "fp_boundary_halfway_arithmetic": "算術の丸め中間値と隣接値",
        "fp_boundary_integer_to_float": "整数 → 浮動小数点の精度境界",
        "fp_boundary_nan_priority": "NaN payload と入力順序",
        "fp_boundary_narrowing": "f64 → f32 の丸め・桁落ち境界",
        "fp_boundary_signed_zero_infinity": "符号付きゼロ・無限大・無効演算",
        "fp_boundary_sqrt": "平方根の丸め境界",
        "fp_boundary_subnormal_arithmetic": "非正規数と通常数の境界",
    }
    family_counts = python.get("model_findings_by_family", {})
    if not isinstance(family_counts, dict):
        family_counts = {}
    family_rows = "".join(
        _matrix_row(family_labels.get(name, name), count, _finding_status(count))
        for name, count in sorted(family_counts.items())
    )
    findings = render_mismatch_details(python)
    other_findings = "".join(
        f'<details><summary>{_text(row.get("test_id", "未記録"))}</summary>'
        f'<p>{_text(row.get("exception", "未記録"))}</p><pre>{_text(row.get("message", "未記録"))}</pre></details>'
        for name in ("test_assertion_failures", "test_execution_errors")
        for row in (python.get(name) if isinstance(python.get(name), list) else [])
        if isinstance(row, dict)
    )
    counts = "".join(
        _matrix_row(label, classification.get(key, "未集計"),
                    _finding_status(classification.get(key)))
        for key, label in (
            ("portable_model_output_mismatches", "モデル出力と期待値の不一致（入力パターン数）"),
            ("other_assertion_failures", "その他のテスト assertion 失敗"),
            ("test_execution_errors", "テスト実行エラー"),
        )
    )
    explanation = '''<p><strong>今回の不一致の対象は Python portable model の出力です。</strong>
      contract 検証とモデル実行が成功した後、比較エンジン <code>equilane.compare</code> を
      通さず、出力を独立した期待値と直接照合して検出しました。
      比較・集計処理の誤判定として検出されたものではありません。</p>
      <p>各CPUの実機の不具合を示す結果ではありません。モデルはこのリポジトリに含まれる
      開発用実装です。この結果だけでフレームワーク全体にバグがないとは判断しません。</p>''' if rows else '''<p>モデル出力の不一致はこの実行では記録されていません。
      実施件数・その他の失敗・実行エラーも併せて確認してください。</p>'''
    gate_rows = "".join(
        _matrix_row(name, gate.get("status", "unknown"), gate.get("status", "unknown"))
        for name, gate in gates.items() if isinstance(gate, dict)
    )
    status = "pass" if quality.get("status") == "pass" else "fail"
    return f'''<section class="panel oracle-report" id="model-oracle" data-status="{status}">
      <div class="kicker">Independent model oracle / failure attribution</div>
      <h2>独立したモデル検証と失敗箇所</h2>
      {explanation}<div class="matrix">{counts}</div>
      <details class="oracle-context"><summary>検証範囲・期待値の出典・品質ゲート</summary>
        <h3>検証範囲と不一致の内訳</h3>
        <p>公式 nearest-even 契約での不一致：{_text(scopes.get("official_nearest_even", "未集計"))}件。
        丸めモードを追加した検証用契約での不一致：{_text(scopes.get("validated_rounding_extension", "未集計"))}件。
        即値の許可範囲を広げた検証用契約での不一致：{_text(scopes.get("validated_immediate_extension", "未集計"))}件。</p>
        <p>公式ケースの対応モードと即値の許可範囲は変更していません。拡張した契約も検証を通してから実行し、
        各不一致のJSONに保存しています。件数は失敗した入力パターン数で、根本原因の個数とは異なります。</p>
        <div class="matrix">{family_rows}</div>
        <p>モデル oracle テスト実施数：{_text(python.get("model_oracle_tests_run", "未集計"))} メソッド。
        独立した出力照合：{_text(python.get("model_oracle_checks_run", "未集計"))}件。
        入力IDを記録した重複のない入力：{_text(python.get("model_oracle_tracked_unique_inputs", "未集計"))}件。
        カバレッジ：{_text(coverage_label)}。
        実行環境：{_text(dumps(environment))}。</p>
        <h3>期待値の出典</h3>{reference_details}
        <p>固定ビット列、独立した整数演算、保存したSSE2実行結果を使用します。
        取得と再確認の手順は <code>tests/BUG_HUNT.md</code> に記載しています。
        この quality 実行では probe を再実行していません。実機間の native evidence ではありません。</p>
        <div class="matrix">{gate_rows}</div>
      </details>
      {findings}
      <details><summary>その他のテスト失敗・実行エラー</summary>{other_findings}</details>
      <p>機械可読の根拠：<code>quality/summary.json</code> の
      <code>gates.python_coverage</code>。入力ID、テストID、期待値、実測値、実行環境、
      検証に使ったソースの SHA-256 を保存しています。</p>
    </section>'''

def render_showcase_html(
    *,
    cases: Iterable[CaseDefinition],
    summary: Mapping[str, JSONValue],
    profile: str,
    seed: str,
    vector_sha256: str,
    case_definitions_sha256: str,
    isa_contract_sha256: str,
    generated_at: datetime,
    native_evidence: bool,
    quality: Mapping[str, JSONValue] | None = None,
    target_roles: tuple[str, ...] | None = None,
    language: str = "ja",
) -> str:
    """Render a portable report. All supplied text is escaped before insertion."""

    target_summaries = summary.get("targets")
    inferred = (
        tuple(target_summaries) if isinstance(target_summaries, dict) and target_summaries
        else (str(summary.get("target_role", "openpower")),)
    )
    if target_roles is None:
        target_roles = inferred
    if (not target_roles or len(set(target_roles)) != len(target_roles)
        or any(role not in TARGETS or role == "intel" for role in target_roles)):
        raise ValueError("showcase requires distinct comparison targets")
    if ((isinstance(target_summaries, dict) or "target_role" in summary)
        and set(target_roles) != set(inferred)):
        raise ValueError("showcase targets do not match comparison summary")
    if len(target_roles) > 1 and not isinstance(target_summaries, dict):
        raise ValueError("multiple showcase targets require per-target summaries")
    ordered_cases = tuple(cases)
    metrics = collect_verification_metrics(ordered_cases, summary)
    case_count = metrics.case_count
    record_count = metrics.trials
    matched = metrics.matched_inputs
    mismatched = metrics.mismatched_inputs
    not_comparable = metrics.not_comparable_inputs
    mismatch_atoms = metrics.mismatch_atoms
    outcome = str(summary["outcome"])
    rate_text = f"{metrics.match_rate:.2f}".rstrip("0").rstrip(".")
    vectors_each = metrics.vectors_per_case
    counts = summary.get("case_input_counts")
    # The meter tracks the largest case. A finite domain can have fewer
    # inputs than the requested count, including a single setzero vector.
    case_counts = counts if isinstance(counts, dict) else None
    minimum = min(case_counts.values()) if case_counts else vectors_each
    unequal = minimum != vectors_each
    vector_range = f"{minimum:,}–{vectors_each:,}" if unequal else f"{vectors_each:,}"
    load_label = "Maximum load density" if unequal else "Load density"
    path_executions = metrics.implementation_path_evaluations
    lane_positions = metrics.lane_verdicts
    paired_bit_positions = metrics.bit_positions
    bit_exact_cases = sum(
        case.comparison["mode"] == "bit_exact" for case in ordered_cases
    )
    load_percent = max(0.0, min(100.0, vectors_each / 1000 * 100))
    load_text = f"{load_percent:.2f}".rstrip("0").rstrip(".")
    meter_value = min(vectors_each, 1000)
    generated_utc = generated_at.astimezone(timezone.utc) if generated_at.tzinfo else generated_at
    generated_text = generated_utc.strftime("%Y-%m-%d // %H:%M:%S UTC")
    report_id = case_definitions_sha256[:12].upper()
    status_class = {
        "pass": "pass",
        "mismatch": "mismatch",
        "not_comparable": "incomplete",
    }.get(outcome, "incomplete")
    status_title = {
        "pass": "PAIRED COMPARISON PASSED",
        "mismatch": "COMPARISON MISMATCH",
        "not_comparable": "COMPARISON INCOMPLETE",
    }.get(outcome, outcome.upper())
    status_copy = {
        "pass": ("The observed target-port results met the selected Intel case contracts."
                 if native_evidence else "Every observed lane completed the fixture comparison without divergence."),
        "mismatch": ("At least one observed target-port result failed the selected Intel case contract."
                     if native_evidence else "At least one fixture result failed the selected case comparison."),
        "not_comparable": "One or more signals could not be compared safely.",
    }.get(outcome, "Verification sequence completed.")
    headline_outcome = outcome
    if quality is not None and quality.get("status") != "pass":
        status_class = "mismatch"
        status_title = "QUALITY CHECK FAILED"
        headline_outcome = "quality_failed"
        status_copy = f"Paired comparison: {outcome}. Independent quality checks failed; see failure attribution."
    quality_section = _quality_section(quality, native_evidence=native_evidence)
    quality_status = "unrecorded" if quality is None else (
        "pass" if quality.get("status") == "pass" else "fail"
    )
    quality_nav_label = {
        "unrecorded": "Model check: not run",
        "pass": "Quality checks: pass",
        "fail": "Quality checks: failed",
    }[quality_status]
    evidence_label = "NATIVE EVIDENCE" if native_evidence else "DEVELOPMENT SIMULATION"
    evidence_copy = (
        "Results were captured from architecture-specific native runners."
        if native_evidence
        else "Portable development fixtures were used. This is not CPU-native evidence."
    )
    lane_metric_label = (
        "LANE VERDICTS" if outcome == "pass" else "MATRIX LANE POSITIONS"
    )
    output_metric_label = (
        "BIT-EXACT POSITIONS"
        if outcome == "pass" and case_count > 0 and bit_exact_cases == case_count
        else "PAIRED OUTPUT-BIT POSITIONS"
    )
    intel_path_copy = (
        "x86_64 // NATIVE RUNNER"
        if native_evidence
        else "SSE2 SEMANTICS // DEV FIXTURE"
    )
    target_nodes = "".join(
        '<div class="route-beam"></div>'
        f'<div class="route-node"><b>{_text(TARGETS[role].label.upper())}</b>'
        f'<small>{_text(TARGETS[role].architecture + " // NATIVE RUNNER" if native_evidence else "SHARED MODEL // DEV FIXTURE")}</small></div>'
        for role in target_roles
    )
    target_summaries = summary.get("targets")
    target_rows = ""
    if isinstance(target_summaries, dict):
        for role in target_roles:
            result = target_summaries[role]
            assert isinstance(result, dict)
            target_rows += _matrix_row(
                TARGETS[role].label,
                f"{result['matched_inputs']:,} / {result['record_count']:,} matched",
                result['outcome'],
            )
    route_title = ("Intel reference → target port" if native_evidence else
                   "Dual-path verification" if len(target_roles) == 1 else "Cross-architecture verification")
    route_kicker = "Two paths, one input" if len(target_roles) == 1 else f"One baseline, {len(target_roles)} target lanes"
    input_count = record_count // len(target_roles)
    record_label = "Input records" if len(target_roles) == 1 else "Comparison pairs"
    matched_label = "Matched inputs" if len(target_roles) == 1 else "Matched pairs"
    trial_note = (
        "Canonical input records presented to the paired equivalence comparison"
        if len(target_roles) == 1 else
        f"{input_count:,} canonical input records × {len(target_roles)} comparison targets"
    )
    path_note = (
        "Two implementation-path observations per deterministic trial"
        if len(target_roles) == 1 else
        f"{input_count:,} unique inputs × {len(target_roles) + 1} implementation paths; Intel is evaluated once"
    )
    observatory_label = (
        "INTEL INTRINSICS PORT CONFORMANCE"
        if native_evidence
        else "SEMANTIC EQUIVALENCE OBSERVATORY"
    )
    hero_copy = (
        "Verify that each target port meets the Intel Intrinsics case contract. The same deterministic inputs crossed the selected native architectures; inspect the saved results to locate unmet requirements."
        if native_evidence
        else "The same deterministic inputs crossed paired development fixtures. Compare their observed outputs, then follow the evidence below."
    )
    trial_label = (
        "DETERMINISTIC CROSS-ARCH TRIALS"
        if native_evidence
        else "DETERMINISTIC PAIRED-FIXTURE TRIALS"
    )
    path_activity_label = (
        "PATH EXECUTIONS" if native_evidence else "FIXTURE PATH EVALUATIONS"
    )
    cards = _case_cards(ordered_cases, vectors_each, target_roles, case_input_counts=case_counts)
    element_options = _filter_options(_case_element(case) for case in ordered_cases)
    comparison_options = _filter_options(str(case.comparison["mode"]) for case in ordered_cases)
    guide_isa_options = _filter_options(
        str(intrinsic["isa"]) for case in ordered_cases
        if (intrinsic := intrinsic_for_case(case.id)) is not None
    )
    run_reading = _run_reading(summary, native_evidence=native_evidence, case_count=case_count,
                              target_roles=target_roles, inputs=input_count,
                              quality_failed=quality_status == "fail")
    native_details = _native_result_details(summary, native_evidence=native_evidence)

    html = f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>EquiLane · {_text(status_title)}</title>
  <style>{_STYLES}
  </style>
</head>
<body class="{_text(status_class)}">
  <main class="shell">
    <div class="chrome">
      <div class="chrome-left"><span class="brand-mark" aria-hidden="true">≡</span><span class="brand-name">EquiLane</span><span>{_text(observatory_label)}</span></div>
      <div>REPORT {_text(report_id)} // {_text(generated_text)}</div>
    </div>

    <nav class="report-nav" aria-label="Report sections">
      <a href="#overview">Overview</a><a href="#read-first">結果の読み方</a><a href="#workload">Workload</a>
      <a href="#paths">Paths</a><a href="#cases">Cases</a><a href="#evidence">Evidence</a>
      <a href="#native-results">比較詳細</a>
      <a class="nav-quality" data-status="{quality_status}" href="#model-oracle">{quality_nav_label}</a>
      <span class="language-switch" aria-label="Language"><a href="showcase.html" lang="ja">Japanese</a> / <a href="showcase.en.html" lang="en">English</a></span>
    </nav>

    <header class="hero" id="overview">
      <div>
        <div class="eyebrow">A little care for every lane</div>
        <h1>EquiLane <span>Intel Intrinsics を、正しくポートできているか。</span></h1>
        <p class="lede">{_text(hero_copy)}</p>
        <div class="status-line">{_text(status_title)} // {_text(headline_outcome.upper())}</div>
      </div>
      <div class="core-wrap" aria-label="Paired comparison match rate">
        {mascot_markup()}
        <div class="core-label"><strong>{_text(rate_text)}%</strong><span>PAIRED COMPARISON MATCH RATE</span></div>
        <p class="core-note">今回観測した入力の一致率。未実行の入力の保証には広げません。</p>
      </div>
    </header>

    {run_reading}

    {_fp_exception_summary(summary)}

    {native_details}

    {quality_section}

    <div class="metrics" data-status="{_text(outcome)}">
      <div class="metric" data-code="A-01"><strong>{case_count}</strong><span>Intrinsic cases</span></div>
      <div class="metric" data-code="V-02"><strong>{record_count}</strong><span>{record_label}</span></div>
      <div class="metric" data-code="M-03"><strong>{matched}</strong><span>{matched_label}</span></div>
      <div class="metric" data-code="D-04"><strong>{mismatched + not_comparable}</strong><span>Mismatch / not comparable</span></div>
    </div>

    <section class="load-spectrum-section" id="workload" aria-labelledby="load-spectrum-title">
      <details class="workload-details"><summary>Workload / 入力・レーン・ビット位置の集計を見る</summary>
      <div class="load-spectrum-layout">
        <div class="density-ledger">
          <div class="kicker">Test load spectrum</div>
          <h2 class="density-title" id="load-spectrum-title">Verification density</h2>
          <p class="density-copy">A deterministic workload was evaluated across paired paths, then resolved at lane and bit-position granularity. These counts are derived from the canonical record stream and declared return-vector shapes.</p>
          <div class="density-evidence">{_text(evidence_label)}</div>
          <div class="load-grid">
            <div class="load-cell primary" data-channel="LOAD-01">
              <span>{_text(trial_label)}</span>
              <strong>{record_count:,}</strong>
              <small>{_text(trial_note)}</small>
            </div>
            <div class="load-cell" data-channel="PATH-02">
              <span>{_text(path_activity_label)}</span>
              <strong>{path_executions:,}</strong>
              <small>{_text(path_note)}</small>
            </div>
            <div class="load-cell" data-channel="LANE-03">
              <span>{_text(lane_metric_label)}</span>
              <strong>{lane_positions:,}</strong>
              <small>Declared return lanes multiplied by vectors per case</small>
            </div>
            <div class="load-cell" data-channel="BIT-04">
              <span>{_text(output_metric_label)}</span>
              <strong>{paired_bit_positions:,}</strong>
              <small>Observed output bits compared as paired positions at declared element width</small>
            </div>
            <div class="load-cell" data-channel="MODE-05">
              <span>Bit-exact contracts</span>
              <strong>{bit_exact_cases:,}</strong>
              <small>Cases whose comparison mode requires exact output representation</small>
            </div>
            <div class="load-cell divergence" data-channel="DIV-00" data-status="{_text(outcome)}">
              <span>Divergence atoms</span>
              <strong>{mismatch_atoms:,}</strong>
              <small>{not_comparable:,} non-comparable {"inputs" if len(target_roles) == 1 else "pairs"} reported independently</small>
            </div>
          </div>
          <p class="density-note">Workload counts do not expand the evidence boundary. The capture classification above identifies whether these observations came from native runners or development fixtures.</p>
        </div>
        <aside class="load-chart-panel" aria-label="Test load spectrum graph">
          <div class="load-chart-label">Standard load scale // 1,000 vectors per case</div>
          <div class="load-profile">Profile // {_text(str(profile).upper())}</div>
          <div class="load-chart" role="meter" aria-label="Verification density by vectors per case" aria-valuemin="0" aria-valuemax="1000" aria-valuenow="{meter_value}" aria-valuetext="{vector_range} vectors per case; standard load scale {_text(load_text)} percent" style="--load-level:{_text(load_text)}%">
            <div class="load-chart-frame">
              <div class="load-y-axis" aria-hidden="true">
                <span class="load-axis-label" style="--level:100%">1000</span>
                <span class="load-axis-label" style="--level:75%">750</span>
                <span class="load-axis-label" style="--level:50%">500</span>
                <span class="load-axis-label" style="--level:25%">250</span>
                <span class="load-axis-label" style="--level:0%">0</span>
              </div>
              <div class="load-plot" aria-hidden="true">
                <i class="load-gridline" style="--level:100%"></i>
                <i class="load-gridline" style="--level:75%"></i>
                <i class="load-gridline" style="--level:50%"></i>
                <i class="load-gridline" style="--level:25%"></i>
                <i class="load-gridline" style="--level:0%"></i>
                <div class="load-bar"></div>
                <div class="load-marker"><span>{"MAX" if unequal else "ACTUAL"} // {vectors_each:,}</span></div>
              </div>
            </div>
            <div class="load-x-label">VECTORS / CASE</div>
          </div>
          <div class="load-readout"><strong>{vector_range}</strong><span>ACTUAL VECTORS / CASE</span></div>
          <div class="load-baseline">{load_label} {_text(load_text)}% // 1,000 vectors per case = standard</div>
          <div class="load-spectrum-key" aria-hidden="true"></div>
          <div class="load-baseline">Mint → sage → butter → peach load spectrum<br>Failure indication remains red</div>
        </aside>
      </div>
      </details>
    </section>

    <section id="paths">
      <div class="section-head">
        <div><div class="kicker">{route_kicker}</div><h2>{route_title}</h2></div>
        <div class="section-code">PROFILE {_text(str(profile).upper())}<br>SEED {_text(seed)}</div>
      </div>
      <div class="split">
        <div class="panel routes{' multi' if len(target_roles) > 1 else ''}">
          <div class="route-node"><b>INTEL</b><small>{_text(intel_path_copy)}</small></div>
          {target_nodes}
        </div>
        <div class="panel">
          <div class="panel-label">Integrity matrix</div>
          <div class="matrix">
            {target_rows}
            <div class="matrix-row"><span>Case contracts</span><b>LOCKED</b></div>
            <div class="matrix-row"><span>Vector stream</span><b>DETERMINISTIC</b></div>
            <div class="matrix-row"><span>{matched_label}</span><b>{matched:04d}</b></div>
            <div class="matrix-row"><span>Mismatch atoms</span><b>{mismatch_atoms:04d}</b></div>
            <div class="matrix-row" data-status="{_text(outcome)}"><span>Comparison outcome</span><b>{_text(outcome.upper())}</b></div>
          </div>
        </div>
      </div>
    </section>

    <section id="cases">
      <div class="section-head">
        <div><div class="kicker">Intrinsic → contract → architecture binding</div><h2>Intrinsic catalog</h2></div>
        <div class="section-code"><span class="case-count" id="case-count" role="status" aria-live="polite" aria-atomic="true">{case_count} / {case_count} cases</span><br>{vector_range} VECTORS / CASE</div>
      </div>
      <p class="catalog-note" data-intrinsic-coverage="partial">このレポートの {case_count} ケースは Intel Intrinsics Guide 全体の一部です。全 intrinsics の対応完了を意味しません。
      <a href="https://github.com/yuna-r/EquiLane/blob/main/documentation/intrinsic-coverage.json" target="_blank" rel="noopener noreferrer">Guide 3.6.9 の全 7,126 関数に対する収録状況と未収録の一覧</a>を確認できます。</p>
      <form class="case-filters" id="case-filters" role="search" aria-label="Filter the case catalog">
        <div class="filter-field"><label for="case-search">Intrinsic / case / operation</label><input id="case-search" type="search" placeholder="_mm_add_pd, ADDPD, case ID…" autocomplete="off" spellcheck="false"></div>
        <div class="filter-field"><label for="case-isa">Guide ISA</label><select id="case-isa"><option value="">All Guide ISA</option>{guide_isa_options}</select></div>
        <div class="filter-field"><label for="case-type">Result type</label><select id="case-type"><option value="">All result types</option>{element_options}</select></div>
        <div class="filter-field"><label for="case-mode">Comparison mode</label><select id="case-mode"><option value="">All comparison modes</option>{comparison_options}</select></div>
        <button id="case-reset" type="button">Reset filters</button>
      </form>
      <p class="catalog-note">Guide の intrinsic 名・prototype を入口に、EquiLane の呼び出し・immediate・FP mode・各アーキテクチャの binding を確認できます。
      Guide ISA と case の required_isa は別の分類です。Filters affect this catalog only. Verification totals describe the complete run; individual case verdicts are not inferred from aggregate results.</p>
      <noscript><p class="catalog-note">Enable JavaScript to search this catalog. All cases are shown below.</p></noscript>
      <p class="empty-state" id="case-empty" hidden>No cases match these filters. Try another name or reset the filters.</p>
      <div class="case-grid">{cards}</div>
    </section>

    <section id="evidence">
      <div class="section-head">
        <div><div class="kicker">Evidence boundary</div><h2>Cryptographic trace</h2></div>
        <div class="section-code">SHA-256<br>FULL-LENGTH IDENTIFIERS</div>
      </div>
      <div class="evidence">
        <div class="panel evidence-state">
          <div>
            <div class="panel-label">Capture classification</div>
            <strong>{_text(evidence_label)}</strong>
            <p>{_text(evidence_copy)}</p>
          </div>
          <div class="stamp">NON-NORMATIVE SHOWCASE VIEW</div>
        </div>
        <div class="panel hashes">
          <div class="hash"><span>TEST VECTOR STREAM</span><code>{_text(vector_sha256)}</code></div>
          <div class="hash"><span>CASE DEFINITION CONTRACT</span><code>{_text(case_definitions_sha256)}</code></div>
          <div class="hash"><span>USED ISA CONTRACT</span><code>{_text(isa_contract_sha256)}</code></div>
        </div>
      </div>
    </section>

    <footer>
      <span>EquiLane · Intrinsics equivalence testing</span>
      <span>{_text(status_copy)}</span>
      <span>SOURCE OF TRUTH: CANONICAL JSON ARTIFACTS</span>
    </footer>
  </main>
  <script>{_CATALOG_SCRIPT}</script>
</body>
</html>
"""
    from .i18n import translate_html
    return translate_html(html, language=language, strict=language == "en")


def write_showcase_report(
    output: str | Path,
    *,
    cases: Iterable[CaseDefinition],
    summary: Mapping[str, JSONValue],
    profile: str,
    seed: str,
    vector_sha256: str,
    case_definitions_sha256: str,
    isa_contract_sha256: str,
    generated_at: datetime,
    native_evidence: bool,
    quality: Mapping[str, JSONValue] | None = None,
    target_roles: tuple[str, ...] | None = None,
) -> Path:
    """Atomically write the optional presentation-only HTML report."""

    path = Path(output)
    html = render_showcase_html(
        cases=cases,
        summary=summary,
        profile=profile,
        seed=seed,
        vector_sha256=vector_sha256,
        case_definitions_sha256=case_definitions_sha256,
        isa_contract_sha256=isa_contract_sha256,
        generated_at=generated_at,
        native_evidence=native_evidence,
        quality=quality,
        target_roles=target_roles,
    )
    from .i18n import translate_html
    english = translate_html(html, language="en", strict=True)
    english_path = path.with_name(path.stem + ".en" + path.suffix)
    for output_path, content in ((path, html), (english_path, english)):
        content = content.replace('href="showcase.html"', f'href="{escape(path.name, quote=True)}"')
        content = content.replace('href="showcase.en.html"', f'href="{escape(english_path.name, quote=True)}"')
        atomic_write(output_path, content.encode("utf-8"))
    return path
