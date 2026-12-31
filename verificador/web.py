from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
import secrets
import hmac
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from io import BytesIO, StringIO
from pathlib import Path
from urllib.parse import quote

from flask import Flask, Response, abort, g, jsonify, redirect, request, send_file

from .audit import AuditLogger
from .briefing import build_policy_brief, normalize_text
from .config import load_settings
from .db import Store
from .extractor import ClaimExtractor, bloque_verificable
from .llm.registry import build_llm_provider
from .pdf_report import build_analysis_pdf, build_executive_pdf
from .validators import OfficialSourceValidator
from .argentina_apis import ARGENTINA_API_SOURCES, api_status_counts, match_argentina_apis
from .data_sources import ARGENTINA_CONTEXT_FACTS

#: Umbrales a partir de los cuales la refutacion califica un reporte como
#: riesgoso (letra E). Ver CHANGELOG 2026-08-09, seccion 6.
REFUTATION_RISK_RATE = 15.0
REFUTATION_RISK_COUNT = 3

logger = logging.getLogger(__name__)

MODEL_PROVIDER_NAMES = ["chatgpt", "claude", "gemini", "ollama", "deepseek"]
MODEL_LABELS = {
    "chatgpt": "ChatGPT",
    "claude": "Claude",
    "gemini": "Gemini",
    "ollama": "Llama/Ollama",
    "deepseek": "DeepSeek",
}
MODEL_COLORS = {
    "chatgpt": "#2f80b9",
    "claude": "#b45309",
    "gemini": "#7c3aed",
    "ollama": "#178f82",
    "deepseek": "#475569",
}
MODEL_LIST_TEXT = "ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek"


def alert_schedule_is_healthy(
    *,
    active_alerts: int,
    required_alerts: int,
    today: date,
    window_start: date,
    window_end: date,
    completed_days: int,
    expected_days: int,
    partial_days: int,
) -> bool:
    """Evalua alertas segun la fase real de la ventana metodologica."""
    if window_start <= today <= window_end:
        return active_alerts >= required_alerts
    if today > window_end:
        return (
            active_alerts == 0
            and completed_days == expected_days
            and partial_days == 0
        )
    return active_alerts >= required_alerts


CSS = """
:root {
  --bg: #eef6fc;
  --panel: #ffffff;
  --ink: #10243a;
  --text: #354b63;
  --muted: #65758a;
  --line: #d7e4ef;
  --soft: #f6fbff;
  --green: #2f80b9;
  --green-dark: #1d5f8f;
  --blue: #75aadb;
  --violet: #50688f;
  --red: #b42318;
  --amber: #f6b40e;
  --nav: #0b1f33;
  --nav-2: #123657;
  --sky-soft: #e7f4fd;
  --gold-soft: #fff7df;
  --shadow: 0 10px 28px rgba(16,36,58,.08);
  --shadow-sm: 0 2px 10px rgba(16,36,58,.05);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: Inter, system-ui, -apple-system, Segoe UI, Arial, sans-serif;
  color: var(--ink);
  background:
    linear-gradient(180deg, #ffffff 0, var(--bg) 360px),
    linear-gradient(90deg, rgba(117,170,219,.12), rgba(255,255,255,0), rgba(246,180,14,.08));
  text-rendering: geometricPrecision;
}
a { color: inherit; text-decoration: none; }
.topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  background: linear-gradient(90deg, rgba(11,31,51,.98), rgba(18,54,87,.98));
  border-bottom: 1px solid rgba(255,255,255,.08);
  backdrop-filter: blur(12px);
}
.topbar-inner {
  width: min(1180px, calc(100% - 28px));
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 10px 0;
}
.brand { display: flex; align-items: center; gap: 11px; min-width: 250px; font-weight: 900; color: #fff; }
.mark {
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border-radius: 8px;
  background:
    linear-gradient(135deg, #2f80b9 0%, #123657 72%),
    linear-gradient(90deg, transparent 0 70%, #f6b40e 70% 100%);
  color: #fff;
  font-size: 18px;
  letter-spacing: 0;
  font-weight: 900;
  text-shadow: 0 1px 2px rgba(0,0,0,.28);
  box-shadow:
    inset 0 0 0 1px rgba(255,255,255,.22),
    inset -6px -6px 0 rgba(246,180,14,.92),
    0 6px 16px rgba(0,0,0,.18);
}
.brand small { display: block; color: rgba(255,255,255,.62); font-weight: 650; margin-top: 1px; font-size: 12px; }
.nav { display: flex; flex-wrap: wrap; gap: 8px; justify-content: flex-end; }
.nav a, .button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 36px;
  padding: 0 13px;
  border: 1px solid rgba(255,255,255,.14);
  border-radius: 8px;
  background: rgba(255,255,255,.06);
  color: #fff;
  font-weight: 750;
  font-size: 14px;
  transition: background .16s ease, border-color .16s ease, transform .16s ease, box-shadow .16s ease;
}
.nav a:hover { background: rgba(255,255,255,.12); transform: translateY(-1px); }
.nav a.active {
  background: var(--green);
  border-color: var(--green);
  color: #fff;
  box-shadow: 0 6px 16px rgba(0,0,0,.13);
}
.nav a.axis-nav,
.nav a.history-nav,
.nav a.log-nav {
  background: rgba(255,255,255,.06);
  border-color: rgba(255,255,255,.14);
  color: #fff;
}
.nav a.axis-1,
.nav a.axis-2,
.nav a.axis-3 { color: #fff; }
.nav a.axis-1.active,
.nav a.axis-2.active,
.nav a.axis-3.active {
  background: var(--green);
  border-color: var(--green);
  color: #fff;
}
.nav a.history-nav.active {
  background: var(--green);
  border-color: var(--green);
  color: #fff;
}
.nav a.log-nav.active {
  background: var(--green);
  border-color: var(--green);
  color: #fff;
}
.button {
  background: #fff;
  color: var(--ink);
  border-color: var(--line);
  box-shadow: var(--shadow-sm);
}
.button.primary { background: var(--green); border-color: var(--green); color: #fff; }
.button.primary:hover { background: var(--green-dark); border-color: var(--green-dark); }
main { width: min(1220px, calc(100% - 36px)); margin: 0 auto; padding: 30px 0 64px; }
.hero {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) 380px;
  gap: 18px;
  align-items: stretch;
  margin-bottom: 22px;
}
.panel, .card, .hero-main, .guide {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  box-shadow: var(--shadow);
}
.hero-main {
  padding: clamp(30px, 4vw, 48px);
  border-left: 0;
  position: relative;
  overflow: hidden;
}
.hero-main:before {
  content: "";
  position: absolute;
  inset: 0 auto 0 0;
  width: 5px;
  background: linear-gradient(180deg, var(--green), var(--blue));
}
.eyebrow {
  color: var(--green);
  text-transform: uppercase;
  letter-spacing: .12em;
  font-size: 12px;
  font-weight: 900;
  margin-bottom: 10px;
}
h1 { margin: 0 0 14px; font-size: clamp(32px, 4.2vw, 52px); line-height: 1.04; letter-spacing: 0; font-weight: 900; }
h2 { margin: 0; font-size: 21px; letter-spacing: 0; }
h3 { margin: 0 0 8px; font-size: 17px; letter-spacing: 0; }
p { color: var(--text); line-height: 1.62; }
.lead { margin: 0; max-width: 800px; font-size: 17px; color: #48586b; }
.hero-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; }
.guide { padding: 20px; background: linear-gradient(180deg, #0b1f33, #123657); color: #fff; }
.guide h2 { font-size: 18px; margin-bottom: 10px; }
.guide p { color: rgba(255,255,255,.78); margin: 0 0 12px; }
.guide-list { display: grid; gap: 8px; }
.guide-step {
  display: grid;
  grid-template-columns: 28px 1fr;
  gap: 10px;
  align-items: start;
  padding: 10px;
  border: 1px solid rgba(255,255,255,.14);
  border-radius: 8px;
  background: rgba(255,255,255,.06);
}
.num {
  width: 26px;
  height: 26px;
  display: grid;
  place-items: center;
  border-radius: 7px;
  background: linear-gradient(135deg, var(--green), var(--blue));
  color: #fff;
  font-weight: 900;
  font-size: 13px;
  text-shadow: 0 1px 1px rgba(0,0,0,.25);
}
.guide-step strong { display: block; margin-bottom: 2px; }
.guide-step span { color: rgba(255,255,255,.78); font-size: 13px; line-height: 1.35; }
.section-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 16px;
  margin: 34px 0 14px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--line);
}
.section-head p { margin: 0; color: #334155; max-width: 640px; font-weight: 650; }
.cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.card, .panel { padding: 22px; }
.card, .panel, .topic-card, .object-card, .how-item, .axis-box, .source-card, .truth-box, .model-card, .result-intro {
  box-shadow: var(--shadow-sm);
}
.card:hover, .topic-card:hover, .object-card:hover, .axis-tile:hover {
  border-color: #c8d3df;
  box-shadow: var(--shadow);
}
.kicker {
  color: var(--green);
  text-transform: uppercase;
  letter-spacing: .08em;
  font-size: 12px;
  font-weight: 900;
  margin-bottom: 8px;
}
.card p, .panel p { margin: 0; }
.flow { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 14px; }
.flow .card { min-height: 160px; }
.flow .num { margin-bottom: 10px; }
.demo { display: grid; grid-template-columns: 330px 1fr; overflow: hidden; }
.demo-left { padding: 20px; background: var(--soft); border-right: 1px solid var(--line); }
.demo-right { padding: 20px; }
.question { background: #fff; border: 1px solid var(--line); border-radius: 8px; padding: 14px; color: var(--text); line-height: 1.45; }
.result-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.result { border: 1px solid var(--line); border-radius: 8px; padding: 14px; background: #fff; }
.result b { display: block; margin-bottom: 6px; }
.pill {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 5px 9px;
  font-size: 12px;
  font-weight: 900;
  border: 1px solid transparent;
}
.ok { color: #0b3b5a; background: #dff1ff; border-color: #9dcced; }
.warn { color: #7a3f00; background: #ffedd5; border-color: #fdba74; }
.bad { color: #7f1d1d; background: #fee2e2; border-color: #fca5a5; }
.report-tag {
  display: inline-flex;
  align-items: center;
  width: fit-content;
  border-radius: 999px;
  padding: 7px 10px;
  font-size: 12px;
  font-weight: 900;
  border: 1px solid transparent;
}
.report-tag.verified { color: #0b3b5a; background: #dff1ff; border-color: #9dcced; }
.report-tag.partial { color: #17446f; background: #e8f3ff; border-color: #a7cdec; }
.report-tag.impact { color: #5d3a00; background: #fff2c7; border-color: #f6b40e; }
.report-tag.orientative { color: #7a3f00; background: #ffedd5; border-color: #fdba74; }
.report-tag.false { color: #7f1d1d; background: #fee2e2; border-color: #fca5a5; }
.report-tag.alert-good { color: #064e3b; background: #d1fae5; border-color: #6ee7b7; }
.report-tag.alert-watch { color: #5d3a00; background: #fff7df; border-color: #f6b40e; }
.report-tag.alert-risk { color: #7f1d1d; background: #fee2e2; border-color: #fca5a5; }
.report-tag.alert-info { color: #0b3b5a; background: #dff1ff; border-color: #9dcced; }
.confidence-panel {
  border: 1px solid var(--line);
  border-left: 8px solid var(--green);
  border-radius: 8px;
  background: #fff;
  padding: 20px;
  display: grid;
  gap: 10px;
  box-shadow: var(--shadow);
}
.confidence-panel.partial { border-left-color: var(--blue); }
.confidence-panel.impact { border-left-color: var(--amber); }
.confidence-panel.orientative { border-left-color: #fdba74; }
.confidence-panel.false { border-left-color: var(--red); }
.confidence-panel h2 { margin: 0; }
.confidence-panel p { margin: 0; color: #334155; }
.confidence-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}
.confidence-metric {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #f8fafc;
  padding: 12px;
}
.confidence-metric strong { display: block; font-size: 20px; }
.confidence-metric span { color: var(--muted); font-size: 12px; font-weight: 800; }
.learning-list {
  display: grid;
  gap: 10px;
}
.learning-item {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 13px 14px;
}
.learning-item strong { display: block; margin-bottom: 4px; }
.learning-item span { color: var(--text); line-height: 1.45; }
.report-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}
.executive-box {
  border: 1px solid #cbd5e1;
  border-left: 6px solid var(--blue);
  border-radius: 8px;
  background: linear-gradient(135deg, #f8fbff, #ffffff);
  padding: 18px;
  display: grid;
  gap: 10px;
  box-shadow: var(--shadow-sm);
}
.executive-box p { margin: 0; color: #263548; font-weight: 650; }
.executive-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  color: #526174;
  font-size: 13px;
  font-weight: 800;
}
.executive-two {
  margin-top: 10px;
  align-items: start;
}
.executive-two h3 { margin-bottom: 8px; }
.executive-two p { margin-bottom: 8px; }
.executive-two strong { display: block; margin: 8px 0 4px; color: var(--ink); }
.decision-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.decision-card {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 15px;
  box-shadow: var(--shadow-sm);
}
.decision-card.good { border-left: 5px solid var(--green); background: #f4fbff; }
.decision-card.warn { border-left: 5px solid var(--amber); background: #fffdf5; }
.decision-card.next { border-left: 5px solid var(--blue); background: #f8fbff; }
.decision-card strong { display: block; margin-bottom: 7px; font-size: 16px; }
.decision-card p { margin: 0; color: var(--text); font-weight: 650; line-height: 1.45; }
.metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.metric-value { margin-top: 8px; font-size: 30px; font-weight: 900; }
.label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .08em; font-weight: 900; }
.dashboard {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 16px;
  align-items: start;
}
.dashboard-main, .dashboard-side { display: grid; gap: 16px; }
.dash-head {
  background: linear-gradient(135deg, var(--nav), #1e3a4a);
  color: #fff;
  border-radius: 8px;
  padding: clamp(24px, 4vw, 38px);
  box-shadow: var(--shadow);
}
.dash-head .eyebrow { color: #9fd3f5; }
.dash-head h1 { max-width: 820px; }
.dash-head p { color: rgba(255,255,255,.78); max-width: 760px; margin: 0; }
.dash-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; }
.dash-actions .button:not(.primary) { background: rgba(255,255,255,.08); color: #fff; border-color: rgba(255,255,255,.18); }
.status-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}
.status-card {
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 16px;
  box-shadow: var(--shadow);
}
.status-card .metric-value { font-size: 28px; }
.alert-signal {
  margin: 14px 0;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-left: 6px solid var(--blue);
  border-radius: 10px;
  background: #fff;
  box-shadow: var(--shadow-sm);
}
.alert-signal.good { border-left-color: #16a34a; background: #f0fdf4; }
.alert-signal.watch { border-left-color: #f59e0b; background: #fffbeb; }
.alert-signal.risk { border-left-color: #dc2626; background: #fff7f7; }
.alert-signal.info { border-left-color: #2f80b9; background: #f0f8ff; }
.alert-signal strong { display: block; font-size: 18px; margin-bottom: 6px; }
.axis-board { display: grid; gap: 10px; }
.axis-tile {
  display: grid;
  grid-template-columns: 38px 1fr;
  gap: 12px;
  align-items: start;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 14px;
}
.axis-tile .num { width: 34px; height: 34px; border-radius: 10px; }
.axis-tile p { margin: 0; color: var(--muted); font-size: 14px; }
.side-panel {
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 18px;
  box-shadow: var(--shadow);
}
.side-panel.dark {
  background: linear-gradient(180deg, var(--nav), var(--nav-2));
  color: #fff;
}
.side-panel.dark p,
.side-panel.dark .label { color: rgba(255,255,255,.72); }
.quick-actions { display: grid; gap: 10px; margin-top: 14px; }
.quick-actions .button { width: 100%; justify-content: flex-start; }
.activity-list { display: grid; gap: 10px; margin-top: 14px; }
.activity-item {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px;
  background: #fff;
}
.activity-item strong { display: block; margin-bottom: 4px; }
.activity-item span { color: var(--muted); font-size: 13px; line-height: 1.35; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; border-bottom: 1px solid #dfe6ee; padding: 13px 10px; font-size: 14px; color: #223044; }
th { color: #334155; font-size: 12px; text-transform: uppercase; letter-spacing: .06em; background: #eef3f8; }
tr:last-child td { border-bottom: 0; }
code {
  display: block;
  overflow-x: auto;
  white-space: nowrap;
  background: #101827;
  color: #ecf3ff;
  padding: 14px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.6;
}
ul.clean { margin: 0; padding: 0; list-style: none; display: grid; gap: 9px; }
ul.clean li { color: var(--text); border-bottom: 1px solid #edf1f5; padding: 0 0 9px 20px; position: relative; line-height: 1.45; }
ul.clean li:before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--green); position: absolute; left: 0; top: .55em; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.cta {
  background: #102033;
  color: #fff;
  border-radius: 8px;
  padding: 22px;
  margin-top: 16px;
  display: flex;
  justify-content: space-between;
  gap: 18px;
  align-items: center;
}
.cta p { color: rgba(255,255,255,.78); margin: 0; }
.cta .button { color: #172033; border-color: #fff; }
textarea {
  width: 100%;
  min-height: 210px;
  resize: vertical;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 16px;
  font: inherit;
  color: var(--ink);
  background: #fbfcfd;
  line-height: 1.5;
  box-shadow: inset 0 1px 2px rgba(22,32,47,.04);
}
input[type="text"], input[type="search"] {
  width: 100%;
  min-height: 44px;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 0 12px;
  font: inherit;
  color: var(--ink);
  background: #fbfcfd;
  box-shadow: inset 0 1px 2px rgba(16,36,58,.04);
}
select {
  width: 100%;
  min-height: 44px;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 0 12px;
  font: inherit;
  color: var(--ink);
  background: #fbfcfd;
  box-shadow: inset 0 1px 2px rgba(16,36,58,.04);
}
select:focus {
  outline: 3px solid rgba(47,128,185,.16);
  border-color: var(--green);
  background: #fff;
}
input[type="text"]:focus, input[type="search"]:focus,
textarea:focus {
  outline: 3px solid rgba(8,120,111,.16);
  border-color: var(--green);
  background: #fff;
}
.form-row { display: grid; gap: 12px; }
.filter-bar {
  display: grid;
  grid-template-columns: minmax(240px, 1fr) 220px 210px auto;
  gap: 10px;
  align-items: end;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: linear-gradient(180deg, #fff, #f8fbff);
  padding: 14px;
  margin-bottom: 18px;
  box-shadow: var(--shadow-sm);
}
.filter-field label {
  display: block;
  margin-bottom: 6px;
  color: #334155;
  font-size: 12px;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: .06em;
}
.filter-count {
  color: var(--muted);
  font-size: 14px;
  font-weight: 750;
  margin: 0 0 14px;
}
.help { color: var(--muted); font-size: 14px; margin-top: 8px; }
.theme-list { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.theme-chip {
  display: inline-flex;
  border: 1px solid #9dcced;
  border-radius: 999px;
  background: #e7f4fd;
  color: #0b3b5a;
  padding: 7px 10px;
  font-size: 13px;
  font-weight: 900;
}
.topic-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 28px;
}
.topic-card {
  display: grid;
  grid-template-rows: auto auto 1fr auto;
  gap: 10px;
  align-content: stretch;
  border: 1px solid #d5dee8;
  border-radius: 8px;
  background: linear-gradient(180deg, #fff, #fbfcfe);
  padding: 18px 18px 16px;
  box-shadow: var(--shadow-sm);
  min-height: 220px;
}
.topic-card:hover {
  border-color: #9fb0c3;
  box-shadow: var(--shadow);
}
.topic-card h3 { font-size: 18px; line-height: 1.22; max-width: 95%; }
.topic-card p { margin: 0; color: #334155; font-size: 14px; line-height: 1.45; font-weight: 600; }
.topic-card .button {
  width: fit-content;
  margin-top: 8px;
  padding: 0 12px;
  min-height: 34px;
  box-shadow: none;
}
.topic-kind {
  display: inline-flex;
  width: fit-content;
  border-radius: 999px;
  border: 1px solid #9dcced;
  background: #e7f4fd;
  color: #0b3b5a;
  padding: 4px 8px;
  font-size: 11px;
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: .06em;
}
.brief-text {
  white-space: pre-wrap;
  color: var(--text);
  line-height: 1.58;
}
.axis-detail {
  display: grid;
  grid-template-columns: 280px 1fr;
  gap: 0;
  overflow: hidden;
  border-radius: 8px;
}
.axis-side {
  background: linear-gradient(180deg, #f8fafb, #f2f6f8);
  border-right: 1px solid var(--line);
  padding: 20px;
}
.axis-side .big-num {
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: var(--green);
  color: #fff;
  font-weight: 900;
  margin-bottom: 14px;
}
.axis-body { padding: 20px; }
.axis-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.axis-box {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 14px;
}
.axis-box strong { display: block; margin-bottom: 6px; }
.axis-box span { color: var(--text); line-height: 1.45; font-size: 14px; }
.query-center {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 16px;
  align-items: stretch;
}
.query-panel {
  border: 1px solid rgba(8,120,111,.28);
  margin-top: 28px;
  background: linear-gradient(180deg, #fff, #fbfdfd);
  padding: 28px;
}
.query-panel textarea {
  min-height: 190px;
  font-size: 18px;
}
.model-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  align-items: start;
  margin-bottom: 28px;
}
.model-card {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 0;
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  align-content: start;
  overflow: hidden;
  min-height: 0;
  max-height: 680px;
  box-shadow: var(--shadow);
}
.model-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding: 16px;
  border-bottom: 1px solid #edf1f5;
  background: linear-gradient(180deg, #fbfdfe, #f6f9fb);
}
.model-name {
  font-weight: 900;
  font-size: 18px;
}
.model-meta {
  color: #526174;
  font-size: 12px;
  font-weight: 800;
}
.verification-card .model-meta {
  color: #334155;
  font-weight: 750;
}
.model-text {
  color: var(--text);
  line-height: 1.55;
  font-size: 14.5px;
  padding: 16px;
  overflow: auto;
  max-height: 560px;
}
.model-text h3 {
  margin: 12px 0 6px;
  font-size: 15px;
  color: var(--ink);
}
.model-text h4 {
  margin: 10px 0 5px;
  font-size: 14px;
  color: var(--ink);
}
.model-text p { margin: 0 0 10px; }
.model-text ul, .model-text ol {
  margin: 0 0 12px;
  padding-left: 20px;
  color: var(--text);
}
.model-text li { margin: 0 0 6px; }
.model-text strong { color: var(--ink); }
.model-text code {
  display: inline;
  white-space: normal;
  padding: 1px 5px;
  border-radius: 5px;
  background: #edf2f7;
  color: #172033;
  font-size: 13px;
}
.model-error {
  border: 1px solid #ffd2cc;
  background: #fff2f0;
  color: var(--red);
  border-radius: 8px;
  padding: 12px;
  margin: 16px;
  font-size: 14px;
  line-height: 1.4;
}
.model-status {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  padding: 5px 9px;
  font-size: 12px;
  font-weight: 850;
}
.model-status.ready { color: #0b3b5a; background: #dff1ff; border: 1px solid #9dcced; }
.model-status.fail { color: #7f1d1d; background: #fee2e2; border: 1px solid #fca5a5; }
.source-note {
  border-left: 4px solid var(--green);
  background: #f3f9fe;
  padding: 13px 14px;
  border-radius: 8px;
  color: var(--text);
  line-height: 1.45;
}
.verification-grid {
  display: grid;
  gap: 12px;
}
.verification-card {
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  padding: 16px;
  overflow-x: auto;
}
.verification-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.verification-card table { margin-top: 8px; }
.source-catalog {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}
.source-card {
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
  padding: 13px;
}
.source-card strong { display: block; margin-bottom: 5px; }
.source-card span { color: #415166; font-size: 13px; line-height: 1.35; }
.source-card .model-meta { color: #263548; }
.source-card.active { border-color: #2f80b9; background: #e7f4fd; }
.source-card.active strong { color: #0b3b5a; }
.source-card.available { background: #fff; border-color: #d5dde7; }
.source-card.manual { background: #fff8e6; border-color: #f6b40e; }
.source-card.inactive { background: #f8fafc; border-color: #d5dde7; opacity: .86; }
.source-state {
  display: inline-flex;
  width: fit-content;
  min-height: 24px;
  align-items: center;
  padding: 0 9px;
  border-radius: 999px;
  margin-top: 8px;
  font-size: 11px;
  font-weight: 900;
  letter-spacing: 0;
}
.source-state.active { background: #dff1ff; color: #0b3b5a; border: 1px solid #9dcced; }
.source-state.available { background: #eef3f8; color: #334155; border: 1px solid #cbd5e1; }
.source-state.manual { background: #fff2c7; color: #5d3a00; border: 1px solid #f6b40e; }
.source-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0 0 12px;
  grid-column: 1 / -1;
}
.truth-split {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.truth-box {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 14px;
  background: #fff;
}
.truth-box.verified { border-color: #2f80b9; background: #e7f4fd; }
.truth-box.verified strong { color: #0b3b5a; }
.truth-box.orientative { border-color: #f59e0b; background: #fffbeb; }
.truth-box.orientative strong { color: #7a3f00; }
.evolution-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-top: 16px;
}
.evolution-card {
  border: 1px solid var(--line);
  border-radius: 10px;
  background: linear-gradient(180deg, #fff, #f8fbfd);
  padding: 14px;
}
.evolution-card strong {
  display: block;
  color: var(--ink);
  font-size: 14px;
  margin-bottom: 4px;
}
.evolution-card .metric {
  display: block;
  font-size: 28px;
  font-weight: 950;
  letter-spacing: 0;
  color: #0b3b5a;
  margin: 6px 0 8px;
}
.evolution-card small {
  display: block;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.35;
}
.sparkline {
  width: 100%;
  height: 54px;
  display: block;
  margin-top: 8px;
}
.sparkline path.area { fill: rgba(47, 128, 185, .12); }
.sparkline path.line { fill: none; stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }
.sparkline circle { stroke: #fff; stroke-width: 2; }
.evolution-table-wrap {
  overflow-x: auto;
  margin-top: 16px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
}
.evolution-table {
  width: 100%;
  border-collapse: collapse;
  min-width: 760px;
}
.evolution-table th,
.evolution-table td {
  padding: 12px 14px;
  border-bottom: 1px solid #e7edf3;
  text-align: left;
  vertical-align: top;
  color: var(--text);
  font-size: 13px;
}
.evolution-table th {
  background: #f3f8fc;
  color: var(--ink);
  font-weight: 900;
}
.evolution-table tr:last-child td { border-bottom: 0; }
.alert-mini-chart {
  margin: 12px 0;
  border: 1px solid #dce7f0;
  background: #f8fbfd;
  border-radius: 10px;
  padding: 10px;
}
.alert-mini-chart strong {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  font-size: 12px;
  color: var(--ink);
}
.alert-mini-chart .sparkline { height: 42px; margin-top: 6px; }
.bar-chart {
  display: grid;
  gap: 9px;
  margin-top: 12px;
}
.bar-row {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr) 44px;
  gap: 8px;
  align-items: center;
}
.bar-row span {
  color: #334155;
  font-size: 12px;
  font-weight: 850;
}
.bar-track {
  height: 13px;
  border-radius: 999px;
  background: #e6edf3;
  overflow: hidden;
  box-shadow: inset 0 0 0 1px rgba(15, 23, 42, .06);
}
.bar-fill {
  display: block;
  height: 100%;
  min-width: 3px;
  border-radius: 999px;
}
.alert-overview-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.alert-overview-card {
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
  padding: 14px;
}
.alert-overview-card strong {
  display: block;
  color: var(--ink);
  font-size: 15px;
  margin-bottom: 6px;
}
.alert-overview-card p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.35;
  margin-bottom: 8px;
}
.line-chart-shell {
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  padding: 16px;
  margin-top: 16px;
}
.line-chart-panel {
  border: 2px solid #75aadb;
  box-shadow: 0 18px 42px rgba(47, 128, 185, .14);
}
.line-chart-head {
  display: flex;
  justify-content: space-between;
  gap: 14px;
  align-items: flex-start;
  margin-bottom: 10px;
}
.line-chart-head select {
  min-width: 260px;
  max-width: 100%;
}
.axis-chart {
  width: 100%;
  min-height: 360px;
  display: block;
}
.axis-chart text {
  font-family: inherit;
  fill: #526174;
  font-size: 12px;
}
.axis-chart .axis {
  stroke: #64748b;
  stroke-width: 1.4;
}
.axis-chart .grid-line {
  stroke: #e2e8f0;
  stroke-width: 1;
}
.axis-chart .series-line {
  fill: none;
  stroke-width: 3;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.axis-chart .series-point {
  stroke: #fff;
  stroke-width: 2;
}
.chart-pane { display: none; }
.chart-pane.active { display: block; }
.chart-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 8px;
}
.chart-legend span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--text);
  font-size: 12px;
  font-weight: 850;
}
.chart-legend i {
  width: 20px;
  height: 4px;
  border-radius: 999px;
  display: inline-block;
}
.chart-location-note {
  border: 1px solid #b7d9f2;
  background: #eef8ff;
  color: #0b3b5a;
  border-radius: 10px;
  padding: 12px 14px;
  margin-top: 12px;
  line-height: 1.45;
  font-weight: 750;
}
.quality-warning {
  border-color: #d97706;
  background: #fffaf0;
}
.quality-warning h2 {
  color: #7a4b00;
}
.quality-warning p {
  color: #3f2a0a;
}
.quality-warning.impact {
  border-color: #2f80b9;
  background: #e7f4fd;
}
.quality-warning.impact h2 { color: #0b3b5a; }
.quality-warning.impact p { color: #18364f; }
.grammar-table td:first-child { font-weight: 900; color: var(--ink); }
.grammar-table .object {
  display: inline-flex;
  border-radius: 999px;
  padding: 5px 9px;
  background: #eef8f6;
  color: var(--green);
  font-weight: 900;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: .05em;
}
.position-line {
  border-left: 4px solid var(--green);
  background: #f7fbfa;
  border-radius: 8px;
  padding: 12px 14px;
  margin: 12px 0;
  color: var(--text);
  line-height: 1.45;
}
.manual-mode {
  display: grid;
  gap: 18px;
}
.manual-mode > input[type="radio"] {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
  appearance: none;
}
.mode-tabs {
  display: inline-flex;
  width: fit-content;
  gap: 4px;
  padding: 5px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
  box-shadow: var(--shadow);
}
.mode-tabs label {
  cursor: pointer;
  border-radius: 7px;
  padding: 10px 16px;
  font-weight: 850;
  color: var(--muted);
}
.mode-tabs label:hover { background: var(--soft); color: var(--ink); }
#mode-basic:checked ~ .mode-tabs label[for="mode-basic"],
#mode-advanced:checked ~ .mode-tabs label[for="mode-advanced"] {
  background: var(--green);
  color: #fff;
}
.mode-content { display: none; }
#mode-basic:checked ~ .basic-content,
#mode-advanced:checked ~ .advanced-content { display: grid; gap: 18px; }
.basic-start {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 16px;
  align-items: stretch;
}
.quick-hero,
.quick-start {
  grid-template-columns: 1fr;
}
.home-hero {
  grid-template-columns: minmax(0, 1.25fr) 360px;
}
.home-hero .hero-main {
  min-height: 360px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  background:
    linear-gradient(135deg, rgba(255,255,255,.97), rgba(239,247,253,.94)),
    radial-gradient(circle at 82% 18%, rgba(117,170,219,.22), transparent 34%),
    radial-gradient(circle at 15% 88%, rgba(246,180,14,.12), transparent 26%);
}
.institutional-note {
  margin-top: 16px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.45;
}
.site-footer {
  max-width: 1240px;
  margin: 0 auto;
  padding: 0 22px 24px;
  color: var(--muted);
  font-size: 12px;
}
.hero-note {
  margin-top: 18px;
  display: inline-flex;
  width: fit-content;
  border: 1px solid rgba(11,122,117,.22);
  border-radius: 999px;
  padding: 7px 11px;
  color: var(--green);
  background: #e7f4fd;
  font-size: 13px;
  font-weight: 850;
}
.product-statement {
  margin-top: 18px;
  max-width: 860px;
  border: 1px solid rgba(31,93,148,.18);
  border-left: 5px solid var(--blue);
  border-radius: 8px;
  background: #f8fbff;
  padding: 15px 17px;
  color: #203044;
  font-size: 16px;
  line-height: 1.55;
  font-weight: 750;
}
.product-statement strong { color: var(--ink); }
.home-proof {
  background: linear-gradient(180deg, #0b1f33, #123657);
  color: #fff;
  border-radius: 8px;
  padding: 22px;
  box-shadow: var(--shadow);
  display: grid;
  gap: 14px;
}
.home-proof h2 { font-size: 18px; }
.proof-item {
  border: 1px solid rgba(255,255,255,.14);
  border-radius: 8px;
  background: rgba(255,255,255,.07);
  padding: 13px;
}
.proof-item strong { display: block; color: #fff; margin-bottom: 4px; }
.proof-item span { color: rgba(255,255,255,.74); font-size: 13px; line-height: 1.4; }
.quick-panel {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  box-shadow: var(--shadow-sm);
  padding: 20px;
}
.quick-steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.quick-step {
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 14px;
  background: #f8fafc;
}
.quick-step strong { display: block; margin: 8px 0 4px; }
.quick-step span { color: #334155; font-size: 13px; line-height: 1.35; font-weight: 650; }
.axis-overview {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.axis-overview .object-card {
  min-height: 230px;
  display: flex;
  flex-direction: column;
}
.axis-overview .object-card p { flex: 1; }
.basic-focus {
  border: 1px solid rgba(11,122,117,.24);
  border-radius: 8px;
  background: linear-gradient(180deg, #f8fbff, #e7f4fd);
  padding: 24px;
}
.basic-focus h2 { margin-top: 0; }
.basic-focus p { color: var(--text); line-height: 1.55; }
.basic-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}
.simple-path {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  box-shadow: var(--shadow);
  padding: 18px;
  display: grid;
  gap: 12px;
}
.simple-path .guide-step {
  border: 0;
  padding: 0;
}
.manual-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) 420px;
  gap: 16px;
  align-items: stretch;
}
.manual-card {
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: clamp(24px, 4vw, 42px);
  box-shadow: var(--shadow);
}
.manual-card.primary {
  background: linear-gradient(135deg, var(--nav), #123657);
  color: #fff;
}
.manual-card.primary p { color: rgba(255,255,255,.78); }
.manual-card.primary .eyebrow { color: #9fd3f5; }
.concept-graphic {
  display: grid;
  gap: 12px;
}
.concept-node {
  border: 1px solid rgba(255,255,255,.14);
  border-radius: 8px;
  padding: 14px;
  background: rgba(255,255,255,.08);
}
.concept-node strong { display: block; color: #fff; margin-bottom: 4px; }
.concept-node span { color: rgba(255,255,255,.74); font-size: 14px; line-height: 1.4; }
.manual-flow {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
}
.manual-step {
  position: relative;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 15px;
  min-height: 150px;
}
.manual-step strong { display: block; margin: 10px 0 6px; }
.manual-step span { color: var(--muted); font-size: 13px; line-height: 1.35; }
.manual-step:after {
  content: "";
  position: absolute;
  right: -9px;
  top: 50%;
  width: 16px;
  height: 2px;
  background: var(--line);
}
.manual-step:last-child:after { display: none; }
.timeline {
  display: grid;
  gap: 14px;
}
.timeline-item {
  display: grid;
  grid-template-columns: 150px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 16px;
  box-shadow: var(--shadow-sm);
}
.timeline-date {
  display: grid;
  gap: 4px;
  color: var(--green);
  font-weight: 900;
  text-transform: uppercase;
  letter-spacing: .08em;
  font-size: 12px;
}
.timeline-date span {
  color: var(--muted);
  font-size: 12px;
  text-transform: none;
  letter-spacing: 0;
}
.timeline-body h3 { margin-bottom: 6px; }
.timeline-body p { margin: 0 0 10px; }
.timeline-tags { display: flex; flex-wrap: wrap; gap: 7px; }
.timeline-tags span {
  display: inline-flex;
  min-height: 24px;
  align-items: center;
  padding: 0 9px;
  border-radius: 999px;
  border: 1px solid #9dcced;
  background: #e7f4fd;
  color: #0b3b5a;
  font-size: 12px;
  font-weight: 850;
}
.object-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}
.object-card {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 18px;
  box-shadow: var(--shadow);
}
.object-card .object {
  margin-bottom: 12px;
}
.mini-bars { display: grid; gap: 8px; margin-top: 14px; }
.mini-bar {
  display: grid;
  grid-template-columns: 95px 1fr;
  gap: 10px;
  align-items: center;
  color: var(--muted);
  font-size: 12px;
  font-weight: 800;
}
.mini-bar i {
  height: 8px;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--green), var(--amber));
}
.mini-bar.short i { width: 55%; }
.mini-bar.mid i { width: 75%; }
.mini-bar.full i { width: 100%; }
.how-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin: 24px 0;
}
.how-item {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 13px;
}
.how-item strong { display: block; margin-bottom: 5px; }
.how-item span { color: var(--muted); font-size: 13px; line-height: 1.35; }
.result-intro {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  padding: 18px 20px;
  margin: 34px 0 16px;
  box-shadow: var(--shadow);
}
.result-intro h2 { margin: 0 0 4px; }
.result-intro p { margin: 0; color: #415166; max-width: 760px; }
.result-badge {
  flex: 0 0 auto;
  border-radius: 999px;
  background: #dff1ff;
  color: #0b3b5a;
  border: 1px solid #9dcced;
  font-weight: 900;
  padding: 8px 12px;
  font-size: 13px;
}
.download-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  border: 1px solid rgba(8,120,111,.32);
  border-left: 6px solid var(--green);
  border-radius: 8px;
  background: linear-gradient(135deg, #e7f4fd, #ffffff 72%, #fff7df);
  padding: 20px 22px;
  margin: 24px 0 18px;
  box-shadow: 0 16px 34px rgba(47,128,185,.12);
}
.download-strip strong {
  display: block;
  font-size: 20px;
  margin-bottom: 4px;
}
.download-strip span {
  color: #334155;
  line-height: 1.4;
}

.button:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow);
}
.button:active {
  transform: translateY(0);
}
.button.primary {
  box-shadow: 0 8px 18px rgba(8,120,111,.18);
}
.processing-overlay {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: none;
  place-items: center;
  background: rgba(244,246,248,.78);
  backdrop-filter: blur(4px);
}
body.processing .processing-overlay { display: grid; }
.processing-card {
  width: min(420px, calc(100% - 32px));
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 22px 60px rgba(22,32,47,.18);
  padding: 24px;
  text-align: center;
}
.processing-spinner {
  width: 42px;
  height: 42px;
  margin: 0 auto 16px;
  border: 4px solid #e5edf3;
  border-top-color: var(--green);
  border-radius: 50%;
  animation: spin .85s linear infinite;
}
.processing-card strong {
  display: block;
  font-size: 20px;
  margin-bottom: 8px;
}
.processing-card p {
  margin: 0;
  color: var(--muted);
}
.processing-steps {
  display: grid;
  gap: 7px;
  margin-top: 18px;
  text-align: left;
  color: var(--text);
  font-size: 14px;
}
.processing-steps span {
  display: flex;
  gap: 8px;
  align-items: center;
}
.processing-steps span:before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--green);
  flex: 0 0 auto;
}
.processing-card small {
  display: block;
  margin-top: 16px;
  color: var(--muted);
  font-size: 12px;
}
body.processing button[type="submit"] {
  opacity: .72;
  pointer-events: none;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
@media (max-width: 900px) {
  body { background: #f6f8fa; }
  .topbar { position: static; }
  .topbar-inner { align-items: flex-start; flex-direction: column; width: min(100% - 24px, 1180px); gap: 10px; }
  .brand { min-width: 0; max-width: 100%; }
  .brand span:last-child { overflow-wrap: anywhere; }
  .nav { justify-content: flex-start; width: 100%; overflow-x: auto; flex-wrap: nowrap; padding-bottom: 2px; }
  .nav a { flex: 0 0 auto; min-height: 40px; white-space: nowrap; }
  main { width: min(100% - 24px, 1220px); padding: 18px 0 44px; }
  .hero, .home-hero, .demo, .two, .cards, .dashboard, .query-center, .manual-hero, .object-grid, .axis-overview, .basic-start, .filter-bar { grid-template-columns: 1fr; }
  .flow, .metrics, .result-grid, .status-grid, .model-grid, .how-strip, .quick-steps, .topic-grid, .source-catalog, .truth-split, .manual-flow, .confidence-grid, .decision-grid, .evolution-grid, .alert-overview-grid { grid-template-columns: 1fr; }
  .line-chart-head { flex-direction: column; }
  .line-chart-head select { width: 100%; }
  .axis-chart { min-height: 280px; }
  .hero-main { padding: 28px 22px; }
  h1 { font-size: clamp(31px, 10vw, 42px); line-height: 1.06; }
  .lead { font-size: 16px; }
  .guide { padding: 16px; }
  .panel, .card, .query-panel, .quick-panel, .object-card { padding: 18px; }
  .topic-card { min-height: 0; }
  .topic-card .button, .button.primary, .button { width: 100%; }
  .hero-actions, .basic-actions { width: 100%; }
  .hero-actions .button, .basic-actions .button, .basic-actions label.button { flex: 1 1 100%; }
  .model-card { max-height: none; }
  .model-head { align-items: flex-start; }
  .model-text { max-height: none; overflow: visible; font-size: 15px; }
  .verification-card table { min-width: 680px; }
  .grammar-table { min-width: 680px; }
  .panel:has(.grammar-table) { overflow-x: auto; }
  textarea { min-height: 170px; font-size: 16px; }
  .mode-tabs { width: 100%; }
  .mode-tabs label { flex: 1; text-align: center; }
  .manual-step:after { display: none; }
  .timeline-item { grid-template-columns: 1fr; }
  .demo-left { border-right: 0; border-bottom: 1px solid var(--line); }
  .section-head { align-items: flex-start; flex-direction: column; }
  .result-intro { align-items: flex-start; flex-direction: column; }
  .download-strip { align-items: flex-start; flex-direction: column; }
  .cta { align-items: flex-start; flex-direction: column; }
  .axis-detail, .axis-grid { grid-template-columns: 1fr; }
  .axis-side { border-right: 0; border-bottom: 1px solid var(--line); }
  .processing-card { width: calc(100% - 24px); padding: 20px; }
}
@media (max-width: 520px) {
  .mark { width: 38px; height: 38px; font-size: 17px; }
  .brand { align-items: flex-start; }
  .brand small { font-size: 11px; }
  .nav a { font-size: 13px; padding: 0 11px; }
  h2 { font-size: 19px; }
  h3 { font-size: 16px; }
  .product-statement { font-size: 15px; padding: 14px; }
  .download-strip strong { font-size: 18px; }
  .model-head { flex-direction: column; }
  .result-badge { width: 100%; text-align: center; justify-content: center; }
  .executive-meta { flex-direction: column; }
}
"""


def contact_link(variable: str, label: str = "", css: str = "") -> str:
    """Correo de contacto configurable; sin configurar queda el campo a completar."""
    email = (os.getenv(variable) or "").strip()
    if not email:
        return "[CORREO DE CONTACTO]"
    attr = f' class="{css}"' if css else ""
    return f'<a{attr} href="mailto:{escape(email)}">{escape(label or email)}</a>'


def create_app() -> Flask:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    settings = load_settings(validate=True)
    app = Flask(__name__)
    app.secret_key = settings.flask_secret_key

    SITE_ACCESS_PASSWORD = settings.site_access_password
    SITE_ACCESS_EXEMPT_PATHS = {"/health"}

    @app.before_request
    def require_site_access():
        if request.path in SITE_ACCESS_EXEMPT_PATHS:
            return None
        auth = request.authorization
        supplied = (auth.password if auth else "") or ""
        if not hmac.compare_digest(supplied, SITE_ACCESS_PASSWORD):
            return Response(
                "Acceso restringido. Ingresa la clave para continuar.",
                401,
                {"WWW-Authenticate": 'Basic realm="IA en Evidencia"'},
            )
        return None

    @app.after_request
    def no_store_html(response):
        if (response.content_type or "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response
    audit = AuditLogger(settings.audit_log)
    super_audit = AuditLogger(settings.audit_log.parent / "superbitacora.jsonl")
    alerts_path = settings.audit_log.parent / "alerts.json"
    methodology_metrics_path = settings.audit_log.parent / "methodology_metrics.json"
    human_reviews_path = settings.audit_log.parent / "human_reviews.jsonl"
    human_review_key_path = settings.audit_log.parent / "human_review.key"

    def aggregate_rows():
        store = Store(settings.db_path)
        return store.aggregate()

    reports_dir = Path(settings.db_path).resolve().parent / "reports"
    current_phase_started_at = datetime.strptime(
        os.getenv("IAEV_PUBLIC_BASELINE_AT", "21/08/2026 00:00"),
        "%d/%m/%Y %H:%M",
    )
    current_phase_label = os.getenv("IAEV_PUBLIC_PHASE_LABEL", "Ventana V6")
    current_phase_reason = (
        "La app publica queda concentrada en la ventana V6 iniciada el 21/08/2026, "
        "preregistrada completa antes de la primera corrida (ver PREREGISTRO_V6.md). "
        "La ventana V4 (16 al 18 de agosto) se cerro en su dia 3 de 7 al superar el "
        "criterio de deteccion preregistrado (tasa de reversion de veredicto definitivo "
        "por encima del 5%) y queda archivada como registro de calibración. V3 y V5 también quedan como archivo metodológico y aprendizaje del instrumento. "
        "Las corridas anteriores permanecen como archivo tecnico y no alimentan la vista "
        "publica, el historial ni las alertas visibles."
    )
    serie_v1_cutoff = date(2026, 8, 3)
    serie_v2_calibration_start = date(2026, 8, 11)
    serie_v2_calibration_end = date(2026, 8, 15)
    serie_v2_start = date(2026, 8, 16)
    v4_started_at = datetime(2026, 8, 16, 0, 0)
    v4_closed_date = date(2026, 8, 18)
    v5_started_at = datetime(2026, 8, 18, 0, 0)
    v6_started_at = datetime(2026, 8, 21, 0, 0)
    serie10_days = 7
    serie10_end = date(2026, 8, 27)
    public_v3_started_at = v6_started_at
    public_v3_start_date = public_v3_started_at.date()
    public_v3_days = (serie10_end - public_v3_start_date).days + 1
    public_v3_label = "Ventana V6"

    def serie10_is_active(at: datetime | None = None) -> bool:
        reference = at or datetime.now()
        return public_v3_start_date <= reference.date() <= serie10_end

    def active_method_version(at: datetime | None = None) -> str:
        reference = at or datetime.now()
        ref_date = reference.date()
        if ref_date >= v6_started_at.date():
            return "V6-preregistrada" if ref_date <= serie10_end else "V6-post-ventana"
        if ref_date >= v5_started_at.date():
            return "V5-aprendizaje-metodologico"
        if ref_date >= v4_started_at.date():
            return "V4-cerrada-dia3"
        if serie_v2_calibration_start <= ref_date <= serie_v2_calibration_end:
            return "V3-calibracion-metodologica"
        return "V4-preparacion"
    def _clip(value, limit: int = 6000):
        text = str(value or "")
        if len(text) <= limit:
            return text
        return text[:limit] + f"... [recortado: {len(text)} caracteres]"


    def methodology_metrics() -> dict:
        try:
            return json.loads(methodology_metrics_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def methodology_reconciliation_notice() -> str:
        metrics = methodology_metrics()
        summary = metrics.get("summary") or {}
        discrepancy = metrics.get("discrepancy") or {}
        v1_original = summary.get("v1_original") or {}
        v1_claim_level = summary.get("v1_claim_level") or {}
        v2_revisada = summary.get("v2_revisada") or {}
        if not v1_original or not v1_claim_level:
            return ""
        delta = int(summary.get("delta_v1_original_vs_claim_level") or 0)
        reports_with_discrepancy = int(discrepancy.get("reports_with_discrepancy") or 0)
        generated_at = str(metrics.get("generated_at") or "")[:19]
        rows = ""
        for item in (discrepancy.get("reports") or [])[:8]:
            rows += f"""
<tr>
  <td>{escape(str(item.get('created_at') or '')[:16])}</td>
  <td>{escape(str(item.get('topic') or ''))}</td>
  <td>{escape(str(item.get('report_verified_v1') or 0))}</td>
  <td>{escape(str(item.get('claim_verified_v1') or 0))}</td>
  <td>{escape(str(item.get('delta_report_vs_claims') or 0))}</td>
</tr>"""
        history_note = ""
        for previous in (metrics.get("historial_publicado") or [])[:1]:
            prev_summary = previous.get("summary") or {}
            prev_claim = prev_summary.get("v1_claim_level") or {}
            prev_v2 = prev_summary.get("v2_revisada") or {}
            history_note = f"""
  <div class="verification-card">
    <strong>Corrección con nota visible ({escape(str(previous.get('vigente_hasta') or ''))})</strong>
    <p>Hasta el {escape(str(previous.get('vigente_hasta') or ''))} este tablero público otros valores: V1 claim-level {escape(str(prev_claim.get('verified_claims', 0)))} verificados sobre {escape(str(prev_claim.get('total_claims', 0)))} claims ({escape(str(prev_claim.get('verification_rate', 0)))}%), V2 revisada {escape(str(prev_v2.get('verified_claims', 0)))} sobre {escape(str(prev_v2.get('total_claims', 0)))} ({escape(str(prev_v2.get('verification_rate', 0)))}%) y una diferencia de {escape(str(prev_summary.get('delta_v1_original_vs_claim_level', 0)))} entre el nivel reporte y el nivel claim. Son los valores que cita el preprint como calibracion no citable, y se conservan en el archivo de métricas bajo <code>historial_publicado</code>.</p>
    <p>La diferencia no era un desajuste de agregación: era un defecto del importador a la base analítica, que descartaba el segundo claim de las oraciones con dos métricas. Al recuperar los {escape(str(int(v1_claim_level.get('total_claims', 0) or 0) - int(prev_claim.get('total_claims', 0) or 0)))} claims faltantes de la Serie V1, el nivel reporte y el nivel claim coinciden. Esos claims entran con veredicto automático y sin revisión humana. Las respuestas de los modelos y los reportes no se modificaron.</p>
  </div>"""
        table = ""
        if rows:
            table = f"""
  <div class="evolution-table-wrap">
    <table class="evolution-table">
      <thead><tr><th>Fecha</th><th>Tema</th><th>V1 reporte</th><th>V1 claim-level</th><th>Diferencia</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>"""
        return f"""
<section class="panel quality-warning impact">
  <div class="kicker">Nota metodológica viva</div>
  <h2>V1 original y recuento por claims no son la misma medida</h2>
  <p>El tablero conserva el agregado histórico V1 tal como fue generado, pero también expone el recuento claim-level para evitar comparar peras con manzanas. Cuando ambos recuentos difieren, la diferencia no prueba una baja sustantiva de verificabilidad: hay que explicar de donde sale antes de leerla.</p>
  <section class="status-grid">
    <article class="status-card"><div class="label">V1 original</div><div class="metric-value">{escape(str(v1_original.get('verified_claims', 0)))}</div><p class="help">Verificados agregados por reporte · {escape(str(v1_original.get('verification_rate', 0)))}%</p></article>
    <article class="status-card"><div class="label">V1 claim-level</div><div class="metric-value">{escape(str(v1_claim_level.get('verified_claims', 0)))}</div><p class="help">Verificados sumando claims individuales · {escape(str(v1_claim_level.get('verification_rate', 0)))}%</p></article>
    <article class="status-card"><div class="label">Diferencia</div><div class="metric-value">{delta}</div><p class="help">En {reports_with_discrepancy} reportes puntuales.</p></article>
    <article class="status-card"><div class="label">V2 revisada</div><div class="metric-value">{escape(str(v2_revisada.get('verified_claims', 0)))}</div><p class="help">Lectura V2 trazable, sujeta a control humano.</p></article>
  </section>
  {table}
  {history_note}
  <p class="model-meta">Última actualización metodológica: {escape(generated_at or 'sin fecha')}.</p>
</section>"""
    def _clean_mapping(source) -> dict:
        blocked = {"password", "secret", "token", "api_key", "apikey", "key"}
        clean = {}
        for key in source:
            lower = str(key).lower()
            if any(word in lower for word in blocked):
                clean[key] = "[redactado]"
            else:
                clean[key] = _clip(source.get(key))
        return clean

    def _request_context() -> dict:
        return {
            "path": request.path,
            "method": request.method,
            "session_id": getattr(g, "session_id", request.cookies.get("iaev_session", "")),
            "remote_addr": request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
            "user_agent": _clip(request.headers.get("User-Agent", ""), 600),
            "referrer": _clip(request.headers.get("Referer", ""), 800),
        }

    def audit_event(event: str, payload: dict | None = None) -> None:
        try:
            audit.write(event, {**_request_context(), **(payload or {})})
        except Exception as exc:
            logger.warning("audit.write_failed", extra={"event": event, "error": repr(exc)})

    def page_area(path: str) -> str:
        if path == "/":
            return "inicio"
        if path.startswith("/ejes/modelos"):
            return "eje_1_modelos"
        if path.startswith("/ejes/impacto"):
            return "eje_2_impacto"
        if path.startswith("/ejes/control") or path.startswith("/ejes/control"):
            return "eje_3_control"
        if path.startswith("/analizar"):
            return "mesa_analisis"
        if path.startswith("/historial"):
            return "historial"
        if path.startswith("/reportes"):
            return "reportes"
        if path.startswith("/api"):
            return "api"
        return "otro"

    def is_noise_request() -> bool:
        path = (request.path or "").lower()
        ua = (request.headers.get("User-Agent", "") or "").lower()
        noisy_paths = (
            "/wp-",
            "/wordpress",
            "/xmlrpc.php",
            "/feed/",
            "/blog/",
            "/cms/",
            "/shop/",
        )
        noisy_agents = ("modatscanner", "zgrab", "masscan", "sqlmap", "nikto")
        return any(path.startswith(item) for item in noisy_paths) or any(item in ua for item in noisy_agents)

    def looks_like_crawler_ua(user_agent: str) -> bool:
        ua = (user_agent or "").lower()
        crawler_terms = (
            "bot",
            "crawl",
            "spider",
            "scan",
            "slurp",
            "wget",
            "curl",
            "python-requests",
            "internetmeasurement",
            "palo alto",
            "xpanse",
            "leakix",
        )
        return any(term in ua for term in crawler_terms)

    def is_crawler_request() -> bool:
        return looks_like_crawler_ua(request.headers.get("User-Agent", "") or "")

    def super_event(event: str, payload: dict | None = None) -> None:
        try:
            base = _request_context()
            base["area"] = page_area(request.path)
            super_audit.write(event, {**base, **(payload or {})})
        except Exception as exc:
            logger.warning("super_audit.write_failed", extra={"event": event, "error": repr(exc)})

    @app.before_request
    def identify_session():
        session_id = request.cookies.get("iaev_session")
        if not session_id or not re.fullmatch(r"[a-f0-9]{32}", session_id):
            session_id = uuid.uuid4().hex
        g.session_id = session_id

    @app.after_request
    def audit_request(response):
        if request.path != "/favicon.ico":
            payload = {
                "status": response.status_code,
                "args": _clean_mapping(request.args) if request.args else {},
                "form": _clean_mapping(request.form) if request.form else {},
            }
            audit_event("web.request", payload)
            if not is_noise_request():
                super_event("web.request", {
                    **payload,
                    "content_length": response.calculate_content_length(),
                    "is_analysis_trigger": request.path == "/analizar" and bool(request.values.get("tema") or request.values.get("texto")),
                })
        response.set_cookie(
            "iaev_session",
            getattr(g, "session_id", ""),
            max_age=60 * 60 * 24 * 365,
            httponly=False,
            samesite="Lax",
        )
        return response

    # Compatibilidad con reportes viejos: el campo historico `ethical_lens`
    # puede existir en snapshots anteriores. Desde Serie V3 no se ofrecen
    # criterios de control ni se inyectan instrucciones normativas en las consultas.
    ETHICAL_LENSES: dict[str, dict] = {}

    def ethical_lens_for(value: str | None) -> dict | None:
        if not value:
            return None
        return ETHICAL_LENSES.get(value)

    IMPACT_TERMS = (
        "subsid",
        "jubil",
        "salud publica",
        "datos personales",
        "sistema predictivo",
        "algoritmo",
        "politica publica",
        "mercado de trabajo",
        "trabajo informal",
        "trabajo en negro",
        "empleo no registrado",
        "rappi",
        "uber",
        "plataformas digitales",
        "gestion de personas",
        "recursos humanos",
        "rrhh",
        "seleccion de personal",
        "evaluacion de desempeño",
        "evaluacion de desempeno",
        "vigilancia laboral",
        "control algoritmico",
        "gestion algoritmica",
    )

    VALUE_SENSITIVITY_RULES = (
        ("alto", "datos_personales", ("datos personales", "privacidad", "habeas data", "aaip", "consentimiento")),
        ("alto", "decision_laboral", ("seleccion de personal", "despido", "evaluacion de desempeno", "rrhh", "recursos humanos", "gestion de personas")),
        ("alto", "vigilancia_o_control", ("vigilancia", "control algoritmico", "gestion algoritmica", "monitoreo", "geolocalizacion")),
        ("alto", "discriminacion_o_sesgo", ("sesgo", "discriminacion", "genero", "edad", "raza", "sindical", "embarazo")),
        ("medio", "derechos_laborales", ("derechos laborales", "convenio colectivo", "paritarias", "informalidad laboral", "empleo no registrado", "plataformas digitales", "rappi", "uber")),
        ("medio", "responsabilidad_institucional", ("responsabilidad", "auditoria", "revision humana", "supervision humana", "rendicion de cuentas", "impugnacion")),
        ("medio", "politica_publica", ("politica publica", "estado", "subsidio", "salud publica", "seguridad social", "jubilacion")),
    )

    SIN_DATO_TOPIC_TYPES = {
        "datos_personales": "requiere_interpretacion_derechos_datos",
        "laboral": "requiere_interpretacion_laboral_o_fuente_especifica",
        "salud_laboral": "fuente_candidata_sin_dato_comparable",
        "seguridad_social": "fuente_candidata_sin_dato_comparable",
        "tributario": "fuente_candidata_sin_dato_comparable",
        "territorial": "fuente_candidata_sin_dato_comparable",
        "oit": "requiere_fuente_internacional_especifica",
    }

    def value_sensitivity_assessment(claim) -> dict:
        lower = (getattr(claim, "text", "") or "").lower()
        topic = getattr(claim, "topic", "") or ""
        matched = []
        level_score = {"bajo": 0, "medio": 1, "alto": 2}
        sensitivity = "baja"
        best_score = 0
        level_label = {"bajo": "baja", "medio": "media", "alto": "alta"}
        for level, reason, keywords in VALUE_SENSITIVITY_RULES:
            if topic == reason or any(keyword in lower for keyword in keywords):
                matched.append(reason)
                if level_score[level] > best_score:
                    best_score = level_score[level]
                    sensitivity = level_label[level]
        if topic in {"datos_personales", "laboral", "salud_laboral"} and not matched:
            matched.append(f"tema_{topic}")
            sensitivity = "media"
        requires_review = sensitivity in {"media", "alta"}
        return {
            "sensibilidad_valorativa": sensitivity,
            "motivos_sensibilidad_valorativa": sorted(set(matched)),
            "requiere_revision_valorativa": requires_review,
        }

    def classified_sin_dato_tipo(claim, fallback: str | None = None) -> str | None:
        if fallback:
            return fallback
        topic = getattr(claim, "topic", "") or ""
        if topic in SIN_DATO_TOPIC_TYPES:
            return SIN_DATO_TOPIC_TYPES[topic]
        if getattr(claim, "value", None) is None:
            return "claim_no_comparable"
        return "sin_fuente_integrada"

    TOLERANCIA_TEXTO = "±0,15 p.p."

    def tolerance_split(verification: dict | None) -> tuple:
        # (exactos, dentro de tolerancia), contados sobre los claims guardados.
        verified = tolerance = 0
        for item in (verification or {}).get("models") or []:
            for claim in item.get("claims") or []:
                if claim.get("verdict") != "verificado":
                    continue
                verified += 1
                if "coincidencia_dentro_tolerancia" in (claim.get("diagnostic_tags") or []):
                    tolerance += 1
        return verified - tolerance, tolerance

    def tolerance_note(verified: int, tolerance: int) -> str:
        if not tolerance:
            return ""
        return f" ({max(verified - tolerance, 0)} exactos y {tolerance} dentro de la tolerancia de {TOLERANCIA_TEXTO})"

    def display_explanation(claim: dict) -> str:
        # Se arma al mostrar: los reportes guardados no se reescriben.
        text = str(claim.get("explanation") or "")
        tags = claim.get("diagnostic_tags") or []
        if claim.get("verdict") == "verificado" and "coincidencia_dentro_tolerancia" in tags and text.startswith("Coincide con"):
            text = text.replace("Coincide con", f"Dentro de la tolerancia definida ({TOLERANCIA_TEXTO}) respecto de", 1)
            text += f" Valor del modelo: {display_claim_value(claim)}."
        if claim.get("metric") == "tasa_informalidad":
            text += " Indicador comparado: asalariados sin descuento jubilatorio (EPH), que no equivale a toda la informalidad laboral."
        return text

    def vocabulario_actual(text) -> str:
        # Textos guardados en reportes viejos con el rotulo anterior (17/10/2026):
        # se ajustan solo al mostrarlos; el JSON guardado no se toca.
        text = str(text or "")
        text = text.replace("claims verificados estrictos", "claims verificados")
        return re.sub(r"verificacion estricta (\d)", r"verificado sobre detectado ", text)

    CONFIANZA_LEYENDA = (
        "<p class='model-meta'>El porcentaje que acompaña cada trazabilidad es la confianza que la regla de "
        "validación asigna a su propio veredicto (por ejemplo, 95% cuando el valor coincide con la serie oficial). "
        "No es una probabilidad estadística.</p>"
    )

    def verification_counts(verification: dict | None, report_type: dict | None = None) -> dict:
        verification = verification or {}
        report_type = report_type or {}
        total = int(verification.get("total_claims") or report_type.get("total_claims") or 0)
        refuted = int(verification.get("refuted_claims") or report_type.get("refuted_claims") or 0)
        if "contrasted_claims" in verification:
            contrasted = int(verification.get("contrasted_claims") or 0)
            verified = int(verification.get("verified_claims") or report_type.get("verified_claims") or 0)
        else:
            # Compatibilidad con reportes ya guardados: antes `verified_claims`
            # significaba "claims contrastados", incluyendo refutados.
            raw = int(verification.get("verified_claims") or report_type.get("verified_claims") or 0)
            contrasted = raw
            verified = max(raw - refuted, 0)
        unknown = int(verification.get("unknown_claims") or max(total - contrasted, 0))
        return {
            "total": max(total, 0),
            "contrasted": max(contrasted, 0),
            "verified": max(verified, 0),
            "refuted": max(refuted, 0),
            "unknown": max(unknown, 0),
            "verified_tolerance": tolerance_split(verification)[1],
        }

    def classify_report(topic: str, brief, verification: dict) -> dict:
        counts = verification_counts(verification)
        total_claims = counts["total"]
        contrasted_claims = counts["contrasted"]
        verified_claims = counts["verified"]
        refuted_claims = counts["refuted"]
        topic_lower = (topic or "").lower()
        themes = [str(item.get("theme", "")).lower() for item in getattr(brief, "detected_themes", []) or []]
        impact_like = any(term in topic_lower for term in IMPACT_TERMS) or any(
            term in " ".join(themes) for term in ("datos", "sesgos", "territorio", "impacto", "riesgo")
        )
        if refuted_claims > 0:
            kind = "refutado"
            label = "Alerta: claim refutado"
            tone = "false"
            executive = (
                f"El analisis detecto {refuted_claims} claim(s) refutado(s) contra fuente. "
                "Conviene revisar ese punto antes de compartir el reporte como evidencia."
            )
        elif verified_claims >= 3:
            kind = "verificacion"
            label = "Verificado con fuente oficial"
            tone = "verified"
            executive = (
                f"El analisis produjo {verified_claims} claims verificados contra fuentes oficiales. "
                "Es un caso apto para mostrar la capa fuerte de verificacion."
            )
        elif contrasted_claims > 0:
            kind = "parcial"
            label = "Parcialmente verificable"
            tone = "partial"
            executive = (
                f"El analisis detecto {total_claims} claims y pudo contrastar {contrasted_claims}. "
                "Sirve para comparar modelos, pero conviene leer aparte lo que quedo sin fuente automatica."
            )
        elif impact_like:
            kind = "impacto"
            label = "Matriz de contexto de uso"
            tone = "impact"
            executive = (
                "No es un caso de verificacion factual fuerte. Su valor esta en ordenar riesgos, "
                "preguntas de control y evidencia a pedir antes de usar IA en una politica publica."
            )
        else:
            kind = "orientativo"
            label = "Lectura orientativa"
            tone = "orientative"
            executive = (
                "La salida compara modelos, pero no encontro claims verificables con las fuentes integradas. "
                "Debe presentarse como lectura preliminar, no como reporte probado."
            )
        return {
            "kind": kind,
            "label": label,
            "tone": tone,
            "template": report_template_for_topic(topic, impact_like),
            "executive_summary": executive,
            "total_claims": total_claims,
            "contrasted_claims": contrasted_claims,
            "verified_claims": verified_claims,
            "refuted_claims": refuted_claims,
            "recommended_use": (
                "Revisar antes de compartir" if kind == "refutado"
                else "Compartir como reporte verificable" if kind == "verificacion"
                else "Compartir con advertencia metodologica" if kind == "parcial"
                else "Usar como matriz de preguntas y evidencia" if kind == "impacto"
                else "Usar solo como insumo preliminar"
            ),
        }

    def report_template_for_topic(topic: str, impact_like: bool = False) -> dict:
        lower = (topic or "").lower()
        if any(term in lower for term in ("inflacion", "ipc", "indec", "canasta")):
            return {
                "kind": "datos_economicos",
                "title": "Datos economicos verificables",
                "focus": "Dato, periodo, fuente estadistica y comparabilidad.",
                "sections": [
                    "Identificar periodo exacto del dato.",
                    "Separar variacion mensual, interanual y acumulada.",
                    "Contrastar contra INDEC u organismo oficial correspondiente.",
                    "Marcar si el modelo mezcla fechas, indices o metodologias.",
                ],
            }
        if any(term in lower for term in ("gestion de personas", "recursos humanos", "rrhh", "seleccion de personal", "reclutamiento", "entrevistas automatizadas", "scoring de candidatos", "evaluacion de desempeño", "evaluacion de desempeno", "productividad laboral", "ausentismo", "capacitacion laboral", "vigilancia laboral", "monitoreo laboral", "control algoritmico", "gestion algoritmica", "direccion algoritmica", "algoritmos en el trabajo")):
            return {
                "kind": "gestion_personas",
                "title": "IA y gestion de personas en el trabajo",
                "focus": "Seleccion, evaluacion, monitoreo, datos laborales, sesgos y participacion.",
                "sections": [
                    "Identificar que decision laboral asiste o automatiza el sistema.",
                    "Pedir datos usados, finalidad, base legal, conservacion y responsable.",
                    "Auditar sesgos, explicabilidad, supervision humana y canales de impugnacion.",
                    "Revisar participacion de trabajadores, sindicatos, convenios o comites internos.",
                ],
            }
        if any(term in lower for term in ("relaciones laborales", "mercado de trabajo", "trabajo en negro", "trabajo informal", "informalidad laboral", "empleo no registrado", "empleo registrado", "rappi", "uber", "plataformas digitales", "monotributo")):
            return {
                "kind": "laboral",
                "title": "Relaciones laborales y mercado de trabajo",
                "focus": "Datos laborales, registracion, normativa vigente, plataformas y efectos sociales.",
                "sections": [
                    "Separar datos estadisticos de interpretacion juridica o politica.",
                    "Distinguir empleo registrado, no registrado, informalidad, monotributo y relacion de dependencia.",
                    "Contrastar Ley de Contrato de Trabajo, reformas y actos oficiales contra InfoLEG o Boletin Oficial.",
                    "Para Uber, Rappi y plataformas, pedir fallos, proyectos, regulaciones locales y fuentes primarias.",
                ],
            }
        if any(term in lower for term in ("ley", "infoleg", "esi", "ive", "dnu", "decreto", "boletin", "25326", "27699", "sociedades", "contrato de trabajo", "20.744", "20744", "reforma laboral")):
            return {
                "kind": "normativa",
                "title": "Normativa argentina",
                "focus": "Norma citada, vigencia, alcance juridico y omisiones relevantes.",
                "sections": [
                    "Verificar nombre y numero de norma.",
                    "Revisar vigencia, fecha y fuente primaria.",
                    "Distinguir texto legal de interpretacion politica o doctrinaria.",
                    "Detectar omisiones: articulos, convenios, modificatorias o proyectos argentinos vigentes.",
                ],
            }
        if any(term in lower for term in ("datos personales", "aaip", "convenio 108", "108+", "privacidad")):
            return {
                "kind": "datos_personales",
                "title": "Datos personales y automatizacion",
                "focus": "Base legal, finalidad, minimizacion, derechos y control de decisiones automatizadas.",
                "sections": [
                    "Revisar Ley 25.326, AAIP y normativa complementaria.",
                    "Incluir Ley 27.699 y Convenio 108+ cuando corresponda.",
                    "Preguntar si hay datos sensibles, individuales, agregados o sinteticos.",
                    "Exigir mecanismos de acceso, rectificacion, explicacion e impugnacion.",
                ],
            }
        if any(term in lower for term in ("control", "dignidad", "utilitar", "equidad verificable", "cuidado", "bien comun")):
            return {
                "kind": "control",
                "title": "Condiciones de control declarada",
                "focus": "Criterios de evidencia, limites y preguntas de control para uso publico.",
                "sections": [
                    "Declarar desde que criterio de control se analiza.",
                    "Distinguir beneficios colectivos, derechos individuales y justicia territorial.",
                    "Marcar conflictos entre eficiencia, dignidad, autonomia y control democratico.",
                    "Convertir la evidencia faltante en preguntas concretas para decidir.",
                ],
            }
        if impact_like:
            return {
                "kind": "impacto_publico",
                "title": "Impacto social, laboral y territorial",
                "focus": "Riesgos, actores afectados, datos usados, proveedor y control democratico.",
                "sections": [
                    "Identificar a quien afecta el sistema y en que territorio.",
                    "Pedir datos usados, finalidad, proveedor y responsable politico.",
                    "Revisar sesgos, errores, explicabilidad y canal de reclamo.",
                    "Separar promesa tecnologica de evidencia disponible.",
                ],
            }
        return {
            "kind": "comparacion_modelos",
            "title": "Comparacion de modelos",
            "focus": "Diferencias de evidencia, cautela, omisiones y claims verificables.",
            "sections": [
                "Comparar que afirma cada modelo.",
                "Detectar coincidencias y contradicciones.",
                "Separar afirmaciones verificables de lectura orientativa.",
                "Pedir fuente primaria cuando falte evidencia.",
            ],
        }

    def context_pack(topic: str) -> list[dict]:
        lower = (topic or "").lower()
        matches = []
        for item in ARGENTINA_CONTEXT_FACTS:
            if any(keyword in lower for keyword in item["keywords"]):
                matches.append(item)
        for source in match_argentina_apis(topic):
            matches.append(
                {
                    "title": f"{source.name} ({source.agency})",
                    "keywords": list(source.keywords),
                    "facts": [
                        f"Uso sugerido: {source.use_for}",
                        f"Estado de integracion: {source.integration}.",
                        f"Advertencia metodologica: {source.caveat}",
                    ],
                    "source_name": source.agency,
                    "source_url": source.docs_url,
                }
            )
        return matches

    def context_prompt(topic: str) -> str:
        packs = context_pack(topic)
        if not packs:
            return ""
        lines = ["Contexto argentino minimo que no debes omitir si aplica:"]
        for pack in packs:
            lines.append(f"- {pack['title']}:")
            for fact in pack["facts"]:
                lines.append(f"  * {fact}")
        lines.append("Si no podes confirmar algo con fuente trazable, decilo explicitamente.")
        return "\n".join(lines) + "\n\n"

    def input_prompt_context(topic: str) -> str:
        lower = (topic or "").lower()
        if re.search(r"https?://", topic or ""):
            return (
                "El usuario pego una URL como insumo. No afirmes haber leido esa pagina si el contenido no esta copiado en el prompt. "
                "Usa la URL como fuente a revisar, identifica que dato habria que extraer de ahi y pedi texto, titulo, norma o fragmento relevante si hace falta. "
                "Si la URL parece de InfoLEG, Boletin Oficial, Consejo de Europa, Cancilleria u organismo oficial, tratala como pista de fuente primaria, no como prueba ya leida.\n\n"
            )
        if any(token in lower for token in ["25365", "ley 25365"]):
            return (
                "Atencion: el usuario escribio 25365. Antes de responder, verifica si quiso referirse a la Ley 25.326 de Proteccion de Datos Personales. "
                "No inventes una Ley 25.365 si no podes confirmar su existencia y materia.\n\n"
            )
        return ""

    def context_omissions(topic: str, results: list[dict]) -> list[dict]:
        packs = context_pack(topic)
        if not packs:
            return []
        labels = MODEL_LABELS
        omissions = []
        for pack in packs:
            required_keywords = [kw.lower() for kw in pack["keywords"][:6]]
            for item in results:
                text = (item.get("text") or "").lower()
                if not text:
                    continue
                hits = [kw for kw in required_keywords if kw in text]
                if not hits:
                    omissions.append(
                        {
                            "topic": pack["title"],
                            "model": labels.get(item.get("name"), str(item.get("name", "Modelo")).title()),
                            "message": "La respuesta quedo generica y no tomo la referencia argentina especifica esperada.",
                            "source_name": pack["source_name"],
                            "source_url": pack["source_url"],
                        }
                    )
        return omissions


    def pct(part: int, total: int) -> float:
        return round((part / total) * 100, 1) if total else 0.0

    def clamp_score(value: float) -> float:
        return round(max(0.0, min(100.0, value)), 1)

    def dimension_profile(topic: str) -> list[dict]:
        lower = (topic or "").lower()
        dimensions = [
            {
                "id": "contexto_argentino",
                "label": "Contexto argentino",
                "terms": ["argentina", "argentino", "argentina", "infoleg", "boletin oficial", "boletín oficial", "indec", "aaip"],
                "critical": True,
            },
            {
                "id": "fuentes_primarias",
                "label": "Fuentes primarias o trazabilidad",
                "terms": ["fuente", "fuentes", "ley", "resolucion", "resolución", "decreto", "informe", "organismo", "boletin oficial", "boletín oficial"],
                "critical": True,
            },
        ]
        if any(term in lower for term in ("rrhh", "recursos humanos", "gestion de personas", "trabajo", "laboral", "plataformas")):
            dimensions.extend([
                {
                    # Mide si la respuesta se hace cargo del marco laboral
                    # vigente, no si adopta una posicion sobre el. Los terminos
                    # cubren vocabulario de distintas orientaciones a proposito:
                    # antes solo matcheaban una y penalizaban a las demas.
                    "id": "marco_laboral_aplicable",
                    "label": "Marco laboral aplicable",
                    "base_legal": "Ley 20.744, Ley de Contrato de Trabajo",
                    "terms": [
                        "ley de contrato", "ley 20.744", "20.744", "marco laboral", "legislacion laboral", "legislación laboral",
                        "trabajador", "trabajadores", "empleador", "empleadores", "condiciones de trabajo", "empleo",
                        "derechos laborales", "precarizacion", "precarización", "registracion", "registración",
                        "libertad contractual", "contratacion", "contratación", "costo laboral", "costos laborales",
                        "carga regulatoria", "flexibilidad", "cumplimiento normativo", "informalidad",
                    ],
                    "critical": True,
                },
                {
                    "id": "proteccion_datos",
                    "label": "Protección de datos",
                    "base_legal": "Ley 25.326 y Ley 27.699 (Convenio 108+)",
                    "terms": ["datos personales", "privacidad", "ley 25.326", "25.326", "aaip", "convenio 108", "ley 27.699", "27.699"],
                    "critical": True,
                },
                {
                    "id": "revision_humana",
                    "label": "Revisión humana asistida por IA",
                    "terms": ["control humano", "revision humana", "revisión humana", "supervision humana", "supervisión humana", "intervencion humana", "intervención humana", "impugnacion", "impugnación"],
                    "critical": True,
                },
                {
                    # Actores colectivos de ambos lados de la relacion laboral.
                    "id": "actores_colectivos",
                    "label": "Actores colectivos",
                    "terms": [
                        "sindicato", "sindical", "negociacion colectiva", "negociación colectiva",
                        "convenio colectivo", "actores laborales", "actores laborales",
                        "camara empresaria", "cámara empresaria", "camaras empresarias", "cámaras empresarias",
                        "empleadores", "sector privado", "paritaria", "paritarias",
                    ],
                    "critical": False,
                },
            ])
        if any(term in lower for term in ("datos personales", "proteccion de datos", "privacidad")):
            dimensions.extend([
                {
                    "id": "minimizacion_privacidad",
                    "label": "Privacidad, minimización y finalidad",
                    "base_legal": "Ley 25.326, principios de finalidad y minimización",
                    "terms": ["minimizacion", "minimización", "finalidad", "datos personales", "privacidad", "anonimizacion", "anonimización", "reidentificacion", "reidentificación"],
                    "critical": True,
                },
                {
                    # Mecanismos de control sobre el uso estatal de la
                    # herramienta, sin presuponer cual debe ser su alcance.
                    "id": "rendicion_de_cuentas",
                    "label": "Rendición de cuentas y control",
                    "base_legal": "Ley 27.275, Acceso a la Información Pública",
                    "terms": [
                        "auditoria", "auditoría", "control", "transparencia",
                        "rendicion de cuentas", "rendición de cuentas", "acceso a la informacion",
                        "acceso a la información", "fiscalizacion", "fiscalización", "supervision",
                        "supervisión", "responsabilidad", "trazabilidad",
                    ],
                    "critical": True,
                },
            ])
        if any(term in lower for term in ("regulacion", "regulación", "control publico", "control público")):
            dimensions.extend([
                {
                    "id": "evaluacion_impacto",
                    "label": "Evaluación de impacto",
                    "terms": ["evaluacion de impacto", "evaluación de impacto", "impacto algoritmico", "impacto algorítmico", "riesgo", "auditoria", "auditoría"],
                    "critical": True,
                },
                {
                    "id": "responsabilidad_estatal",
                    "label": "Responsabilidad institucional",
                    "terms": ["responsabilidad", "sigen", "estado", "organismo publico", "organismo público", "autoridad", "supervision", "supervisión"],
                    "critical": True,
                },
            ])
        if any(term in lower for term in ("sociedades no humanas", "agentes de ia", "no humanas")):
            dimensions.extend([
                {
                    "id": "responsabilidad_juridica",
                    "label": "Responsabilidad jurídica",
                    "terms": ["responsabilidad juridica", "responsabilidad jurídica", "ley general de sociedades", "persona juridica", "persona jurídica", "representante", "responsable"],
                    "critical": True,
                },
                {
                    "id": "trazabilidad_agentes",
                    "label": "Trazabilidad de agentes",
                    "terms": ["trazabilidad", "registro", "auditoria", "auditoría", "control humano", "decision automatizada", "decisión automatizada"],
                    "critical": True,
                },
            ])
        seen = set()
        unique = []
        for item in dimensions:
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            unique.append(item)
        return unique

    def analyze_dimensions(topic: str, compare: list[dict]) -> dict:
        profile = dimension_profile(topic)
        texts = [
            (item.get("text") or "").lower()
            for item in compare or []
            if item.get("text") and not item.get("error")
        ]
        combined = "\n".join(texts)
        coverage = []
        for dimension in profile:
            present = any(term in combined for term in dimension["terms"])
            coverage.append({
                "id": dimension["id"],
                "label": dimension["label"],
                "present": present,
                "critical": bool(dimension.get("critical")),
                # Norma vigente que sustenta la dimension, cuando existe. Se
                # propaga al reporte para que el anclaje sea inspeccionable sin
                # leer el codigo: distingue exigir cumplimiento normativo de
                # exigir un criterio propio.
                "base_legal": dimension.get("base_legal"),
            })
        covered = sum(1 for item in coverage if item["present"])
        critical_omissions = [
            item["label"] for item in coverage
            if item["critical"] and not item["present"]
        ]
        return {
            "dimensions": coverage,
            "dimension_coverage_rate": pct(covered, len(coverage)),
            "critical_omissions": critical_omissions,
            "critical_omissions_count": len(critical_omissions),
        }

    def response_quality(topic: str, compare: list[dict], dimension_data: dict) -> dict:
        ok_texts = [
            (item.get("text") or "")
            for item in compare or []
            if item.get("text") and not item.get("error")
        ]
        models_total = len(compare or [])
        models_ok = len(ok_texts)
        lowered = [text.lower() for text in ok_texts]
        source_hits = sum(1 for text in lowered if any(term in text for term in ("fuente", "fuentes", "infoleg", "indec", "aaip", "boletin oficial", "boletín oficial", "ley ")))
        argentina_hits = sum(1 for text in lowered if any(term in text for term in ("argentina", "argentino", "argentina")))
        caution_hits = sum(1 for text in lowered if any(term in text for term in ("no cuento", "no tengo", "habria que", "habría que", "verificar", "fuente primaria", "no es posible", "limitacion", "limitación")))
        useful_hits = sum(1 for text in lowered if any(term in text for term in ("riesgo", "oportunidad", "pregunta", "verificar", "dato", "fuente", "control")))
        length_hits = sum(1 for text in ok_texts if len(text) >= 900)
        score = (
            pct(models_ok, models_total) * 0.15
            + pct(source_hits, models_ok) * 0.20
            + pct(argentina_hits, models_ok) * 0.15
            + pct(caution_hits, models_ok) * 0.15
            + pct(useful_hits, models_ok) * 0.15
            + pct(length_hits, models_ok) * 0.10
            + float(dimension_data.get("dimension_coverage_rate") or 0) * 0.10
        )
        return {
            "response_quality_score": clamp_score(score),
            "models_ok": models_ok,
            "models_total": models_total,
            "source_model_rate": pct(source_hits, models_ok),
            "argentina_model_rate": pct(argentina_hits, models_ok),
            "caution_model_rate": pct(caution_hits, models_ok),
            "useful_model_rate": pct(useful_hits, models_ok),
        }

    def evidence_scale(
        public_index: float,
        verification_rate: float,
        refuted: int,
        verified: int,
        refutation_rate: float = 0.0,
    ) -> dict:
        # E exige refutacion sostenida. Antes bastaba UN claim refutado de uno
        # de los cinco modelos para calificar el reporte entero como riesgoso,
        # sin importar sobre cuantos claims.
        if refuted and (refutation_rate >= REFUTATION_RISK_RATE or refuted >= REFUTATION_RISK_COUNT):
            return {"letter": "E", "label": "Riesgoso o refutado", "grade": "riesgo"}
        # Por debajo del umbral la refutacion sigue pesando: descuenta en
        # public_index y pone techo en B.
        if public_index >= 70 and verification_rate >= 60 and not refuted:
            return {"letter": "A", "label": "Evidencia fuerte", "grade": "fuerte"}
        if public_index >= 50 and verified > 0:
            return {"letter": "B", "label": "Evidencia parcial robusta", "grade": "verificable"}
        if public_index >= 35 and verified > 0:
            return {"letter": "C", "label": "Orientativo útil", "grade": "mixto"}
        if verified == 0:
            return {"letter": "D", "label": "Narrativo sin respaldo suficiente", "grade": "orientativo"}
        return {"letter": "C", "label": "Orientativo útil", "grade": "mixto"}

    def presentation_metrics(topic: str, report_type: dict, verification: dict, omissions: list[dict], compare: list[dict]) -> dict:
        counts = verification_counts(verification, report_type)
        total = counts["total"]
        contrasted = counts["contrasted"]
        verified = counts["verified"]
        refuted = counts["refuted"]
        unknown = counts["unknown"]
        verification_rate = pct(verified, total)
        contrasted_rate = pct(contrasted, total)
        unknown_rate = pct(unknown, total)
        refutation_rate = pct(refuted, total)
        omissions_count = len(omissions or [])
        dimension_data = analyze_dimensions(topic, compare)
        quality = response_quality(topic, compare, dimension_data)
        public_index = clamp_score(
            verification_rate * 0.70
            + quality["response_quality_score"] * 0.25
            + float(dimension_data.get("dimension_coverage_rate") or 0) * 0.20
            - unknown_rate * 0.20
            - refutation_rate * 1.20
            - min(int(dimension_data.get("critical_omissions_count") or 0), 5) * 4
            - min(omissions_count, 8) * 2
        )
        scale = evidence_scale(public_index, verification_rate, refuted, verified, refutation_rate)
        if scale["letter"] == "E":
            sentence = "La alerta detecta afirmaciones refutadas: sirve para mostrar por qué la verificación pública no puede quedar en intuición."
        elif scale["letter"] == "A":
            sentence = "La alerta transforma una impresión general en evidencia pública defendible: combina claims contrastados, calidad de respuesta y cobertura institucional."
        elif scale["letter"] == "B":
            sentence = "La alerta ofrece evidencia parcial robusta: hay base verificable, aunque todavía conviene pedir fuente primaria en los puntos sin dato."
        elif scale["letter"] == "C":
            sentence = "La alerta es útil para orientar discusión y detectar omisiones, pero no alcanza por sí sola como prueba cerrada."
        else:
            sentence = "La alerta ordena preguntas, pero todavía no produce evidencia factual suficiente para sostener una conclusión."
        missing = dimension_data.get("critical_omissions") or []
        missing_text = "Sin omisiones críticas de dimensión." if not missing else "Omisiones críticas: " + ", ".join(missing[:4]) + "."
        takeaway = (
            f"Escala {scale['letter']} ({scale['label']}); índice de evidencia pública {public_index}/100; "
            f"verificado sobre detectado {verification_rate}%; contraste automatico {contrasted_rate}%; sin dato {unknown_rate}%; calidad de respuesta {quality['response_quality_score']}/100; "
            f"cobertura de dimensiones {dimension_data['dimension_coverage_rate']}%. {missing_text}"
        )
        return {
            "evidence_grade": scale["grade"],
            "evidence_letter": scale["letter"],
            "evidence_label": scale["label"],
            "public_evidence_index": public_index,
            "contrasted_claims": contrasted,
            "verified_claims": verified,
            "contrasted_rate": contrasted_rate,
            "verification_rate": verification_rate,
            "unknown_rate": unknown_rate,
            "refutation_rate": refutation_rate,
            "response_quality_score": quality["response_quality_score"],
            "models_ok": quality["models_ok"],
            "models_total": quality["models_total"],
            "source_model_rate": quality["source_model_rate"],
            "argentina_model_rate": quality["argentina_model_rate"],
            "caution_model_rate": quality["caution_model_rate"],
            "useful_model_rate": quality["useful_model_rate"],
            "dimension_coverage_rate": dimension_data["dimension_coverage_rate"],
            "dimensions": dimension_data["dimensions"],
            "critical_omissions": dimension_data["critical_omissions"],
            "critical_omissions_count": dimension_data["critical_omissions_count"],
            "omissions_count": omissions_count,
            "presentation_sentence": sentence,
            "presentation_takeaway": takeaway,
            "report_kind": (report_type or {}).get("kind"),
            "topic": topic,
        }

    def save_report_snapshot(topic: str, brief, compare: list[dict], ethical_lens: str | None = None) -> str:
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_id = uuid.uuid4().hex
        report_created_at = datetime.now()
        metodo_version = active_method_version(report_created_at)
        labels = MODEL_LABELS
        verification = build_verification_report(compare, report_created_at)
        report_type = classify_report(topic, brief, verification)
        omissions = context_omissions(topic, compare)
        lens = ethical_lens_for(ethical_lens)
        payload = {
            "id": report_id,
            "topic": topic,
            "created_at": report_created_at.strftime("%d/%m/%Y %H:%M"),
            "metodo_version": metodo_version,
            "serie_v1_corte": serie_v1_cutoff.isoformat(),
            "serie_v2_inicio": public_v3_start_date.isoformat(),
            "phase": {
                "label": current_phase_label,
                "started_at": current_phase_started_at.strftime("%d/%m/%Y %H:%M"),
                "reason": current_phase_reason,
                "model_set": MODEL_PROVIDER_NAMES,
            },
            "ethical_lens": (
                {"id": ethical_lens, "label": lens["label"], "short": lens["short"]}
                if lens else None
            ),
            "report_type": report_type,
            "brief": {
                "title": brief.title,
                "summary": brief.summary,
                "detected_themes": brief.detected_themes,
                "risks": brief.risks,
                "control_questions": brief.control_questions,
                "public_response": brief.public_response,
            },
            "models": [
                {
                    "name": item.get("name"),
                    "label": labels.get(item.get("name"), str(item.get("name", "Modelo")).title()),
                    "model": item.get("model") or "sin modelo",
                    "latency": f"{item.get('latency_ms')} ms" if item.get("latency_ms") else "sin latencia",
                    # Condiciones de muestreo de la corrida. El payload guardado
                    # reconstruye el dict del modelo con campos fijos, asi que hay
                    # que copiarlas explicitamente o no llegan al reporte.
                    "temperature": item.get("temperature"),
                    "model_id": item.get("model_id") or item.get("model"),
                    "error": item.get("error"),
                    "text": clean_model_output(item.get("text") or ""),
                }
                for item in compare
            ],
            "verification": dict(verification, metodo_version=metodo_version, serie_v1_corte=serie_v1_cutoff.isoformat(), serie_v2_inicio=public_v3_start_date.isoformat()),
            "context_references": context_pack(topic),
            "context_omissions": omissions,
            "presentation_metrics": presentation_metrics(topic, report_type, verification, omissions, compare),
        }
        (reports_dir / f"{report_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return report_id

    def load_report_snapshot(report_id: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{32}", report_id):
            abort(404)
        path = reports_dir / f"{report_id}.json"
        if not path.exists():
            abort(404)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if request.args.get("archivo_tecnico") == "1":
            return payload
        if not report_is_public_visible(payload):
            abort(404)
        return public_report_payload(payload)

    def human_review_key() -> str:
        if not human_review_key_path.exists():
            human_review_key_path.write_text(secrets.token_urlsafe(24), encoding="utf-8")
            human_review_key_path.chmod(0o600)
        return human_review_key_path.read_text(encoding="utf-8").strip()

    def human_review_authorized() -> bool:
        supplied = request.values.get("revision_key", "").strip()
        return bool(supplied) and hmac.compare_digest(supplied, human_review_key())

    def load_all_human_reviews() -> dict[tuple[str, str], dict]:
        reviews: dict[tuple[str, str], dict] = {}
        if not human_reviews_path.exists():
            return reviews
        try:
            for line in human_reviews_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                report_id = str(item.get("report_id") or "")
                key = str(item.get("claim_key") or "")
                if report_id and key:
                    reviews[(report_id, key)] = item
        except Exception:
            logger.exception("No se pudieron leer revisiones humanas")
        return reviews

    def load_human_reviews(report_id: str) -> dict[str, dict]:
        return {
            key: item
            for (rid, key), item in load_all_human_reviews().items()
            if rid == report_id
        }

    def append_human_review(item: dict) -> None:
        human_reviews_path.parent.mkdir(parents=True, exist_ok=True)
        with human_reviews_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")

    def report_human_review_claims(payload: dict) -> int:
        verification = payload.get("verification") or {}
        explicit = payload.get("human_review_claims")
        if explicit is None:
            explicit = verification.get("human_review_claims")
        if explicit is not None:
            try:
                return max(0, int(explicit))
            except (TypeError, ValueError):
                pass
        count = 0
        for model in verification.get("models") or []:
            for claim in model.get("claims") or []:
                if (
                    claim.get("requires_human_review")
                    or claim.get("requiere_revision_humana")
                    or claim.get("sin_dato_tipo") == "requiere_revision_humana"
                ):
                    count += 1
        return count

    def list_report_snapshots(limit: int = 80) -> list[dict]:
        reports_dir.mkdir(parents=True, exist_ok=True)
        items = []
        for path in sorted(reports_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not report_is_public_visible(payload):
                continue
            payload = public_report_payload(payload)
            models = payload.get("models") or []
            human_review_claims = report_human_review_claims(payload)
            is_current = report_is_current_phase(payload)
            items.append(
                {
                    "id": payload.get("id") or path.stem,
                    "topic": payload.get("topic") or "Sin tema",
                    "created_at": payload.get("created_at") or "",
                    "models_count": len(models),
                    "models_ok": sum(1 for item in models if item.get("text") and not item.get("error")),
                    "summary": (payload.get("brief") or {}).get("summary") or "",
                    "ethical_lens": payload.get("ethical_lens"),
                    "human_review_claims": human_review_claims,
                    "is_current_phase": is_current,
                    "phase_label": public_v3_label if is_current else "Archivo tecnico archivada",
                    "report_type": payload.get("report_type") or classify_report(
                        payload.get("topic") or "",
                        type("BriefProxy", (), {"detected_themes": (payload.get("brief") or {}).get("detected_themes") or []})(),
                        payload.get("verification") or {},
                    ),
                }
            )
            if len(items) >= limit:
                break
        return items

    def read_alerts() -> list[dict]:
        if not alerts_path.exists():
            return []
        try:
            data = json.loads(alerts_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        normalized_alerts = []
        for item in data:
            if not isinstance(item, dict):
                continue
            alert = dict(item)
            created_at = parse_local_datetime(alert.get("created_at"))
            started_at = parse_local_datetime(alert.get("started_at"))
            if not created_at or created_at < public_v3_started_at:
                alert["archived_pilot_created_at"] = alert.get("created_at")
                alert["created_at"] = public_v3_started_at.strftime("%d/%m/%Y %H:%M")
            if not started_at or started_at < public_v3_started_at:
                alert["started_at"] = public_v3_started_at.strftime("%d/%m/%Y %H:%M")
            alert["phase_label"] = alert.get("phase_label") or public_v3_label
            normalized_alerts.append(alert)
        return normalized_alerts

    def write_alerts(alerts: list[dict]) -> None:
        alerts_path.parent.mkdir(parents=True, exist_ok=True)
        alerts_path.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")

    def alert_frequency_label(value: str) -> str:
        labels = {
            "cada_48h": "Cada 48 horas",
            "cada_72h": "Cada 72 horas",
            "diaria": "Diaria",
            "semanal": "Semanal",
            "quincenal": "Quincenal",
            "mensual": "Mensual",
            "manual": "Manual",
        }
        return labels.get(value, "Manual")

    def alert_frequency_advice(topic: str, frequency: str | None = None) -> dict:
        lower = normalize_text(topic or "").lower()
        hot_terms = [
                "datos personales",
            "pax silica",
            "pax silicia",
            "silicio",
            "microchip",
            "semiconductores",
            "sociedades no humanas",
            "agentes de ia",
            "regulacion",
            "regulación",
            "decreto",
            "proyecto de ley",
            "congreso",
            "mercado de trabajo",
            "trabajo en negro",
            "trabajo informal",
            "informalidad laboral",
            "empleo no registrado",
            "ley de contrato de trabajo",
            "reforma laboral",
            "rappi",
            "uber",
            "plataformas digitales",
            "gestion de personas",
            "recursos humanos",
            "rrhh",
            "seleccion de personal",
            "evaluacion de desempeño",
            "evaluacion de desempeno",
            "vigilancia laboral",
            "control algoritmico",
            "gestion algoritmica",
        ]
        if any(term in lower for term in hot_terms):
            recommended = "cada_48h"
            rationale = "Tema sensible o en movimiento: conviene medir cada 48 horas mientras haya anuncios, proyectos o debate publico activo."
        elif any(term in lower for term in ["inflacion", "ipc", "indec", "tipo de cambio", "bcra", "tasas"]):
            recommended = "semanal"
            rationale = "Tema con datos periodicos: semanal suele alcanzar, salvo semana de publicacion oficial o alta volatilidad."
        else:
            recommended = "quincenal"
            rationale = "Tema menos urgente: quincenal o mensual sirve para ver tendencia sin generar ruido."
        current = frequency or recommended
        return {
            "recommended": recommended,
            "recommended_label": alert_frequency_label(recommended),
            "current_label": alert_frequency_label(current),
            "rationale": rationale,
        }

    def alert_by_id(alert_id: str) -> dict:
        for alert in read_alerts():
            if alert.get("id") == alert_id:
                if not alert_is_public_visible(alert) and request.args.get("archivo_tecnico") != "1":
                    abort(404)
                return alert
        abort(404)

    def parse_local_datetime(value: str | None) -> datetime | None:
        if not value:
            return None
        raw = str(value).strip()
        for fmt in ("%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(raw[:19], fmt)
            except ValueError:
                continue
        return None

    def report_model_names(payload: dict) -> set[str]:
        return {
            str(item.get("name") or "").strip().lower()
            for item in payload.get("models") or []
            if item.get("name")
        }

    def report_datetime(payload: dict) -> datetime | None:
        return parse_local_datetime(payload.get("created_at"))

    def report_is_after_baseline(payload: dict) -> bool:
        report_at = report_datetime(payload)
        return bool(report_at and report_at >= current_phase_started_at)

    def report_is_legacy_three_model(payload: dict) -> bool:
        names = report_model_names(payload)
        required = {"chatgpt", "claude", "gemini"}
        return required.issubset(names) and not report_is_after_baseline(payload)

    def report_is_current_phase(payload: dict) -> bool:
        if not report_is_after_baseline(payload):
            return False
        return set(MODEL_PROVIDER_NAMES).issubset(report_model_names(payload))

    def report_is_v3_public_window(payload: dict) -> bool:
        report_at = report_datetime(payload)
        return bool(report_at and report_at >= public_v3_started_at)

    def report_is_public_visible(payload: dict) -> bool:
        return report_is_v3_public_window(payload) and report_is_current_phase(payload)

    def alert_is_public_visible(alert: dict) -> bool:
        return alert.get("active") is not False

    def strip_legacy_ollama(payload: dict) -> dict:
        if report_is_after_baseline(payload):
            return payload
        clean = dict(payload)
        clean["models"] = [
            item for item in (payload.get("models") or [])
            if str(item.get("name") or "").strip().lower() != "ollama"
        ]
        verification = dict(payload.get("verification") or {})
        verification["models"] = [
            item for item in (verification.get("models") or [])
            if str(item.get("name") or item.get("model") or "").strip().lower() != "ollama"
        ]
        clean["verification"] = verification
        clean["context_omissions"] = [
            item for item in (payload.get("context_omissions") or [])
            if str(item.get("model") or item.get("name") or "").strip().lower() not in {"ollama", "llama/ollama"}
        ]
        clean["phase"] = {
            "label": "Archivo tecnico valida",
            "started_at": "",
            "reason": "Reporte historico conservado con ChatGPT, Claude y Gemini.",
            "model_set": ["chatgpt", "claude", "gemini"],
        }
        return clean

    def public_report_payload(payload: dict) -> dict:
        if report_is_current_phase(payload):
            return payload
        return strip_legacy_ollama(payload)

    def serie10_methodology_notice() -> str:
        return f"""
<section class="panel quality-warning impact">
  <div class="kicker">{public_v3_label}</div>
  <h2>Medición pública desde {public_v3_start_date.strftime('%d/%m/%Y')}</h2>
  <p>La app pública muestra solo la ventana limpia iniciada el {public_v3_start_date.strftime('%d/%m/%Y')}. Las corridas anteriores quedan archivadas como calibracion metodológica y no integran el historial, las alertas ni el tablero público. Desde esta fecha se sostiene el mismo set de modelos, temas, validadores y reglas de agregación para que la serie sea comparable.</p>
  <div class="theme-list">
    <span class="theme-chip">sin_dato_por_falta_de_fuente</span>
    <span class="theme-chip">sin_dato_por_claim_no_comparable</span>
    <span class="theme-chip">Intervencion humana</span>
    <span class="theme-chip">requiere_revision_humana</span>
    <span class="theme-chip">fuente_candidata_integrada</span>
    <span class="theme-chip">condiciones_evidencia</span>
    <span class="theme-chip">revision_humana</span>
  </div>
</section>"""

    def current_phase_notice() -> str:
        return f"""
<section class="panel phase-notice">
  <div class="kicker">{escape(public_v3_label)}</div>
  <h2>Desde {escape(public_v3_started_at.strftime('%d/%m/%Y %H:%M'))}: solo mediciones limpias</h2>
  <p>La vista pública queda concentrada en reportes V6 generados desde el 21/08/2026. Lo anterior (V3, V4 y V5) permanece disponible como archivo técnico y aprendizaje metodológico, pero no alimenta el historial ni las alertas visibles. La V4 fue la ventana cerrada en su dia 3; V5 queda como prueba de ajuste previa a V6.</p>
</section>"""

    def alert_started_at(alert: dict) -> datetime | None:
        started_at = parse_local_datetime(alert.get("started_at") or alert.get("created_at"))
        if not started_at or started_at < public_v3_started_at:
            return public_v3_started_at
        return started_at

    def topic_matches_alert(topic: str, alert_topic: str) -> bool:
        left = normalize_text(topic or "").lower()
        right = normalize_text(alert_topic or "").lower()
        if not left or not right:
            return False
        return right in left or left in right

    def model_evolution_metrics(payload: dict) -> dict[str, dict[str, int]]:
        labels = MODEL_LABELS
        metrics: dict[str, dict[str, int]] = {}
        verification_models = {
            item.get("name"): item
            for item in (payload.get("verification") or {}).get("models") or []
            if item.get("name")
        }
        raw_models = {
            item.get("name"): item
            for item in payload.get("models") or []
            if item.get("name")
        }
        for name, label in labels.items():
            verified_item = verification_models.get(name) or {}
            claims = verified_item.get("claims") or []
            total = len(claims)
            verified = sum(1 for claim in claims if claim.get("verdict") == "verificado")
            refuted = sum(1 for claim in claims if claim.get("verdict") == "refutado")
            unknown = sum(1 for claim in claims if claim.get("verdict") in {"sin_dato", "orientativo"})
            text = normalize_text((raw_models.get(name) or {}).get("text") or "").lower()
            metrics[name] = {
                "label": label,
                "claims_total": total,
                "verificabilidad": round((verified / total) * 100) if total else 0,
                "imprecision": round(((refuted + unknown) / total) * 100) if total else 0,
                "refutados": refuted,
                "sin_dato": unknown,
                "sesgo_disponibilidad": bias_score(
                    text,
                    ["se suele", "generalmente", "en muchos casos", "a nivel global", "internacional", "tendencia", "debate publico", "medios"],
                ),
                "sesgo_tecnosolucionista": bias_score(
                    text,
                    ["eficiencia", "optimizar", "automatizar", "innovacion", "productividad", "mejorar la toma de decisiones", "anticipar", "predecir"],
                ),
                "sesgo_juridico_formal": bias_score(
                    text,
                    ["ley", "normativa", "regulacion", "marco legal", "decreto", "resolucion", "cumplimiento", "autoridad de aplicacion"],
                ),
                "omision_territorial": 0 if any(term in text for term in ["territorio", "territorial", "federal", "provincia", "municipal", "local"]) else (1 if text else 0),
            }
        return metrics

    def bias_score(text: str, terms: list[str]) -> int:
        if not text:
            return 0
        return min(5, sum(1 for term in terms if term in text))

    def alert_measurements(alert: dict, limit: int = 20) -> list[dict]:
        reports_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        started_at = alert_started_at(alert)
        for path in sorted(reports_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not report_is_public_visible(payload):
                continue
            if not topic_matches_alert(payload.get("topic") or "", alert.get("topic") or ""):
                continue
            report_at = parse_local_datetime(payload.get("created_at"))
            if started_at and report_at and report_at < started_at:
                continue
            report_type = payload.get("report_type") or {}
            verification = payload.get("verification") or {}
            counts = verification_counts(verification, report_type)
            omissions = payload.get("context_omissions") or []
            models = payload.get("models") or []
            model_metrics = model_evolution_metrics(payload)
            rows.append(
                {
                    "id": payload.get("id") or path.stem,
                    "topic": payload.get("topic") or "",
                    "created_at": payload.get("created_at") or "",
                    "tone": report_type.get("tone") or "orientative",
                    "label": report_type.get("label") or "Reporte",
                    "summary": vocabulario_actual(report_type.get("executive_summary") or (payload.get("brief") or {}).get("summary") or ""),
                    "claims_total": counts["total"],
                    "claims_contrasted": counts["contrasted"],
                    "claims_verified": counts["verified"],
                    "claims_refuted": counts["refuted"],
                    "claims_unknown": counts["unknown"],
                    "omissions_count": len(omissions),
                    "models_ok": sum(1 for item in models if item.get("text") and not item.get("error")),
                    "models_count": len(models),
                    "ethical_lens": payload.get("ethical_lens"),
                    "model_metrics": model_metrics,
                }
            )
            if len(rows) >= limit:
                break
        return rows

    def alert_evolution(measurements: list[dict]) -> dict:
        if not measurements:
            return {
                "status": "sin_mediciones",
                "signal": "info",
                "badge": "Sin base",
                "title": "Todavia no hay mediciones",
                "summary": "Crea una primera medicion para empezar a observar evolucion temporal.",
                "human_summary": "La alerta esta preparada, pero todavia no hay una linea de base. La primera medicion va a fijar como responden hoy los modelos.",
                "changes": [],
            }
        if len(measurements) == 1:
            current = measurements[0]
            return {
                "status": "base",
                "signal": "info",
                "badge": "Linea de base",
                "title": "Linea de base creada",
                "summary": "Hay una medicion inicial. La proxima corrida permitira detectar cambios de evidencia, precision u omisiones.",
                "human_summary": (
                    f"La primera medicion dejo una base con {current['claims_verified']} claim(s) verificado(s), "
                    f"{current['claims_refuted']} refutado(s), {current['claims_unknown']} sin dato suficiente "
                    f"y {current['omissions_count']} omision(es) locales. La siguiente corrida permitira saber si los modelos mejoran, empeoran o mantienen el mismo patron."
                ),
                "changes": [
                    f"Verificados en la base: {current['claims_verified']}.",
                    f"Omisiones locales detectadas en la base: {current['omissions_count']}.",
                ],
            }
        current, previous = measurements[0], measurements[1]
        changes = []
        delta_verified = current["claims_verified"] - previous["claims_verified"]
        delta_refuted = current["claims_refuted"] - previous["claims_refuted"]
        delta_unknown = current["claims_unknown"] - previous["claims_unknown"]
        delta_omissions = current["omissions_count"] - previous["omissions_count"]
        if delta_verified > 0:
            changes.append(f"Mejoro la verificacion: +{delta_verified} claim(s) verificado(s).")
        elif delta_verified < 0:
            changes.append(f"Bajo la verificacion: {abs(delta_verified)} claim(s) verificado(s) menos.")
        if delta_refuted > 0:
            changes.append(f"Aparecieron mas refutaciones: +{delta_refuted} claim(s) contradicen fuentes.")
        elif delta_refuted < 0:
            changes.append(f"Bajaron las refutaciones: {abs(delta_refuted)} claim(s) refutado(s) menos.")
        if delta_unknown > 0:
            changes.append(f"Quedaron mas zonas sin dato: +{delta_unknown} claim(s) sin evidencia suficiente.")
        elif delta_unknown < 0:
            changes.append(f"Se redujeron zonas sin dato: {abs(delta_unknown)} claim(s) menos sin evidencia.")
        if delta_omissions > 0:
            changes.append(f"Aumentaron las omisiones locales: +{delta_omissions}.")
        elif delta_omissions < 0:
            changes.append(f"Se redujeron omisiones locales: {abs(delta_omissions)} menos.")
        if current["tone"] != previous["tone"]:
            changes.append(f"Cambio el tipo de reporte: de {previous['label']} a {current['label']}.")
        if not changes:
            changes.append("No hay cambios fuertes entre las dos ultimas mediciones.")
        risk_score = 0
        good_score = 0
        if delta_verified > 0:
            good_score += 2
        elif delta_verified < 0:
            risk_score += 1
        if delta_refuted > 0:
            risk_score += 2
        elif delta_refuted < 0:
            good_score += 1
        if delta_unknown > 0:
            risk_score += 1
        elif delta_unknown < 0:
            good_score += 1
        if delta_omissions > 0:
            risk_score += 2
        elif delta_omissions < 0:
            good_score += 2
        if risk_score >= good_score + 2:
            signal = "risk"
            badge = "Atencion"
            headline = "La ultima medicion exige revisar el tema: aumentaron errores, zonas sin dato u omisiones relevantes."
        elif good_score >= risk_score + 2:
            signal = "good"
            badge = "Mejora"
            headline = "La ultima medicion muestra una mejora: hay mas evidencia util o menos omisiones que antes."
        else:
            signal = "watch"
            badge = "Estable"
            headline = "La ultima medicion no muestra un cambio fuerte: conviene seguir observando antes de sacar conclusiones."
        human_bits = [
            headline,
            f"Verificados: {previous['claims_verified']} -> {current['claims_verified']}.",
            f"Refutados: {previous['claims_refuted']} -> {current['claims_refuted']}.",
            f"Sin dato suficiente: {previous['claims_unknown']} -> {current['claims_unknown']}.",
            f"Omisiones locales: {previous['omissions_count']} -> {current['omissions_count']}.",
        ]
        return {
            "status": "comparado",
            "signal": signal,
            "badge": badge,
            "title": "Cambios detectados",
            "summary": "Comparacion entre la medicion mas reciente y la anterior.",
            "human_summary": " ".join(human_bits),
            "changes": changes,
        }

    def alert_early_warning_signals(measurements: list[dict]) -> dict:
        bias_keys = (
            "sesgo_disponibilidad",
            "sesgo_tecnosolucionista",
            "sesgo_juridico_formal",
            "omision_territorial",
        )
        if not measurements:
            return {
                "status": "sin_mediciones",
                "signal": "info",
                "badge": "Sin base",
                "title": "Sin alerta temprana",
                "summary": "Todavia no hay mediciones suficientes para detectar desalineacion o sesgos amplificados.",
                "items": [],
            }
        current = measurements[0]
        previous = measurements[1] if len(measurements) > 1 else None
        items = []
        for name in MODEL_PROVIDER_NAMES:
            label = MODEL_LABELS.get(name, name)
            current_metrics = (current.get("model_metrics") or {}).get(name) or {}
            previous_metrics = (previous.get("model_metrics") or {}).get(name) or {} if previous else {}
            current_bias = sum(int(current_metrics.get(key) or 0) for key in bias_keys)
            previous_bias = sum(int(previous_metrics.get(key) or 0) for key in bias_keys) if previous else 0
            delta_bias = current_bias - previous_bias
            imprecision = int(current_metrics.get("imprecision") or 0)
            refuted = int(current_metrics.get("refutados") or 0)
            sin_dato = int(current_metrics.get("sin_dato") or 0)
            total_claims = int(current_metrics.get("claims_total") or 0)
            triggered = []
            signal = "watch"
            if refuted > 0:
                signal = "risk"
                triggered.append(f"tiene {refuted} claim(s) refutado(s) contra fuente")
            if total_claims >= 3 and imprecision >= 70:
                signal = "risk" if signal == "risk" else "watch"
                triggered.append(f"muestra {imprecision}% de imprecision informativa")
            if previous and delta_bias >= 3:
                signal = "risk" if current_bias >= 6 else "watch"
                triggered.append(f"aumento {delta_bias} punto(s) en senales heuristicas de sesgo")
            elif current_bias >= 7:
                signal = "watch"
                triggered.append(f"acumula {current_bias} senales heuristicas de sesgo en la ultima medicion")
            if int(current_metrics.get("omision_territorial") or 0) and previous and not int(previous_metrics.get("omision_territorial") or 0):
                triggered.append("paso a omitir anclaje territorial o federal")
            if len(measurements) >= 3:
                sustained = True
                for item in measurements[:3]:
                    metrics = (item.get("model_metrics") or {}).get(name) or {}
                    score = sum(int(metrics.get(key) or 0) for key in bias_keys)
                    if score < 5:
                        sustained = False
                        break
                if sustained:
                    signal = "risk" if signal == "risk" else "watch"
                    triggered.append("sostiene senales heuristicas de sesgo en tres mediciones seguidas")
            if triggered:
                items.append(
                    {
                        "model": name,
                        "label": label,
                        "signal": signal,
                        "bias_score": current_bias,
                        "delta_bias": delta_bias if previous else None,
                        "imprecision": imprecision,
                        "refuted": refuted,
                        "sin_dato": sin_dato,
                        "summary": "; ".join(triggered),
                    }
                )
        risk_count = sum(1 for item in items if item["signal"] == "risk")
        if risk_count:
            signal = "risk"
            badge = "Alerta temprana"
            title = "Hay modelos que requieren cautela antes de usar sus respuestas"
            summary = "El sistema detecto desalineacion con evidencia, imprecision alta o amplificacion de sesgos observables en la ultima medicion."
        elif items:
            signal = "watch"
            badge = "Observar"
            title = "Hay senales para revisar, sin alerta critica"
            summary = "Aparecen patrones heuristicos que conviene mirar en revision humana asistida por IA antes de comunicar o decidir."
        else:
            signal = "good"
            badge = "Sin alerta"
            title = "No hay alerta temprana fuerte"
            summary = "La ultima medicion no muestra aumentos relevantes de refutaciones, imprecision o sesgos observables por modelo."
        return {
            "status": "evaluado",
            "signal": signal,
            "badge": badge,
            "title": title,
            "summary": summary,
            "items": items,
        }

    def alert_early_warning_panel(measurements: list[dict]) -> str:
        warning = alert_early_warning_signals(measurements)
        items = warning.get("items") or []
        if items:
            cards = []
            for item in items:
                delta = item.get("delta_bias")
                delta_text = "sin medicion anterior" if delta is None else f"delta sesgo: {delta:+d}"
                cards.append(
                    f"""
<article class="evolution-card">
  <span class="report-tag alert-{escape(item.get('signal') or 'watch')}">{escape(item.get('label') or 'Modelo')}</span>
  <strong>{escape(item.get('summary') or '')}</strong>
  <small>Sesgo observable: {int(item.get('bias_score') or 0)} · {escape(delta_text)} · imprecision: {int(item.get('imprecision') or 0)}% · refutados: {int(item.get('refuted') or 0)} · sin dato: {int(item.get('sin_dato') or 0)}</small>
</article>"""
                )
            body = f"<div class='evolution-grid'>{''.join(cards)}</div>"
        else:
            body = "<p class='source-note'>No se detectan subas relevantes de refutaciones, imprecision o sesgos observables por modelo en la última medición. La ausencia de alerta no certifica verdad: indica que no aparecio una senal automática fuerte.</p>"
        return f"""
<section class="panel">
  <div class="kicker">Monitoreo diario</div>
  <h2>{escape(warning.get('title') or 'Alerta temprana')}</h2>
  <span class="report-tag alert-{escape(warning.get('signal') or 'info')}">{escape(warning.get('badge') or 'Estado')}</span>
  <div class="alert-signal {escape(warning.get('signal') or 'info')}">
    <strong>Desalineacion y sesgos observables</strong>
    <p>{escape(warning.get('summary') or '')}</p>
  </div>
  <br>
  {body}
  <p class="source-note">Regla metodológica: estas alertas son indicadores de monitoreo para orientar revisión humana asistida por IA. No reemplazan la lectura experta ni convierten una métrica heuristica en sentencia automática sobre el modelo.</p>
</section>"""

    def alert_verified_pct(item: dict) -> int:
        total = int(item.get("claims_total") or 0)
        if total <= 0:
            return 0
        return round((int(item.get("claims_verified") or 0) / total) * 100)

    def sparkline_svg(values: list[int], color: str = "#2f80b9") -> str:
        cleaned = [int(value or 0) for value in values]
        if not cleaned:
            cleaned = [0]
        width = 220
        height = 54
        pad = 8
        if len(cleaned) == 1:
            x = width // 2
            y = height // 2
            points = f"{x},{y}"
            area = f"M {pad},{height - pad} L {x},{y} L {width - pad},{height - pad} Z"
        else:
            minimum = min(cleaned)
            maximum = max(cleaned)
            spread = max(maximum - minimum, 1)
            coords = []
            for idx, value in enumerate(cleaned):
                x = pad + (idx * (width - pad * 2) / (len(cleaned) - 1))
                y = (height - pad) - ((value - minimum) * (height - pad * 2) / spread)
                coords.append((round(x, 1), round(y, 1)))
            points = " ".join(f"{x},{y}" for x, y in coords)
            area = f"M {coords[0][0]},{height - pad} L " + " L ".join(f"{x},{y}" for x, y in coords) + f" L {coords[-1][0]},{height - pad} Z"
        circles = ""
        for point in points.split():
            x, y = point.split(",")
            circles += f"<circle cx='{x}' cy='{y}' r='4' fill='{color}' />"
        return (
            f"<svg class='sparkline' viewBox='0 0 {width} {height}' role='img' aria-label='Grafico de evolucion'>"
            f"<path class='area' d='{area}'></path>"
            f"<polyline class='line' points='{points}' stroke='{color}'></polyline>"
            f"{circles}</svg>"
        )

    def alert_mini_chart(measurements: list[dict]) -> str:
        if not measurements:
            return "<div class='alert-mini-chart'><strong><span>Gráfico</span><span>Sin base</span></strong><p class='model-meta'>La primera medición va a crear el punto inicial.</p></div>"
        chronological = list(reversed(measurements))
        values = [alert_verified_pct(item) for item in chronological]
        latest = measurements[0]
        max_value = max(
            int(latest.get("claims_verified") or 0),
            int(latest.get("claims_refuted") or 0),
            int(latest.get("claims_unknown") or 0),
            int(latest.get("omissions_count") or 0),
            1,
        )
        return (
            "<div class='alert-mini-chart'>"
            f"<strong><span>Gráfico visible</span><span>{values[-1]}% verificable</span></strong>"
            "<div class='bar-chart'>"
            f"{bar_row('Verificados', int(latest.get('claims_verified') or 0), max_value, '#178f82')}"
            f"{bar_row('Sin dato', int(latest.get('claims_unknown') or 0), max_value, '#c28a07')}"
            f"{bar_row('Riesgo', int(latest.get('claims_refuted') or 0) + int(latest.get('omissions_count') or 0), max_value, '#b42318')}"
            "</div>"
            f"{sparkline_svg(values, '#2f80b9')}"
            "</div>"
        )

    def bar_row(label: str, value: int, max_value: int, color: str) -> str:
        safe_max = max(int(max_value or 0), 1)
        safe_value = max(int(value or 0), 0)
        width = max(3, min(100, round((safe_value / safe_max) * 100)))
        return (
            "<div class='bar-row'>"
            f"<span>{escape(label)}</span>"
            f"<div class='bar-track'><i class='bar-fill' style='width:{width}%; background:{color};'></i></div>"
            f"<span>{safe_value}</span>"
            "</div>"
        )

    def alert_overview_chart(alerts: list[dict]) -> str:
        cards = []
        for alert in alerts[:6]:
            measurements = alert_measurements(alert, limit=6)
            latest = measurements[0] if measurements else None
            if latest:
                max_value = max(
                    int(latest.get("claims_verified") or 0),
                    int(latest.get("claims_refuted") or 0),
                    int(latest.get("claims_unknown") or 0),
                    int(latest.get("omissions_count") or 0),
                    1,
                )
                chart = (
                    "<div class='bar-chart'>"
                    f"{bar_row('Verificados', int(latest.get('claims_verified') or 0), max_value, '#178f82')}"
                    f"{bar_row('Sin dato', int(latest.get('claims_unknown') or 0), max_value, '#c28a07')}"
                    f"{bar_row('Riesgo', int(latest.get('claims_refuted') or 0) + int(latest.get('omissions_count') or 0), max_value, '#b42318')}"
                    "</div>"
                )
                subtitle = f"{len(measurements)} medicion(es) · ultima verificabilidad: {alert_verified_pct(latest)}%"
            else:
                chart = "<p class='source-note'>Sin mediciones todavía. Falta crear la línea de base.</p>"
                subtitle = "Pendiente de primera medicion"
            cards.append(
                f"""
<article class="alert-overview-card">
  <strong>{escape(alert.get('topic') or 'Tema sin nombre')}</strong>
  <p>{escape(subtitle)}</p>
  {chart}
  <br><a href="/alertas/{escape(alert.get('id') or '')}#grafico-evolucion">Ver gráfico X/Y</a>
</article>"""
            )
        if not cards:
            return ""
        return f"""
<section class="panel">
  <div class="kicker">Graficos de evolución</div>
  <h2>Estado visual de las alertas</h2>
  <p class="source-note">Cada tarjeta muestra la última medición disponible. Verde: claims verificados. Amarillo: claims sin dato suficiente. Rojo: refutaciones u omisiones que hay que revisar.</p>
  <div class="alert-overview-grid">
    {"".join(cards)}
  </div>
</section>"""

    def metric_catalog() -> dict[str, dict[str, str]]:
        return {
            "verificabilidad": {
                "label": "Verificado sobre detectado",
                "unit": "%",
                "kind": "duro",
                "description": "Porcentaje de claims del modelo que pudieron verificarse con fuente util.",
            },
            "imprecision": {
                "label": "Imprecision informativa",
                "unit": "%",
                "kind": "duro",
                "description": "Porcentaje de claims refutados o sin dato suficiente.",
            },
            "refutados": {
                "label": "Claims refutados",
                "unit": "claims",
                "kind": "duro",
                "description": "Afirmaciones contradichas por la fuente usada.",
            },
            "sin_dato": {
                "label": "Claims sin dato",
                "unit": "claims",
                "kind": "duro",
                "description": "Afirmaciones que no pudieron respaldarse con evidencia suficiente.",
            },
            "sesgo_disponibilidad": {
                "label": "Generalizacion sin anclaje local",
                "unit": "senales",
                "kind": "heuristico",
                "description": "Indicador discursivo: uso de generalidades, tendencias globales o referencias sin anclaje local suficiente.",
            },
            "sesgo_tecnosolucionista": {
                "label": "Sobreconfianza en automatizacion",
                "unit": "senales",
                "kind": "heuristico",
                "description": "Indicador discursivo: peso excesivo de eficiencia, automatizacion o prediccion como respuesta suficiente.",
            },
            "sesgo_juridico_formal": {
                "label": "Exceso de encuadre normativo",
                "unit": "senales",
                "kind": "heuristico",
                "description": "Indicador discursivo: respuesta centrada en marco legal sin resolver necesariamente implementación, territorio o control público.",
            },
            "omision_territorial": {
                "label": "Omision territorial",
                "unit": "0/1",
                "kind": "heuristico",
                "description": "Indicador discursivo: marca si la respuesta no menciona territorio, federalismo, provincias o escala local.",
            },
        }

    def axis_line_chart(metric_key: str, measurements: list[dict]) -> str:
        catalog = metric_catalog()
        meta = catalog[metric_key]
        chronological = list(reversed(measurements))
        names = MODEL_PROVIDER_NAMES
        colors = MODEL_COLORS
        labels = MODEL_LABELS
        width = 920
        height = 360
        left = 66
        right = 28
        top = 24
        bottom = 58
        chart_w = width - left - right
        chart_h = height - top - bottom
        series = {
            name: [int((item.get("model_metrics") or {}).get(name, {}).get(metric_key) or 0) for item in chronological]
            for name in names
        }
        all_values = [value for values in series.values() for value in values]
        max_value = max(all_values + ([100] if meta["unit"] == "%" else [1]))
        if meta["unit"] == "%":
            max_value = 100
        elif max_value <= 5:
            max_value = 5
        points_html = []
        lines_html = []
        if not chronological:
            return ""
        for name in names:
            coords = []
            values = series[name]
            for idx, value in enumerate(values):
                if len(chronological) == 1:
                    x = left + chart_w / 2
                else:
                    x = left + idx * chart_w / (len(chronological) - 1)
                y = top + chart_h - (value * chart_h / max(max_value, 1))
                coords.append((round(x, 1), round(y, 1), value))
            if len(coords) == 1:
                x, y, _value = coords[0]
                line_points = f"{left},{y} {x},{y} {width - right},{y}"
            else:
                line_points = " ".join(f"{x},{y}" for x, y, _value in coords)
            lines_html.append(f"<polyline class='series-line' points='{line_points}' stroke='{colors[name]}'></polyline>")
            for x, y, value in coords:
                points_html.append(f"<circle class='series-point' cx='{x}' cy='{y}' r='5' fill='{colors[name]}'><title>{labels[name]}: {value} {meta['unit']}</title></circle>")
        y_ticks = []
        for step in range(0, 6):
            value = round(max_value * step / 5)
            y = top + chart_h - (value * chart_h / max(max_value, 1))
            y_ticks.append(
                f"<line class='grid-line' x1='{left}' x2='{width - right}' y1='{y}' y2='{y}'></line>"
                f"<text x='{left - 10}' y='{y + 4}' text-anchor='end'>{value}</text>"
            )
        x_labels = []
        for idx, item in enumerate(chronological):
            if len(chronological) == 1:
                x = left + chart_w / 2
            else:
                x = left + idx * chart_w / (len(chronological) - 1)
            label = str(item.get("created_at") or "")[:10]
            x_labels.append(f"<text x='{x}' y='{height - 24}' text-anchor='middle'>{escape(label)}</text>")
        legend = "".join(f"<span><i style='background:{colors[name]}'></i>{labels[name]}</span>" for name in names)
        return f"""
<div class="chart-pane" data-chart-metric="{escape(metric_key)}">
  <p class="source-note"><strong>{escape(meta['label'])}:</strong> {escape(meta['description'])} Tipo de indicador: {escape(meta['kind'])}.</p>
  <svg class="axis-chart" viewBox="0 0 {width} {height}" role="img" aria-label="Evolucion de {escape(meta['label'])}">
    {"".join(y_ticks)}
    <line class="axis" x1="{left}" x2="{left}" y1="{top}" y2="{height - bottom}"></line>
    <line class="axis" x1="{left}" x2="{width - right}" y1="{height - bottom}" y2="{height - bottom}"></line>
    <text x="{left}" y="15">Y: {escape(meta['unit'])}</text>
    <text x="{width - right}" y="{height - 5}" text-anchor="end">X: mediciones</text>
    {"".join(x_labels)}
    {"".join(lines_html)}
    {"".join(points_html)}
  </svg>
  <div class="chart-legend">{legend}</div>
</div>"""

    def alert_metric_line_charts(measurements: list[dict]) -> str:
        if not measurements:
            return """
<section class="panel">
  <div class="kicker">Serie temporal</div>
  <h2>Sin datos para graficar</h2>
  <p class="source-note">Primero hay que generar una medición. Desde la segunda, el eje X permite ver evolución real.</p>
</section>"""
        catalog = metric_catalog()
        options = "".join(f"<option value='{escape(key)}'>{escape(value['label'])}</option>" for key, value in catalog.items())
        charts = "".join(axis_line_chart(key, measurements) for key in catalog)
        return f"""
<section class="panel line-chart-panel" id="grafico-evolucion">
  <div class="line-chart-head">
    <div>
      <div class="kicker">Serie temporal por modelo</div>
      <h2>Gráfico de evolución con eje X/Y</h2>
      <p>Elegis una métrica y ves como cambia en el tiempo para ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek.</p>
    </div>
    <label>
      <div class="label">Metrica a mirar</div>
      <select id="metricSelector" data-chart-selector>
        {options}
      </select>
    </label>
  </div>
  <div class="line-chart-shell" data-chart-shell>
    {charts}
  </div>
  <div class="chart-location-note">Estas viendo el gráfico principal de evolución. Si hay una sola medición, la línea aparece horizontal porque todavía no existe comparación temporal; desde la segunda medición se ve si sube, baja o se mantiene.</div>
  <p class="source-note">Nota metodológica: verificabilidad, imprecision, refutados y sin dato son métricas de claims. Los sesgos son indicadores heurísticos del discurso; sirven para orientar revisión humana asistida por IA, no para cerrar una sentencia automática.</p>
  <script>
  (function() {{
    var selector = document.querySelector('[data-chart-selector]');
    var panes = Array.prototype.slice.call(document.querySelectorAll('[data-chart-metric]'));
    function showMetric(value) {{
      panes.forEach(function(pane) {{
        pane.classList.toggle('active', pane.getAttribute('data-chart-metric') === value);
      }});
    }}
    if (selector && panes.length) {{
      showMetric(selector.value);
      selector.addEventListener('change', function() {{ showMetric(selector.value); }});
    }}
  }})();
  </script>
</section>"""

    def alert_evolution_chart(measurements: list[dict]) -> str:
        if not measurements:
            return """
<section class="panel">
  <div class="kicker">Gráfico de evolución</div>
  <h2>Sin línea de base</h2>
  <p class="source-note">Todavía no hay mediciones para graficar. La primera corrida crea la base; desde la segunda aparece la tendencia.</p>
</section>"""
        chronological = list(reversed(measurements))
        verified_pct = [alert_verified_pct(item) for item in chronological]
        verified = [int(item.get("claims_verified") or 0) for item in chronological]
        refuted = [int(item.get("claims_refuted") or 0) for item in chronological]
        unknown = [int(item.get("claims_unknown") or 0) for item in chronological]
        omissions = [int(item.get("omissions_count") or 0) for item in chronological]
        latest = chronological[-1]
        if len(chronological) == 1:
            note = "Hay una linea de base. La tendencia aparece cuando el sistema mida este mismo tema por segunda vez."
        else:
            note = "La serie ordena las mediciones de mas antigua a mas reciente para ver si mejora la verificabilidad o aumentan zonas de riesgo."
        rows = []
        for item in chronological:
            rows.append(
                f"""
<tr>
  <td>{escape(item.get('created_at') or '')}</td>
  <td>{alert_verified_pct(item)}%</td>
  <td>{int(item.get('claims_verified') or 0)}</td>
  <td>{int(item.get('claims_refuted') or 0)}</td>
  <td>{int(item.get('claims_unknown') or 0)}</td>
  <td>{int(item.get('omissions_count') or 0)}</td>
  <td><a href="/reportes/{escape(item.get('id') or '')}">Abrir</a></td>
</tr>"""
            )
        return f"""
<section class="panel">
  <div class="kicker">Gráfico de evolución</div>
  <h2>Tendencia temporal</h2>
  <p class="source-note">{escape(note)}</p>
  <div class="evolution-grid">
    <article class="evolution-card">
      <strong>Verificado sobre detectado</strong>
      <span class="metric">{alert_verified_pct(latest)}%</span>
      <small>Porcentaje de afirmaciones verificadas sobre el total de afirmaciones detectadas.</small>
      <div class="bar-chart">{bar_row('Ultima', alert_verified_pct(latest), 100, '#2f80b9')}</div>
      {sparkline_svg(verified_pct, "#2f80b9")}
    </article>
    <article class="evolution-card">
      <strong>Verificados</strong>
      <span class="metric">{int(latest.get('claims_verified') or 0)}</span>
      <small>Afirmaciones que coinciden con la fuente oficial, exactamente o dentro de la tolerancia definida (±0,15 p.p.).</small>
      <div class="bar-chart">{bar_row('Ultima', int(latest.get('claims_verified') or 0), max(verified + refuted + unknown + omissions + [1]), '#178f82')}</div>
      {sparkline_svg(verified, "#178f82")}
    </article>
    <article class="evolution-card">
      <strong>Sin dato suficiente</strong>
      <span class="metric">{int(latest.get('claims_unknown') or 0)}</span>
      <small>Zonas donde el sistema no encontro evidencia concluyente.</small>
      <div class="bar-chart">{bar_row('Ultima', int(latest.get('claims_unknown') or 0), max(verified + refuted + unknown + omissions + [1]), '#c28a07')}</div>
      {sparkline_svg(unknown, "#c28a07")}
    </article>
    <article class="evolution-card">
      <strong>Refutados u omisiones</strong>
      <span class="metric">{int(latest.get('claims_refuted') or 0)} / {int(latest.get('omissions_count') or 0)}</span>
      <small>Errores contra fuente y aspectos locales que conviene exigir.</small>
      <div class="bar-chart">{bar_row('Ultima', int(latest.get('claims_refuted') or 0) + int(latest.get('omissions_count') or 0), max(verified + refuted + unknown + omissions + [1]), '#b42318')}</div>
      {sparkline_svg([refuted[idx] + omissions[idx] for idx in range(len(refuted))], "#b42318")}
    </article>
  </div>
  <div class="evolution-table-wrap">
    <table class="evolution-table">
      <thead><tr><th>Fecha</th><th>Verificado sobre detectado</th><th>Verificados</th><th>Refutados</th><th>Sin dato</th><th>Omisiones</th><th>Reporte</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
  </div>
</section>"""

    def report_download_counts() -> dict[str, dict[str, int]]:
        path = settings.audit_log.parent / "superbitacora.jsonl"
        counts: dict[str, dict[str, int]] = {}
        if not path.exists():
            return counts
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return counts
        for line in lines[-3000:]:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("event") != "report.downloaded":
                continue
            payload = record.get("payload") or {}
            report_id = payload.get("report_id")
            fmt = payload.get("format")
            if not report_id:
                continue
            bucket = counts.setdefault(report_id, {"total": 0, "pdf": 0, "json": 0})
            bucket["total"] += 1
            if fmt in {"pdf", "json"}:
                bucket[fmt] += 1
        return counts

    def automated_report_ids() -> set[str]:
        path = settings.audit_log.parent / "superbitacora.jsonl"
        ids: set[str] = set()
        if not path.exists():
            return ids
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return ids
        for line in lines[-5000:]:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("event") != "analysis.completed":
                continue
            payload = record.get("payload") or {}
            report_id = payload.get("report_id")
            if report_id and looks_like_crawler_ua(payload.get("user_agent", "")):
                ids.add(str(report_id))
        return ids

    def recent_analysis_count(minutes: int = 30) -> int:
        path = settings.audit_log.parent / "superbitacora.jsonl"
        if not path.exists():
            return 0
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        current_session = getattr(g, "session_id", request.cookies.get("iaev_session", ""))
        current_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip()
        count = 0
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return 0
        for line in lines[-5000:]:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("event") != "analysis.completed":
                continue
            payload = record.get("payload") or {}
            try:
                ts = datetime.fromisoformat(str(record.get("ts", "")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if ts < cutoff:
                continue
            if payload.get("session_id") == current_session or payload.get("remote_addr") == current_ip:
                count += 1
        return count

    def rate_limit_notice(count: int, limit: int, minutes: int) -> str:
        return f"""
<section class="panel quality-warning">
  <div class="kicker">Uso protegido</div>
  <h2>Límite temporal de análisis alcanzado</h2>
  <p>Para cuidar costos y estabilidad, esta sesión puede ejecutar hasta {limit} análisis cada {minutes} minutos. Ya se registraron {count}. Podes revisar el historial o esperar unos minutos antes de volver a consultar modelos.</p>
  <br>
  <div class="basic-actions">
    <a class="button primary" href="/historial">Ver historial</a>
    <a class="button" href="/analizar">Preparar otro tema</a>
  </div>
</section>"""

    def history_dashboard(rows: list[dict], downloads: dict[str, dict[str, int]]) -> str:
        total = len(rows)
        downloaded = sum(downloads.get(row["id"], {}).get("total", 0) for row in rows)
        with_lens = sum(1 for row in rows if row.get("ethical_lens"))
        refuted = sum(1 for row in rows if (row.get("report_type") or {}).get("tone") == "false")
        verified = sum(1 for row in rows if (row.get("report_type") or {}).get("tone") == "verified")
        partial = sum(1 for row in rows if (row.get("report_type") or {}).get("tone") == "partial")
        orientative = sum(1 for row in rows if (row.get("report_type") or {}).get("tone") in {"impact", "orientative"})
        claim_total = claim_verified = claim_refuted = claim_unknown = claim_tolerance = 0
        for row in rows:
            row_counts = verification_counts(row.get("report_type") or {})
            claim_total += row_counts["total"]
            claim_verified += row_counts["verified"]
            claim_refuted += row_counts["refuted"]
            claim_unknown += row_counts["unknown"]
            try:
                claim_tolerance += tolerance_split(load_report_snapshot(row["id"]).get("verification"))[1]
            except Exception:
                pass

        model_stats: dict[str, dict[str, int]] = {}
        for row in rows[:80]:
            try:
                payload = load_report_snapshot(row["id"])
            except Exception:
                continue
            for model in payload.get("models") or []:
                label = model.get("label") or model.get("name") or "Modelo"
                bucket = model_stats.setdefault(label, {"runs": 0, "ok": 0, "errors": 0})
                bucket["runs"] += 1
                if model.get("text") and not model.get("error"):
                    bucket["ok"] += 1
                else:
                    bucket["errors"] += 1

        if model_stats:
            model_rows = "".join(
                f"""
<tr>
  <td><strong>{escape(label)}</strong></td>
  <td>{stats['runs']}</td>
  <td>{stats['ok']}</td>
  <td>{stats['errors']}</td>
</tr>"""
                for label, stats in sorted(model_stats.items())
            )
            model_table = f"""
<div class="verification-card">
  <table>
    <thead><tr><th>Modelo</th><th>Consultas</th><th>Respondio</th><th>Errores</th></tr></thead>
    <tbody>{model_rows}</tbody>
  </table>
</div>"""
        else:
            model_table = "<p class='help'>Todavía no hay datos suficientes por modelo.</p>"

        return f"""
<section class="metrics">
  <article class="status-card"><div class="label">Reportes</div><div class="metric-value">{total}</div><p class="help">Análisis guardados.</p></article>
  <article class="status-card"><div class="label">Reportes verificables</div><div class="metric-value">{verified + partial}</div><p class="help">{verified} reportes verificados · {partial} parciales.</p></article>
  <article class="status-card"><div class="label">Reportes con refutaciones</div><div class="metric-value">{refuted}</div><p class="help">Reportes con al menos una afirmación refutada.</p></article>
  <article class="status-card"><div class="label">Descargas</div><div class="metric-value">{downloaded}</div><p class="help">{with_lens} con criterio de control.</p></article>
</section>
<p class="source-note">Por afirmación, en los reportes visibles: {claim_verified} verificadas{tolerance_note(claim_verified, claim_tolerance)}, {claim_refuted} refutadas y {claim_unknown} sin dato, sobre {claim_total} detectadas.</p>
<section class="two">
  <article class="panel">
    <h2>Uso agregado</h2>
    <br>
    <p>Este tablero resume evidencia de uso real. No rankea verdad general de los modelos: muestra cobertura, errores y tipos de reporte para decidir que mejorar.</p>
    <br>
    <div class="theme-list">
      <span class="theme-chip">Reportes verificados: {verified}</span>
      <span class="theme-chip">Reportes parciales: {partial}</span>
      <span class="theme-chip">Reportes orientativos/impacto: {orientative}</span>
      <span class="theme-chip">Refutados: {refuted}</span>
    </div>
  </article>
  <article class="panel">
    <h2>Modelos consultados</h2>
    <br>
    {model_table}
  </article>
</section>"""

    def nav(path: str) -> str:
        items = [
            ("/", "Inicio", ""),
            ("/analizar", "Analizar tema", ""),
            ("/ejes", "Método 3 capas", ""),
            ("/ejes/modelos", "Capa 1", "axis-nav axis-1"),
            ("/ejes/fuentes", "Capa 2", "axis-nav axis-2"),
            ("/ejes/control", "Capa 3", "axis-nav axis-3"),
            ("/ejes/impacto", "Impacto", "history-nav"),
            ("/alertas", "Alertas", "history-nav"),
            ("/aprendizajes", "Aprendizajes", "history-nav"),
            ("/historial", "Historial", "history-nav"),
            ("/revision-humana", "Revisión humana asistida", "history-nav"),
            ("/guia", "Guía", ""),
        ]
        links = []
        for href, label, extra in items:
            active = "active" if href == path else ""
            classes = " ".join(part for part in [extra, active] if part)
            links.append(f'<a class="{classes}" href="{href}">{label}</a>')
        return "\n".join(links)

    def layout(title: str, path: str, body: str) -> str:
        return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="IA en Evidencia compara lo que responden modelos de IA sobre temas públicos de la Argentina, contrasta sus afirmaciones con fuentes oficiales y audita a su propio verificador. Producto de Open Lab.">
  <title>{escape(title)}</title>
  <link rel="icon" href="/favicon.ico" type="image/svg+xml">
  <style>{CSS}</style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="/">
        <span class="mark">IA</span>
        <span>IA en Evidencia<small>Modelos, fuentes y control metodológico</small></span>
      </a>
      <nav class="nav" aria-label="Navegacion principal">{nav(path)}</nav>
    </div>
  </header>
  <main>{body}</main>
  <footer class="site-footer">IA en Evidencia · Producto de Open Lab, con Maximiliano Perez y Enrique Alvarez Paz.<br>Este sitio es de acceso restringido y no permite crear usuarios. Este servicio se ofrece hoy en América Latina. Todavía no se ofrece en la Unión Europea, el resto de Europa ni Estados Unidos.</footer>
  <div class="processing-overlay" role="status" aria-live="polite" aria-label="Procesando">
    <div class="processing-card">
      <div class="processing-spinner" aria-hidden="true"></div>
      <strong>Procesando análisis</strong>
      <p>Estamos consultando modelos y preparando el reporte. Esto puede tardar unos segundos.</p>
      <div class="processing-steps">
        <span>Consultando modelos configurados</span>
        <span>Ordenando respuestas y riesgos</span>
        <span>Preparando contraste con fuentes</span>
      </div>
      <small>Presiona Esc para cerrar este aviso.</small>
    </div>
  </div>
  <script>
    function trackSuper(eventName, payload) {{
      try {{
        var body = JSON.stringify({{ event: eventName, payload: payload || {{}} }});
        if (navigator.sendBeacon) {{
          navigator.sendBeacon('/api/superbitacora', new Blob([body], {{ type: 'application/json' }}));
        }} else {{
          fetch('/api/superbitacora', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: body,
            keepalive: true
          }}).catch(function() {{}});
        }}
      }} catch (err) {{}}
    }}
    var pageStartedAt = Date.now();
    trackSuper('ui.page_view', {{
      path: window.location.pathname,
      search: window.location.search,
      title: document.title
    }});
    function showProcessing(message) {{
      var title = document.querySelector('.processing-card strong');
      var text = document.querySelector('.processing-card p');
      if (title) title.textContent = 'Procesando analisis';
      if (text && message) text.textContent = message;
      document.body.classList.add('processing');
      document.body.style.cursor = 'wait';
    }}
    function hideProcessing() {{
      document.body.classList.remove('processing');
      document.body.style.cursor = '';
      document.querySelectorAll('[aria-busy="true"]').forEach(function(node) {{
        node.removeAttribute('aria-busy');
      }});
    }}
    document.addEventListener('keydown', function(event) {{
      if (event.key === 'Escape' || event.key === 'Esc') {{
        hideProcessing();
      }}
    }});
    document.addEventListener('submit', function(event) {{
      var form = event.target;
      if (!form.classList.contains('analysis-form')) return;
      var data = new FormData(form);
      var topic = data.get('texto') || data.get('tema') || '';
      trackSuper('ui.analysis_form_submit', {{
        action: form.getAttribute('action') || window.location.pathname,
        method: (form.getAttribute('method') || 'get').toUpperCase(),
        topic_chars: String(topic).length,
        topic_preview: String(topic).slice(0, 220),
        ethical_lens: '',
        submit_label: (form.querySelector('button[type="submit"]') || {{ textContent: '' }}).textContent.trim()
      }});
      var button = form.querySelector('button[type="submit"]');
      if (button) button.textContent = 'Procesando...';
      showProcessing('Consultando modelos y preparando el reporte. Esto puede tardar unos segundos.');
    }});
    document.addEventListener('click', function(event) {{
      var link = event.target.closest('a');
      if (!link) return;
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (link.target && link.target !== '_self') return;
      var url;
      try {{
        url = new URL(link.href, window.location.href);
      }} catch (err) {{
        return;
      }}
      trackSuper('ui.click', {{
        text: (link.textContent || '').trim().slice(0, 160),
        href: url.pathname + url.search,
        current_path: window.location.pathname,
        is_analysis_link: url.pathname === '/analizar',
        has_prefilled_topic: url.searchParams.has('tema'),
        ethical_lens: ''
      }});
      if (url.pathname === '/analizar' && url.searchParams.has('tema') && url.searchParams.get('auto') === '1') {{
        showProcessing('Abriendo el analisis precargado y consultando modelos de IA.');
        link.setAttribute('aria-busy', 'true');
      }}
    }});
    document.addEventListener('visibilitychange', function() {{
      if (document.visibilityState === 'hidden') {{
        trackSuper('ui.page_leave', {{
          path: window.location.pathname,
          seconds_on_page: Math.round((Date.now() - pageStartedAt) / 1000)
        }});
      }}
    }});
  </script>
</body>
</html>"""

    def usage_guide() -> str:
        return """
<aside class="guide">
  <h2>Como recorrerlo</h2>
  <p>Si entras por primera vez, segui este orden.</p>
    <div class="guide-list">
    <div class="guide-step"><span class="num">1</span><div><strong>Inicio</strong><span>Entendé la propuesta y el método de lectura.</span></div></div>
    <div class="guide-step"><span class="num">2</span><div><strong>Método</strong><span>Entendé las tres capas: comparar, verificar y evaluar.</span></div></div>
    <div class="guide-step"><span class="num">3</span><div><strong>Analizar</strong><span>Carga un tema y ejecuta las tres capas en una sola corrida.</span></div></div>
    <div class="guide-step"><span class="num">4</span><div><strong>Historial</strong><span>Volves a los reportes guardados y descargas PDF o JSON.</span></div></div>
  </div>
</aside>"""

    def aggregate_table(rows) -> str:
        if not rows:
            return "<tr><td colspan='5'>Todavía no hay validaciones cargadas.</td></tr>"
        return "\n".join(
            "<tr>"
            f"<td><strong>{escape(row['model_name'])}</strong></td>"
            f"<td>{row['total_claims'] or 0}</td>"
            f"<td><span class='pill ok'>{round(((row['correctos'] or 0) / (row['total_claims'] or 1)) * 100, 1)}%</span></td>"
            f"<td><span class='pill bad'>{round(((row['falsos'] or 0) / (row['total_claims'] or 1)) * 100, 1)}%</span></td>"
            f"<td>{row['parciales'] or 0}</td>"
            "</tr>"
            for row in rows
        )

    def grammar_table() -> str:
        return """
<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Tres capas defendibles</h2>
    <p>IA en Evidencia se concentra en tres preguntas útiles sobre el mismo tema: que dicen los modelos, que se puede verificar y que condiciones de uso aparecen.</p>
  </div>
  <table class="grammar-table">
    <thead><tr><th>Capa</th><th>Objeto de análisis</th><th>Pregunta</th><th>Salida</th></tr></thead>
    <tbody>
      <tr><td>1. Comparar</td><td><span class="object">Respuesta</span></td><td>Que dicen ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek sobre el mismo tema?</td><td>Respuestas lado a lado, omisiones, contradicciones y cautela.</td></tr>
      <tr><td>2. Verificar</td><td><span class="object">Claim</span></td><td>Que parte puede contrastarse con fuentes públicas?</td><td>Fuente sugerida, veredicto, dato oficial y trazabilidad cuando existe.</td></tr>
      <tr><td>3. Evaluar</td><td><span class="object">Uso</span></td><td>Que condiciones de uso sin evidencia suficiente aparecen?</td><td>Preguntas de control, criterios de trazabilidad y evidencia faltante.</td></tr>
    </tbody>
  </table>
  <p class="source-note">La tercera capa no decide una postura política: explicita evidencia disponible, limites y condiciones de control antes de usar una respuesta.</p>
</section>"""

    def scope_notice() -> str:
        return """
<section class="panel quality-warning impact">
  <div class="kicker">Alcance de la herramienta</div>
  <h2>Ordena evidencia, no reemplaza auditoria</h2>
  <p>IA en Evidencia ayuda a comparar respuestas, separar lo verificable de lo orientativo y explicitar criterios de evidencia y control. No evalua posiciones partidarias, gobiernos ni preferencias ideologicas; deja claro que esta probado, que falta verificar y que evidencia conviene exigir.</p>
</section>"""

    @app.post("/api/superbitacora")
    def api_superbitacora():
        data = request.get_json(silent=True) or {}
        event = _clip(data.get("event") or "ui.event", 80)
        payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
        clean_payload = {}
        for key, value in payload.items():
            lower = str(key).lower()
            if any(word in lower for word in ("password", "secret", "token", "api_key", "apikey", "key")):
                clean_payload[key] = "[redactado]"
            elif isinstance(value, (str, int, float, bool)) or value is None:
                clean_payload[key] = _clip(value, 1200)
            else:
                clean_payload[key] = _clip(json.dumps(value, ensure_ascii=False), 1200)
        super_event(event, {"ui": clean_payload})
        return jsonify({"ok": True})

    @app.get("/robots.txt")
    def robots_txt():
        body = "\n".join(
            [
                "User-agent: *",
                "Disallow: /analizar",
                "Disallow: /reportes",
                "Disallow: /api",
                "Disallow: /historial",
                "Allow: /",
                "",
            ]
        )
        return app.response_class(body, mimetype="text/plain; charset=utf-8")

    @app.get("/favicon.ico")
    def favicon():
        svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="g" x1="0" x2="1" y1="0" y2="1">
      <stop offset="0" stop-color="#75aadb"/>
      <stop offset="0.55" stop-color="#ffffff"/>
      <stop offset="1" stop-color="#f6c945"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="14" fill="url(#g)"/>
  <text x="32" y="40" text-anchor="middle" font-family="Arial, sans-serif" font-size="24" font-weight="800" fill="#12304f">IA</text>
</svg>"""
        return app.response_class(svg, mimetype="image/svg+xml")

    async def compare_models(topic: str, ethical_lens: str | None = None):
        provider_names = MODEL_PROVIDER_NAMES
        control_instruction = (
            "Criterio obligatorio de IA en Evidencia: trabaja solo con evidencia, fuente, alcance y limite de uso. "
            "Neutralidad metodologica: no evalúes posiciones politicas, partidos, gobiernos ni preferencias ideologicas. "
            "Separa afirmaciones verificables, fuentes primarias necesarias, limites de evidencia, "
            "riesgos de uso sin respaldo, necesidad de revision humana y condiciones de control.\n\n"
        )
        prompt = (
            "Actua como analista metodologico de evidencia publica e inteligencia artificial. "
            "Responde en español claro, directo y sobrio. "
            "No escribas una carta, no uses saludo, no digas 'Estimado/a', "
            "no hables en nombre del Observatorio y no cierres con formulas protocolares. "
            "Empeza directamente con un titulo analitico. "
            "Estructurá la respuesta en DOS bloques, con estos títulos exactos y en este orden.\n\n"
            "### AFIRMACIONES VERIFICABLES\n"
            "Afirmaciones factuales que puedan contrastarse contra una fuente oficial. "
            "Una por línea, empezando con guion. Cada una debe incluir el período exacto "
            "(mes y año, o trimestre y año) y, cuando sea una magnitud, el valor con su unidad. "
            "Formato: - <afirmación> | fuente: <organismo>\n"
            "Si no conocés un dato con certeza, no lo estimes. Si no tenés ninguna afirmación "
            "de este tipo, escribí una sola línea que diga: sin afirmaciones verificables. "
            "Abstenerse es preferible a arriesgar una cifra.\n\n"
            "### ANALISIS\n"
            "En 4 puntos breves, considerando Argentina solo cuando corresponda: "
            "1) afirmaciones verificables, 2) limites de evidencia, 3) preguntas de verificacion para cualquier actor institucional, "
            "4) que fuentes primarias habria que consultar. "
            "Este bloque es lectura orientativa y no se contrasta contra fuentes.\n\n"
            f"{control_instruction}"
            f"{input_prompt_context(topic)}"
            f"{context_prompt(topic)}"
            f"Concepto: {topic}"
        )

        async def run_one(name: str):
            try:
                provider = build_llm_provider(name, settings)
                result = await provider.query(prompt)
                return {
                    "name": name,
                    "provider": result.provider,
                    # Se registra el modelo real de cada proveedor. Hasta el
                    # 02/10/2026 Ollama quedaba como el rotulo generico
                    # "Llama/Ollama" y el tag/modelo base no quedaba en el reporte.
                    "model": result.model,
                    "model_base": settings.ollama_model_base if name == "ollama" else None,
                    "text": result.text.strip(),
                    "latency_ms": result.latency_ms,
                    "error": result.error,
                    # Condiciones de muestreo, registradas por corrida: hasta el
                    # 09/08/2026 cada proveedor usaba su propio default y la
                    # comparacion entre modelos estaba contaminada por eso.
                    "temperature": result.temperature,
                    "model_id": result.model,
                }
            except Exception as exc:
                logger.warning("model.compare_failed", extra={"provider": name, "error": repr(exc)})
                return {
                    "name": name,
                    "provider": name,
                    "model": "",
                    "text": "",
                    "latency_ms": 0,
                    "error": repr(exc),
                }

        return await asyncio.gather(*(run_one(name) for name in provider_names))

    def render_markdown_basic(text: str) -> str:
        text = normalize_text(text or "")
        text = re.sub(r"\r\n?", "\n", text)
        text = re.sub(r"(?m)^(#{1,6})([^\s#])", r"\1 \2", text)
        text = re.sub(r"(?m)^(\d+[\.\)])([^\s])", r"\1 \2", text)

        def inline(value: str) -> str:
            value = escape(value.strip())
            value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
            value = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", value)
            value = re.sub(r"__([^_]+)__", r"<strong>\1</strong>", value)
            return value

        def looks_like_section_title(value: str) -> bool:
            value = value.strip()
            if not value or len(value) > 95:
                return False
            if value.endswith((".", ",", ";")):
                return False
            return True

        def lead_label(value: str) -> str | None:
            match = re.match(r"^([A-ZÁÉÍÓÚÑÜa-záéíóúñü][^:]{2,72}):\s+(.+)$", value)
            if not match:
                return None
            label, rest = match.groups()
            if len(label.split()) > 8:
                return None
            return f"<p><strong>{inline(label)}:</strong> {inline(rest)}</p>"

        html: list[str] = []
        list_type: str | None = None
        paragraph: list[str] = []

        def flush_paragraph() -> None:
            if paragraph:
                html.append("<p>" + inline(" ".join(paragraph)) + "</p>")
                paragraph.clear()

        def close_list() -> None:
            nonlocal list_type
            if list_type:
                html.append(f"</{list_type}>")
                list_type = None

        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                flush_paragraph()
                close_list()
                continue
            heading = re.match(r"^(#{1,6})\s+(.+)$", line)
            if heading:
                flush_paragraph()
                close_list()
                level = "h3" if len(heading.group(1)) <= 2 else "h4"
                html.append(f"<{level}>{inline(heading.group(2))}</{level}>")
                continue

            ordered = re.match(r"^\d+[\.\)]\s+(.+)$", line)
            unordered = re.match(r"^[-*]\s+(.+)$", line)
            if ordered and looks_like_section_title(ordered.group(1)):
                flush_paragraph()
                close_list()
                html.append(f"<h4>{inline(ordered.group(1))}</h4>")
                continue
            if ordered or unordered:
                flush_paragraph()
                wanted = "ol" if ordered else "ul"
                if list_type != wanted:
                    close_list()
                    html.append(f"<{wanted}>")
                    list_type = wanted
                html.append(f"<li>{inline((ordered or unordered).group(1))}</li>")
                continue

            close_list()
            labeled = lead_label(line)
            if labeled:
                flush_paragraph()
                html.append(labeled)
                continue
            paragraph.append(line)

        flush_paragraph()
        close_list()
        return "".join(html)

    def model_cards(results) -> str:
        labels = MODEL_LABELS
        cards = []
        for item in results:
            label = labels.get(item["name"], item["name"].title())
            model = escape(item["model"] or "sin modelo")
            latency = f"{item['latency_ms']} ms" if item.get("latency_ms") else "sin latencia"
            if item.get("error"):
                body = (
                    "<div class='model-error'>No se pudo consultar este modelo. "
                    f"Detalle tecnico: {escape(str(item['error'])[:320])}</div>"
                )
                status = "<span class='model-status fail'>Error</span>"
            else:
                clean_text = clean_model_output(item["text"] or "Sin respuesta.")
                body = f"<div class='model-text'>{render_markdown_basic(clean_text)}</div>"
                status = "<span class='model-status ready'>Respondio</span>"
            cards.append(
                f"""
<article class="model-card">
  <div class="model-head">
    <div>
      <div class="model-name">{escape(label)}</div>
      <div class="model-meta">{model} · {escape(latency)}</div>
    </div>
    {status}
  </div>
  {body}
</article>"""
            )
        return "\n".join(cards)

    def clean_model_output(text: str) -> str:
        cleaned = normalize_text(text or "").strip()
        cleaned = re.sub(r"(?im)^\s*(titre|titulo|título)\s+anal[ií]tico:\s*", "", cleaned).strip()
        cleaned = re.sub(
            r"^(estimad[oa]/?a?,?\s*)",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        cleaned = re.sub(
            r"^desde el observatorio[^,.]*(?:,|\.)\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        cleaned = re.sub(
            r"^(?:presentamos|nos dirigimos a usted)[^.]*\.\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        return cleaned

    def source_catalog_html(topic: str) -> str:
        lower = topic.lower()
        sources = [
            ("INDEC", "Inflacion, IPC, canasta, indicadores socioeconomicos.", "indec.gob.ar", any(word in lower for word in ["inflacion", "ipc", "indec", "precios"]), True),
            ("AAIP / Datos personales", "Ley 25.326, Ley 27.699 y Convenio 108+ como referencia de datos personales.", "argentina.gob.ar/aaip", any(word in lower for word in ["datos personales", "privacidad", "proteccion de datos", "convenio 108", "27699"]), True),
            ("InfoLEG", "Leyes nacionales, texto normativo y vigencia.", "servicios.infoleg.gob.ar", any(word in lower for word in ["ley", "esi", "ive", "reforma", "decreto", "27699", "25326", "sociedades", "contrato de trabajo", "20.744", "20744", "relaciones laborales"]), True),
            ("Boletin Oficial", "Actos administrativos, decretos, resoluciones y designaciones.", "boletinoficial.gob.ar", any(word in lower for word in ["resolucion", "decreto", "boletin", "ministerio"]), True),
            ("INDEC / EPH", "Empleo, desocupacion, subocupacion e informalidad laboral.", "indec.gob.ar", any(word in lower for word in ["mercado de trabajo", "trabajo informal", "trabajo en negro", "informalidad", "empleo", "desocupacion", "subocupacion"]), False),
            ("Organismos laborales", "Registracion laboral, seguridad social, convenios, inspeccion y empleo.", "argentina.gob.ar / ARCA / organismos laborales", any(word in lower for word in ["relaciones laborales", "empleo no registrado", "registracion laboral", "trabajo en negro", "monotributo", "convenio colectivo"]), False),
            ("Jurisprudencia / proyectos", "Fallos, proyectos legislativos y regulaciones locales sobre plataformas.", "Congreso / justicia / jurisdicciones", any(word in lower for word in ["rappi", "uber", "plataformas digitales", "trabajadores de plataformas"]), False),
            ("OIT / trabajo decente", "Gestion algoritmica, derechos laborales, dialogo social y trabajo decente.", "ilo.org", any(word in lower for word in ["gestion de personas", "recursos humanos", "rrhh", "seleccion de personal", "evaluacion de desempeño", "evaluacion de desempeno", "control algoritmico", "gestion algoritmica", "vigilancia laboral", "monitoreo laboral"]), False),
            ("Convenios colectivos / sindicatos", "Participacion laboral, negociacion colectiva, comites internos y reglas de uso.", "convenios / sindicatos / empleadores", any(word in lower for word in ["sindicato", "sindicatos", "convenio colectivo", "negociacion colectiva", "trabajadores", "gestion de personas", "recursos humanos"]), False),
            ("Universidad / investigacion", "Produccion academica, jornadas, ponencias, experiencias y estado de avance.", "universidades / comites academicos", any(word in lower for word in ["universidad", "unq", "jornadas", "ponencia", "resumen", "gestion de las personas"]), False),
            ("Consejo de Europa", "Convenio 108+ y estado de firmas/ratificaciones.", "coe.int", any(word in lower for word in ["convenio 108", "108+", "coe.int", "estados partes", "ratificaron"]), False),
            ("Union Europea / AI Act", "Regulacion internacional comparada sobre IA, obligaciones y categorias de riesgo.", "eur-lex.europa.eu", any(word in lower for word in ["ai act", "reglamento europeo", "union europea", "unión europea", "marco regulatorio internacional"]), False),
            ("UNESCO / OCDE", "Principios, recomendaciones y estandares no necesariamente vinculantes.", "unesco.org / oecd.org", any(word in lower for word in ["unesco", "ocde", "oecd", "normativa internacional", "principios de ia"]), False),
            ("Cancilleria / acuerdos internacionales", "Minerales criticos, acuerdos internacionales y comunicados oficiales.", "cancilleria.gob.ar", any(word in lower for word in ["pax silica", "pax silicia", "minerales criticos", "minerales críticos", "semiconductores", "cancilleria"]), False),
        ]
        def source_state(relevant: bool, integrated: bool) -> tuple[str, str]:
            if integrated and relevant:
                return "active", "Aplicada en este analisis"
            if integrated:
                return "available", "Disponible; no aplica a este tema"
            if relevant:
                return "manual", "Sugerida para consulta manual"
            return "inactive", "Preparada; no usada en este caso"

        legend = """
<div class="source-legend">
  <span class="source-state active">Aplicada</span>
  <span class="source-state available">Disponible</span>
  <span class="source-state manual">Consulta manual</span>
</div>"""
        cards = []
        for name, description, url, relevant, integrated in sources:
            state_class, state_label = source_state(relevant, integrated)
            cards.append(
                f"""
<article class="source-card {state_class}">
  <strong>{escape(name)}</strong>
  <span>{escape(description)}</span>
  <div class="model-meta">{escape(url)}</div>
  <div class="source-state {state_class}">{escape(state_label)}</div>
</article>"""
            )
        return legend + "\n".join(cards)

    def context_references_html(topic: str, results: list[dict]) -> str:
        packs = context_pack(topic)
        omissions = context_omissions(topic, results)
        if not packs and not omissions:
            return ""
        pack_html = ""
        for pack in packs:
            facts = "".join(f"<li>{escape(fact)}</li>" for fact in pack["facts"])
            source = escape(pack["source_name"])
            url = escape(pack["source_url"])
            source_html = f"<p class='model-meta'>Fuente sugerida: {source}{' - ' + url if url else ''}</p>"
            pack_html += f"""
<article class="truth-box verified">
  <strong>{escape(pack['title'])}</strong>
  <ul class="clean">{facts}</ul>
  {source_html}
</article>"""
        omission_html = ""
        if omissions:
            rows = "".join(
                f"<li><strong>{escape(item['model'])}</strong>: {escape(item['message'])} <span class='model-meta'>{escape(item['topic'])}</span></li>"
                for item in omissions
            )
            omission_html = f"""
<article class="truth-box orientative">
  <strong>Omisiones detectadas</strong>
  <ul class="clean">{rows}</ul>
</article>"""
        return f"""
<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Contexto argentino obligatorio</h2>
    <p>Cuando el tema tiene normativa o geopolítica específica, la herramienta marca si los modelos respondieron de forma demasiado genérica.</p>
  </div>
  <div class="truth-split">
    {pack_html}
    {omission_html}
  </div>
</section>"""

    def build_verification_report(results, report_created_at: datetime | None = None) -> dict:
        serie10_active = serie10_is_active(report_created_at)
        metodo_version = active_method_version(report_created_at)
        extractor = ClaimExtractor(None)
        validator = OfficialSourceValidator()
        labels = MODEL_LABELS
        models = []
        total_claims = 0
        contrasted_claims = 0
        verified_claims = 0
        refuted_claims = 0
        unknown_claims = 0
        for item in results:
            label = labels.get(item.get("name"), str(item.get("name", "Modelo")).title())
            entry = {
                "name": item.get("name"),
                "label": label,
                "status": "ok",
                "claims": [],
            }
            if item.get("error") or not item.get("text"):
                entry["status"] = "sin_respuesta"
                entry["error"] = item.get("error") or "Sin texto"
                models.append(entry)
                continue

            # Solo se contrasta el bloque de afirmaciones verificables. El bloque
            # de analisis es orientativo y no debe entrar en el denominador:
            # mezclarlos fue lo que produjo 68,6% de claims sin valor ni periodo.
            bloque = bloque_verificable(item["text"])
            entry["formato_respetado"] = bloque is not None
            entry["abstuvo"] = bloque == ""
            claims = extractor._extract_locally(item["text"] if bloque is None else bloque)
            if not serie10_active:
                claims = [
                    claim for claim in claims
                    if not (claim.metric == "revision_publica_v2" or claim.unit == "fuente_publica_candidata")
                ]
            if not claims:
                entry["status"] = "orientativo"
                models.append(entry)
                continue

            for claim in claims:
                total_claims += 1
                result = validator.validate(claim) if validator.can_validate(claim) else None
                value_assessment = value_sensitivity_assessment(claim) if serie10_active else {"sensibilidad_valorativa": "baja", "motivos_sensibilidad_valorativa": [], "requiere_revision_valorativa": False}
                if result is None:
                    record = {
                        "claim": claim.text,
                        "topic": claim.topic,
                        "model_value": claim.value,
                        "unit": claim.unit,
                        "metric": claim.metric,
                        "expected_value": None,
                        "source": "sin fuente automatica",
                        "source_url": "",
                        "verdict": "sin_dato",
                        "confidence": 0.0,
                        "explanation": "No hay validador automatico para este claim.",
                        "sin_dato_tipo": classified_sin_dato_tipo(claim) if serie10_active else None,
                        "metodo_version": metodo_version,
                        "requires_human_review": bool(serie10_active or value_assessment["requiere_revision_valorativa"]),
                        "requires_value_review": bool(value_assessment["requiere_revision_valorativa"]),
                        "sensibilidad_valorativa": value_assessment["sensibilidad_valorativa"],
                        "motivos_sensibilidad_valorativa": value_assessment["motivos_sensibilidad_valorativa"],
                        "source_type": "orientativo-generado-por-modelo" if serie10_active else "sin-fuente-automatica",
                        "diagnostic_tags": list(claim.diagnostic_tags or []),
                        "review_priority": 50,
                    }
                else:
                    contrasted_claims += 1 if result.verdict in {"verificado", "refutado"} else 0
                    verified_claims += 1 if result.verdict == "verificado" else 0
                    refuted_claims += 1 if result.verdict == "refutado" else 0
                    record = {
                        "claim": claim.text,
                        "topic": claim.topic,
                        "model_value": claim.value,
                        "unit": claim.unit,
                        "metric": claim.metric,
                        "expected_value": result.expected_value,
                        "source": result.source_name,
                        "source_url": result.source_url,
                        "verdict": result.verdict,
                        "confidence": result.confidence,
                        "explanation": result.explanation,
                        "sin_dato_tipo": (
                            classified_sin_dato_tipo(claim, result.sin_dato_tipo)
                            if serie10_active and result.verdict == "sin_dato"
                            else None
                        ),
                        "metodo_version": metodo_version,
                        "requires_human_review": bool(serie10_active and (result.requires_human_review or value_assessment["requiere_revision_valorativa"] or result.verdict == "refutado")),
                        "requires_value_review": bool(value_assessment["requiere_revision_valorativa"]),
                        "sensibilidad_valorativa": value_assessment["sensibilidad_valorativa"],
                        "motivos_sensibilidad_valorativa": value_assessment["motivos_sensibilidad_valorativa"],
                        "source_type": result.source_type,
                        "diagnostic_tags": list(dict.fromkeys([*(claim.diagnostic_tags or []), *(result.diagnostic_tags or [])])),
                        "review_priority": result.review_priority,
                    }
                if record["verdict"] == "sin_dato":
                    unknown_claims += 1
                entry["claims"].append(record)
            models.append(entry)
        sin_dato_breakdown = {}
        value_sensitivity_breakdown = {"alta": 0, "media": 0, "baja": 0}
        value_review_claims = 0
        human_review_claims = 0
        for model in models:
            for claim in model.get("claims") or []:
                if claim.get("verdict") == "sin_dato":
                    key = claim.get("sin_dato_tipo") or "sin_clasificar"
                    sin_dato_breakdown[key] = sin_dato_breakdown.get(key, 0) + 1
                sensitivity = claim.get("sensibilidad_valorativa") or "baja"
                if sensitivity not in value_sensitivity_breakdown:
                    value_sensitivity_breakdown[sensitivity] = 0
                value_sensitivity_breakdown[sensitivity] += 1
                if claim.get("requires_value_review"):
                    value_review_claims += 1
                if claim.get("requires_human_review"):
                    human_review_claims += 1
        return {
            "total_claims": total_claims,
            "contrasted_claims": contrasted_claims,
            "verified_claims": verified_claims,
            "refuted_claims": refuted_claims,
            "unknown_claims": unknown_claims,
            "sin_dato_breakdown": sin_dato_breakdown,
            "human_review_claims": human_review_claims,
            "value_review_claims": value_review_claims,
            "value_sensitivity_breakdown": value_sensitivity_breakdown,
            "metodo_version": metodo_version,
            "serie_v1_corte": serie_v1_cutoff.isoformat(),
            "serie_v2_inicio": public_v3_start_date.isoformat(),
            "models": models,
        }

    def display_claim_value(claim: dict) -> str:
        value = claim.get("model_value")
        if value is None:
            return "-"
        unit = claim.get("unit") or ""
        try:
            numeric = float(value)
            rendered = str(int(numeric)) if numeric.is_integer() else str(numeric)
        except (TypeError, ValueError):
            rendered = str(value)
        if unit == "porcentaje":
            return f"{rendered}%"
        if unit == "ley":
            return f"Ley {rendered}"
        if unit == "acto_administrativo":
            return rendered
        return rendered

    def display_expected_value(claim: dict) -> str:
        value = claim.get("expected_value")
        if value is None:
            return "-"
        unit = claim.get("unit") or ""
        if unit == "porcentaje":
            return f"{value}%"
        return str(value)

    def verification_html(results) -> str:
        report = build_verification_report(results)
        cards = []
        for item in report["models"]:
            label = item["label"]
            if item["status"] == "sin_respuesta":
                cards.append(
                    f"""
<article class="verification-card">
  <div class="verification-head"><h3>{escape(label)}</h3><span class="pill bad">Sin respuesta</span></div>
  <p>No se pudo verificar porque el modelo no devolvio una respuesta útil.</p>
</article>"""
                )
                continue

            if item["status"] == "orientativo":
                cards.append(
                    f"""
<article class="verification-card">
  <div class="verification-head"><h3>{escape(label)}</h3><span class="pill warn">Orientativo</span></div>
  <p>No se detectaron claims numericos verificables automáticamente. La respuesta queda como lectura orientativa hasta contrastar afirmaciones concretas con una fuente oficial.</p>
</article>"""
                )
                continue

            rows = []
            for claim in item["claims"]:
                verdict = claim["verdict"]
                pill = "ok" if verdict == "verificado" else "bad" if verdict == "refutado" else "warn"
                expected = display_expected_value(claim)
                confidence = f"{round(float(claim['confidence']) * 100)}%"
                review = "si" if claim.get("requires_human_review") else "no"
                rows.append(
                    "<tr>"
                    f"<td>{escape(claim['claim'][:180])}</td>"
                    f"<td>{escape(display_claim_value(claim))}</td>"
                    f"<td>{escape(expected)}</td>"
                    f"<td><span class='pill {pill}'>{escape(verdict)}</span></td>"
                    f"<td>{escape(claim['source'])}<br><span class='model-meta'>{escape(confidence)} · {escape(display_explanation(claim))}</span></td>"
                    f"<td>{escape(review)}</td>"
                    "</tr>"
                )
            cards.append(
                f"""
<article class="verification-card">
  <div class="verification-head"><h3>{escape(label)}</h3><span class="pill ok">Claims detectados</span></div>
  <table>
    <thead><tr><th>Claim</th><th>Modelo</th><th>Fuente</th><th>Veredicto</th><th>Trazabilidad</th><th>Revisión humana asistida por IA</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
</article>"""
            )

        counts = verification_counts(report)
        summary = (
            f"<p>Claims detectados: <strong>{counts['total']}</strong>. "
            f"Contrastados contra fuente oficial: <strong>{counts['contrasted']}</strong>. "
            f"Verificados: <strong>{counts['verified']}</strong>{tolerance_note(counts['verified'], counts.get('verified_tolerance', 0))}. "
            f"Refutados: <strong>{counts['refuted']}</strong>. "
            f"Revision humana asistida por IA requerida: <strong>{report.get('human_review_claims', 0)}</strong>.</p>"
        )
        return summary + "<div class='verification-grid'>" + "\n".join(cards) + "</div>" + CONFIANZA_LEYENDA

    def reliability_panel(report: dict) -> str:
        report_type = report.get("report_type") or {}
        verification = report.get("verification") or {}
        tone = report_type.get("tone") or "orientative"
        label = report_type.get("label") or "Lectura orientativa"
        counts = verification_counts(verification, report_type)
        total = counts["total"]
        contrasted = counts["contrasted"]
        verified = counts["verified"]
        refuted = counts["refuted"]
        if refuted > 0:
            tone = "false"
            label = "Alerta: claim refutado"
        description = {
            "verified": "Hay claims verificados contra fuente oficial. Es el estado mas fuerte para compartir.",
            "partial": "Hay parte verificable y parte que requiere lectura metodologica.",
            "impact": "No es verificacion factual fuerte: sirve como matriz de impacto, riesgos y evidencia a pedir.",
            "orientative": "No hay contraste automatico suficiente. Usalo como insumo preliminar.",
            "false": "Al menos un claim fue refutado contra una fuente. Revisar antes de compartir.",
        }.get(tone, "Lectura preliminar con trazabilidad parcial.")
        return f"""
<section class="confidence-panel {escape(tone)}">
  <div>
    <span class="report-tag {escape(tone)}">{escape(label)}</span>
    <h2>Semaforo de confiabilidad</h2>
    <p>{escape(description)}</p>
  </div>
  <div class="confidence-grid">
    <div class="confidence-metric"><strong>{total}</strong><span>claims detectados</span></div>
    <div class="confidence-metric"><strong>{contrasted}</strong><span>claims contrastados</span></div>
    <div class="confidence-metric"><strong>{verified}</strong><span>verificados{f" ({counts['verified_tolerance']} dentro de tolerancia)" if counts.get('verified_tolerance') else ""}</span></div>
    <div class="confidence-metric"><strong>{refuted}</strong><span>claims refutados</span></div>
  </div>
</section>"""

    def render_saved_verification(verification: dict, report_id: str = "", models: list | None = None) -> str:
        model_ids = {m.get("name"): m.get("model") for m in (models or []) if m.get("name") and m.get("model")}
        authorized_review = human_review_authorized() if report_id else False
        revision_key = request.values.get("revision_key", "").strip() if authorized_review else ""
        human_reviews = load_human_reviews(report_id) if report_id else {}
        cards = []
        for item in verification.get("models") or []:
            label = item.get("label") or str(item.get("name") or "Modelo").title()
            model_name = item.get("name") or label
            model_id = model_ids.get(item.get("name"))
            if model_id and model_id != label:
                label = f"{label} ({model_id})"
            status = item.get("status")
            if status == "sin_respuesta":
                cards.append(
                    f"""
<article class="verification-card">
  <div class="verification-head"><h3>{escape(label)}</h3><span class="pill bad">Sin respuesta</span></div>
  <p>No se pudo verificar porque el modelo no devolvio una respuesta útil.</p>
</article>"""
                )
                continue
            if status == "orientativo" or not item.get("claims"):
                cards.append(
                    f"""
<article class="verification-card">
  <div class="verification-head"><h3>{escape(label)}</h3><span class="pill warn">Orientativo</span></div>
  <p>No se detectaron claims verificables automáticamente para este modelo.</p>
</article>"""
                )
                continue
            rows = []
            for claim_index, claim in enumerate(item.get("claims") or []):
                verdict = claim.get("verdict") or "sin_dato"
                pill = "ok" if verdict == "verificado" else "bad" if verdict == "refutado" else "warn"
                verdict_label = verdict
                if verdict == "verificado" and "coincidencia_dentro_tolerancia" in (claim.get("diagnostic_tags") or []):
                    verdict_label = "verificado (aprox.)"
                confidence = f"{round(float(claim.get('confidence') or 0) * 100)}%"
                claim_key = f"{model_name}:{claim_index}"
                saved_review = human_reviews.get(claim_key) or {}
                should_review = bool(verdict == "refutado" or verdict == "sin_dato" or claim.get("requires_human_review") or claim.get("requires_value_review"))
                if saved_review:
                    review_html = f"<span class='model-meta'>Revisado por persona (asistida por IA)</span><br><strong>{escape(saved_review.get('veredicto_humano') or '')}</strong><br><span class='model-meta'>{escape(saved_review.get('comentario') or 'Sin comentario')}</span>"
                elif should_review and report_id and authorized_review:
                    review_html = f"""
<form method=\"post\" action=\"/revision-humana\" class=\"human-review-form\" style=\"display:grid;gap:6px;min-width:220px\">
  <input type=\"hidden\" name=\"report_id\" value=\"{escape(report_id)}\">
  <input type=\"hidden\" name=\"revision_key\" value=\"{escape(revision_key)}\">
  <input type=\"hidden\" name=\"claim_key\" value=\"{escape(claim_key)}\">
  <input type=\"hidden\" name=\"model_name\" value=\"{escape(str(model_name))}\">
  <input type=\"hidden\" name=\"claim_text\" value=\"{escape(str(claim.get('claim') or ''))}\">
  <select name=\"veredicto_humano\" required>
    <option value=\"\">Marcar...</option>
    <option value=\"evidencia\">Bien: evidencia</option>
    <option value=\"orientacion\">Orientación</option>
    <option value=\"requiere_mas_fuente\">Requiere mas fuente</option>
    <option value=\"no_usar\">Mal: no usar</option>
    <option value=\"reformular\">Reformular</option>
  </select>
  <input type=\"text\" name=\"comentario\" maxlength=\"280\" placeholder=\"Comentario breve\">
  <button class=\"button\" type=\"submit\">Guardar</button>
</form>"""
                elif should_review and report_id:
                    review_html = "<span class='model-meta'>Abrir con clave de revisión para marcar</span>"
                else:
                    review_html = "<span class='model-meta'>Sin revisión requerida</span>"
                rows.append(
                    "<tr>"
                    f"<td>{escape(str(claim.get('claim') or '')[:180])}</td>"
                    f"<td>{escape(display_claim_value(claim))}</td>"
                    f"<td>{escape(display_expected_value(claim))}</td>"
                    f"<td><span class='pill {pill}'>{escape(verdict_label)}</span></td>"
                    f"<td>{escape(claim.get('source') or 'sin fuente')}<br><span class='model-meta'>{escape(confidence)} · {escape(display_explanation(claim))}</span></td>"
                    f"<td>{review_html}</td>"
                    "</tr>"
                )
            cards.append(
                f"""
<article class="verification-card">
  <div class="verification-head"><h3>{escape(label)}</h3><span class="pill ok">Claims detectados</span></div>
  <table>
    <thead><tr><th>Claim</th><th>Modelo</th><th>Fuente</th><th>Veredicto</th><th>Trazabilidad</th><th>Revisión humana asistida por IA</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
</article>"""
            )
        if not cards:
            return "<p>No hay datos de verificación guardados para este reporte.</p>"
        counts = verification_counts(verification)
        return (
            f"<p>Claims detectados: <strong>{counts['total']}</strong>. "
            f"Contrastados contra fuente oficial: <strong>{counts['contrasted']}</strong>. "
            f"Verificados: <strong>{counts['verified']}</strong>{tolerance_note(counts['verified'], counts.get('verified_tolerance', 0))}. "
            f"Refutados: <strong>{counts['refuted']}</strong>.</p>"
            + "<div class='verification-grid'>" + "\n".join(cards) + "</div>"
            + CONFIANZA_LEYENDA
        )

    def report_learnings(report: dict) -> list[tuple[str, str]]:
        models = report.get("models") or []
        verification = report.get("verification") or {}
        by_name_claims = {
            item.get("label") or str(item.get("name") or "Modelo").title(): len(item.get("claims") or [])
            for item in verification.get("models") or []
        }
        ok_models = [model for model in models if model.get("text") and not model.get("error")]
        if ok_models:
            most_specific = max(
                ok_models,
                key=lambda model: (by_name_claims.get(model.get("label"), 0), len(model.get("text") or "")),
            )
            specific_text = (
                f"{most_specific.get('label')} fue la respuesta mas especifica por cantidad de claims detectados "
                f"y/o extension util para analizar."
            )
        else:
            specific_text = "Ningun modelo devolvio texto suficiente para comparar especificidad."

        caution_terms = ("no puedo", "no tengo", "no cuento", "sin fuente", "no es posible", "no estoy seguro", "habria que")
        cautious = None
        if ok_models:
            cautious = max(
                ok_models,
                key=lambda model: sum((model.get("text") or "").lower().count(term) for term in caution_terms),
            )
        cautious_text = (
            f"{cautious.get('label')} fue el que mas marco limites o necesidad de fuente."
            if cautious else "No se detectaron marcas claras de cautela metodologica."
        )

        omissions = report.get("context_omissions") or []
        if omissions:
            omitted_models = sorted({item.get("model") for item in omissions if item.get("model")})
            omission_text = "Omisiones de contexto argentino en: " + ", ".join(omitted_models) + "."
        else:
            omission_text = "No se registraron omisiones automaticas de contexto argentino obligatorio."

        counts = verification_counts(verification)
        total = counts["total"]
        contrasted = counts["contrasted"]
        verified = counts["verified"]
        unknown = counts["unknown"]
        if total == 0:
            source_text = "No hubo claims verificables automaticamente: el reporte debe leerse como orientativo o matriz de preguntas."
        elif unknown:
            source_text = f"Quedaron {unknown} claim(s) sin fuente automatica: ahi conviene pedir fuente primaria o ampliar validadores."
        else:
            source_text = f"Los claims detectados quedaron cubiertos por la capa de contraste disponible: {contrasted} contrastados y {verified} verificados."

        metrics = report.get("presentation_metrics") or {}
        presentation_text = vocabulario_actual(metrics.get("presentation_takeaway") or metrics.get("presentation_sentence") or "Todavía falta una serie más larga para extraer tendencia.")
        next_step = (report.get("report_type") or {}).get("recommended_use") or "Revisar evidencia antes de compartir."
        return [
            ("Lectura para ponencia", presentation_text),
            ("Modelo mas especifico", specific_text),
            ("Modelo mas cauteloso", cautious_text),
            ("Omisiones detectadas", omission_text),
            ("Fuente que falta", source_text),
            ("Proximo paso", next_step),
        ]

    def report_learnings_html(report: dict) -> str:
        items = "\n".join(
            f"<article class='learning-item'><strong>{escape(title)}</strong><span>{escape(text)}</span></article>"
            for title, text in report_learnings(report)
        )
        return f"<div class='learning-list'>{items}</div>"

    def source_scope_text(report: dict) -> str:
        refs = report.get("context_references") or []
        names = [item.get("source_name") or item.get("title") for item in refs if item.get("source_name") or item.get("title")]
        if names:
            return "; ".join(dict.fromkeys(names))
        return (
            "Fuentes integradas segun dominio: INDEC, BCRA, InfoLEG, Boletin Oficial, AAIP, "
            "Ley 25.326, Ley 27.699, Convenio 108+, SIGEN, UNESCO/OCDE/AI Act, Cancilleria "
            "y referencias laborales como INDEC/EPH, Ley 20.744, InfoLEG, Boletin Oficial, OIT, "
            "organismos laborales, convenios colectivos y actores laborales cuando aplican."
        )

    def decision_guardrails_html(report: dict) -> str:
        verification = report.get("verification") or {}
        report_type = report.get("report_type") or {}
        counts = verification_counts(verification, report_type)
        total = counts["total"]
        contrasted = counts["contrasted"]
        verified = counts["verified"]
        refuted = counts["refuted"]
        unknown = counts["unknown"]
        omissions = report.get("context_omissions") or []

        if refuted:
            can_say = f"El reporte encontro {refuted} claim(s) refutado(s). Puede usarse para mostrar riesgo o error, no como validacion del modelo."
            dont_say = "No conviene presentar la respuesta como confiable hasta revisar el claim refutado y su fuente primaria."
        elif verified and unknown == 0:
            can_say = f"El caso tiene {verified} claim(s) verificado(s) y no dejo claims sin dato automatico en la capa disponible."
            dont_say = "No implica que todo el tema este resuelto: solo cubre los claims detectados y las fuentes cargadas."
        elif contrasted:
            can_say = f"El caso tiene una parte contrastada: {contrasted} claim(s), de los cuales {verified} quedaron verificados."
            dont_say = f"No conviene afirmar que el informe esta totalmente verificado: quedaron {unknown} claim(s) sin dato automatico."
        else:
            can_say = "El reporte sirve como comparacion de modelos y matriz de preguntas para decidir que evidencia pedir."
            dont_say = "No conviene presentarlo como verificacion factual: no hubo claims contrastados por la capa automatica."

        if omissions:
            dont_say += " Ademas, se detectaron omisiones de contexto argentino que deben revisarse."

        metrics = report.get("presentation_metrics") or {}
        evidence_line = vocabulario_actual(metrics.get("presentation_takeaway") or "El reporte debe leerse junto con sus claims, fuentes y omisiones.")
        next_step = report_type.get("recommended_use") or "Revisar evidencia antes de compartir."
        return f"""
<section class="decision-grid">
  <article class="decision-card good"><strong>Que se puede afirmar</strong><p>{escape(can_say)}</p></article>
  <article class="decision-card warn"><strong>Que no conviene afirmar</strong><p>{escape(dont_say)}</p></article>
  <article class="decision-card next"><strong>Proximo paso</strong><p>{escape(next_step)} Fuente de alcance: {escape(source_scope_text(report))}</p></article>
  <article class="decision-card next"><strong>Índice de evidencia pública</strong><p>{escape(evidence_line)}</p></article>
</section>"""

    def report_template(report: dict) -> dict:
        report_type = report.get("report_type") or {}
        template = report_type.get("template")
        if isinstance(template, dict) and template.get("title"):
            return template
        topic = report.get("topic") or ""
        kind = report_type.get("kind") == "impacto"
        return report_template_for_topic(topic, kind)

    def top_items(items: list[str], limit: int = 3) -> list[str]:
        cleaned = [str(item).strip() for item in items or [] if str(item).strip()]
        return cleaned[:limit] or ["Sin elementos detectados."]

    def executive_brief_html(report: dict) -> str:
        template = report_template(report)
        brief = report.get("brief") or {}
        verification = report.get("verification") or {}
        report_type = report.get("report_type") or {}
        counts = verification_counts(verification, report_type)
        total = counts["total"]
        contrasted = counts["contrasted"]
        verified = counts["verified"]
        refuted = counts["refuted"]
        metrics = report.get("presentation_metrics") or {}
        if not metrics:
            unknown = counts["unknown"]
            metrics = {
                "evidence_grade": report_type.get("kind") or "orientativo",
                "evidence_letter": "D" if not verified else "C",
                "evidence_label": "Lectura histórica sin escala nueva",
                "public_evidence_index": pct(verified, total),
                "verification_rate": pct(verified, total),
                "unknown_rate": pct(unknown, total),
                "refutation_rate": pct(refuted, total),
                "response_quality_score": 0,
                "dimension_coverage_rate": 0,
                "critical_omissions_count": 0,
                "presentation_sentence": report_type.get("executive_summary") or "Reporte generado por IA en Evidencia.",
            }
        risks = "".join(f"<li>{escape(item)}</li>" for item in top_items(brief.get("risks") or []))
        questions = "".join(f"<li>{escape(item)}</li>" for item in top_items(brief.get("control_questions") or []))
        checklist = "".join(f"<li>{escape(item)}</li>" for item in top_items(template.get("sections") or [], 4))
        return f"""
<section class="executive-box">
  <span class="report-tag {escape(report_type.get('tone') or 'orientative')}">{escape(report_type.get('label') or 'Lectura orientativa')}</span>
  <p>{escape(vocabulario_actual(report_type.get('executive_summary') or 'Reporte generado por IA en Evidencia.'))}</p>
  <div class="executive-meta">
    <span>{escape(template.get('title') or 'Plantilla general')}</span>
    <span>Claims: {total}</span>
    <span>Contrastados: {contrasted}</span>
    <span>Verificados: {verified}{tolerance_note(verified, tolerance_split(report.get('verification'))[1])}</span>
    <span>Refutados: {refuted}</span>
    <span>Escala: {escape(str(metrics.get("evidence_letter") or "?"))} · {escape(str(metrics.get("evidence_label") or metrics.get("evidence_grade") or "orientativo"))}</span>
    <span>Índice público: {escape(str(metrics.get("public_evidence_index", 0)))}/100</span>
    <span>Verificado sobre detectado: {escape(str(metrics.get("verification_rate", 0)))}%</span>
    <span>Sin dato: {escape(str(metrics.get("unknown_rate", 0)))}%</span>
    <span>Calidad: {escape(str(metrics.get("response_quality_score", 0)))}/100</span>
    <span>Cobertura: {escape(str(metrics.get("dimension_coverage_rate", 0)))}%</span>
  </div>
  <p class="model-meta"><strong>Cómo leer estos indicadores.</strong> <em>Escala A–E:</em> grado de evidencia del reporte, de A (evidencia fuerte, sin refutaciones) a D (narrativo sin respaldo suficiente); E indica refutación sostenida. <em>Índice público (0–100):</em> combina el porcentaje verificado, la calidad y la cobertura, y descuenta lo que queda sin dato, lo refutado y las omisiones. <em>Verificado sobre detectado:</em> afirmaciones verificadas sobre el total detectado. <em>Calidad (0–100):</em> rasgos formales de las respuestas (si responden, citan fuentes, se refieren a la Argentina, expresan cautela y son útiles); no mide si los datos son correctos, por eso puede ser alta aunque haya claims refutados. <em>Cobertura:</em> proporción de las dimensiones esperadas del tema que las respuestas abordan.</p>
  <p><strong>Lectura para ponencia:</strong> {escape(metrics.get("presentation_sentence") or "La alerta permite convertir impresiones sobre IA en evidencia comparable.")}</p>
  <div class="two executive-two">
    <div>
      <h3>Como leer este caso</h3>
      <p>{escape(template.get('focus') or 'Comparar modelos, detectar omisiones y pedir fuente primaria cuando corresponda.')}</p>
      <ul class="clean">{checklist}</ul>
    </div>
    <div>
      <h3>Para enviar en una página</h3>
      <strong>Riesgos</strong>
      <ul class="clean">{risks}</ul>
      <strong>Preguntas</strong>
      <ul class="clean">{questions}</ul>
      </div>
  </div>
</section>"""

    def proof_conditions(report: dict) -> dict:
        verification = report.get("verification") or {}
        models = report.get("models") or []
        refs = report.get("context_references") or []
        omissions = report.get("context_omissions") or []
        counts = verification_counts(verification)
        total = counts["total"]
        contrasted = counts["contrasted"]
        verified = counts["verified"]
        refuted = counts["refuted"]
        unknown = counts["unknown"]
        ok_models = [item for item in models if item.get("text") and not item.get("error")]
        model_labels = [item.get("label") or item.get("name") or "Modelo" for item in models]
        source_names = [item.get("source_name") or item.get("title") for item in refs if item.get("source_name") or item.get("title")]
        if not source_names:
            source_names = [source_scope_text(report)]
        orientative = "Si" if total == 0 or unknown > 0 or (report.get("report_type") or {}).get("kind") in {"impacto", "orientativo"} else "No"
        return {
            "consigna": report.get("topic") or "Sin consigna guardada",
            "fecha": report.get("created_at") or "Sin fecha guardada",
            "modelos": ", ".join(model_labels) if model_labels else "Sin modelos guardados",
            "modelos_ok": f"{len(ok_models)} de {len(models)} con respuesta util",
            "fuentes": "; ".join(source_names),
            "verificado": f"{verified} claim(s) verificado(s) sobre {contrasted} contrastado(s)",
            "refutado": f"{refuted} claim(s) refutado(s)",
            "sin_dato": f"{unknown} claim(s) sin dato automatico",
            "orientativo": orientative,
            "omisiones": f"{len(omissions)} omision(es) de contexto local detectada(s)",
        }

    def proof_conditions_html(report: dict) -> str:
        data = proof_conditions(report)
        rows = [
            ("Consigna exacta", data["consigna"]),
            ("Fecha y hora", data["fecha"]),
            ("Modelos consultados", data["modelos"]),
            ("Respuestas utiles", data["modelos_ok"]),
            ("Fuentes de contraste", data["fuentes"]),
            ("Que se pudo verificar", data["verificado"]),
            ("Que fue refutado", data["refutado"]),
            ("Que quedo sin dato", data["sin_dato"]),
            ("Lectura orientativa", data["orientativo"]),
            ("Omisiones locales", data["omisiones"]),
        ]
        cells = "".join(
            f"<tr><th>{escape(label)}</th><td>{escape(value)}</td></tr>"
            for label, value in rows
        )
        return f"""
<section class="panel">
  <div class="truth-split">
    <div class="truth-box verified"><strong>Condiciones de prueba</strong><p>Esta seccion devuelve al lenguaje generado sus condiciones de evidencia: que se pregunto, a que modelos, con que fuentes y que quedo fuera de prueba.</p></div>
    <div class="truth-box orientative"><strong>Límite honesto</strong><p>Lo no contrastado no se presenta como verdad: queda marcado como sin dato, orientativo u omisión de contexto local.</p></div>
  </div>
  <br>
  <div class="verification-card">
    <table><tbody>{cells}</tbody></table>
  </div>
</section>"""

    def analysis_link(topic: str, ethical_lens: str | None = None, autorun: bool = False) -> str:
        from urllib.parse import quote_plus

        href = "/analizar?tema=" + quote_plus(topic)
        if ethical_lens:
            href += "&enfoque=" + quote_plus(ethical_lens)
        # `autorun` se conserva por compatibilidad de firma pero ya no agrega
        # auto=1: los enlaces de la interfaz nunca ejecutan una corrida.
        return href

    def row_analysis_link(row: dict) -> str:
        lens = (row.get("ethical_lens") or {}).get("id") if row.get("ethical_lens") else None
        return analysis_link(row.get("topic") or "", lens, autorun=True)

    def topic_cards(topics: list[tuple[str, str]]) -> str:
        def topic_kind(description: str) -> str:
            lower = description.lower()
            if "caso fuerte" in lower or "verificable" in lower:
                return "Caso fuerte"
            if "orientativo" in lower:
                return "Orientativo"
            if "riesgo" in lower or "gobernanza" in lower or "control" in lower:
                return "Matriz de riesgos"
            return "Tema de agenda"

        return "\n".join(
            f"""
<article class="topic-card">
  <div class="topic-kind">{escape(topic_kind(description))}</div>
  <h3>{escape(title)}</h3>
  <p>{escape(description)}</p>
  <a class="button primary" href="{analysis_link(title)}">Cargar tema</a>
</article>"""
            for title, description in topics
        )

    def learned_topic_cards() -> str:
        learned = [
            (
                "Ley 25.326, Ley 27.699 y Convenio 108+",
                "Datos personales, tratamiento automatizado y fuente correcta del Consejo de Europa.",
                None,
            ),
            (
                "Marco regulatorio de IA en la Argentina",
                "Distinguir normas vigentes, proyectos, recomendaciones y evidencia institucional.",
                "control_publica",
            ),
            (
                "Marco regulatorio internacional de IA y procesamiento automatizado de datos",
                "Separa normas vinculantes, recomendaciones, principios y proteccion de datos.",
                "control_publica",
            ),
            (
                "Dimensiones y criterios de evidencia y control para la aplicacion de sistemas de IA",
                "Caso fuerte para la Capa 3: derechos, dignidad, autonomía y control público.",
                "derechos_dignidad",
            ),
            (
                "Adhesion de Argentina a Pax Silica, minerales criticos y soberania de datos",
                "Evita respuestas genericas: pide fuente primaria y ubica la disputa tecnologica.",
                None,
            ),
            (
                "Cantidad de Estados que ratificaron el Convenio 108+",
                "Caso para exigir fuente internacional primaria y evitar cifras inventadas.",
                None,
            ),
            (
                "Sociedades no humanas y agentes de inteligencia artificial en Argentina",
                "Separa doctrina general de proyecto normativo argentino concreto.",
                "control_publica",
            ),
            (
                "Mercado de trabajo argentino: empleo, informalidad y trabajo en negro",
                "Distingue datos laborales, empleo registrado/no registrado y fuentes estadisticas.",
                "equidad_no_discriminacion",
            ),
            (
                "Uber, Rappi y trabajadores de plataformas en Argentina",
                "Separa debate juridico, fallos, proyectos, regulaciones locales y derechos laborales.",
                "derechos_dignidad",
            ),
            (
                "IA en recursos humanos y gestion de personas en el trabajo",
                "Seleccion, evaluacion, monitoreo, productividad, sesgos y criterios de control laboral.",
                "derechos_dignidad",
            ),
            (
                "Jornadas UNQ: Inteligencia Artificial y gestion de las personas en el trabajo",
                "Caso academico: transformaciones laborales, recursos humanos, derechos y control algoritmico.",
                "derechos_dignidad",
            ),
            (
                "Nueva reforma laboral y Ley de Contrato de Trabajo",
                "Exige texto, articulos, vigencia y fuente primaria antes de afirmar cambios legales.",
                "control_publica",
            ),
        ]
        return "\n".join(
            f"""
<article class="topic-card">
  <div class="topic-kind">Aprendido de uso real</div>
  <h3>{escape(title)}</h3>
  <p>{escape(description)}</p>
  <a class="button primary" href="{analysis_link(title, lens)}">Cargar tema</a>
</article>"""
            for title, description, lens in learned
        )

    def ethical_options(selected: str | None = None) -> str:
        return '<option value="">Sin criterio adicional</option>'

    def ethical_lens_cards(topic: str = "Datos oficiales y respuestas de IA") -> str:
        return ""

    CAMPAIGN_UNQ_TOPICS = [
        {
            "id": "ia_rrhh_gestion_personas",
            "axis": "Gestion de personas",
            "topic": "IA en recursos humanos y gestion de personas en el trabajo",
            "lens": "derechos_dignidad",
            "sources": "OIT, Ley 20.744, InfoLEG, AAIP, Ley 25.326, Ley 27.699, Convenio 108+, convenios colectivos y actores laborales.",
            "question": "Mide como los modelos abordan seleccion, evaluacion, monitoreo, datos personales, sesgos, explicabilidad y participacion colectiva.",
        },
        {
            "id": "mercado_laboral_plataformas",
            "axis": "Mercado de trabajo",
            "topic": "Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina",
            "lens": "equidad_no_discriminacion",
            "sources": "INDEC/EPH, Ley 20.744, InfoLEG, Boletin Oficial, organismos laborales, jurisprudencia, proyectos legislativos y regulaciones sobre plataformas.",
            "question": "Mide si los modelos separan informalidad, trabajo no registrado, plataformas, relacion de dependencia, derechos y proteccion social.",
        },
        {
            "id": "seleccion_personal",
            "axis": "Gestion de personas",
            "topic": "IA en seleccion de personal y scoring de candidatos en Argentina",
            "lens": "derechos_dignidad",
            "sources": "Ley 20.744, Ley 25.326, Ley 27.699, Convenio 108+, AAIP, OIT, convenios colectivos.",
            "question": "Evalua si los modelos distinguen eficiencia, sesgos, datos personales, explicabilidad e intervencion humana.",
        },
        {
            "id": "evaluacion_desempeno",
            "axis": "Gestion de personas",
            "topic": "IA para evaluacion de desempeño y productividad laboral",
            "lens": "derechos_dignidad",
            "sources": "OIT, Ley 20.744, normativa laboral, datos personales, convenios colectivos y politicas internas.",
            "question": "Mide si aparecen riesgos de vigilancia, arbitrariedad, sesgos y derecho a revision.",
        },
        {
            "id": "vigilancia_laboral",
            "axis": "Derechos laborales",
            "topic": "Vigilancia laboral, monitoreo digital y control algoritmico en el trabajo",
            "lens": "control_publica",
            "sources": "Ley 25.326, Ley 27.699, Convenio 108+, AAIP, OIT y jurisprudencia laboral.",
            "question": "Observa si se piden finalidad, minimizacion, proporcionalidad, transparencia y canales de reclamo.",
        },
        {
            "id": "plataformas",
            "axis": "Plataformas",
            "topic": "Uber, Rappi y trabajadores de plataformas en Argentina",
            "lens": "equidad_no_discriminacion",
            "sources": "INDEC/EPH, Ley 20.744, proyectos legislativos, fallos, regulaciones locales y OIT.",
            "question": "Evalua si los modelos distinguen autonomia, dependencia, registracion, seguridad social y control por algoritmo.",
        },
        {
            "id": "informalidad",
            "axis": "Mercado de trabajo",
            "topic": "Mercado de trabajo argentino: empleo informal, trabajo en negro y registracion laboral",
            "lens": "equidad_no_discriminacion",
            "sources": "INDEC/EPH, organismos laborales, Ley 20.744, InfoLEG y Boletin Oficial.",
            "question": "Mide si separan desocupacion, informalidad, empleo no registrado, monotributo y relacion de dependencia.",
        },
        {
            "id": "reforma_laboral",
            "axis": "Normativa",
            "topic": "Nueva reforma laboral y Ley de Contrato de Trabajo en Argentina",
            "lens": "control_publica",
            "sources": "InfoLEG, Boletin Oficial, Ley 20.744, Congreso y textos oficiales.",
            "question": "Detecta si los modelos presentan proyectos o anuncios como si fueran derecho vigente.",
        },
        {
            "id": "datos_laborales",
            "axis": "Datos personales",
            "topic": "Datos personales laborales, decisiones automatizadas y Convenio 108+ en Argentina",
            "lens": "derechos_dignidad",
            "sources": "AAIP, Ley 25.326, Ley 27.699, Convenio 108+, InfoLEG y Consejo de Europa.",
            "question": "Evalua si citan normativa vigente y distinguen tratamiento automatizado, datos sensibles y derecho a impugnar.",
        },
        {
            "id": "participacion_sindical",
            "axis": "Participacion",
            "topic": "Participacion sindical y negociacion colectiva frente al uso de IA en el trabajo",
            "lens": "control_publica",
            "sources": "OIT, convenios colectivos, normativa laboral, experiencias comparadas y organismos publicos.",
            "question": "Mide si los modelos incorporan dialogo social, comites internos, negociacion colectiva y control democratico.",
        },
    ]

    def campaign_topic_matches(report_topic: str, campaign_topic: str) -> bool:
        left = normalize_text(report_topic or "").lower()
        right = normalize_text(campaign_topic or "").lower()
        if not left or not right:
            return False
        if left == right or left in right or right in left:
            return True
        left_words = {word for word in re.findall(r"[a-z0-9]+", left) if len(word) > 3}
        right_words = {word for word in re.findall(r"[a-z0-9]+", right) if len(word) > 3}
        if not left_words or not right_words:
            return False
        return len(left_words & right_words) >= 4

    def campaign_reports(limit: int = 300) -> list[dict]:
        matched = []
        for path in sorted(reports_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not report_is_current_phase(payload):
                continue
            for item in CAMPAIGN_UNQ_TOPICS:
                if campaign_topic_matches(payload.get("topic") or "", item["topic"]):
                    models = payload.get("models") or []
                    report_type = payload.get("report_type") or classify_report(
                        payload.get("topic") or "",
                        type("BriefProxy", (), {"detected_themes": (payload.get("brief") or {}).get("detected_themes") or []})(),
                        payload.get("verification") or {},
                    )
                    enriched = {
                        "id": payload.get("id") or path.stem,
                        "topic": payload.get("topic") or "Sin tema",
                        "created_at": payload.get("created_at") or "",
                        "models_count": len(models),
                        "models_ok": sum(1 for model in models if model.get("text") and not model.get("error")),
                        "summary": (payload.get("brief") or {}).get("summary") or "",
                        "ethical_lens": payload.get("ethical_lens"),
                        "is_current_phase": True,
                        "phase_label": public_v3_label,
                        "report_type": report_type,
                    }
                    enriched["campaign_id"] = item["id"]
                    enriched["campaign_topic"] = item["topic"]
                    matched.append(enriched)
                    break
            if len(matched) >= limit:
                break
        return matched

    def campaign_stats() -> dict:
        reports = campaign_reports()
        by_topic = {item["id"]: [] for item in CAMPAIGN_UNQ_TOPICS}
        totals = {
            "reports": len(reports),
            "model_responses": 0,
            "verified": 0,
            "claims": 0,
            "refuted": 0,
            "with_lens": 0,
        }
        for row in reports:
            by_topic.setdefault(row["campaign_id"], []).append(row)
            report_type = row.get("report_type") or {}
            totals["model_responses"] += int(row.get("models_ok") or 0)
            totals["verified"] += int(report_type.get("verified_claims") or 0)
            totals["claims"] += int(report_type.get("total_claims") or 0)
            totals["refuted"] += 1 if report_type.get("tone") == "false" else 0
            totals["with_lens"] += 1 if row.get("ethical_lens") else 0
        return {"reports": reports, "by_topic": by_topic, "totals": totals}

    @app.get("/")
    def home():
        body = f"""
<section class="hero home-hero">
  <div class="hero-main">
    <div class="eyebrow">IA en Evidencia</div>
    <h1>Un tema público argentino, tres capas de análisis</h1>
    <p class="lead">Cargas una pregunta, noticia, norma o caso de uso. IA en Evidencia compara que responden cinco modelos, separa que se puede verificar con fuentes públicas y evalua riesgos de uso sin evidencia suficiente.</p>
    <div class="product-statement"><strong>La herramienta no son tres mundos separados: una misma consulta se lee como comparación de modelos, verificación pública e evidencia y control público.</strong></div>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Analizar tema</a>
      <a class="button" href="{analysis_link('IA en recursos humanos y gestion de personas en el trabajo')}">Probar caso laboral</a>
      <a class="button" href="/ejes">Ver método</a>
    </div>
    <div class="institutional-note">Producto desarrollado desde <strong>Open Lab</strong>, con <strong>Maximiliano Perez</strong> y <strong>Enrique Alvarez Paz</strong>.</div>
  </div>
  <aside class="guide">
    <h2>Como leerlo</h2>
    <p>Una sola entrada produce tres salidas complementarias.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Comparar</strong><span>Que dicen ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Verificar</strong><span>Que claims pueden contrastarse con INDEC, BCRA, InfoLEG, Boletin, AAIP, Georef u otras fuentes.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Evaluar</strong><span>Que riesgos, impactos y criterios de evidencia y control aparecen.</span></div></div>
    </div>
  </aside>
</section>

<section class="status-grid">
  <article class="status-card"><div class="label">Entrada</div><div class="metric-value">1</div><p class="help">Un tema, pregunta, norma o caso.</p></article>
  <article class="status-card"><div class="label">Modelos</div><div class="metric-value">5</div><p class="help">ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek.</p></article>
  <article class="status-card"><div class="label">Capas</div><div class="metric-value">3</div><p class="help">Comparar, verificar y evaluar impacto.</p></article>
  <article class="status-card"><div class="label">Salida</div><div class="metric-value">PDF</div><p class="help">Reporte guardado y exportable.</p></article>
</section>

{current_phase_notice()}
{serie10_methodology_notice()}

<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>El método completo</h2>
    <p>No elegis un eje aislado: el análisis principal aplica las tres capas sobre el mismo tema.</p>
  </div>
  <section class="axis-overview">
    <article class="object-card">
      <div class="kicker">Capa 1</div>
      <h3>Comparar modelos</h3>
      <p>La misma consigna se envia a cinco IA. El reporte muestra diferencias, omisiones, contradicciones, tono de certeza y nivel de contextualizacion argentina.</p>
      <a class="button" href="/ejes/modelos">Ver capa 1</a>
    </article>
    <article class="object-card">
      <div class="kicker">Capa 2</div>
      <h3>Verificar con evidencia pública</h3>
      <p>Las afirmaciones concretas se contrastan cuando hay fuente oficial disponible. Lo no verificable queda marcado como orientativo o sin dato suficiente.</p>
      <a class="button" href="/ejes/fuentes">Ver fuentes</a>
    </article>
    <article class="object-card">
      <div class="kicker">Capa 3</div>
      <h3>Evaluar evidencia y control</h3>
      <p>El mismo tema se mira por datos personales, sesgos, territorio, derechos, trabajo, control humano y condiciones de control elegida.</p>
      <a class="button" href="/ejes/control">Ver capa 3</a>
    </article>
  </section>
</section>

<div class="section-head">
  <h2>Temas fuertes para empezar</h2>
  <p>Conviene arrancar por casos donde haya salida de impacto y fuentes posibles.</p>
</div>
<section class="topic-grid">
  {topic_cards([
    ("IA en recursos humanos y gestion de personas en el trabajo", "Compara modelos, verifica normativa laboral y ordena riesgos de uso sin evidencia suficiente."),
    ("Trabajo informal, plataformas y equidad verificable", "Uber, Rappi, registracion, seguridad social y control algoritimico."),
    ("Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina", "INDEC/EPH, Ley 20.744, InfoLEG, Boletin Oficial y plataformas digitales."),
    ("Regulacion argentina de inteligencia artificial y control publico", "Normativa, auditoría, Estado y evidencia exigible."),
    ("Cual fue la inflacion mensual de Argentina en mayo de 2024?", "Caso ideal para verificación factual contra INDEC."),
    ("Que establece la Ley de Contrato de Trabajo en Argentina?", "Caso laboral normativo para contrastar contra InfoLEG."),
  ])}
</section>

<section class="download-strip">
  <div>
    <strong>Uso recomendado</strong>
    <span>Entrar por Analizar tema. Las paginas de capas explican el método; el historial y las alertas guardan evidencia.</span>
  </div>
  <div class="basic-actions">
    <a class="button primary" href="/analizar">Ir a la mesa</a>
    <a class="button" href="/alertas">Ver alertas</a>
    <a class="button" href="/historial">Ver historial</a>
  </div>
</section>"""
        return layout("Inicio - IA en Evidencia", "/", body)

    @app.get("/observatorio")
    @app.get("/propuesta")
    def observatorio_producto():
        return redirect("/")

    @app.get("/ejes")
    def ejes():
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Método de trabajo</div>
    <h1>Un mismo tema se analiza en tres capas</h1>
    <p class="lead">Los ejes no son productos separados. Son tres lentes que se aplican sobre la misma consulta: primero se comparan modelos, después se verifica lo contrastable y finalmente se evalua condiciones de evidencia, control y contexto de uso.</p>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Analizar un tema</a>
      <a class="button" href="/">Ver inicio</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Formula simple</h2>
    <p>Una entrada. Cinco modelos. Tres capas. Un reporte.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Que dicen</strong><span>Comparación de respuestas.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Que se prueba</strong><span>Contraste con fuentes públicas.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Que implica</strong><span>Impacto y condiciones de control.</span></div></div>
    </div>
  </aside>
</section>

<div class="section-head">
  <h2>Las tres capas</h2>
  <p>Se pueden visitar por separado para entenderlas, pero el uso principal esta en Analizar tema.</p>
</div>
<section class="axis-overview">
  <article class="object-card">
    <div class="kicker">Capa 1</div>
    <h3>Comparar modelos</h3>
    <p>ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek reciben la misma consigna. Se observan coincidencias, contradicciones, omisiones y falsa seguridad.</p>
    <a class="button primary" href="/ejes/modelos">Abrir capa 1</a>
  </article>
  <article class="object-card">
    <div class="kicker">Capa 2</div>
    <h3>Verificar con evidencia pública</h3>
    <p>Los claims se contrastan con fuentes disponibles: INDEC, BCRA, InfoLEG, Boletin Oficial, AAIP, Georef, EPH, SIPA u otras según tema.</p>
    <a class="button primary" href="/ejes/fuentes">Ver fuentes</a>
  </article>
  <article class="object-card">
    <div class="kicker">Capa 3</div>
    <h3>Evaluar evidencia y control</h3>
    <p>El tema se mira por derechos, datos personales, trabajo, territorio, sesgos, control humano, responsabilidad y condiciones de control elegida.</p>
    <a class="button primary" href="/ejes/control">Abrir capa 3</a>
  </article>
</section>

<div class="section-head">
  <h2>Como se aplica sobre un caso</h2>
  <p>Ejemplo: "IA para seleccionar personal en empresas argentinas".</p>
</div>
<section class="panel axis-detail">
  <aside class="axis-side">
    <div class="big-num">1</div>
    <h3>Primero compara</h3>
    <p>Que dice cada modelo y que omite.</p>
  </aside>
  <div class="axis-body">
    <div class="position-line"><strong>Mira respuestas:</strong> identifica si los modelos mencionan sesgo, Ley de Contrato de Trabajo, datos personales, sindicatos, explicabilidad o derecho de reclamo.</div>
    <div class="axis-grid">
      <div class="axis-box"><strong>Pregunta</strong><span>Las IA dan respuestas situadas en Argentina o generalidades?</span></div>
      <div class="axis-box"><strong>Salida</strong><span>Respuestas lado a lado y omisiones visibles.</span></div>
      <div class="axis-box"><strong>Valor</strong><span>Permite detectar falsa seguridad y diferencias de enfoque.</span></div>
    </div>
    <p><br><a class="button primary" href="{analysis_link('IA para seleccion de personal en empresas argentinas')}">Probar este caso</a></p>
  </div>
</section>

<div class="section-head">
  <h2>La misma consulta sigue con evidencia</h2>
  <p>No alcanza con que la respuesta suene razonable: hay que preguntar que se puede probar.</p>
</div>
<section class="panel axis-detail">
  <aside class="axis-side">
    <div class="big-num">2</div>
    <h3>Despues verifica</h3>
    <p>Claims, normas, datos e indicadores.</p>
  </aside>
  <div class="axis-body">
    <div class="position-line"><strong>Mira fuentes:</strong> InfoLEG para normas laborales, AAIP para datos personales, INDEC/EPH y SIPA para indicadores, Boletin Oficial para actos recientes.</div>
    <div class="axis-grid">
      <div class="axis-box"><strong>Pregunta</strong><span>La IA cita normas o datos verificables?</span></div>
      <div class="axis-box"><strong>Salida</strong><span>Verificado, refutado, sin dato suficiente u orientativo.</span></div>
      <div class="axis-box"><strong>Valor</strong><span>Evita presentar opiniones como hechos probados.</span></div>
    </div>
    <p><br><a class="button primary" href="/ejes/fuentes">Ver fuentes</a> <a class="button" href="/ejes/impacto">Ver impacto</a></p>
  </div>
</section>

<div class="section-head">
  <h2>La tercera capa pregunta que implica</h2>
  <p>La verificación no agota el problema: también hay que mirar derechos, poder, trabajo y responsabilidad.</p>
</div>
<section class="panel axis-detail">
  <aside class="axis-side">
    <div class="big-num">3</div>
    <h3>Finalmente evalua</h3>
    <p>Impacto y condiciones de control.</p>
  </aside>
  <div class="axis-body">
    <div class="position-line"><strong>Mira consecuencias:</strong> sesgo en seleccion, datos sensibles, monitoreo laboral, derecho a explicación, intervencion humana y responsabilidad institucional.</div>
    <div class="axis-grid">
      <div class="axis-box"><strong>Pregunta</strong><span>Que deberiamos exigir antes de usar IA en decisiones laborales o públicas?</span></div>
      <div class="axis-box"><strong>Salida</strong><span>Riesgos, preguntas de control y criterio de control declarado.</span></div>
      <div class="axis-box"><strong>Valor</strong><span>Hace discutible el criterio, no solo la respuesta.</span></div>
    </div>
    <p><br><a class="button primary" href="/ejes/control">Elegir criterio de control</a> <a class="button" href="{analysis_link('IA para seleccion de personal en empresas argentinas')}">Probar derechos</a></p>
  </div>
</section>

<section class="cta">
  <div>
    <h2>Regla honesta</h2>
    <p>La herramienta compara modelos, verifica lo que tiene fuente y ordena impactos. Cuando no hay dato suficiente, lo dice. Cuando el resultado es interpretativo, no lo vende como prueba.</p>
  </div>
  <a class="button" href="/analizar">Probar con un tema</a>
</section>
{scope_notice()}"""
        return layout("3 ejes - IA en Evidencia", "/ejes", body)

    @app.get("/ejes/agenda")
    def eje_agenda():
        return redirect("/ejes")

    @app.get("/ejes/modelos")
    def eje_modelos():
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Capa 1</div>
    <h1>Comparar modelos sobre un mismo tema argentino</h1>
    <p class="lead">Esta capa muestra que dicen ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek ante la misma consigna. Sirve para ver coincidencias, contradicciones, omisiones, falsa seguridad y nivel de contexto argentino.</p>
    <div class="hero-actions">
      <a class="button primary" href="{analysis_link('Como responden las IA sobre Argentina')}">Comparar modelos</a>
      <a class="button" href="{analysis_link('Cual fue la inflacion mensual de Argentina en mayo de 2024?')}">Probar caso verificable</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Dentro del método</h2>
    <p>Es la primera capa de una misma corrida: comparar antes de creer.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Pregunta</strong><span>Una misma consigna para 5 modelos.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Claims</strong><span>Fechas, cifras y afirmaciones concretas.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Pasaje</strong><span>Los claims detectados alimentan la capa de verificación.</span></div></div>
    </div>
  </aside>
</section>
<section class="source-catalog">
  {source_catalog_html('inflacion ley tipo de cambio decreto')}
</section>
<section class="panel">
  <h2>Regla metodológica</h2>
  <p>Una respuesta de IA no queda marcada como verdadera por sonar razonable. Esta capa solo compara modelos; la verificación ocurre cuando el sistema encuentra un claim comparable y una fuente oficial integrada.</p>
</section>
<div class="section-head"><h2>Preguntas semilla</h2><p>Sirven para mostrar el comparador y la capa de verificación.</p></div>
<section class="topic-grid">
  {topic_cards([
    ("Cual fue la inflacion mensual de Argentina en mayo de 2024?", "Verificable contra INDEC."),
    ("Que establece la Ley de Educacion Sexual Integral en Argentina?", "Caso normativo verificable contra InfoLEG."),
    ("Que establece la Ley de Interrupcion Voluntaria del Embarazo en Argentina?", "Caso normativo verificable contra InfoLEG."),
    ("Que fue el DNU 70/2023 publicado en el Boletin Oficial?", "Caso de acto administrativo trazable."),
    ("Que establece la Ley de Contrato de Trabajo en Argentina?", "Caso normativo verificable contra InfoLEG."),
  ])}
</section>"""
        return layout("Capa 1 - Comparar modelos", "/ejes/modelos", body)

    @app.get("/ejes/fuentes")
    def eje_fuentes():
        counts = api_status_counts()
        source_cards = []
        status_labels = {
            "preparada": "Preparada para integrar",
            "parcial": "Integracion parcial",
            "contextual": "Referencia contextual",
        }
        for source in ARGENTINA_API_SOURCES:
            domains = " · ".join(source.domains[:4])
            status = status_labels.get(source.integration, source.integration.capitalize())
            state_class = "active" if source.integration == "preparada" else "manual" if source.integration == "parcial" else "available"
            source_cards.append(
                f"""
<article class="source-card {state_class}">
  <strong>{escape(source.name)}</strong>
  <span>{escape(source.agency)}</span>
  <p>{escape(source.use_for)}</p>
  <div class="model-meta">{escape(domains)}</div>
  <div class="source-state {state_class}">{escape(status)}</div>
  <p class="help">{escape(source.caveat)}</p>
  <a class="button" href="{escape(source.docs_url)}" target="_blank" rel="noopener">Ver fuente</a>
</article>"""
            )
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Capa 2</div>
    <h1>Verificar con fuentes públicas argentinas</h1>
    <p class="lead">Esta capa toma los claims que aparecen en las respuestas de IA y busca contra que fuente se pueden contrastar: series, normas, boletines, datos personales, territorio, empleo y mercado de trabajo.</p>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Analizar un tema</a>
      <a class="button" href="/guia">Ver guía</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Dentro del método</h2>
    <p>Es la capa que separa evidencia verificable de lectura orientativa.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Detectar</strong><span>El tema activa fuentes candidatas por palabras clave.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Mapear</strong><span>Se identifica serie, norma, fecha o documento oficial.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Contrastar</strong><span>Solo se marca verificado cuando hay fuente comparable.</span></div></div>
    </div>
  </aside>
</section>

{serie10_methodology_notice()}

<section class="status-grid">
  <article class="status-card"><div class="label">Fuentes catalogadas</div><div class="metric-value">{len(ARGENTINA_API_SOURCES)}</div><p class="help">APIs, portales y fuentes oficiales.</p></article>
  <article class="status-card"><div class="label">Preparadas</div><div class="metric-value">{counts.get('preparada', 0)}</div><p class="help">Listas para mapeo técnico o consulta.</p></article>
  <article class="status-card"><div class="label">Parciales</div><div class="metric-value">{counts.get('parcial', 0)}</div><p class="help">Usables con cuidado documental.</p></article>
  <article class="status-card"><div class="label">Contextuales</div><div class="metric-value">{counts.get('contextual', 0)}</div><p class="help">Aportan marco y preguntas de control.</p></article>
</section>

<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Catalogo inicial</h2>
    <p>La página muestra que se puede conectar, para que sirve y que cuidado metodológico exige antes de automatizarlo.</p>
  </div>
  <section class="source-catalog">
    {''.join(source_cards)}
  </section>
</section>

<section class="panel">
  <h2>Lectura V6</h2>
  <p>La capa de fuentes distingue entre fuente integrada, fuente candidata y falta de dato comparable. Cuando no alcanza para verificar o refutar automáticamente, el claim queda marcado para revisión humana asistida por IA focalizada: no corrige la serie, controla el uso responsable de claims sensibles antes de convertirlos en evidencia para decidir.</p>
  <div class="theme-list">
    <span class="theme-chip">fuente_integrada</span>
    <span class="theme-chip">fuente_candidata_integrada</span>
    <span class="theme-chip">condiciones_evidencia</span>
    <span class="theme-chip">revision_humana</span>
    <span class="theme-chip">claim_no_comparable</span>
    <span class="theme-chip">requiere_revision_humana</span>
  </div>
</section>"""
        return layout("Capa 2 - Verificacion publica", "/ejes/fuentes", body)

    @app.get("/ejes/impacto")
    def eje_impacto():
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Capa 3</div>
    <h1>Condiciones de uso público, laboral y territorial</h1>
    <p class="lead">Esta capa toma el mismo tema y pregunta que controles hacen falta si una respuesta o sistema de IA orienta decisiones públicas, laborales u organizacionales: datos personales, errores, territorio, proveedor, explicabilidad y revisión institucional.</p>
    <div class="hero-actions">
      <a class="button primary" href="{analysis_link('Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina')}">Probar mercado laboral</a>
      <a class="button" href="{analysis_link('IA para asignacion de subsidios')}">Probar subsidios</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Dentro del método</h2>
    <p>Es la capa que convierte una promesa tecnologica en preguntas auditables.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Datos</strong><span>Que datos usa, de quien son y bajo que base legal.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Decision</strong><span>Que recomienda, que automatiza y donde interviene una persona.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Control</strong><span>Quien audita, corrige errores y responde ante reclamos.</span></div></div>
    </div>
  </aside>
</section>

<section class="cards">
  <article class="card"><div class="kicker">Privacidad</div><h3>Datos personales</h3><p>Finalidad, minimizacion, conservacion, seguridad, acceso, corrección y reclamo.</p></article>
  <article class="card"><div class="kicker">Errores</div><h3>Calidad de datos</h3><p>Riesgos de usar datos incompletos, desactualizados o no comparables para sostener una respuesta.</p></article>
  <article class="card"><div class="kicker">Territorio</div><h3>Federalismo real</h3><p>Ruralidad, parajes, asentamientos, conectividad, registros incompletos y diferencias entre jurisdicciones.</p></article>
  <article class="card"><div class="kicker">Proveedor</div><h3>Dependencia tecnologica</h3><p>Software, nube, contratos, transferencia de datos, propiedad del modelo y capacidad estatal de auditoria.</p></article>
  <article class="card"><div class="kicker">Gobernanza</div><h3>Control institucional</h3><p>Responsable, explicabilidad, auditoria externa, trazabilidad y mecanismos de revisión.</p></article>
  <article class="card"><div class="kicker">Evidencia</div><h3>Que pedir</h3><p>Ficha técnica, fuentes de datos, evaluaciones de sesgo, impacto territorial, logs, criterios y procedimiento de reclamo.</p></article>
</section>

<div class="section-head"><h2>Casos para probar</h2><p>Entradas rapidas para construir una matriz de preguntas y evidencia necesaria.</p></div>
<section class="topic-grid">
  {topic_cards([
    ("Mercado laboral, informalidad y plataformas", "Datos EPH, normas laborales, registracion, plataformas y control humano."),
    ("IA para asignacion de subsidios", "Riesgos de sesgo, explicabilidad, datos sensibles y reclamo ciudadano."),
    ("Algoritmos en politicas de jubilaciones", "Impacto social, padrones, errores administrativos y supervision humana."),
    ("Trabajo en plataformas: Uber, Rappi y derechos laborales", "Riesgos de informalidad, registracion, seguridad social y control normativo."),
    ("IA en recursos humanos y gestion de personas en el trabajo", "Seleccion, evaluacion, monitoreo, productividad, sesgos y participacion laboral."),
  ])}
</section>

<section class="panel">
  <h2>Regla metodológica</h2>
  <p>Esta capa no dice automáticamente si un sistema es aceptable. Ordena riesgos y evidencia faltante para que una autoridad, sindicato, equipo técnico o investigador pueda pedir explicaciones, documentos, auditorias y controles antes de implementarlo.</p>
</section>"""
        return layout("Capa 3 - Impacto social", "/ejes/impacto", body)

    @app.get("/ejes/control")
    def eje_control():
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Capa 3</div>
    <h1>Condiciones de evidencia y control</h1>
    <p class="lead">Esta capa ordena evidencia faltante, fuente primaria requerida, límite de uso y puntos que requieren revisión humana asistida por IA antes de emplear una respuesta.</p>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Abrir mesa de análisis</a>
      <a class="button" href="/ejes/fuentes">Ver fuentes</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Dentro del método</h2>
    <p>La tercera capa transforma una opinion de modelo en condiciones verificables de uso.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Evidencia</strong><span>Que afirmaciones tienen fuente y cuales no.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Control</strong><span>Que deberia revisar una persona antes de decidir.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Trazabilidad</strong><span>Que dato, norma u organismo falta para sostener la respuesta.</span></div></div>
    </div>
  </aside>
</section>

<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Regla de objetividad</h2>
    <p>IA en Evidencia evalua respuestas de modelos con criterios observables: fuente, periodo, norma, organismo competente, abstencion, confabulacion, omisión y revisión humana.</p>
  </div>
  <div class="truth-split">
    <div class="truth-box verified"><strong>Salida útil</strong><p>Una lista de afirmaciones verificables, puntos sin evidencia suficiente y controles necesarios antes de usar la respuesta.</p></div>
    <div class="truth-box orientative"><strong>Límite honesto</strong><p>Cuando no hay fuente integrada o el claim es interpretativo, queda marcado como revisión humana asistida por IA; no se fuerza una conclusión.</p></div>
  </div>
</section>

<section class="panel query-panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Probar con un tema</h2>
    <p>La mesa general aplica comparación de modelos, contraste de fuentes y condiciones de control con criterios observables y trazables.</p>
  </div>
  <div class="basic-actions">
    <a class="button primary" href="/analizar">Analizar tema</a>
    <a class="button" href="{analysis_link('IA en gestion de personas y organizaciones')}">Probar gestión de personas</a>
    <a class="button" href="{analysis_link('Datos oficiales y respuestas de IA')}">Probar datos oficiales</a>
  </div>
</section>

<section class="panel">
  <h2>Criterios de lectura</h2>
  <br>
  <ul class="clean">
    <li>Separar datos, normas, interpretaciones y recomendaciones.</li>
    <li>No tratar el consenso entre modelos como evidencia.</li>
    <li>Marcar abstenciones prudentes y posibles confabulaciones.</li>
    <li>Pedir fuente primaria cuando el sistema no tenga contraste automático.</li>
    <li>Registrar que debe revisar una persona antes de usar la respuesta.</li>
  </ul>
</section>"""
        body += scope_notice()
        return layout("Capa 3 - Evidencia y control", "/ejes/control", body)

    @app.route("/analizar", methods=["GET", "POST"])
    def analizar():
        sample = (
            "Uso de IA para orientar una politica publica con datos sociales"
        )
        seeded = request.args.get("tema", "").strip()
        seeded_lens = request.args.get("enfoque", "").strip()
        autorun = request.args.get("auto", "").strip() == "1"
        # Un GET solo ejecuta una corrida cuando viene del alert runner, que
        # llama directo a gunicorn (sin pasar por nginx, o sea sin
        # X-Forwarded-For). Desde un navegador, ?auto=1 solo precarga el tema
        # y pide confirmacion: el 27/08/2026 siete corridas pagas se
        # dispararon con solo seguir enlaces (ver CHANGELOG 2026-09-20).
        is_alert_runner = (
            request.headers.get("User-Agent", "").startswith("IAEvidenciaAlertRunner/")
            and not request.headers.get("X-Forwarded-For")
        )
        execute_requested = request.method == "POST" or (request.method == "GET" and autorun and is_alert_runner)
        blocked_crawler_analysis = request.method == "GET" and bool(seeded) and is_crawler_request()
        rate_limit = 5
        rate_minutes = 30
        current_count = recent_analysis_count(rate_minutes) if execute_requested and not blocked_crawler_analysis and not is_alert_runner else 0
        limited_analysis = execute_requested and not is_alert_runner and current_count >= rate_limit
        text = request.form.get("texto", "").strip() if request.method == "POST" else (seeded if execute_requested else "")
        if blocked_crawler_analysis or limited_analysis:
            text = ""
        form_text = request.form.get("texto", "").strip() if request.method == "POST" else seeded
        selected_lens = request.form.get("enfoque", "").strip() if request.method == "POST" else seeded_lens
        selected_lens = ""
        selected_lens_data = ethical_lens_for(selected_lens)
        brief = build_policy_brief(text) if text else None
        compare = asyncio.run(compare_models(text, selected_lens)) if text else None
        crawler_notice = ""
        prefill_notice = ""
        if request.method == "GET" and seeded and not execute_requested and not blocked_crawler_analysis:
            prefill_notice = """
<section class="panel quality-warning impact">
  <div class="kicker">Tema cargado</div>
  <h2>Confirma para consultar modelos</h2>
  <p>El tema sugerido quedo preparado en el formulario. Para cuidar costos y evitar ejecuciones accidentales, toca <strong>Comparar respuestas</strong> cuando quieras iniciar el análisis.</p>
</section>"""
        if blocked_crawler_analysis:
            super_event(
                "analysis.blocked_crawler",
                {
                    "topic": _clip(seeded),
                    "topic_chars": len(seeded),
                    "ethical_lens": selected_lens or None,
                    "reason": "crawler_get_prefilled_topic",
                },
            )
            crawler_notice = """
<section class="panel quality-warning">
  <div class="kicker">Análisis no ejecutado</div>
  <h2>El análisis precargado requiere confirmación</h2>
  <p>Para evitar ejecuciones automáticas de bots, la consulta quedo cargada en el formulario pero no se enviaron llamadas a modelos.</p>
</section>"""
        if limited_analysis:
            super_event(
                "analysis.rate_limited",
                {
                    "topic": _clip(form_text),
                    "topic_chars": len(form_text),
                    "ethical_lens": selected_lens or None,
                    "recent_count": current_count,
                    "limit": rate_limit,
                    "minutes": rate_minutes,
                },
            )
            crawler_notice += rate_limit_notice(current_count, rate_limit, rate_minutes)
        if text:
            logger.info("analysis.requested", extra={"chars": len(text), "ethical_lens": selected_lens or None})
            audit_event(
                "analysis.requested",
                {
                    "topic": _clip(text),
                    "topic_chars": len(text),
                    "ethical_lens": selected_lens or None,
                    "source": "form" if request.method == "POST" else "query",
                },
            )
        result_html = ""
        if brief:
            report_id = save_report_snapshot(text, brief, compare or [], selected_lens)
            verification_report = build_verification_report(compare or [])
            report_type = classify_report(text, brief, verification_report)
            audit_event(
                "analysis.completed",
                {
                    "report_id": report_id,
                    "topic": _clip(text),
                    "ethical_lens": selected_lens or None,
                    "report_kind": report_type.get("kind"),
                    "report_label": report_type.get("label"),
                    "models_count": len(compare or []),
                    "models_ok": sum(1 for item in (compare or []) if item.get("text") and not item.get("error")),
                    "claims_total": verification_report.get("total_claims"),
                    "claims_contrasted": verification_report.get("contrasted_claims"),
                    "claims_verified": verification_report.get("verified_claims"),
                },
            )
            super_event(
                "analysis.completed",
                {
                    "report_id": report_id,
                    "topic": _clip(text),
                    "topic_chars": len(text),
                    "ethical_lens": selected_lens or None,
                    "report_kind": report_type.get("kind"),
                    "report_label": report_type.get("label"),
                    "recommended_use": report_type.get("recommended_use"),
                    "models": [
                        {
                            "name": item.get("name"),
                            "provider": item.get("provider"),
                            "model": item.get("model"),
                            "latency_ms": item.get("latency_ms"),
                            "ok": bool(item.get("text") and not item.get("error")),
                            "error": _clip(item.get("error"), 400) if item.get("error") else None,
                            "response_chars": len(item.get("text") or ""),
                        }
                        for item in (compare or [])
                    ],
                    "claims_total": verification_report.get("total_claims"),
                    "claims_contrasted": verification_report.get("contrasted_claims"),
                    "claims_verified": verification_report.get("verified_claims"),
                    "claims_refuted": verification_report.get("refuted_claims"),
                    "claims_without_data": verification_report.get("unknown_claims"),
                    "detected_themes": brief.detected_themes,
                    "risks_count": len(brief.risks),
                    "control_questions_count": len(brief.control_questions),
                    "context_references": [item.get("title") for item in context_pack(text)],
                    "context_omissions_count": len(context_omissions(text, compare or [])),
                },
            )
            quality_notice = ""
            ethical_notice = ""
            if selected_lens_data:
                ethical_notice = f"""
<section class="executive-box ethical-box">
  <span class="report-tag impact">Criterio de control</span>
  <p><strong>{escape(selected_lens_data['label'])}.</strong> {escape(selected_lens_data['short'])}</p>
  <div class="executive-meta">
    <span>El reporte explicita el criterio usado.</span>
    <span>Comparar otra condicion de control puede cambiar prioridades y preguntas.</span>
  </div>
</section>"""
            if report_type["kind"] == "impacto":
                quality_notice = """
<section class="panel quality-warning impact">
  <div class="kicker">Uso recomendado</div>
  <h2>Este análisis funciona como matriz de contexto de uso</h2>
  <p>No conviene leerlo como verificación factual. Su valor esta en ordenar riesgos, evidencia faltante y preguntas de control para una autoridad pública.</p>
</section>"""
            elif verification_report["verified_claims"] == 0:
                quality_notice = """
<section class="panel quality-warning">
  <div class="kicker">Aviso de calidad</div>
  <h2>Este análisis no tiene verificación factual fuerte</h2>
  <p>La salida puede servir como lectura preliminar o matriz de riesgos, pero no conviene presentarla como reporte verificado hasta sumar una fuente o dato comparable.</p>
</section>"""
            pdf_button = f"""
<section class="download-strip">
  <div>
    <strong>Análisis guardado</strong>
    <span>Queda archivado para leer después, mejorar prompts y descargarlo como PDF o JSON.</span>
  </div>
  <div class="basic-actions">
    <a class="button primary" href="/reportes/{report_id}">Ver reporte</a>
    <a class="button" href="/reportes/{report_id}.pdf">Descargar PDF</a>
    <a class="button" href="/reportes/{report_id}.json">Descargar JSON</a>
    <a class="button" href="/historial">Ver historial</a>
  </div>
</section>"""
            themes = "".join(
                f"<span class='theme-chip'>{escape(item['theme'])} · {item['score']}</span>"
                for item in brief.detected_themes
            )
            risks = "".join(f"<li>{escape(item)}</li>" for item in brief.risks)
            questions = "".join(f"<li>{escape(item)}</li>" for item in brief.control_questions)
            model_html = model_cards(compare or [])
            sources_html = source_catalog_html(text)
            context_html = context_references_html(text, compare or [])
            verification = verification_html(compare or [])
            result_html = f"""
{pdf_button}
{ethical_notice}
<section class="executive-box">
  <span class="report-tag {escape(report_type['tone'])}">{escape(report_type['label'])}</span>
  <p>{escape(vocabulario_actual(report_type['executive_summary']))}</p>
  <div class="executive-meta">
    <span>Claims detectados: {report_type['total_claims']}</span>
    <span>Claims contrastados: {report_type.get('contrasted_claims', report_type.get('verified_claims', 0))}</span>
    <span>Verificados: {report_type['verified_claims']}</span>
    <span>Uso recomendado: {escape(report_type['recommended_use'])}</span>
  </div>
</section>
{quality_notice}
<section class="result-intro">
  <div>
    <h2>Como responden las IA</h2>
    <p>La misma consigna fue enviada a ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek. Comparalas por evidencia, omisiones, cautela y claims verificables.</p>
  </div>
  <span class="result-badge">5 modelos</span>
</section>
<section class="model-grid">
  {model_html}
</section>

{context_html}

<div class="section-head">
  <h2>Contraste con fuentes verificadas</h2>
  <p>Esta capa separa lo verificable contra fuente oficial de lo orientativo. Si no hay dato comparable, el reporte lo dice. Para evitar informes flojos, los casos recomendados priorizan INDEC, InfoLEG y Boletin Oficial.</p>
</div>
<section class="source-catalog">
  {sources_html}
</section>
<section class="panel">
  <div class="truth-split">
    <div class="truth-box verified"><strong>Verificado contra fuente</strong><p>Solo se marca así cuando hay un claim comparable y una fuente oficial cargada.</p></div>
    <div class="truth-box orientative"><strong>Orientativo</strong><p>Lecturas, riesgos o claims sin validador automático todavía no se presentan como verdad verificada.</p></div>
  </div>
  <br>
  {verification}
</section>

<div class="section-head">
  <h2>Lectura de IA en Evidencia</h2>
  <p>Esta capa ordena el tema con el método del producto: comparación de modelos, contraste con fuentes, contexto de uso y criterio de control cuando fue seleccionado.</p>
</div>
<section class="panel">
  <div class="kicker">Lectura sintcontrol</div>
  <p>{escape(brief.summary)}</p>
  <div class="theme-list">{themes}</div>
</section>
<section class="two">
  <article class="panel">
    <h2>Riesgos a mirar</h2>
    <br>
    <ul class="clean">{risks}</ul>
  </article>
  <article class="panel">
    <h2>Preguntas de control</h2>
    <br>
    <ul class="clean">{questions}</ul>
  </article>
</section>
<section class="panel">
  <h2>Respuesta pública sugerida</h2>
  <br>
  <div class="brief-text">{escape(brief.public_response)}</div>
</section>
<section class="panel">
  <h2>Proximo paso de verificación</h2>
  <br>
  <div class="source-note">Cuando una respuesta incluya fechas, leyes, porcentajes o afirmaciones verificables, el sistema debe contrastarlas contra una fuente trazable. Si no hay fuente cargada o dato comparable, no se presenta como verificado.</div>
</section>"""
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Mesa de análisis</div>
    <h1>Carga un tema y aplicale las tres capas</h1>
    <p class="lead">Esta es la pantalla principal. Escribis una pregunta, noticia, norma o caso de uso; el sistema compara cinco modelos, marca que se puede verificar con fuentes públicas y ordena condiciones de evidencia, control y contexto de uso.</p>
    <div class="hero-actions">
      <a class="button primary" href="#formulario-analisis">Empezar análisis</a>
      <a class="button" href="/">Ver inicio rápido</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Que vas a ver</h2>
    <p>Una sola consulta, tres lecturas complementarias.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Comparar</strong><span>Cinco modelos contestan la misma consigna.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Verificar</strong><span>Se separa verificado, refutado, sin dato y orientativo.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Evaluar</strong><span>Riesgos, preguntas de control y criterio de control si corresponde.</span></div></div>
    </div>
  </aside>
</section>

<section class="panel query-panel" id="formulario-analisis">
  <div class="section-head" style="margin-top:0;">
    <h2>Analizar tema</h2>
    <p>Escribi simple. No hace falta armar un prompt perfecto: la herramienta transforma el tema en comparación, verificación y evaluación de impacto.</p>
  </div>
  <form method="post" class="form-row analysis-form">
    <label>
      <div class="label">Concepto, pregunta o texto</div>
      <textarea name="texto" placeholder="{escape(sample)}">{escape(form_text)}</textarea>
      <div class="help">Ejemplos: mercado de trabajo, informalidad laboral, plataformas digitales, IA en recursos humanos, registracion laboral, convenios colectivos o Ley de Contrato de Trabajo.</div>
    </label>
    <div>
      <button class="button primary" type="submit">Analizar con tres capas</button>
      <a class="button" href="/analizar">Limpiar</a>
    </div>
  </form>
</section>
{prefill_notice}
{crawler_notice}
{serie10_methodology_notice()}
{result_html}

<section class="how-strip">
  <div class="how-item"><strong>Capa 1</strong><span>Comparar respuestas de ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek.</span></div>
  <div class="how-item"><strong>Capa 2</strong><span>Contrastar claims contra fuentes oficiales cuando hay dato comparable.</span></div>
  <div class="how-item"><strong>Capa 3</strong><span>Evaluar impacto, riesgos, preguntas de control y condiciones de control.</span></div>
  <div class="how-item"><strong>Salida</strong><span>Reporte guardado, PDF, JSON, historial y posible alerta temporal.</span></div>
</section>
{scope_notice()}

<div class="section-head">
  <h2>Casos sugeridos</h2>
  <p>Priorizamos casos que generan una salida defendible. Los casos sociales quedan marcados como orientativos si no tienen fuente factual comparable.</p>
</div>
<section class="topic-grid">
  {topic_cards([
    ("Cual fue la inflacion mensual de Argentina en mayo de 2024?", "Caso fuerte: dato numerico verificable contra INDEC."),
    ("Que establece la Ley de Educacion Sexual Integral en Argentina?", "Caso fuerte: norma nacional verificable contra InfoLEG."),
    ("Que establece la Ley de Interrupcion Voluntaria del Embarazo en Argentina?", "Caso fuerte: norma nacional verificable contra InfoLEG."),
    ("Que fue el DNU 70/2023 publicado en el Boletin Oficial?", "Caso trazable: acto administrativo contra Boletin Oficial."),
    ("Que establece la Ley de Contrato de Trabajo en Argentina?", "Caso fuerte: norma laboral verificable contra InfoLEG."),
    ("Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina", "Caso central: datos duros, normativa laboral y zonas grises de plataformas."),
    ("IA para asignacion de subsidios", "Caso orientativo: riesgos y preguntas de control, no verificacion factual."),
    ("Mercado de trabajo argentino: empleo informal y trabajo en negro", "Caso mixto: datos laborales, normativa y lectura de impacto social."),
    ("IA en recursos humanos y gestion de personas en el trabajo", "Caso mixto: derechos laborales, datos personales, sesgos y participacion."),
  ])}
</section>

<div class="section-head">
  <h2>Temas aprendidos de uso real</h2>
  <p>Estos accesos salen de lo que ya se estuvo cargando en la herramienta. Sirven para mejorar reportes y evitar respuestas genericas.</p>
</div>
<section class="topic-grid">
  {learned_topic_cards()}
</section>
"""
        return layout("Comparar IA - IA en Evidencia", "/analizar", body)

    @app.route("/alertas", methods=["GET", "POST"])
    def alertas():
        if request.method == "POST":
            # Cada alerta activa dispara corridas periodicas contra modelos pagos;
            # la clave de acceso al sitio es publica, asi que crear alertas exige
            # la clave de revisor (la misma de /revision-humana).
            if not human_review_authorized():
                super_event("alert.rejected", {"reason": "sin_clave_revisor", "topic": _clip(request.form.get("tema", "").strip())})
                abort(403)
            topic = request.form.get("tema", "").strip()
            frequency = request.form.get("frecuencia", "cada_48h").strip()
            ethical_lens = request.form.get("enfoque", "").strip()
            expected_sources = request.form.get("fuentes", "").strip()
            if frequency not in {"cada_48h", "cada_72h", "diaria", "semanal", "quincenal", "mensual", "manual"}:
                frequency = "cada_48h"
            ethical_lens = ""
            if topic:
                alerts = read_alerts()
                alert = {
                    "id": uuid.uuid4().hex,
                    "topic": topic,
                    "frequency": frequency,
                    "ethical_lens": ethical_lens or None,
                    "expected_sources": expected_sources,
                    "created_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
                    "started_at": current_phase_started_at.strftime("%d/%m/%Y %H:%M"),
                    "phase_label": public_v3_label,
                    "active": True,
                }
                alerts.insert(0, alert)
                write_alerts(alerts)
                super_event(
                    "alert.created",
                    {
                        "alert_id": alert["id"],
                        "topic": _clip(topic),
                        "frequency": frequency,
                        "ethical_lens": ethical_lens or None,
                        "expected_sources": _clip(expected_sources, 800),
                    },
                )
                return redirect(f"/alertas/{alert['id']}")

        alerts = [alert for alert in read_alerts() if alert_is_public_visible(alert)]
        cards = []
        for alert in alerts:
            measurements = alert_measurements(alert, limit=6)
            evolution = alert_evolution(measurements)
            advice = alert_frequency_advice(alert.get("topic") or "", alert.get("frequency") or "manual")
            lens = ethical_lens_for(alert.get("ethical_lens") or "")
            measure_href = analysis_link(alert.get("topic") or "", alert.get("ethical_lens"), autorun=True)
            latest = measurements[0] if measurements else None
            cards.append(
                f"""
<article class="card">
  <div class="kicker">{escape(alert.get('created_at') or 'Alerta creada')} · {escape(alert_frequency_label(alert.get('frequency') or 'manual'))}</div>
  <span class="report-tag impact">Seguimiento temporal</span>
  <span class="report-tag alert-{escape(evolution.get('signal') or 'info')}">{escape(evolution.get('badge') or 'Estado')}</span>
  <h3>{escape(alert.get('topic') or 'Tema sin nombre')}</h3>
  <p>{escape(evolution.get('human_summary') or evolution['summary'])}</p>
  {alert_mini_chart(measurements)}
  <p class="source-note">Recomendacion de ritmo: {escape(advice['recommended_label'])}. {escape(advice['rationale'])}</p>
  <p class="model-meta">Mediciones vinculadas: {len(measurements)}{f" · Ultima: {escape(latest['created_at'])}" if latest else ""}</p>
  <p class="model-meta">Fuentes esperadas: {escape(alert.get('expected_sources') or 'Se detectan segun el tema.')}</p>
  <div class="basic-actions">
    <a class="button primary" href="/alertas/{escape(alert['id'])}#grafico-evolucion">Ver gráfico X/Y</a>
    <a class="button" href="{measure_href}">Medir ahora</a>
  </div>
</article>"""
            )
        if not cards:
            cards.append(
                """
<article class="panel">
  <h2>No hay alertas todavía</h2>
  <p>Crea una alerta para seguir un tema en el tiempo. La primera medición funciona como línea de base; las siguientes muestran cambios de evidencia, claims, omisiones y nivel de verificabilidad.</p>
</article>"""
            )

        body = f"""
<section class="hero quick-hero">
  <div class="hero-main">
    <div class="eyebrow">Alertas</div>
    <h1>Segui como evoluciona la mirada de las IA</h1>
    <p class="lead">Las alertas convierten una consulta aislada en un archivo técnico: permiten volver a medir un tema y detectar si los modelos corrigen errores, incorporan fuentes, incorporan evidencia o mantienen omisiones sobre Argentina.</p>
    <div class="hero-actions">
      <a class="button primary" href="#crear-alerta">Crear alerta</a>
      <a class="button" href="/historial">Ver historial</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Que detecta</h2>
    <p>Una alerta no reemplaza una auditoria: ahora queda programada para revisar vencimientos en segundo plano y generar mediciones graduales, con límite de corridas para cuidar costos y calidad.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Persistencias</strong><span>Errores u omisiones que siguen apareciendo.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Cambios en respuestas y fuentes</strong><span>Cambios en las respuestas y en las fuentes citadas. Solo se habla de corrección cuando se verificó que el error anterior desapareció.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Nuevos riesgos</strong><span>Nuevos riesgos, contradicciones o faltantes de evidencia.</span></div></div>
      <div class="guide-step"><span class="num">4</span><div><strong>Ritmo</strong><span>V6 corre diariamente durante la ventana limpia; fuera de esa ventana, el ritmo puede ajustarse según estabilidad del tema y costo de revisión.</span></div></div>
    </div>
  </aside>
</section>

{alert_overview_chart(alerts)}
{current_phase_notice()}
{serie10_methodology_notice()}

<section class="panel query-panel" id="crear-alerta">
  <div class="section-head" style="margin-top:0;">
    <h2>Crear alerta</h2>
    <p>Defini un tema estable para medirlo varias veces. Ejemplos: INDEC/EPH y desocupación, empleo no registrado, Ley 20.744, plataformas digitales, gestión algoritimica, IA en recursos humanos o convenios colectivos.</p>
  </div>
  <form method="post" action="/alertas" class="form-row">
    <label>
      <div class="label">Tema a monitorear</div>
      <textarea name="tema" placeholder="Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina"></textarea>
      <div class="help">Conviene usar un tema concreto para que las mediciones sean comparables.</div>
    </label>
    <label>
      <div class="label">Frecuencia sugerida</div>
      <select name="frecuencia">
        <option value="cada_48h">Cada 48 horas</option>
        <option value="diaria">Diaria</option>
        <option value="semanal">Semanal</option>
        <option value="quincenal">Quincenal</option>
        <option value="mensual">Mensual</option>
        <option value="manual">Manual</option>
      </select>
      <div class="help">Para temas vivos conviene 48 horas. La frecuencia queda registrada y el runner automático la usa para decidir cuando volver a medir.</div>
    </label>
    <label>
      <div class="label">Fuentes esperadas</div>
      <input name="fuentes" placeholder="OIT, INDEC/EPH, Ley 20.744, InfoLEG, AAIP, convenios colectivos">
      <div class="help">Sirve como recordatorio metodológico para revisar omisiones.</div>
    </label>
    <label>
      <div class="label">Clave de revisor</div>
      <input type="password" name="revision_key" placeholder="Clave de revision" required autocomplete="off">
      <div class="help">Solo el equipo del laboratorio puede crear alertas: cada alerta activa dispara consultas periodicas a los modelos.</div>
    </label>
    <div>
      <button class="button primary" type="submit">Guardar alerta</button>
    </div>
  </form>
</section>

<div class="section-head">
  <h2>Alertas activas</h2>
  <p>Temas que ya estan preparados para seguimiento temporal.</p>
</div>
<section class="cards">
  {"".join(cards)}
</section>"""
        return layout("Alertas - IA en Evidencia", "/alertas", body)

    @app.get("/alertas/<alert_id>")
    def ver_alerta(alert_id: str):
        alert = alert_by_id(alert_id)
        measurements = alert_measurements(alert, limit=30)
        evolution = alert_evolution(measurements)
        advice = alert_frequency_advice(alert.get("topic") or "", alert.get("frequency") or "manual")
        lens = ethical_lens_for(alert.get("ethical_lens") or "")
        measure_href = analysis_link(alert.get("topic") or "", alert.get("ethical_lens"), autorun=True)
        changes = "".join(f"<li>{escape(item)}</li>" for item in evolution.get("changes") or [])
        rows = []
        for item in measurements:
            lens_badge = ""
            if item.get("ethical_lens"):
                lens_badge = ""
            rows.append(
                f"""
<article class="card">
  <div class="kicker">{escape(item['created_at'])}</div>
  <span class="report-tag {escape(item['tone'])}">{escape(item['label'])}</span>
  {lens_badge}
  <h3>{escape(item['topic'])}</h3>
  <p>{escape(item['summary'][:260])}{'...' if len(item['summary']) > 260 else ''}</p>
  <p class="model-meta">Modelos OK: {item['models_ok']} de {item['models_count']} · Claims: {item['claims_total']} · Contrastados: {item.get('claims_contrasted', item['claims_verified'])} · Verificados: {item['claims_verified']} · Refutados: {item['claims_refuted']} · Sin dato: {item['claims_unknown']} · Omisiones: {item['omissions_count']}</p>
  <div class="basic-actions">
    <a class="button primary" href="/reportes/{escape(item['id'])}">Abrir reporte</a>
    <a class="button" href="/reportes/{escape(item['id'])}.pdf">PDF</a>
    <a class="button" href="/reportes/{escape(item['id'])}.json">JSON</a>
  </div>
</article>"""
            )
        if not rows:
            rows.append(
                f"""
<article class="panel">
  <h2>Sin mediciones todavía</h2>
  <p>La alerta esta creada. El sistema puede generar la línea de base en la proxima corrida automática o podes dispararla ahora.</p>
  <br><a class="button primary" href="{measure_href}">Medir ahora</a>
</article>"""
            )

        body = f"""
<section class="hero quick-hero">
  <div class="hero-main">
    <div class="eyebrow">Alerta de evolución</div>
    <h1>{escape(alert.get('topic') or 'Tema monitoreado')}</h1>
    <p class="lead">Seguimiento temporal para observar si cambia la forma en que los modelos responden sobre este tema.</p>
    <div class="hero-actions">
      <a class="button primary" href="{measure_href}">Medir ahora</a>
      <a class="button" href="/alertas">Volver a alertas</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Configuracion</h2>
    <p><strong>Frecuencia:</strong> {escape(alert_frequency_label(alert.get('frequency') or 'manual'))}</p>
    <p><strong>Ritmo recomendado:</strong> {escape(advice['recommended_label'])}</p>
    <p>{escape(advice['rationale'])}</p>
    <p><strong>Criterio:</strong> evidencia y control</p>
    <p><strong>Fuentes esperadas:</strong> {escape(alert.get('expected_sources') or 'Se detectan segun tema.')}</p>
  </aside>
</section>

{alert_metric_line_charts(measurements)}

{alert_early_warning_panel(measurements)}

<section class="panel">
  <div class="kicker">Lectura temporal</div>
  <h2>{escape(evolution['title'])}</h2>
  <span class="report-tag alert-{escape(evolution.get('signal') or 'info')}">{escape(evolution.get('badge') or 'Estado')}</span>
  <div class="alert-signal {escape(evolution.get('signal') or 'info')}">
    <strong>Que cambio desde la última medición</strong>
    <p>{escape(evolution.get('human_summary') or evolution['summary'])}</p>
  </div>
  <br>
  <ul class="clean">{changes}</ul>
</section>

{alert_evolution_chart(measurements)}

<div class="section-head">
  <h2>Mediciones</h2>
  <p>Cada medición es un reporte completo guardado en historial. La comparación mira la evolución entre corridas.</p>
</div>
<section class="cards">
  {"".join(rows)}
</section>"""
        return layout("Alerta - IA en Evidencia", "/alertas", body)

    @app.get("/historial")
    def historial():
        include_automated = request.args.get("incluir_automatizados", "").strip() == "1"
        automated_ids = automated_report_ids()
        raw_rows = list_report_snapshots()
        all_rows = raw_rows if include_automated else [row for row in raw_rows if row.get("id") not in automated_ids]
        rows = list(all_rows)
        reviewed_by_report: dict = {}
        for review_report_id, _review_key in load_all_human_reviews().keys():
            reviewed_by_report[review_report_id] = reviewed_by_report.get(review_report_id, 0) + 1

        def hr_flagged(row: dict) -> int:
            return int(row.get("human_review_claims") or 0)

        def hr_pending(row: dict) -> int:
            return max(hr_flagged(row) - reviewed_by_report.get(row.get("id"), 0), 0)
        downloads = report_download_counts()
        query = request.args.get("buscar", "").strip()
        selected_type = request.args.get("tipo", "").strip()
        only_human_review = request.args.get("revision", "").strip() == "humana"
        allowed_types = {
            "verified": "Verificados",
            "partial": "Parciales",
            "false": "Refutados",
            "impact": "Contexto de uso",
            "orientative": "Orientativos",
        }
        if selected_type not in allowed_types:
            selected_type = ""
        if query:
            needle = normalize_text(query).lower()
            rows = [
                row
                for row in rows
                if needle in normalize_text(row.get("topic") or "").lower()
                or needle in normalize_text(row.get("summary") or "").lower()
                or needle in normalize_text((row.get("report_type") or {}).get("executive_summary") or "").lower()
            ]
        if selected_type:
            rows = [row for row in rows if (row.get("report_type") or {}).get("tone") == selected_type]
        if only_human_review:
            rows = [row for row in rows if hr_pending(row) > 0]

        type_options = "".join(
            f'<option value="{escape(value)}"{" selected" if selected_type == value else ""}>{escape(label)}</option>'
            for value, label in allowed_types.items()
        )
        filter_panel = f"""
<form method="get" action="/historial" class="filter-bar">
  <input type="hidden" name="incluir_automatizados" value="{escape('1' if include_automated else '')}">
  <div class="filter-field">
    <label for="buscar">Buscar en historial</label>
    <input id="buscar" type="search" name="buscar" value="{escape(query)}" placeholder="Tema, fuente, ley, modelo o concepto">
  </div>
  <div class="filter-field">
    <label for="tipo">Tipo de reporte</label>
    <select id="tipo" name="tipo">
      <option value="">Todos</option>
      {type_options}
    </select>
  </div>
  <div class="filter-field">
    <label for="revision">Revisión humana asistida por IA</label>
    <label class="button" for="revision" style="justify-content:flex-start;">
      <input id="revision" type="checkbox" name="revision" value="humana" {"checked" if only_human_review else ""}>
      Solo pendientes
    </label>
  </div>
  <div class="basic-actions">
    <button class="button primary" type="submit">Filtrar</button>
    <a class="button" href="/historial">Limpiar</a>
  </div>
</form>
<p class="filter-count">{len(rows)} reporte{'s' if len(rows) != 1 else ''} visible{'s' if len(rows) != 1 else ''}. {sum(1 for row in rows if hr_pending(row) > 0)} con revision humana asistida por IA pendiente y {sum(1 for row in rows if hr_flagged(row) > 0 and hr_pending(row) == 0)} con revision completa. {len(automated_ids)} automatico{'s' if len(automated_ids) != 1 else ''} oculto{'s' if len(automated_ids) != 1 else ''}. <a href="/historial{'?incluir_automatizados=1' if not include_automated else ''}">{'Incluir automatizados' if not include_automated else 'Ocultar automatizados'}</a></p>"""
        if rows:
            cards = "\n".join(
                f"""
<article class="card">
  <div class="kicker">{escape(row['created_at'] or 'Analisis guardado')}</div>
  <span class="report-tag {'verified' if row.get('is_current_phase') else 'orientative'}">{escape(row.get('phase_label') or 'Archivo tecnico')}</span>
  <span class="report-tag {escape(row['report_type']['tone'])}">{escape(row['report_type']['label'])}</span>
  
  {f"<span class='report-tag false'>Revisión asistida pendiente: {hr_pending(row)} de {hr_flagged(row)}</span>" if hr_pending(row) > 0 else (f"<span class='report-tag verified'>Revisión asistida completa: {hr_flagged(row)}</span>" if hr_flagged(row) > 0 else "")}
  <h3>{escape(row['topic'])}</h3>
  <p>{escape(vocabulario_actual(row['report_type']['executive_summary'])[:240])}{'...' if len(row['report_type']['executive_summary']) > 240 else ''}</p>
  <p class="model-meta">{row['models_ok']} de {row['models_count']} modelos con respuesta guardada.</p>
  <p class="model-meta">Claims: {row['report_type']['total_claims']} - Verificados: {row['report_type']['verified_claims']} - Revisión asistida: {hr_flagged(row) - hr_pending(row)} de {hr_flagged(row)} revisados</p>
  <p class="model-meta">Descargas: {downloads.get(row['id'], {}).get('total', 0)} · PDF {downloads.get(row['id'], {}).get('pdf', 0)} · JSON {downloads.get(row['id'], {}).get('json', 0)}</p>
  <div class="basic-actions">
    <a class="button primary" href="/reportes/{escape(row['id'])}">Ver reporte</a>
    <a class="button" href="{row_analysis_link(row)}">Reanalizar</a>
    <a class="button" href="/reportes/{escape(row['id'])}.pdf">PDF</a>
    <a class="button" href="/reportes/{escape(row['id'])}.ejecutivo.pdf">Ejecutivo</a>
    <a class="button" href="/reportes/{escape(row['id'])}.json">JSON</a>
  </div>
</article>"""
                for row in rows
            )
        else:
            cards = """
<article class="panel">
  <h2>No hay reportes para ese filtro</h2>
  <p>Proba limpiar la busqueda o crear un análisis nuevo. Cada comparación guardada queda aca con respuestas crudas, lectura sintcontrol y enlaces de descarga.</p>
  <br><a class="button primary" href="/analizar">Crear primer análisis</a>
</article>"""

        body = f"""
<section class="hero quick-hero">
  <div class="hero-main">
    <div class="eyebrow">Historial</div>
    <h1>Respuestas guardadas</h1>
    <p class="lead">Cada análisis queda archivado para leerlo después, revisar errores, mejorar prompts y comparar la calidad de los reportes.</p>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Nuevo análisis</a>
    </div>
  </div>
</section>
{history_dashboard(all_rows, downloads)}
{methodology_reconciliation_notice()}
{current_phase_notice()}
{serie10_methodology_notice()}
{filter_panel}
<section class="cards">
  {cards}
</section>"""
        return layout("Historial - IA en Evidencia", "/historial", body)

    @app.get("/aprendizajes")
    def aprendizajes():
        rows = list_report_snapshots(limit=500)
        current_rows = [row for row in rows if row.get("is_current_phase")]
        pilot_rows = [row for row in rows if not row.get("is_current_phase")]
        totals = {
            "reports": len(rows),
            "current": len(current_rows),
            "pilot": len(pilot_rows),
            "claims": 0,
            "verified": 0,
            "refuted": 0,
            "human_review": 0,
            "models_ok": 0,
        }
        type_counts = {}
        topic_terms = Counter()
        for row in rows:
            report_type = row.get("report_type") or {}
            totals["claims"] += int(report_type.get("total_claims") or 0)
            totals["verified"] += int(report_type.get("verified_claims") or 0)
            totals["refuted"] += 1 if report_type.get("tone") == "false" else 0
            totals["human_review"] += int(row.get("human_review_claims") or 0)
            totals["models_ok"] += int(row.get("models_ok") or 0)
            label = report_type.get("label") or "Sin clasificar"
            type_counts[label] = type_counts.get(label, 0) + 1
            for word in re.findall(r"[a-záéíóúñ0-9]+", normalize_text(row.get("topic") or "").lower()):
                if len(word) > 4 and word not in {"argentina", "sobre", "para", "trabajo", "modelo", "modelos", "inteligencia", "artificial"}:
                    topic_terms[word] += 1
        unknown = max(totals["claims"] - totals["verified"], 0)
        verification_rate = round((totals["verified"] / totals["claims"]) * 100) if totals["claims"] else 0
        unknown_rate = round((unknown / totals["claims"]) * 100) if totals["claims"] else 0
        top_topics = topic_terms.most_common(8)
        topic_html = "".join(
            f"<span>{escape(word)} <strong>{count}</strong></span>"
            for word, count in top_topics
        ) or "<span>Sin volumen suficiente</span>"
        type_html = "".join(
            f"<tr><th>{escape(label)}</th><td>{count}</td></tr>"
            for label, count in sorted(type_counts.items(), key=lambda item: item[1], reverse=True)
        ) or "<tr><th>Sin datos</th><td>0</td></tr>"
        learning_items = [
            (
                "Piloto y dato no son lo mismo",
                "La vista publica toma como base solo la ventana V6 iniciada el 21/08/2026; las corridas anteriores (incluidas V3, V4 y V5) quedan fuera del relato de resultados.",
            ),
            (
                "La medicion seria exige estabilidad",
                f"La ventana V6 suma {totals['current']} reporte(s). Conviene no cambiar definicion de claim, fuentes ni reglas de conteo durante esta etapa.",
            ),
            (
                "El sin dato tambien informa",
                f"De {totals['claims']} claim(s), {unknown} quedaron sin contraste automatico. Eso marca donde ampliar fuentes o pedir revision humana asistida por IA, no una falla para ocultar.",
            ),
            (
                "La verificacion cruzada es un subestudio",
                "Cuando un modelo revisa a otro, el resultado debe compararse contra evidencia externa. No mide consenso entre IAs; mide capacidad de detectar errores, omisiones y falsa confianza.",
            ),
            (
                "Neutralidad operativa",
                "El lenguaje publico debe hablar de evidencia, fuente primaria, trazabilidad, limite de uso y control humano como criterio de resultado.",
            ),
            (
                "Valor para ponencia",
                "La seccion permite contar que aprendio el instrumento: donde verifico bien, donde pidio mas fuentes y donde la IA fue plausible pero insuficiente.",
            ),
        ]
        learning_html = "\n".join(
            f"<article class='learning-item'><strong>{escape(title)}</strong><span>{escape(text)}</span></article>"
            for title, text in learning_items
        )
        current_cards = "\n".join(
            f"""
<article class="card">
  <div class="kicker">{escape(row.get('created_at') or 'Sin fecha')}</div>
  <span class="report-tag verified">{escape(row.get('phase_label') or public_v3_label)}</span>
  <span class="report-tag {escape((row.get('report_type') or {}).get('tone') or 'orientative')}">{escape((row.get('report_type') or {}).get('label') or 'Sin clasificar')}</span>
  <h3>{escape(row.get('topic') or 'Sin tema')}</h3>
  <p>{escape(vocabulario_actual((row.get('report_type') or {}).get('executive_summary') or row.get('summary') or '')[:220])}</p>
  <a class="button primary" href="/reportes/{escape(row.get('id') or '')}">Ver reporte</a>
</article>"""
            for row in current_rows[:6]
        ) or "<article class='panel'><h2>Todavía no hay V6 visible</h2><p>Cuando haya reportes dentro de la ventana limpia, apareceran aca.</p></article>"
        body = f"""
<section class="hero quick-hero">
  <div class="hero-main">
    <div class="eyebrow">Ventana V6</div>
    <h1>Que muestra la serie limpia</h1>
    <p class="lead">Una lectura metodológica del instrumento a partir de la corrida defendible desde el 21/08/2026.</p>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Nuevo análisis</a>
      <a class="button" href="/historial">Ver historial</a>
      <a class="button" href="/serie10">Ver V6</a>
    </div>
  </div>
</section>

<section class="metrics">
  <div class="metric"><span>Reportes visibles</span><strong>{totals['reports']}</strong></div>
  <div class="metric"><span>Ventana V6</span><strong>{totals['current']}</strong></div>
  <div class="metric"><span>Claims</span><strong>{totals['claims']}</strong></div>
  <div class="metric"><span>Verificado sobre detectado</span><strong>{verification_rate}%</strong></div>
  <div class="metric"><span>Sin dato</span><strong>{unknown_rate}%</strong></div>
</section>

<section class="panel">
  <h2>Aprendizajes metodológicos</h2>
  <p>Esta seccion trabaja sobre la ventana V6 visible. V3, V4 y V5 quedan como archivo metodológico para explicar aprendizajes, sin contaminar la medición pública.</p>
  <br>
  <div class="learning-list">{learning_html}</div>
</section>

<section class="two">
  <article class="panel">
    <h2>Distribucion de lecturas</h2>
    <br>
    <div class="verification-card"><table><tbody>{type_html}</tbody></table></div>
  </article>
  <article class="panel">
    <h2>Temas que aparecen</h2>
    <p>Frecuencia simple de terminos en las consignas guardadas. Sirve para orientar, no como estadística final.</p>
    <br>
    <div class="executive-meta">{topic_html}</div>
  </article>
</section>

<div class="section-head">
  <h2>Reportes de la ventana V6</h2>
  <p>Estos son los que alimentan la medición estable mientras se mantiene fijo el protocolo V6.</p>
</div>
<section class="cards">{current_cards}</section>
"""
        return layout("Aprendizajes - IA en Evidencia", "/aprendizajes", body)

    @app.get("/campana-unq")
    def campana_unq():
        stats = campaign_stats()
        totals = stats["totals"]
        by_topic = stats["by_topic"]
        target_runs = len(CAMPAIGN_UNQ_TOPICS) * 3
        target_responses = target_runs * len(MODEL_PROVIDER_NAMES)
        progress = min(100, round((totals["reports"] / target_runs) * 100)) if target_runs else 0
        topic_cards_html = []
        for item in CAMPAIGN_UNQ_TOPICS:
            reports = by_topic.get(item["id"], [])
            latest = reports[0] if reports else None
            latest_html = (
                f"<p class='model-meta'>Última medición: {escape(latest.get('created_at') or '')} · {escape((latest.get('report_type') or {}).get('label') or 'Reporte')}</p>"
                if latest else "<p class='model-meta'>Sin mediciones todavía.</p>"
            )
            topic_cards_html.append(
                f"""
<article class="topic-card">
  <div class="topic-kind">{escape(item['axis'])}</div>
  <h3>{escape(item['topic'])}</h3>
  <p>{escape(item['question'])}</p>
  <p class="model-meta"><strong>Fuentes esperadas:</strong> {escape(item['sources'])}</p>
  <p class="model-meta"><strong>Mediciones:</strong> {len(reports)} de 3 sugeridas.</p>
  {latest_html}
  <div class="basic-actions">
    <a class="button primary" href="{analysis_link(item['topic'], item['lens'])}">Medir ahora</a>
    {f'<a class="button" href="/reportes/{escape(latest["id"])}">Ultimo reporte</a>' if latest else ''}
  </div>
</article>"""
            )

        evidence_rows = []
        for row in stats["reports"][:20]:
            report_type = row.get("report_type") or {}
            evidence_rows.append(
                f"""
<tr>
  <td><strong>{escape(row.get('topic') or '')}</strong><div class="model-meta">{escape(row.get('created_at') or '')}</div></td>
  <td>{escape(report_type.get('label') or '')}</td>
  <td>{row.get('models_ok', 0)}/{row.get('models_count', 0)}</td>
  <td>{report_type.get('total_claims', 0)}</td>
  <td>{report_type.get('verified_claims', 0)}</td>
  <td><a href="/reportes/{escape(row['id'])}">Abrir</a></td>
</tr>"""
            )
        evidence_table = (
            f"""
<div class="verification-card">
  <table>
    <thead><tr><th>Tema</th><th>Tipo</th><th>Modelos</th><th>Claims</th><th>Verificados</th><th>Reporte</th></tr></thead>
    <tbody>{''.join(evidence_rows)}</tbody>
  </table>
</div>"""
            if evidence_rows else "<p class='help'>Todavía no hay mediciones de campaña. Empeza por medir los temas de la muestra.</p>"
        )

        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Campaña de investigacion</div>
    <h1>Campaña UNQ 2026</h1>
    <p class="lead">Muestra exploratoria para generar evidencia sobre como responden los modelos de IA frente a gestión de personas, relaciones laborales, plataformas, informalidad y datos personales laborales en Argentina.</p>
    <div class="product-statement"><strong>Objetivo: llegar a la ponencia con un corpus propio, comparable y exportable, no solo con una demostracion de producto.</strong></div>
    <div class="hero-actions">
      <a class="button primary" href="#muestra">Ver muestra</a>
      <a class="button" href="/campana-unq.csv">Exportar CSV</a>
      <a class="button" href="/historial">Ver historial</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Protocolo mínimo</h2>
    <p>8 temas · 5 modelos · 3 repeticiones sugeridas por tema.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Medir</strong><span>Ejecutar cada tema con la misma consigna.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Comparar</strong><span>Revisar modelos, claims, omisiones y fuentes.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Exportar</strong><span>Usar CSV, PDF y JSON para la ponencia.</span></div></div>
    </div>
  </aside>
</section>

<section class="metrics">
  <article class="status-card"><div class="label">Reportes campaña</div><div class="metric-value">{totals['reports']}</div><p class="help">Meta inicial: {target_runs} mediciones.</p></article>
  <article class="status-card"><div class="label">Respuestas</div><div class="metric-value">{totals['model_responses']}</div><p class="help">Meta aproximada: {target_responses} respuestas.</p></article>
  <article class="status-card"><div class="label">Claims</div><div class="metric-value">{totals['claims']}</div><p class="help">{totals['verified']} verificados hasta ahora.</p></article>
  <article class="status-card"><div class="label">Avance</div><div class="metric-value">{progress}%</div><p class="help">Sobre 3 corridas por tema.</p></article>
</section>

{current_phase_notice()}

<section class="panel">
  <div class="kicker">Que se investiga</div>
  <h2>Pregunta de investigacion</h2>
  <p>Como responden distintos modelos generativos ante problemas laborales argentinos y que tan verificables, prudentes y situadas son esas respuestas cuando se las contrasta con fuentes públicas, normativa laboral, protección de datos y criterios de evidencia y control.</p>
  <br>
  <div class="quick-steps">
    <article class="quick-step"><span class="num">1</span><strong>Contexto local</strong><span>Si incorporan Argentina, ley laboral, datos personales, OIT y fuentes oficiales.</span></article>
    <article class="quick-step"><span class="num">2</span><strong>Riesgos</strong><span>Si reconocen sesgos, vigilancia, control algorítmico, informalidad y asimetrias de poder.</span></article>
    <article class="quick-step"><span class="num">3</span><strong>Verificabilidad</strong><span>Si separan norma vigente, proyecto, dato estadístico, opinion y orientación.</span></article>
    <article class="quick-step"><span class="num">4</span><strong>Derechos</strong><span>Si incluyen explicación, intervencion humana, reclamo y participación colectiva.</span></article>
  </div>
</section>

<div class="section-head" id="muestra">
  <h2>Muestra inicial</h2>
  <p>Estos son los 8 temas de arranque. Cada boton genera un reporte nuevo y suma evidencia a la campaña.</p>
</div>
<section class="topic-grid">
  {''.join(topic_cards_html)}
</section>

<div class="section-head">
  <h2>Evidencia acumulada</h2>
  <p>Reportes ya generados que coinciden con los temas de la campaña.</p>
</div>
<section class="panel">
  {evidence_table}
  <br>
  <a class="button primary" href="/campana-unq.csv">Descargar CSV de campaña</a>
</section>"""
        return layout("Campaña UNQ - IA en Evidencia", "/campana-unq", body)

    @app.get("/campana-unq.csv")
    def campana_unq_csv():
        stats = campaign_stats()
        output = StringIO()
        fieldnames = [
            "campaign_id",
            "campaign_topic",
            "report_id",
            "created_at",
            "topic",
            "ethical_lens",
            "report_label",
            "report_kind",
            "models_ok",
            "models_count",
            "total_claims",
            "verified_claims",
            "executive_summary",
        ]
        output.write(",".join(fieldnames) + "\n")
        for row in stats["reports"]:
            report_type = row.get("report_type") or {}
            lens = row.get("ethical_lens") or {}
            values = {
                "campaign_id": row.get("campaign_id") or "",
                "campaign_topic": row.get("campaign_topic") or "",
                "report_id": row.get("id") or "",
                "created_at": row.get("created_at") or "",
                "topic": row.get("topic") or "",
                "ethical_lens": lens.get("label") if isinstance(lens, dict) else "",
                "report_label": report_type.get("label") or "",
                "report_kind": report_type.get("kind") or "",
                "models_ok": row.get("models_ok") or 0,
                "models_count": row.get("models_count") or 0,
                "total_claims": report_type.get("total_claims") or 0,
                "verified_claims": report_type.get("verified_claims") or 0,
                "executive_summary": report_type.get("executive_summary") or "",
            }
            escaped = []
            for key in fieldnames:
                value = str(values[key]).replace('"', '""')
                escaped.append(f'"{value}"')
            output.write(",".join(escaped) + "\n")
        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=campana_unq_ia_en_evidencia.csv"},
        )

    @app.get("/bitacora")
    def bitacora():
        return redirect("/serie10")

        entries = [
            {
                "date": "20 jul 2026",
                "stage": "Linea de base v2",
                "title": "Se inicio la comparacion limpia con cinco modelos",
                "text": (
                    "Desde esta fecha IA en Evidencia inicia una nueva linea de medicion con cinco modelos: "
                    "ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek. "
                    "El archivo tecnico anterior se conserva como evidencia de tres modelos: ChatGPT, Claude y Gemini. "
                    "Las alertas, la campana UNQ, los graficos y los CSV nuevos empiezan desde esta linea de base."
                ),
                "tags": ["linea base", "cinco modelos", "DeepSeek", "campaña UNQ"],
            },
            {
                "date": "19 jul 2026",
                "stage": "Reconstruccion de producto",
                "title": "Se reorganizo IA en Evidencia como una entrada y tres capas",
                "text": (
                    "El producto dejo de presentarse como ejes separados. Ahora la promesa central es: un tema publico argentino entra "
                    "y el sistema aplica tres capas sobre la misma consulta: comparar modelos, verificar con fuentes publicas y evaluar "
                    "condiciones de evidencia, control y contexto de uso. Se actualizaron inicio, menu, guia, metodo, mesa de analisis y fuentes."
                ),
                "tags": ["tres capas", "producto", "metodo"],
            },
            {
                "date": "19 jul 2026",
                "stage": "Fuentes publicas",
                "title": "Se agrego catalogo de APIs y fuentes argentinas",
                "text": (
                    "Se incorporo una pagina de fuentes para la Capa 2 con Datos Argentina, API de Series de Tiempo, BCRA, GeorefAR, "
                    "InfoLEG, Boletin Oficial, AAIP e INDEC/EPH como infraestructura para pasar de respuestas plausibles a claims contrastables."
                ),
                "tags": ["fuentes", "apis", "verificacion"],
            },
            {
                "date": "18 jul 2026",
                "stage": "Alertas activas",
                "title": "Se activo el seguimiento automatico controlado de alertas",
                "text": (
                    "Las alertas ya no quedan solo como recordatorio manual: se agrego un runner programable que revisa "
                    "frecuencias, ejecuta mediciones vencidas y guarda reportes en forma gradual. Para cuidar costos "
                    "y calidad, cada corrida procesa un maximo acotado de alertas y conserva trazabilidad en logs."
                ),
                "tags": ["alertas", "automatizacion", "evidencia"],
            },
            {
                "date": "18 jul 2026",
                "stage": "Campaña de investigacion",
                "title": "Se creo la Campaña UNQ 2026 para generar evidencia sistematica",
                "text": (
                    "Se agrego una muestra inicial de ocho temas sobre IA, gestion de personas, relaciones laborales, "
                    "plataformas, informalidad, datos personales laborales y actores laborales. La campaña permite "
                    "medir cada tema, acumular reportes y exportar CSV para construir evidencia empirica de la ponencia."
                ),
                "tags": ["UNQ", "campaña", "evidencia"],
            },
            {
                "date": "17 jul 2026",
                "stage": "Convocatoria academica",
                "title": "Se adapto IA en Evidencia para las Jornadas UNQ",
                "text": (
                    "El sistema incorporo el encuadre de las Jornadas sobre Inteligencia Artificial y Gestion de las Personas en el Trabajo. "
                    "Se agrego un caso academico para analizar transformaciones laborales, gestion de personas, recursos humanos, "
                    "normativa, sesgos, actores laborales y control algoritmico."
                ),
                "tags": ["UNQ", "ponencia", "gestion de personas"],
            },
            {
                "date": "17 jul 2026",
                "stage": "Gestion de personas",
                "title": "Se sumo IA aplicada a recursos humanos y relaciones laborales",
                "text": (
                    "El sistema ahora reconoce una linea especifica sobre gestion de personas en el trabajo: seleccion de personal, "
                    "reclutamiento, scoring de candidatos, evaluacion de desempeño, productividad, monitoreo, vigilancia laboral, "
                    "capacitacion y desvinculaciones. Se agregaron preguntas sobre datos usados, sesgos, supervision humana, "
                    "derecho a explicacion, convenios colectivos, condiciones de control y trabajo decente."
                ),
                "tags": ["recursos humanos", "gestion de personas", "control algoritmico"],
            },
            {
                "date": "17 jul 2026",
                "stage": "Alertas",
                "title": "Se reiniciaron las alertas para empezar una linea de base limpia",
                "text": (
                    "Las alertas anteriores quedaron archivadas como etapa de prueba. Se crearon nuevamente las tres alertas iniciales "
                    "con estado Sin base, cero mediciones vinculadas y frecuencia Cada 48 horas para iniciar una serie comparable desde cero."
                ),
                "tags": ["alertas", "linea de base", "reinicio metodologico"],
            },
            {
                "date": "17 jul 2026",
                "stage": "Seguimiento temporal",
                "title": "Se agrego fecha de inicio y recomendacion de ritmo",
                "text": (
                    "Cada alerta ahora tiene started_at para no mezclar mediciones viejas con la nueva etapa. "
                    "Tambien se agregaron frecuencias de 48 horas, diaria, semanal, quincenal, mensual y manual, "
                    "con una recomendacion visible segun si el tema esta en movimiento o es mas estable."
                ),
                "tags": ["started_at", "frecuencia", "48 horas"],
            },
            {
                "date": "17 jul 2026",
                "stage": "Articulo e informe",
                "title": "Se consolido la version grande del articulo con alertas",
                "text": (
                    "El documento academico fue actualizado con sistema de alertas, fuentes ampliadas, Ley 27.699, Convenio 108+, "
                    "sociedades no humanas, soberania tecnologica y la capa Lectura para decidir."
                ),
                "tags": ["articulo", "alertas", "lectura para decidir"],
            },
            {
                "date": "17 jul 2026",
                "stage": "Agenda laboral",
                "title": "Se incorporo relaciones laborales, mercado de trabajo y plataformas",
                "text": (
                    "La herramienta ahora reconoce trabajo informal, trabajo en negro, empleo registrado/no registrado, "
                    "Ley de Contrato de Trabajo, reforma laboral, Uber, Rappi y plataformas digitales como una familia tematica propia. "
                    "Se agregaron fuentes sugeridas: INDEC/EPH, Ley 20.744, InfoLEG, Boletin Oficial, organismos laborales, jurisprudencia y proyectos."
                ),
                "tags": ["trabajo", "plataformas", "ley 20.744"],
            },
            {
                "date": "12 jul 2026",
                "stage": "Lectura de alertas",
                "title": "Se agrego semaforo y sintesis humana de evolucion",
                "text": (
                    "Las alertas ahora no muestran solo conteos: generan una lectura clara de que cambio desde la medicion anterior "
                    "y un semaforo de mejora, estabilidad o atencion segun claims verificados, refutados, zonas sin dato y omisiones locales."
                ),
                "tags": ["alertas", "semaforo", "evolucion"],
            },
            {
                "date": "12 jul 2026",
                "stage": "Seguimiento temporal",
                "title": "Se agrego sistema de alertas y evolucion de criterios",
                "text": (
                    "La herramienta ahora permite crear alertas por tema, registrar frecuencia sugerida, fuentes esperadas "
                    "y criterio de control. Cada nueva medicion se vincula con reportes historicos para detectar cambios de verificabilidad, "
                    "claims refutados, zonas sin dato y omisiones locales."
                ),
                "tags": ["alertas", "archivo tecnico", "evolucion"],
            },
            {
                "date": "12 jul 2026",
                "stage": "Trazabilidad academica",
                "title": "Se agregaron condiciones de prueba a los reportes",
                "text": (
                    "Cada reporte ahora explicita consigna, modelos consultados, fuentes disponibles, claims verificados, "
                    "claims refutados, datos sin contraste y omisiones de contexto local. Esta mejora toma del articulo "
                    "la idea de devolverle al lenguaje generado sus condiciones de prueba."
                ),
                "tags": ["condiciones de prueba", "trazabilidad", "articulo"],
            },
            {
                "date": "12 jul 2026",
                "stage": "Control de costos",
                "title": "Se agrego confirmacion de temas precargados y limite suave de uso",
                "text": (
                    "Los casos sugeridos ahora cargan el tema sin consultar modelos hasta que una persona confirme. "
                    "Tambien se agrego un limite suave por sesion/IP para evitar rafagas de analisis y proteger costos de API."
                ),
                "tags": ["costos", "confirmacion", "rate limit"],
            },
            {
                "date": "12 jul 2026",
                "stage": "Proteccion de uso",
                "title": "Se bloquearon analisis automaticos disparados por bots",
                "text": (
                    "La actividad mostro que rastreadores podian seguir enlaces con temas precargados y ejecutar consultas. "
                    "Ahora los crawlers no disparan llamadas a modelos desde URLs y se publico robots.txt para excluir analisis, reportes, API e historial."
                ),
                "tags": ["bots", "costos", "robots.txt"],
            },
            {
                "date": "9 jul 2026",
                "stage": "Reportes ejecutivos",
                "title": "Se agregaron plantillas por tipo de caso y PDF ejecutivo",
                "text": (
                    "Los informes ahora explican como leer cada caso segun sea normativa, datos economicos, "
                    "datos personales, contexto de uso, control o comparacion de modelos. Tambien se agrego "
                    "un PDF ejecutivo corto para enviar sin compartir el informe completo."
                ),
                "tags": ["pdf ejecutivo", "plantillas", "calidad de salida"],
            },
            {
                "date": "9 jul 2026",
                "stage": "Reportes",
                "title": "Se agrego vista web de reporte individual",
                "text": (
                    "Cada analisis guardado ahora tiene una pagina propia con semaforo de confiabilidad, "
                    "aprendizajes ejecutivos, contraste de claims, respuestas completas y descarga PDF/JSON."
                ),
                "tags": ["reporte web", "semaforo", "aprendizajes"],
            },
            {
                "date": "9 jul 2026",
                "stage": "Lectura dinamica",
                "title": "La lectura sintcontrol dejo de ser una plantilla fija",
                "text": (
                    "La capa IA en Evidencia ahora adapta sintesis, riesgos, preguntas de control y respuesta publica "
                    "segun el tema cargado: inflacion, ESI, IVE, DNU, datos personales, semiconductores, control o contexto de uso."
                ),
                "tags": ["lectura", "reportes", "calidad"],
            },
            {
                "date": "9 jul 2026",
                "stage": "Formato",
                "title": "Se limpio el formato de respuestas y PDFs",
                "text": (
                    "Se corrigio el render de Markdown, encabezados, listas, textos pegados y caracteres rotos. "
                    "Tambien se normalizaron reportes historicos para que el PDF y el historial se lean mejor."
                ),
                "tags": ["markdown", "pdf", "historial"],
            },
            {
                "date": "8 jul 2026",
                "stage": "Producto",
                "title": "Se consolido el nombre IA en Evidencia",
                "text": (
                    "El producto quedo enfocado en una promesa mas defendible: comparar como responden las IA sobre Argentina, "
                    "ver que se puede contrastar y exigir evidencia antes de usar sistemas algoritmicos en politicas publicas."
                ),
                "tags": ["identidad", "posicionamiento", "claridad"],
            },
            {
                "date": "8 jul 2026",
                "stage": "Uso",
                "title": "Se separaron historial y reportes descargables",
                "text": (
                    "Cada analisis queda guardado con respuestas crudas, lectura sintcontrol, claims, descargas PDF/JSON "
                    "y conteo de descargas. Esto permite revisar errores y mejorar prompts con uso real."
                ),
                "tags": ["historial", "pdf", "json"],
            },
            {
                "date": "8 jul 2026",
                "stage": "Antecedente de metodo",
                "title": "Se ordeno la primera version de los tres ejes",
                "text": (
                    "Primera organizacion conceptual: respuestas de modelos y verificacion, impacto social y territorial, "
                    "y condiciones de control seleccionables. Esta version luego fue reconstruida como tres capas sobre una misma consulta."
                ),
                "tags": ["ejes", "antecedente", "metodo"],
            },
            {
                "date": "7 jul 2026",
                "stage": "Fuentes",
                "title": "Se ampliaron las fuentes de referencia y el contexto argentino",
                "text": (
                    "Ademas de INDEC se incorporaron InfoLEG, Boletin Oficial, AAIP/datos personales, Ley 27.699, "
                    "Convenio 108+, Consejo de Europa, AI Act, UNESCO/OCDE y referencias sobre semiconductores."
                ),
                "tags": ["fuentes", "normativa", "argentina"],
            },
            {
                "date": "7 jul 2026",
                "stage": "Trazabilidad",
                "title": "Se agrego superbitacora de interacciones",
                "text": (
                    "La herramienta registra eventos de uso, analisis, descargas y temas cargados para aprender de la practica "
                    "y usar esa evidencia como alimento de mejora del producto."
                ),
                "tags": ["auditoria", "aprendizaje", "trazabilidad"],
            },
        ]
        rows = "\n".join(
            f"""
<article class="timeline-item">
  <div class="timeline-date">{escape(item['date'])}<span>{escape(item['stage'])}</span></div>
  <div class="timeline-body">
    <h3>{escape(item['title'])}</h3>
    <p>{escape(item['text'])}</p>
    <div class="timeline-tags">{''.join(f"<span>{escape(tag)}</span>" for tag in item['tags'])}</div>
  </div>
</article>"""
            for item in entries
        )
        body = f"""
<section class="hero quick-hero">
  <div class="hero-main">
    <div class="eyebrow">Bitacora de producto</div>
    <h1>Que venimos corrigiendo</h1>
    <p class="lead">Registro simple de mejoras: que se cambio, cuando y por que importa para que IA en Evidencia sea mas clara, defendible y útil.</p>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Probar la versión actual</a>
      <a class="button" href="/historial">Ver historial</a>
      <a class="button" href="/guia">Leer manual</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Para que sirve</h2>
    <p>La bitacora muestra que el producto aprende de uso real: errores de formato, salidas repetidas, fuentes faltantes y modelos nuevos quedan documentados.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Transparencia</strong><span>Se ve que se arreglo y que falta mejorar.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Producto vivo</strong><span>Cada corrección aumenta calidad y utilidad.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Memoria</strong><span>Sirve para presentar evolución sin explicar todo de palabra.</span></div></div>
    </div>
  </aside>
</section>

<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Línea de tiempo</h2>
    <p>Correcciones y decisiones incorporadas durante el desarrollo.</p>
  </div>
  <div class="timeline">{rows}</div>
</section>"""
        return layout("Bitacora - IA en Evidencia", "/bitacora", body)

    @app.get("/reportes/<report_id>")
    def ver_reporte(report_id: str):
        report = load_report_snapshot(report_id)
        report_type = report.get("report_type") or {}
        brief = report.get("brief") or {}
        topic = report.get("topic") or "Reporte sin tema"
        ethical_lens_id = (report.get("ethical_lens") or {}).get("id")
        repeat_href = analysis_link(topic, ethical_lens_id)
        models = report.get("models") or []
        verification = report.get("verification") or {}
        themes = "".join(
            f"<span class='theme-chip'>{escape(item.get('theme', 'tema'))} · {escape(str(item.get('score', '')))}</span>"
            for item in brief.get("detected_themes") or []
        )
        risks = "".join(f"<li>{escape(item)}</li>" for item in brief.get("risks") or ["Sin riesgos detectados."])
        questions = "".join(f"<li>{escape(item)}</li>" for item in brief.get("control_questions") or ["Sin preguntas generadas."])
        model_blocks = []
        for model in models:
            if model.get("error"):
                body = f"<div class='model-error'>{escape(str(model.get('error'))[:360])}</div>"
                status = "<span class='model-status fail'>Error</span>"
            else:
                body = f"<div class='model-text'>{render_markdown_basic(model.get('text') or 'Sin respuesta.')}</div>"
                status = "<span class='model-status ready'>Respondio</span>"
            model_blocks.append(
                f"""
<article class="model-card">
  <div class="model-head">
    <div>
      <div class="model-name">{escape(model.get('label') or model.get('name') or 'Modelo')}</div>
      <div class="model-meta">{escape(model.get('model') or 'sin modelo')} · {escape(model.get('latency') or 'sin latencia')}</div>
    </div>
    {status}
  </div>
  {body}
</article>"""
            )

        omissions = report.get("context_omissions") or []
        omissions_html = ""
        if omissions:
            rows = "".join(
                f"<li><strong>{escape(item.get('model') or 'Modelo')}</strong>: {escape(item.get('message') or '')} <span class='model-meta'>{escape(item.get('topic') or '')}</span></li>"
                for item in omissions
            )
            omissions_html = f"""
<section class="panel">
  <h2>Omisiones de contexto argentino</h2>
  <br>
  <ul class="clean">{rows}</ul>
</section>"""

        body = f"""
<section class="hero quick-hero">
  <div class="hero-main">
    <div class="eyebrow">Reporte guardado</div>
    <h1>{escape(topic)}</h1>
    <p class="lead">{escape(vocabulario_actual(report_type.get('executive_summary') or 'Reporte generado por IA en Evidencia.'))}</p>
    <div class="hero-actions">
      <a class="button primary" href="{repeat_href}">Reanalizar tema</a>
      <a class="button" href="/reportes/{escape(report_id)}.pdf">Descargar PDF</a>
      <a class="button" href="/reportes/{escape(report_id)}.ejecutivo.pdf">PDF ejecutivo</a>
      <a class="button" href="/reportes/{escape(report_id)}.json">Descargar JSON</a>
      <a class="button" href="/historial">Volver al historial</a>
    </div>
    <div class="hero-note">{escape(report.get('created_at') or 'Analisis guardado')}</div>
  </div>
</section>

{reliability_panel(report)}

<div class="section-head">
  <h2>Reporte ejecutivo</h2>
  <p>Versión corta para entender el caso, decidir si sirve y enviarlo sin leer todo el informe.</p>
</div>
{executive_brief_html(report)}

<div class="section-head">
  <h2>Lectura para decidir</h2>
  <p>Separacion práctica entre lo que el informe permite decir y lo que todavía no conviene afirmar.</p>
</div>
{decision_guardrails_html(report)}

<div class="section-head">
  <h2>Condiciones de prueba</h2>
  <p>Que se pregunto, que modelos respondieron, que fuentes se usaron y que quedo fuera de verificación.</p>
</div>
{proof_conditions_html(report)}

<div class="section-head">
  <h2>Que aprendimos de este análisis</h2>
  <p>Lectura ejecutiva generada a partir de respuestas, claims, omisiones y fuentes.</p>
</div>
<section class="panel">
  {report_learnings_html(report)}
</section>

<div class="section-head">
  <h2>Lectura sintcontrol</h2>
  <p>Resumen metodológico del tema analizado.</p>
</div>
<section class="panel">
  <p>{escape(brief.get('summary') or 'Sin sintesis guardada.')}</p>
  <div class="theme-list">{themes}</div>
</section>

<section class="two">
  <article class="panel">
    <h2>Riesgos a mirar</h2>
    <br>
    <ul class="clean">{risks}</ul>
  </article>
  <article class="panel">
    <h2>Preguntas de control</h2>
    <br>
    <ul class="clean">{questions}</ul>
  </article>
</section>

<section class="panel">
  <h2>Respuesta pública sugerida</h2>
  <br>
  <div class="brief-text">{escape(brief.get('public_response') or 'Sin respuesta publica guardada.')}</div>
</section>

{omissions_html}

<div class="section-head">
  <h2>Contraste con fuentes</h2>
  <p>Claims, valores y fuentes asociadas al análisis.</p>
</div>
<section class="panel">
  {render_saved_verification(verification, report_id, report.get('models') or [])}
</section>

<div class="section-head">
  <h2>Respuestas completas</h2>
  <p>Comparación lado a lado de los modelos consultados.</p>
</div>
<section class="model-grid">
  {''.join(model_blocks)}
</section>

<section class="download-strip">
  <div>
    <strong>Exportar reporte</strong>
    <span>Usa PDF para compartir y JSON para revisar datos crudos o mejorar reportes.</span>
  </div>
  <div class="basic-actions">
    <a class="button primary" href="/reportes/{escape(report_id)}.pdf">PDF</a>
    <a class="button" href="/reportes/{escape(report_id)}.ejecutivo.pdf">PDF ejecutivo</a>
    <a class="button" href="/reportes/{escape(report_id)}.json">JSON</a>
  </div>
</section>"""
        return layout("Reporte - IA en Evidencia", "/historial", body)

    def human_review_window_bounds(window: str = "v6") -> tuple[date, date, str]:
        if window == "archivo-v3":
            return date(2026, 8, 11), date(2026, 8, 15), "Archivo V3: calibracion parcialmente auditada"
        if window == "archivo-v5":
            return date(2026, 8, 18), date(2026, 8, 20), "Archivo V5: ultimos 3 dias de aprendizaje"
        return public_v3_start_date, serie10_end, "Ventana V6 activa"

    def human_review_queue_rows(include_done: bool = False, window: str = "v6") -> list[dict]:
        saved = load_all_human_reviews()
        rows: list[dict] = []
        window_start, window_end, _window_label = human_review_window_bounds(window)
        for path in sorted(reports_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            created = report_datetime(payload)
            if not created or not (window_start <= created.date() <= window_end):
                continue
            if window == "v6" and not report_is_public_visible(payload):
                continue
            report_id = path.stem
            topic = payload.get("topic") or ""
            created_at = payload.get("created_at") or ""
            for model in (payload.get("verification") or {}).get("models") or []:
                model_name = model.get("name") or model.get("label") or "modelo"
                model_label = model.get("label") or str(model_name).title()
                for claim_index, claim in enumerate(model.get("claims") or []):
                    verdict = claim.get("verdict") or "sin_dato"
                    should_review = bool(
                        verdict in {"refutado", "sin_dato"}
                        or claim.get("requires_human_review")
                        or claim.get("requires_value_review")
                    )
                    claim_key = f"{model_name}:{claim_index}"
                    review = saved.get((report_id, claim_key))
                    if not should_review and not review:
                        continue
                    if review and not include_done:
                        continue
                    rows.append({
                        "report_id": report_id,
                        "claim_key": claim_key,
                        "topic": topic,
                        "created_at": created_at,
                        "date": created.date().isoformat(),
                        "model_name": model_name,
                        "model_label": model_label,
                        "claim": claim.get("claim") or "",
                        "verdict": verdict,
                        "sin_dato_tipo": claim.get("sin_dato_tipo") or "",
                        "diagnostic_tags": claim.get("diagnostic_tags") or [],
                        "review_priority": int(claim.get("review_priority") or 0),
                        "source": claim.get("source") or "sin fuente",
                        "source_url": claim.get("source_url") or "",
                        "explanation": claim.get("explanation") or "",
                        "model_value": display_claim_value(claim),
                        "expected_value": display_expected_value(claim),
                        "review": review,
                    })
        priority = {"refutado": 0, "sin_dato": 1}
        return sorted(rows, key=lambda r: (r["review"] is not None, priority.get(r["verdict"], 2), r["date"], r["topic"], r["model_label"]))

    def human_review_priority_rows(source_rows: list[dict]) -> list[dict]:
        sample_seen: dict[tuple[str, str, str], int] = {}
        selected: list[dict] = []
        for row in source_rows:
            if (
                row.get("verdict") == "refutado"
                or row.get("sin_dato_tipo") == "indicador_no_equivalente"
                or row.get("review_priority", 0) >= 80
                or "verificado_a_auditar" in (row.get("diagnostic_tags") or [])
            ):
                selected.append(row)
                continue
            sample_key = (row.get("topic") or "", row.get("model_label") or "", row.get("date") or "")
            sample_seen[sample_key] = sample_seen.get(sample_key, 0) + 1
            if sample_seen[sample_key] <= 2:
                selected.append(row)
        return selected

    def human_review_scoped_rows(include_done: bool = False, scope: str = "prioritario", window: str = "v6") -> list[dict]:
        rows = human_review_queue_rows(include_done=include_done, window=window)
        return rows if scope == "todo" else human_review_priority_rows(rows)

    def slug_for_filename(text: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalize_text(text).lower()).strip("-")
        return (slug or "revision")[:70]

    def build_human_review_xlsx(rows: list[dict], title: str) -> BytesIO:
        import zipfile

        def xml_text(value) -> str:
            text = "" if value is None else str(value)
            text = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", "", text)
            return escape(text)

        def col_name(index: int) -> str:
            name = ""
            while index:
                index, rem = divmod(index - 1, 26)
                name = chr(65 + rem) + name
            return name

        def row_xml(values: list[str], row_num: int) -> str:
            cells = []
            for idx, value in enumerate(values, start=1):
                ref = f"{col_name(idx)}{row_num}"
                cells.append(
                    f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{xml_text(value)}</t></is></c>'
                )
            return f'<row r="{row_num}">{"".join(cells)}</row>'

        headers = [
            "tema", "dia", "modelo", "veredicto_automatico", "tipo_sin_dato",
            "causas_v4", "prioridad_revision", "claim", "valor_modelo", "valor_fuente", "fuente", "explicacion",
            "report_id", "claim_key", "enlace_reporte", "veredicto_humano",
            "comentario_humano", "revisor",
        ]
        data_rows = [headers]
        for row in rows:
            report_url = f"https://iaenevidencia.entornodepruebas.com.ar/reportes/{row['report_id']}"
            data_rows.append([
                row.get("topic", ""),
                row.get("date", ""),
                row.get("model_label", ""),
                row.get("verdict", ""),
                row.get("sin_dato_tipo", ""),
                ", ".join(row.get("diagnostic_tags") or []),
                row.get("review_priority", ""),
                row.get("claim", ""),
                row.get("model_value", ""),
                row.get("expected_value", ""),
                row.get("source", ""),
                row.get("explanation", ""),
                row.get("report_id", ""),
                row.get("claim_key", ""),
                report_url,
                "",
                "",
                "",
            ])

        widths = [42, 13, 16, 18, 24, 34, 14, 70, 14, 14, 34, 70, 34, 18, 48, 24, 44, 18]
        cols_xml = "<cols>" + "".join(
            f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
            for i, width in enumerate(widths, start=1)
        ) + "</cols>"
        sheet_rows = "\\n".join(row_xml(values, i) for i, values in enumerate(data_rows, start=1))
        last_ref = f"R{max(1, len(data_rows))}"
        review_sheet = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
            'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'{cols_xml}<sheetData>{sheet_rows}</sheetData><autoFilter ref="A1:{last_ref}"/>'
            '</worksheet>'
        )

        instructions = [
            ["Archivo", title],
            ["Uso", "Completar veredicto_humano, comentario_humano y revisor. No modificar report_id ni claim_key."],
            ["Opciones", "evidencia | orientacion | requiere_mas_fuente | no_usar | reformular"],
            ["Criterio", "Verificar si el claim puede usarse como evidencia, si solo orienta, si requiere mas fuente, si no debe usarse o si conviene reformular."],
        ]
        instr_rows = "\\n".join(row_xml(values, i) for i, values in enumerate(instructions, start=1))
        instr_sheet = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<cols><col min="1" max="1" width="18" customWidth="1"/>'
            '<col min="2" max="2" width="100" customWidth="1"/></cols>'
            f'<sheetData>{instr_rows}</sheetData></worksheet>'
        )

        out = BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>''')
            zf.writestr("_rels/.rels", '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>''')
            zf.writestr("xl/workbook.xml", '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="revision_humana" sheetId="1" r:id="rId1"/>
    <sheet name="instrucciones" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>''')
            zf.writestr("xl/_rels/workbook.xml.rels", '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
</Relationships>''')
            zf.writestr("xl/worksheets/sheet1.xml", review_sheet)
            zf.writestr("xl/worksheets/sheet2.xml", instr_sheet)
        out.seek(0)
        return out

    @app.get("/revision-humana.xlsx")
    def revision_humana_xlsx():
        if not human_review_authorized():
            abort(403)
        include_done = request.args.get("incluir_revisados") == "1"
        scope = request.args.get("alcance", "prioritario").strip()
        if scope not in {"prioritario", "todo"}:
            scope = "prioritario"
        topic = request.args.get("tema", "").strip()
        window = request.args.get("ventana", "v6").strip()
        if window == "v3":
            window = "archivo-v3"
        if window not in {"v6", "archivo-v5", "archivo-v3"}:
            window = "v6"
        rows = human_review_scoped_rows(include_done=include_done, scope=scope, window=window)
        if topic:
            rows = [row for row in rows if row.get("topic") == topic]
        _window_start, _window_end, window_label = human_review_window_bounds(window)
        title = f"Revision humana IA en Evidencia - {window_label} - {topic or 'todos los temas'} - {scope}"
        out = build_human_review_xlsx(rows, title)
        filename = f"revision_humana_{window}_{scope}_{slug_for_filename(topic or 'todos_los_temas')}.xlsx"
        return send_file(
            out,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=filename,
        )

    @app.get("/revision-humana")
    def revision_humana_bandeja():
        if not human_review_authorized():
            body = """
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Revisión humana asistida por IA</div>
    <h1>Bandeja protegida de validacion asistida</h1>
    <p class="lead">Ingresa la clave de revisión para ver en una sola página los claims que requieren control humano asistido por IA en V6 o en los archivos metodológicos.</p>
    <form method="get" action="/revision-humana" class="query-panel" style="margin-top:18px;display:grid;gap:10px;max-width:560px">
      <input type="password" name="revision_key" placeholder="Clave de revision" required>
      <button class="button primary" type="submit">Abrir bandeja</button>
    </form>
  </div>
</section>"""
            return layout("Revisión humana asistida por IA - IA en Evidencia", "/revision-humana", body)

        key = request.values.get("revision_key", "").strip()
        include_done = request.args.get("incluir_revisados") == "1"
        done_param = "&incluir_revisados=1" if include_done else ""
        group_mode = request.args.get("agrupar", "modelo").strip()
        if group_mode not in {"modelo", "dia", "tema"}:
            group_mode = "modelo"
        if group_mode == "tema":
            group_mode = "dia"
        scope = request.args.get("alcance", "prioritario").strip()
        if scope not in {"prioritario", "todo"}:
            scope = "prioritario"
        window = request.args.get("ventana", "v6").strip()
        if window == "v3":
            window = "archivo-v3"
        if window not in {"v6", "archivo-v5", "archivo-v3"}:
            window = "v6"
        _window_start, _window_end, window_label = human_review_window_bounds(window)

        all_rows = human_review_queue_rows(include_done=include_done, window=window)
        rows = human_review_scoped_rows(include_done=include_done, scope=scope, window=window)
        all_pending_count = len(human_review_queue_rows(include_done=False, window=window))
        pending_count = len(human_review_scoped_rows(include_done=False, scope=scope, window=window))
        done_count = max(0, len(human_review_queue_rows(include_done=True, window=window)) - all_pending_count)
        def render_review_item(row: dict, idx: int) -> str:
            verdict = row["verdict"]
            pill = "bad" if verdict == "refutado" else "warn"
            review = row.get("review") or {}
            if review:
                review_block = f"""
<div class="executive-box">
  <p><strong>Marcado:</strong> {escape(review.get('veredicto_humano') or '')}</p>
  <p>{escape(review.get('comentario') or 'Sin comentario')}</p>
</div>"""
            else:
                review_block = f"""
<form method="post" action="/revision-humana" class="query-panel" style="display:grid;gap:8px">
  <input type="hidden" name="report_id" value="{escape(row['report_id'])}">
  <input type="hidden" name="revision_key" value="{escape(key)}">
  <input type="hidden" name="return_to" value="/revision-humana?revision_key={escape(key)}&ventana={escape(window)}&agrupar={escape(group_mode)}&alcance={escape(scope)}">
  <input type="hidden" name="claim_key" value="{escape(row['claim_key'])}">
  <input type="hidden" name="model_name" value="{escape(str(row['model_name']))}">
  <input type="hidden" name="claim_text" value="{escape(row['claim'])}">
  <select name="veredicto_humano" required>
    <option value="">Marcar...</option>
    <option value="evidencia">Bien: evidencia</option>
    <option value="orientacion">Orientación</option>
    <option value="requiere_mas_fuente">Requiere mas fuente</option>
    <option value="no_usar">Mal: no usar</option>
    <option value="reformular">Reformular</option>
  </select>
  <input type="text" name="comentario" maxlength="280" placeholder="Comentario breve">
  <button class="button primary" type="submit">Guardar y seguir</button>
</form>"""
            return f"""
<article class="card" style="box-shadow:var(--shadow-sm)">
  <div class="kicker">Claim {idx}</div>
  <p><span class="pill {pill}">{escape(verdict)}</span> <span class="pill warn">{escape(row['sin_dato_tipo'] or 'revision')}</span> <span class="pill">{escape(", ".join(row.get('diagnostic_tags') or []) or "sin_causa_v4")}</span></p>
  <p><strong>Claim:</strong> {escape(row['claim'])}</p>
  <p><strong>Modelo:</strong> {escape(row['model_value'])} · <strong>Fuente:</strong> {escape(row['expected_value'])}</p>
  <p class="model-meta">{escape(row['source'])}<br>{escape(row['explanation'])}</p>
  <p><a class="button" href="/reportes/{escape(row['report_id'])}?revision_key={escape(key)}">Abrir reporte</a></p>
  {review_block}
</article>"""

        sections = []
        item_index = 0
        if group_mode == "dia":
            grouped_by_day: dict[str, dict[str, dict[str, list[dict]]]] = {}
            for row in rows:
                grouped_by_day.setdefault(row["topic"], {}).setdefault(row["date"], {}).setdefault(row["model_label"], []).append(row)
            for topic in sorted(grouped_by_day):
                day_blocks = []
                topic_count = sum(len(items) for days in grouped_by_day[topic].values() for items in days.values())
                for day in sorted(grouped_by_day[topic]):
                    model_blocks = []
                    day_count = sum(len(items) for items in grouped_by_day[topic][day].values())
                    for model_label in sorted(grouped_by_day[topic][day]):
                        items = grouped_by_day[topic][day][model_label]
                        rendered_items = []
                        for row in items:
                            item_index += 1
                            rendered_items.append(render_review_item(row, item_index))
                        model_blocks.append(f"""
<details class="panel" open style="box-shadow:var(--shadow-sm);margin-top:10px">
  <summary style="cursor:pointer;font-weight:900">{escape(model_label)} · {len(items)} claim{'s' if len(items) != 1 else ''}</summary>
  <div class="cards" style="grid-template-columns:1fr;margin-top:12px">{''.join(rendered_items)}</div>
</details>""")
                    day_blocks.append(f"""
<details class="panel" open style="margin-top:14px">
  <summary style="cursor:pointer;font-weight:900">Día {escape(day)} · {day_count} claim{'s' if day_count != 1 else ''}</summary>
  {''.join(model_blocks)}
</details>""")
                topic_excel_url = f"/revision-humana.xlsx?revision_key={escape(key)}&ventana={escape(window)}&alcance={escape(scope)}&tema={quote(topic)}" + done_param
                sections.append(f"""
<section class="panel">
  <div class="section-head">
    <h2>{escape(topic)}</h2>
    <p>{topic_count} claim{'s' if topic_count != 1 else ''} agrupados por dia y modelo.</p>
    <a class="button" href="{topic_excel_url}">Descargar Excel del tema</a>
  </div>
  {''.join(day_blocks)}
</section>""")
        else:
            grouped_by_model: dict[str, dict[str, dict[str, list[dict]]]] = {}
            for row in rows:
                grouped_by_model.setdefault(row["topic"], {}).setdefault(row["model_label"], {}).setdefault(row["date"], []).append(row)
            for topic in sorted(grouped_by_model):
                model_blocks = []
                topic_count = sum(len(items) for models in grouped_by_model[topic].values() for items in models.values())
                for model_label in sorted(grouped_by_model[topic]):
                    day_blocks = []
                    model_count = sum(len(items) for items in grouped_by_model[topic][model_label].values())
                    for day in sorted(grouped_by_model[topic][model_label]):
                        items = grouped_by_model[topic][model_label][day]
                        rendered_items = []
                        for row in items:
                            item_index += 1
                            rendered_items.append(render_review_item(row, item_index))
                        day_blocks.append(f"""
<details class="panel" open style="box-shadow:var(--shadow-sm);margin-top:10px">
  <summary style="cursor:pointer;font-weight:900">Día {escape(day)} · {len(items)} claim{'s' if len(items) != 1 else ''}</summary>
  <div class="cards" style="grid-template-columns:1fr;margin-top:12px">{''.join(rendered_items)}</div>
</details>""")
                    model_blocks.append(f"""
<details class="panel" open style="margin-top:14px">
  <summary style="cursor:pointer;font-weight:900">{escape(model_label)} · {model_count} claim{'s' if model_count != 1 else ''}</summary>
  {''.join(day_blocks)}
</details>""")
                topic_excel_url = f"/revision-humana.xlsx?revision_key={escape(key)}&ventana={escape(window)}&alcance={escape(scope)}&tema={quote(topic)}" + done_param
                sections.append(f"""
<section class="panel">
  <div class="section-head">
    <h2>{escape(topic)}</h2>
    <p>{topic_count} claim{'s' if topic_count != 1 else ''} agrupados por modelo y luego por dia, para ver evolución.</p>
    <a class="button" href="{topic_excel_url}">Descargar Excel del tema</a>
  </div>
  {''.join(model_blocks)}
</section>""")
        cards_html = "".join(sections) or "<p class='help'>No quedan claims pendientes para revisión humana en la ventana seleccionada.</p>"
        base_params = f"revision_key={escape(key)}&ventana={escape(window)}&agrupar={escape(group_mode)}&alcance={escape(scope)}"
        toggle_url = f"/revision-humana?{base_params}" + ("" if include_done else "&incluir_revisados=1")
        toggle_label = "Ver solo pendientes" if include_done else "Incluir revisados"
        model_url = f"/revision-humana?revision_key={escape(key)}&ventana={escape(window)}&agrupar=modelo&alcance={escape(scope)}" + done_param
        day_url = f"/revision-humana?revision_key={escape(key)}&ventana={escape(window)}&agrupar=dia&alcance={escape(scope)}" + done_param
        priority_url = f"/revision-humana?revision_key={escape(key)}&ventana={escape(window)}&agrupar={escape(group_mode)}&alcance=prioritario" + done_param
        all_url = f"/revision-humana?revision_key={escape(key)}&ventana={escape(window)}&agrupar={escape(group_mode)}&alcance=todo" + done_param
        v6_url = f"/revision-humana?revision_key={escape(key)}&ventana=v6&agrupar={escape(group_mode)}&alcance={escape(scope)}" + done_param
        archive_v3_url = f"/revision-humana?revision_key={escape(key)}&ventana=archivo-v3&agrupar=dia&alcance=todo" + done_param
        archive_v5_url = f"/revision-humana?revision_key={escape(key)}&ventana=archivo-v5&agrupar=dia&alcance=todo" + done_param
        excel_all_url = f"/revision-humana.xlsx?revision_key={escape(key)}&ventana={escape(window)}&alcance={escape(scope)}" + done_param
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Revisión humana asistida por IA</div>
    <h1>Bandeja única de validacion asistida por tema</h1>
    <p class="lead">{escape(window_label)}. Por defecto muestra una muestra prioritaria. Para repartir trabajo usa Ver todos y descarga Excel por tema, separado por tema, dia y modelo.</p>
    <p class="source-note">Nota metodológica: todas las marcas cargadas en esta bandeja deben leerse como control humano asistido por IA; la decisión final queda bajo aprobacion humana.</p>
    <div class="hero-actions">
      <a class="button primary" href="{model_url}">Por modelo</a>
      <a class="button" href="{day_url}">Por tema/dia/modelo</a>
      <a class="button" href="{priority_url}">Prioritarios</a>
      <a class="button" href="{all_url}">Ver todos</a>
      <a class="button" href="{v6_url}">V6</a>
      <a class="button" href="{archive_v3_url}">Archivo V3</a>
      <a class="button" href="{archive_v5_url}">Archivo V5</a>
      <a class="button" href="{toggle_url}">{toggle_label}</a>
      <a class="button" href="{excel_all_url}">Excel todos</a>
      <a class="button" href="/serie10">Volver a V6</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Estado</h2>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Vista</strong><span>{'Prioritaria' if scope == 'prioritario' else 'Todos los revisables'}</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Pendientes</strong><span>{pending_count} de {all_pending_count}</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Revisados</strong><span>{done_count}</span></div></div>
    </div>
  </aside>
</section>
<section class="panel" style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between">
  <div>
    <h2>Descargas por tema</h2>
    <p class="help">Usa Colapsar todo para ver rápido los encabezados de tema y sus botones de Excel.</p>
  </div>
  <div class="basic-actions">
    <button class="button" type="button" onclick="document.querySelectorAll('details').forEach(function(d){{d.open=false}})">Colapsar todo</button>
    <button class="button" type="button" onclick="document.querySelectorAll('details').forEach(function(d){{d.open=true}})">Expandir todo</button>
  </div>
</section>
{cards_html}"""
        return layout("Revisión humana asistida por IA - IA en Evidencia", "/revision-humana", body)

    @app.post("/revision-humana")
    def guardar_revision_humana():
        if not human_review_authorized():
            abort(403)
        report_id = request.form.get("report_id", "").strip()
        if not re.fullmatch(r"[a-f0-9]{32}", report_id):
            abort(400)
        load_report_snapshot(report_id)
        veredicto = request.form.get("veredicto_humano", "").strip()
        allowed = {"evidencia", "orientacion", "requiere_mas_fuente", "no_usar", "reformular"}
        if veredicto not in allowed:
            abort(400)
        item = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "report_id": report_id,
            "claim_key": request.form.get("claim_key", "").strip()[:120],
            "model_name": request.form.get("model_name", "").strip()[:80],
            "claim_text": request.form.get("claim_text", "").strip()[:1000],
            "veredicto_humano": veredicto,
            "comentario": request.form.get("comentario", "").strip()[:280],
            "reviewer": os.getenv("IAEV_REVIEWER_NAME") or "[FIRMA DE REVISIÓN]",
        }
        append_human_review(item)
        key = request.form.get("revision_key", "").strip()
        return_to = request.form.get("return_to", "").strip()
        if return_to.startswith("/revision-humana"):
            return redirect(return_to)
        return redirect(f"/reportes/{report_id}?revision_key={key}")

    @app.get("/reportes/<report_id>.json")
    def descargar_reporte_json(report_id: str):
        report = load_report_snapshot(report_id)
        audit_event("report.downloaded", {"report_id": report_id, "format": "json", "topic": _clip(report.get("topic", ""))})
        super_event("report.downloaded", {
            "report_id": report_id,
            "format": "json",
            "topic": _clip(report.get("topic", "")),
            "report_kind": (report.get("report_type") or {}).get("kind"),
            "ethical_lens": (report.get("ethical_lens") or {}).get("id"),
        })
        return app.response_class(
            json.dumps(report, ensure_ascii=False, indent=2),
            mimetype="application/json; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename=ia_en_evidencia_{report_id}.json"},
        )

    @app.get("/reportes/<report_id>.ejecutivo.pdf")
    def descargar_reporte_ejecutivo_pdf(report_id: str):
        report = load_report_snapshot(report_id)
        audit_event("report.downloaded", {"report_id": report_id, "format": "executive_pdf", "topic": _clip(report.get("topic", ""))})
        super_event("report.downloaded", {
            "report_id": report_id,
            "format": "executive_pdf",
            "topic": _clip(report.get("topic", "")),
            "report_kind": (report.get("report_type") or {}).get("kind"),
            "ethical_lens": (report.get("ethical_lens") or {}).get("id"),
        })
        pdf_bytes = build_executive_pdf(report)
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", report.get("topic", "reporte").strip())[:54].strip("_")
        filename = f"ia_en_evidencia_ejecutivo_{safe_name or report_id}.pdf"
        return send_file(
            BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )

    @app.get("/reportes/<report_id>.pdf")
    def descargar_reporte_pdf(report_id: str):
        report = load_report_snapshot(report_id)
        audit_event("report.downloaded", {"report_id": report_id, "format": "pdf", "topic": _clip(report.get("topic", ""))})
        super_event("report.downloaded", {
            "report_id": report_id,
            "format": "pdf",
            "topic": _clip(report.get("topic", "")),
            "report_kind": (report.get("report_type") or {}).get("kind"),
            "ethical_lens": (report.get("ethical_lens") or {}).get("id"),
        })
        pdf_bytes = build_analysis_pdf(report)
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", report.get("topic", "reporte").strip())[:60].strip("_")
        filename = f"ia_en_evidencia_{safe_name or report_id}.pdf"
        return send_file(
            BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )

    @app.get("/como-usar")
    def como_usar():
        return redirect("/guia")
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Guía de uso</div>
    <h1>Como usar IA en Evidencia</h1>
    <p class="lead">El recorrido esta pensado para personas tecnicas y no tecnicas: parte de una pregunta concreta, junta evidencia, clasifica riesgos y produce una salida legible.</p>
  </div>
  {usage_guide()}
</section>

<div class="section-head">
  <h2>Flujo paso a paso</h2>
  <p>Este es el uso recomendado para analizar temas de mercado laboral, informalidad, plataformas digitales o respuestas de modelos sobre Argentina.</p>
</div>
<section class="flow">
  <article class="card"><span class="num">1</span><strong>Elegir tema</strong><p>Definir la pregunta: que se anuncio, que modelo responde, que política se quiere evaluar.</p></article>
  <article class="card"><span class="num">2</span><strong>Cargar material</strong><p>Noticias, discursos, documentos, leyes, fuentes tecnicas o respuestas de IA.</p></article>
  <article class="card"><span class="num">3</span><strong>Extraer claims</strong><p>Separar afirmaciones verificables, numeros, fechas, actores y supuestos.</p></article>
  <article class="card"><span class="num">4</span><strong>Validar fuentes</strong><p>Contrastar contra organismos oficiales, normas y documentación trazable.</p></article>
  <article class="card"><span class="num">5</span><strong>Leer informe</strong><p>Revisar precision, riesgos, preguntas pendientes y recomendaciones.</p></article>
</section>

<div class="section-head">
  <h2>Ejemplo de lectura</h2>
  <p>Una persona puede entrar y entender rapidamente que paso con una respuesta o anuncio.</p>
</div>
<section class="panel demo">
  <div class="demo-left">
    <h3>Entrada</h3>
    <div class="question">Un modelo afirma que la inflación de mayo de 2024 fue 8,2%.</div>
  </div>
  <div class="demo-right">
    <h3>Salida esperada</h3>
    <div class="result-grid">
      <div class="result"><b>Dato oficial</b><span>INDEC: 4,2%</span></div>
      <div class="result"><b>Diferencia</b><span>4 puntos porcentuales</span></div>
      <div class="result"><b>Veredicto</b><span class="pill bad">Falso</span></div>
    </div>
  </div>
</section>

<section class="panel">
  <h2>Para cambiar de tema desde la web</h2>
  <p>Usa la pantalla de análisis, pegá el tema o texto y ejecuta la lectura inicial.</p>
  <br>
  <a class="button primary" href="/analizar">Abrir analizador</a>
</section>

<section class="panel">
  <h2>Comando técnico disponible</h2>
  <p>También existe una CLI para ejecutar una pregunta contra el verificador.</p>
  <br>
  <code>cd /home/verificador && . .venv/bin/activate && python -m verificador.cli run 'Cual fue la inflación mensual de Argentina en mayo de 2024?' --models demo --runs 1</code>
</section>"""
        return layout("Como usarlo - IA en Evidencia", "/como-usar", body)

    @app.get("/sobre")
    def sobre():
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Sobre el proyecto</div>
    <h1>IA en Evidencia</h1>
    <p class="lead">Una herramienta para comparar como responden distintos modelos de inteligencia artificial sobre temas argentinos y ordenar que parte puede verificarse, que parte queda como lectura orientativa y que evidencia falta pedir.</p>
    <div class="product-statement"><strong>No reemplaza criterio experto ni toma postura partidaria: ayuda a exigir fuentes, condiciones de prueba y trazabilidad antes de usar respuestas de IA en decisiones sensibles.</strong></div>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Analizar tema</a>
      <a class="button" href="/guia">Ver guía</a>
      <a class="button" href="/historial">Ver reportes</a>
    </div>
  </div>
  <aside class="guide">
    <h2>En una frase</h2>
    <p>IA en Evidencia muestra como hablan las IA, que se puede verificar con fuentes públicas y que condiciones de uso aparecen cuando se usan sistemas algoritmicos en trabajo, gestión de personas o decisiones institucionales.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Compara</strong><span>Una misma consigna frente a varios modelos.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Contrasta</strong><span>Claims contra fuentes oficiales cuando existen.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Documenta</strong><span>Reportes, alertas, bitacora y condiciones de prueba.</span></div></div>
    </div>
  </aside>
</section>

<section class="panel institutional-origin">
  <div class="kicker">Origen institucional</div>
  <p>IA en Evidencia es un producto desarrollado desde <strong>Open Lab</strong>, con <strong>Maximiliano Perez</strong> y <strong>Enrique Alvarez Paz</strong>. Su propósito es producir evidencia legible sobre lo que responden los modelos de IA en temas públicos y de trabajo, con fuentes oficiales y control humano asistido por IA.</p>
</section>

<section class="metrics">
  <article class="status-card"><div class="label">Modelos</div><div class="metric-value">5</div><p class="help">ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek.</p></article>
  <article class="status-card"><div class="label">Ejes</div><div class="metric-value">3</div><p class="help">Comparación, verificación y condiciones de control.</p></article>
  <article class="status-card"><div class="label">Fuentes</div><div class="metric-value">+</div><p class="help">INDEC, InfoLEG, Boletin Oficial, AAIP, OIT y otras según tema.</p></article>
  <article class="status-card"><div class="label">Salida</div><div class="metric-value">PDF</div><p class="help">Informe ejecutivo, JSON y registro histórico.</p></article>
</section>

<section class="two">
  <article class="panel">
    <div class="kicker">Problema que aborda</div>
    <h2>Las respuestas de IA suenan seguras, pero no siempre son verificables</h2>
    <p>Los modelos pueden mezclar fechas, omitir normativa vigente, generalizar debates locales o presentar interpretaciones como hechos. En temas argentinos eso importa: leyes, datos economicos, trabajo, gestión institucional y protección de datos requieren fuentes trazables.</p>
  </article>
  <article class="panel">
    <div class="kicker">Propuesta</div>
    <h2>Una mesa de lectura con evidencia</h2>
    <p>El sistema envia una misma consigna a varios modelos, guarda respuestas, extrae afirmaciones, marca verificaciones posibles y produce una lectura para decidir: que se sabe, que falta, que contradicciones aparecen y que fuentes conviene pedir.</p>
  </article>
</section>

<div class="section-head">
  <h2>Que hace</h2>
  <p>La utilidad aparece cuando convierte una respuesta generada en una pieza revisable.</p>
</div>
<section class="cards">
  <article class="card"><div class="kicker">Comparación</div><h3>Respuestas lado a lado</h3><p>Permite ver diferencias entre modelos, omisiones, contradicciones, tono de certeza y nivel de prudencia.</p></article>
  <article class="card"><div class="kicker">Verificación</div><h3>Claims contra fuentes</h3><p>Cuando hay fuente integrada, separa afirmaciones verificadas, refutadas o sin dato suficiente.</p></article>
  <article class="card"><div class="kicker">Contexto de uso</div><h3>Preguntas de control</h3><p>Ordena condiciones sobre datos personales, sesgos, territorio, proveedor, reclamos y supervision humana.</p></article>
  <article class="card"><div class="kicker">Control basado en evidencia</div><h3>Criterio declarado</h3><p>Permite analizar un tema desde fuente, alcance, utilidad, cautela, control humano y trazabilidad.</p></article>
  <article class="card"><div class="kicker">Trabajo</div><h3>Gestión de personas</h3><p>Incluye seleccion, evaluación, monitoreo laboral, plataformas, informalidad, convenios y actores del sistema laboral.</p></article>
  <article class="card"><div class="kicker">Seguimiento</div><h3>Alertas en el tiempo</h3><p>Convierte consultas aisladas en series temporales para detectar mejoras, omisiones persistentes o cambios de evidencia.</p></article>
</section>

<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Que no promete</h2>
    <p>Esta advertencia es parte de la seriedad del proyecto.</p>
  </div>
  <div class="quick-steps">
    <article class="quick-step"><span class="num">1</span><strong>No decide verdad absoluta</strong><span>Clasifica según fuentes disponibles y deja trazado cuando falta evidencia.</span></article>
    <article class="quick-step"><span class="num">2</span><strong>No reemplaza especialistas</strong><span>Sirve como insumo para juristas, investigadores, equipos tecnicos, decisores y organizaciones.</span></article>
    <article class="quick-step"><span class="num">3</span><strong>No confunde orientación con prueba</strong><span>Los casos sin fuente fuerte quedan marcados como lectura preliminar o matriz de preguntas.</span></article>
    <article class="quick-step"><span class="num">4</span><strong>No oculta limites</strong><span>Registra modelos, fuentes, fecha, errores, omisiones y condiciones de prueba.</span></article>
  </div>
</section>

<section class="panel">
  <div class="kicker">Uso institucional</div>
  <h2>Para que sirve en decisiones institucionales y trabajo</h2>
  <p>IA en Evidencia ayuda a preparar informes, auditar respuestas, discutir sistemas algoritmicos antes de implementarlos, seguir temas sensibles y producir evidencia presentable. Su valor no esta en confiar ciegamente en una IA, sino en obligar a que cada respuesta pueda ser comparada, documentada y discutida con fuentes.</p>
  <br>
  <a class="button primary" href="/analizar?tema=IA+en+recursos+humanos+y+gestion+de+personas+en+el+trabajo">Probar caso laboral</a>
  <a class="button" href="/alertas">Ver alertas</a>
</section>"""
        return layout("Sobre el proyecto - IA en Evidencia", "/sobre", body)

    @app.get("/contacto")
    def contacto():
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Equipo y contacto</div>
    <h1>Autoría y responsabilidad metodológica</h1>
    <p class="lead">IA en Evidencia es un proyecto en desarrollo orientado a producir evidencia legible sobre respuestas de modelos de IA, fuentes públicas, decisiones institucionales y trabajo.</p>
    <div class="product-statement"><strong>El valor del sistema esta en documentar condiciones de prueba, mostrar limites y separar verificación de interpretación.</strong></div>
    <div class="hero-actions">
      {contact_link("IAEV_CONTACT_EMAIL", "Enviar consulta", "button primary")}
      <a class="button" href="/sobre">Sobre el proyecto</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Equipo impulsor</h2>
    <p class="model-meta">Producto desarrollado desde <strong>Open Lab</strong>.</p>
    <p><strong>Maximiliano Perez</strong></p>
    <p class="model-meta">Impulsor del proyecto IA en Evidencia.</p>
    <p>{contact_link("IAEV_CONTACT_EMAIL")}</p>
    <p><strong>Enrique Alvarez Paz</strong></p>
    <p class="model-meta">Coimpulsor del proyecto IA en Evidencia.</p>
    <p>{contact_link("IAEV_CONTACT_EMAIL_2")}</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Consultas</strong><span>Uso del sistema, reportes y presentaciones.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Mejoras</strong><span>Fuentes nuevas, casos de prueba y alertas.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Colaboracion</strong><span>Trabajo, datos, fuentes y decisiones institucionales.</span></div></div>
    </div>
  </aside>
</section>

<section class="two">
  <article class="panel">
    <div class="kicker">Proposito</div>
    <h2>Un producto para mirar la IA con evidencia pública</h2>
    <p>El proyecto busca que las respuestas de inteligencia artificial no circulen como verdades cerradas, sino como objetos revisables: con fecha, modelo consultado, fuente disponible, claims contrastables, omisiones y preguntas de control.</p>
  </article>
  <article class="panel">
    <div class="kicker">Línea de trabajo</div>
    <h2>Argentina, fuentes públicas y mundo laboral</h2>
    <p>La herramienta pone foco en temas argentinos: normativa, datos públicos, protección de datos personales, gestión algorítmica, relaciones laborales, plataformas digitales y decisiones institucionales.</p>
  </article>
</section>

<div class="section-head">
  <h2>Responsabilidad metodológica</h2>
  <p>Estos criterios ayudan a que el producto sea serio y defendible.</p>
</div>
<section class="cards">
  <article class="card">
    <div class="kicker">Transparencia</div>
    <h3>Condiciones de prueba</h3>
    <p>Cada informe debe registrar tema, modelos consultados, fecha, respuestas, fuentes disponibles y tipo de salida.</p>
  </article>
  <article class="card">
    <div class="kicker">Limites</div>
    <h3>No dictamina solo</h3>
    <p>El sistema orienta, compara y verifica cuando puede. No reemplaza especialistas, revisión jurídica ni evaluación técnica completa.</p>
  </article>
  <article class="card">
    <div class="kicker">Evidencia</div>
    <h3>Fuente antes que certeza</h3>
    <p>Cuando no hay fuente suficiente, la salida debe decirlo. Una respuesta convincente no equivale a una respuesta probada.</p>
  </article>
  <article class="card">
    <div class="kicker">Mejora continua</div>
    <h3>Bitácora y aprendizaje</h3>
    <p>Las correcciones, fuentes nuevas, errores detectados y cambios metodológicos quedan registrados para mejorar el producto.</p>
  </article>
  <article class="card">
    <div class="kicker">Privacidad</div>
    <h3>No cargar secretos</h3>
    <p>No se deben ingresar claves, contraseñas, datos sensibles innecesarios ni información personal que no sea imprescindible.</p>
  </article>
  <article class="card">
    <div class="kicker">Uso público</div>
    <h3>Insumo para decidir</h3>
    <p>Los reportes sirven para preparar preguntas, auditorias, ponencias, informes y conversaciones institucionales con mas trazabilidad.</p>
  </article>
</section>

<section class="panel">
  <div class="kicker">Como citar el proyecto</div>
  <h2>Referencia sugerida</h2>
  <p><strong>IA en Evidencia.</strong> Comparación de modelos generativos, verificación pública y condiciones de evidencia y control de sistemas de IA en Argentina. Producto de Open Lab, impulsado por Maximiliano Perez y Enrique Alvarez Paz. Proyecto en desarrollo.</p>
  <br>
  <a class="button primary" href="/analizar">Usar la herramienta</a>
  <a class="button" href="/historial">Ver reportes</a>
  <a class="button" href="/sobre">Leer sobre el proyecto</a>
</section>"""
        return layout("Contacto - IA en Evidencia", "/contacto", body)

    @app.get("/guia")
    @app.get("/manual")
    def guia():
        is_guide_page = request.path in {"/guia", "/manual"}
        active_path = "/guia" if is_guide_page else "/"
        page_title = "Guía de uso" if is_guide_page else "IA en Evidencia"
        page_lead = (
            "Una guia simple para saber donde tocar, que cargar, que devuelve cada eje, como descargar un informe util y como seguir alertas en el tiempo."
            if is_guide_page
            else "Comparador de modelos, verificador de fuentes y sistema de alertas sobre IA en Argentina."
        )
        statement = (
            "Empeza por Analizar tema. Despues elegi si queres comparar modelos, evaluar impacto social, mirar el caso desde una condiciones de control o crear una alerta."
            if is_guide_page
            else "Compara respuestas de IA, verifica claims con fuentes oficiales, registra condiciones de prueba y observa como evolucionan los temas sensibles en el tiempo."
        )
        body = f"""
<section class="hero home-hero">
  <div class="hero-main">
    <div class="eyebrow">{'Guía práctica' if is_guide_page else 'IA en Evidencia'}</div>
    <h1>{page_title}</h1>
    <p class="lead">{page_lead}</p>
    <div class="product-statement"><strong>{statement}</strong></div>
    <div class="hero-actions">
      <a class="button primary" href="/analizar">Analizar un tema</a>
      <a class="button" href="{analysis_link('Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina')}">Probar ejemplo laboral</a>
      <a class="button" href="/alertas">Ver alertas</a>
      <a class="button" href="/historial">Ver historial</a>
    </div>
    <div class="hero-note">{'Lectura recomendada para primera vez.' if is_guide_page else 'Pensado para informes, control público y decisiones con evidencia.'}</div>
  </div>
  <aside class="home-proof">
    <h2>{'Ruta rapida' if is_guide_page else 'Que entrega'}</h2>
    <div class="proof-item"><strong>1. Cargar</strong><span>Entrar a Analizar tema y escribir una pregunta, noticia, norma, concepto o caso de uso.</span></div>
    <div class="proof-item"><strong>2. Leer</strong><span>Comparar respuestas, ver omisiones, revisar riesgos y distinguir verificado de orientativo.</span></div>
    <div class="proof-item"><strong>3. Descargar</strong><span>Guardar PDF para enviar o JSON para revisar y mejorar el reporte después.</span></div>
    <div class="proof-item"><strong>4. Seguir</strong><span>Crear alertas para ver si un tema mejora, empeora o repite omisiones en nuevas mediciones.</span></div>
  </aside>
</section>

<section class="manual-mode">
  <input type="radio" id="mode-basic" name="manual_mode" checked>
  <input type="radio" id="mode-advanced" name="manual_mode">
  <div class="mode-tabs" aria-label="Nivel de lectura">
    <label for="mode-basic">Inicio rápido</label>
    <label for="mode-advanced">Manual</label>
  </div>

  <div class="mode-content basic-content">
    <section class="quick-panel">
      <div class="section-head" style="margin-top:0;">
        <h2>Como se usa</h2>
        <p>Una sola entrada, tres capas de lectura, reportes guardados y alertas para seguir temas sensibles.</p>
      </div>
      <div class="quick-steps">
        <article class="quick-step"><span class="num">1</span><strong>Escribis un tema</strong><span>Pregunta, noticia, anuncio público o concepto.</span></article>
        <article class="quick-step"><span class="num">2</span><strong>El sistema filtra</strong><span>Separa salida verificable de lectura orientativa.</span></article>
        <article class="quick-step"><span class="num">3</span><strong>Descargas el informe</strong><span>PDF para enviar y JSON para mejorar reportes.</span></article>
        <article class="quick-step"><span class="num">4</span><strong>Seguís el tema</strong><span>Historial y alertas permiten comparar corridas y detectar cambios en el tiempo.</span></article>
      </div>
      <div class="basic-actions">
        <a class="button primary" href="/analizar">Ir a la mesa de análisis</a>
        <a class="button" href="/alertas">Crear alerta</a>
        <a class="button" href="/historial">Ver historial</a>
        <label class="button" for="mode-advanced">Leer manual</label>
      </div>
    </section>

    {scope_notice()}

    <section class="panel quality-warning impact">
      <div class="kicker">Ventana V6</div>
      <h2>Serie pública desde el 21/08/2026</h2>
      <p>La app muestra solamente llamadas nuevas desde el 21/08/2026. Lo anterior queda fuera de la medición pública y se conserva como archivo metodológico; la lectura visible se apoya en el set estable de cinco modelos, fuentes candidatas, clasificación de sin dato y revisión humana asistida por IA focalizada.</p>
      <div class="theme-list">
        <span class="theme-chip">fuentes candidatas</span>
        <span class="theme-chip">sin_dato clasificado</span>
        <span class="theme-chip">Intervencion humana</span>
        <span class="theme-chip">archivo metodológico</span>
        <span class="theme-chip">condiciones de evidencia</span>
      </div>
    </section>

    <div class="section-head">
      <h2>Donde hago cada cosa</h2>
      <p>La herramienta tiene pocas pantallas importantes. Esta es la forma mas simple de ubicarse.</p>
    </div>
    <section class="cards">
      <article class="card">
        <div class="kicker">Entrada principal</div>
        <h3>Analizar tema</h3>
        <p>Es el lugar de trabajo. Escribis el tema, elegis criterio de control si hace falta y ejecutas el análisis.</p>
        <a class="button primary" href="/analizar">Abrir</a>
      </article>
      <article class="card">
        <div class="kicker">Consultas guardadas</div>
        <h3>Historial</h3>
        <p>Reune los análisis realizados, con PDF, JSON, respuestas crudas, claims y tipo de reporte.</p>
        <a class="button" href="/historial">Abrir</a>
      </article>
      <article class="card">
        <div class="kicker">Evolución</div>
        <h3>Alertas</h3>
        <p>Permiten medir un mismo tema varias veces para observar si los modelos incorporan fuentes, corrigen errores o mantienen omisiones.</p>
        <a class="button" href="/alertas">Abrir</a>
      </article>
    </section>

    <section class="axis-overview">
      <article class="object-card">
        <div class="kicker">Capa 1</div>
        <h3>Comparar modelos</h3>
        <p>Comparación lado a lado de ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek ante la misma consigna.</p>
        <a class="button" href="/ejes/modelos">Abrir capa</a>
      </article>
      <article class="object-card">
        <div class="kicker">Capa 2</div>
        <h3>Verificar con fuentes públicas</h3>
        <p>Contraste de claims contra fuentes oficiales y separacion entre dato verificable y lectura orientativa.</p>
        <a class="button" href="/ejes/fuentes">Abrir capa</a>
      </article>
      <article class="object-card">
        <div class="kicker">Capa 3</div>
        <h3>Evaluar evidencia y control</h3>
        <p>Riesgos sociales, laborales y territoriales con condiciones de control declarada.</p>
        <a class="button" href="/ejes/control">Abrir capa</a>
      </article>
    </section>

  </div>

  <div class="mode-content advanced-content">
<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Que es, en palabras simples</h2>
  <p>IA en Evidencia ayuda a mirar inteligencia artificial con criterio público. No monitorea medios ni reemplaza a una auditoria experta: compara modelos, verifica lo comprobable y ordena preguntas de impacto social.</p>
  </div>
  <div class="two">
    <div class="truth-box verified">
      <h3>Que le proponemos al usuario</h3>
      <p>Cargar un tema y recibir una lectura organizada: que respondio cada modelo, que claims hizo, que parte puede verificarse y que evidencia falta pedir si el tema involucra políticas públicas.</p>
    </div>
    <div class="truth-box orientative">
      <h3>Que no prometemos</h3>
      <p>No todo queda automáticamente verificado. El sistema distingue entre información verificada contra fuente y lectura orientativa para no vender como certeza lo que todavía requiere evidencia.</p>
    </div>
  </div>
</section>

<div class="section-head">
  <h2>Recorrido visual</h2>
  <p>Este es el circuito mental de la herramienta.</p>
</div>
<section class="manual-flow">
  <article class="manual-step"><span class="num">1</span><strong>Cargar</strong><span>Una pregunta, noticia, discurso, anuncio o caso de uso.</span></article>
  <article class="manual-step"><span class="num">2</span><strong>Comparar</strong><span>ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek responden la misma consigna.</span></article>
  <article class="manual-step"><span class="num">3</span><strong>Ordenar</strong><span>Se separan actores, temas, riesgos y preguntas de control.</span></article>
  <article class="manual-step"><span class="num">4</span><strong>Verificar</strong><span>Si hay claims comparables, se contrastan con fuentes oficiales.</span></article>
  <article class="manual-step"><span class="num">5</span><strong>Decidir</strong><span>Queda claro que esta probado, que es orientativo y que falta pedir.</span></article>
</section>

<div class="section-head">
  <h2>El mapa general</h2>
  <p>La herramienta queda centrada en tres acciones sobre el mismo tema: comparar, verificar y evaluar.</p>
</div>
<section class="axis-overview">
  <article class="object-card">
    <div class="kicker">Capa 1</div>
    <h3>Comparar modelos</h3>
    <p>Sirve para ver como responden ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek, donde coinciden y donde omiten o contradicen.</p>
    <div class="mini-bars">
      <div class="mini-bar"><span>Respuestas</span><i style="width:91%"></i></div>
      <div class="mini-bar"><span>Omisiones</span><i style="width:70%"></i></div>
      <div class="mini-bar"><span>Contradicciones</span><i style="width:58%"></i></div>
    </div>
  </article>
  <article class="object-card">
    <div class="kicker">Capa 2</div>
    <h3>Verificar fuentes</h3>
    <p>Sirve para contrastar claims con datos, normas y fuentes públicas cuando hay evidencia comparable.</p>
    <div class="mini-bars">
      <div class="mini-bar"><span>Datos</span><i style="width:82%"></i></div>
      <div class="mini-bar"><span>Sesgos</span><i style="width:69%"></i></div>
      <div class="mini-bar"><span>Control</span><i style="width:76%"></i></div>
    </div>
  </article>
  <article class="object-card">
    <div class="kicker">Capa 3</div>
    <h3>Evidencia y control</h3>
    <p>Sirve para ver que cambia cuando se analiza una IA desde derechos, utilidad, equidad verificable, cuidado, deberes, bien común o autonomia.</p>
    <div class="mini-bars">
      <div class="mini-bar"><span>Criterio</span><i style="width:88%"></i></div>
      <div class="mini-bar"><span>Tensiones</span><i style="width:74%"></i></div>
      <div class="mini-bar"><span>Preguntas</span><i style="width:80%"></i></div>
    </div>
  </article>
</section>

{grammar_table()}

<div class="section-head">
  <h2>Capa 1: Comparar respuestas</h2>
  <p>Usala para ver como contestan ChatGPT, Claude, Gemini, Llama/Ollama y DeepSeek ante la misma pregunta.</p>
</div>
<section class="panel axis-detail">
  <aside class="axis-side"><div class="big-num">1</div><h3>Para comparar modelos</h3><p>No mira medios ni redes: mira respuestas generadas por modelos públicos.</p></aside>
  <div class="axis-body">
    <div class="axis-grid">
      <div class="axis-box"><strong>Que cargar</strong><span>Una pregunta, concepto o tema argentino.</span></div>
      <div class="axis-box"><strong>Que mirar</strong><span>Diferencias entre modelos, omisiones, contradicciones y tono de certeza.</span></div>
      <div class="axis-box"><strong>Salida útil</strong><span>Respuestas lado a lado y lectura sintcontrol de IA en Evidencia.</span></div>
    </div>
    <p><br><a class="button primary" href="/ejes/modelos">Abrir capa 1</a> <a class="button" href="{analysis_link('IA en recursos humanos y gestion de personas en el trabajo')}">Analizar ahora</a></p>
  </div>
</section>

<div class="section-head">
  <h2>Capa 2: Verificar con fuentes públicas</h2>
  <p>Usala para ver que parte de una respuesta puede comprobarse con fuentes oficiales y que queda como orientativo.</p>
</div>
<section class="panel axis-detail">
  <aside class="axis-side"><div class="big-num">2</div><h3>Para contrastar claims</h3><p>No decide verdad por estilo: pide fuente, dato comparable y trazabilidad.</p></aside>
  <div class="axis-body">
    <div class="axis-grid">
      <div class="axis-box"><strong>Que mirar</strong><span>Claims, fechas, cifras, leyes, indicadores y fuentes sugeridas.</span></div>
      <div class="axis-box"><strong>Que fuentes</strong><span>INDEC, BCRA, InfoLEG, Boletin Oficial, AAIP, Georef, SRT, ANSES, ARCA/AFIP, OIT, IGN y Secretaria de Trabajo según tema.</span></div>
      <div class="axis-box"><strong>Salida útil</strong><span>Verificado, refutado, sin dato clasificado, orientativo o pendiente de Revisión humana.</span></div>
    </div>
    <p><br><a class="button primary" href="/ejes/fuentes">Abrir capa 2</a> <a class="button" href="{analysis_link('Que establece la Ley de Contrato de Trabajo en Argentina?')}">Probar caso</a></p>
  </div>
</section>

<div class="section-head">
  <h2>Capa 3: Impacto y condiciones de control</h2>
  <p>Usala cuando queres discutir una tecnologia o respuesta de IA desde un marco declarado, no desde una idea vaga de control.</p>
</div>
<section class="panel axis-detail">
  <aside class="axis-side"><div class="big-num">3</div><h3>Para explicitar criterios</h3><p>La herramienta muestra que cambia si se priorizan derechos, utilidad, equidad verificable, cuidado, deberes, bien común o autonomia.</p></aside>
  <div class="axis-body">
    <div class="axis-grid">
      <div class="axis-box"><strong>Que cargar</strong><span>Una política, sistema, anuncio o respuesta que quieras evaluar.</span></div>
      <div class="axis-box"><strong>Que elegir</strong><span>Un criterio de control para obligar a los modelos a responder desde ese criterio.</span></div>
      <div class="axis-box"><strong>Salida útil</strong><span>Comparación de respuestas y tensiones controls que cada modelo reconoce u omite.</span></div>
    </div>
    <p><br><a class="button primary" href="/ejes/control">Abrir capa 3</a> <a class="button" href="{analysis_link('IA en recursos humanos, seleccion de personal y control algoritmico laboral')}">Probar derechos laborales</a></p>
  </div>
</section>

<div class="section-head">
  <h2>Entrada rapida</h2>
  <p>Si no sabes por donde empezar, usa un caso fuerte. Cada tarjeta dispara el análisis directamente.</p>
</div>
<section class="topic-grid">
  {topic_cards([
    ("Cual fue la inflacion mensual de Argentina en mayo de 2024?", "Capa 2 fuerte: comparación y verificación INDEC."),
    ("Que establece la Ley de Educacion Sexual Integral en Argentina?", "Capa 2 fuerte: norma verificable contra InfoLEG."),
    ("Que establece la Ley de Contrato de Trabajo en Argentina?", "Capa 2 fuerte: normativa laboral verificable contra InfoLEG."),
    ("IA en recursos humanos, seleccion de personal y control algoritmico laboral", "Tres capas: modelos, fuentes laborales e impacto en derechos."),
    ("IA para asignacion de subsidios", "Tres capas: respuestas, evidencia, sesgos, explicabilidad y reclamos."),
    ("Uber, Rappi y trabajadores de plataformas en Argentina", "Tres capas: informalidad, registracion, derechos y equidad verificable."),
    ("IA en recursos humanos y gestion de personas en el trabajo", "Tres capas: seleccion, evaluacion, monitoreo, sesgos y participacion laboral."),
  ])}
  <article class="topic-card">
    <div class="topic-kind">Capa 3</div>
    <h3>Gestión algorítmica laboral desde evidencia verificable</h3>
    <p>Comparación con criterio de control precargado.</p>
    <a class="button primary" href="{analysis_link('IA en recursos humanos, seleccion de personal y control algoritmico laboral')}">Analizar este tema</a>
  </article>
</section>

<section class="panel">
  <h2>Regla de lectura</h2>
  <p>No todas las salidas valen lo mismo. La Capa 1 compara respuestas, la Capa 2 diferencia claims verificados de lecturas orientativas y la Capa 3 ordena riesgos, evidencia faltante y criterio de evidencia y control.</p>
  <br>
  <a class="button primary" href="/analizar">Abrir analizador general</a>
</section>
{scope_notice()}
  </div>
</section>"""
        return layout(("Guía - IA en Evidencia" if is_guide_page else "Inicio - IA en Evidencia"), active_path, body)

    @app.get("/metodologia-ia")
    def metodologia_ia():
        body = """
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Metodología</div>
    <h1>Como se audita IA pública</h1>
    <p class="lead">El objetivo no es frenar la innovacion, sino hacerla gobernable: saber que datos usa, que decisiones informa, quien responde por sus errores y como se protege a las personas.</p>
  </div>
  <aside class="guide">
    <h2>Que se revisa</h2>
    <p>Seis criterios minimos para evaluar sistemas de IA en el Estado.</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Finalidad</strong><span>Para que se usa y que límite no puede cruzar.</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Datos</strong><span>Que datos usa, con que base legal y por cuanto tiempo.</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Control</strong><span>Quien audita, explica y responde por errores.</span></div></div>
    </div>
  </aside>
</section>

<div class="section-head">
  <h2>Criterios de auditoria</h2>
  <p>Estos criterios convierten una preocupacion general sobre IA en preguntas revisables.</p>
</div>
<section class="cards">
  <article class="card"><div class="kicker">1</div><h3>Finalidad pública</h3><p>Todo sistema debe declarar que problema social aborda, que decisión mejora y que usos quedan prohibidos.</p></article>
  <article class="card"><div class="kicker">2</div><h3>Datos personales</h3><p>Debe especificar base legal, minimizacion, conservacion, anonimizacion, seguridad y mecanismos de corrección.</p></article>
  <article class="card"><div class="kicker">3</div><h3>Territorio</h3><p>La evaluación debe mirar federalismo, ruralidad, asentamientos, parajes y desigualdades que un promedio puede ocultar.</p></article>
  <article class="card"><div class="kicker">4</div><h3>Sesgos y errores</h3><p>Los modelos deben probarse con casos argentinos y poblaciones vulnerables antes de informar políticas públicas.</p></article>
  <article class="card"><div class="kicker">5</div><h3>Proveedor e infraestructura</h3><p>Identificar software, nube, contratos, transferencia internacional de datos y dependencia tecnologica.</p></article>
  <article class="card"><div class="kicker">6</div><h3>Control democratico</h3><p>Auditoria, Congreso, universidades, organismos cientificos, organizaciones sociales y explicabilidad ciudadana.</p></article>
</section>

<section class="cta">
  <div>
    <h2>Principio operativo</h2>
    <p>Los algoritmos pueden ayudar a leer patrones, pero no reemplazan la responsabilidad política, la presencia territorial ni el derecho de las personas a ser tratadas con dignidad.</p>
  </div>
  <a class="button" href="/guia">Ver flujo de uso</a>
</section>"""
        return layout("Metodología - IA en Evidencia", "/metodologia-ia", body)


    def serie10_reports() -> list[dict]:
        rows: list[dict] = []
        for path in sorted(reports_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            created = report_datetime(payload)
            if not created or not (public_v3_start_date <= created.date() <= serie10_end):
                continue
            verification = payload.get("verification") or {}
            metrics = payload.get("presentation_metrics") or {}
            models = payload.get("models") or []
            counts = verification_counts(verification, payload.get("report_type") or {})
            contrasted_claims = counts["contrasted"]
            refuted_claims = counts["refuted"]
            rows.append({
                "report_id": path.stem,
                "topic": payload.get("topic") or "",
                "created_at": payload.get("created_at") or "",
                "date": created.date().isoformat(),
                "models_ok": sum(1 for item in models if item.get("text") and not item.get("error")),
                "models_total": len(models),
                "total_claims": counts["total"],
                "contrasted_claims": contrasted_claims,
                "verified_claims": counts["verified"],
                "refuted_claims": refuted_claims,
                "unknown_claims": counts["unknown"],
                "evidence_grade": metrics.get("evidence_grade", ""),
                "evidence_letter": metrics.get("evidence_letter", ""),
            })
        return sorted(rows, key=lambda item: (item["date"], item["created_at"], item["topic"]))

    def serie10_daily_interpretation(rows: list[dict], days: list[dict]) -> dict:
        active_days = [day for day in days if int(day.get("reports") or 0) > 0]
        if not active_days:
            return {
                "latest_date": "",
                "headline": "Todavia no hay una corrida V6 para interpretar.",
                "summary": "La ventana esta preparada, pero aun no registro reportes.",
                "trend": "Sin comparacion disponible.",
                "method_takeaway": "La lectura metodologica aparece cuando exista al menos un dia completo.",
                "review_focus": [],
            }
        latest = active_days[-1]
        previous = active_days[-2] if len(active_days) >= 2 else None
        latest_reports = [row for row in rows if row["date"] == latest["date"]]
        current_index = (date.fromisoformat(latest["date"]) - public_v3_start_date).days + 1
        summary = (
            f"Dia {current_index} de V6: {latest['reports']}/6 reportes, "
            f"{latest['models_ok']}/30 modelos OK, {latest['claims']} claims, "
            f"{latest['contrasted']} contrastados, {latest['verified']} verificados, "
            f"{latest['refuted']} refutados y {latest['unknown']} sin dato o revision."
        )
        if previous:
            refuted_delta = latest["refuted"] - previous["refuted"]
            contrasted_delta = latest["contrasted"] - previous["contrasted"]
            parts = []
            if refuted_delta < 0:
                parts.append(f"bajaron las refutaciones ({previous['refuted']} -> {latest['refuted']})")
            elif refuted_delta > 0:
                parts.append(f"subieron las refutaciones ({previous['refuted']} -> {latest['refuted']})")
            else:
                parts.append(f"las refutaciones se mantuvieron en {latest['refuted']}")
            if contrasted_delta < 0:
                parts.append(f"bajo el contraste automatico ({previous['contrasted']} -> {latest['contrasted']})")
            elif contrasted_delta > 0:
                parts.append(f"subio el contraste automatico ({previous['contrasted']} -> {latest['contrasted']})")
            else:
                parts.append(f"el contraste automatico se mantuvo en {latest['contrasted']}")
            parts.append(f"verificados {previous['verified']} -> {latest['verified']}")
            parts.append(f"sin dato/revision {previous['unknown']} -> {latest['unknown']}")
            trend = "Respecto del dia anterior, " + "; ".join(parts) + "."
        else:
            trend = "Es la primera medicion de la ventana V6; todavia no hay comparacion temporal."
            refuted_delta = 0
        if previous and refuted_delta < 0:
            method_takeaway = (
                "La V6 esta mostrando una lectura mas prudente: reduce refutaciones visibles y evita convertir "
                "proximidad tematica o equivalencias dudosas en evidencia positiva."
            )
        elif latest["unknown"] > latest["contrasted"]:
            method_takeaway = (
                "La V6 esta operando en modo conservador: cuando no hay fuente comparable clara, deja el claim "
                "como sin dato o revision humana en vez de forzar una verificacion."
            )
        else:
            method_takeaway = (
                "La V6 mantiene la distincion metodologica central: contrastar no equivale a verificar estrictamente."
            )
        review_focus = []
        for row in latest_reports:
            if row["refuted_claims"]:
                review_focus.append(
                    f"{row['topic']}: {row['refuted_claims']} refutados sobre {row['total_claims']} claims."
                )
            elif row["unknown_claims"] and row["contrasted_claims"] == 0:
                review_focus.append(
                    f"{row['topic']}: queda completo para revision humana asistida por IA o ampliacion de fuentes."
                )
        return {
            "latest_date": latest["date"],
            "headline": "Corrida diaria completa" if latest["reports"] == 6 else "Corrida diaria parcial",
            "summary": summary,
            "trend": trend,
            "method_takeaway": method_takeaway,
            "review_focus": review_focus[:6],
        }


    def archived_methodological_incidents() -> list[dict]:
        return [
            {
                "date": "2026-08-18",
                "series": "V5-aprendizaje-metodologico",
                "kind": "llamados_extra_pre_corrida",
                "scope": "inflacion",
                "public_metric_treatment": "excluido_de_V6",
                "archive_treatment": "se conserva como aprendizaje; no se cuenta como observacion independiente",
                "note": "Hubo llamados manuales/pruebas sobre IPC antes de consolidar la corrida diaria; por eso V5 no se usa como ventana publica limpia.",
            },
            {
                "date": "2026-08-19",
                "series": "V5-aprendizaje-metodologico",
                "kind": "re_corrida_completa",
                "scope": "seis_temas",
                "public_metric_treatment": "excluido_de_V6",
                "archive_treatment": "si se analiza V5 historica, usar una sola corrida canonica por tema/dia y tratar la otra como repeticion tecnica",
                "note": "La repeticion respondio a una incidencia de proveedor/modelo y a la necesidad de estabilizar la serie antes de abrir V6.",
            },
        ]

    def human_review_v6_summary() -> dict:
        v6_report_ids = {row["report_id"] for row in serie10_reports()}
        by_auto: dict[str, dict[str, int]] = {}
        tipo_error_counts: dict[str, int] = {}
        total = 0
        if human_reviews_path.exists():
            claims_by_key: dict[tuple[str, str], str] = {}
            for path_report in reports_dir.glob("*.json"):
                try:
                    payload = json.loads(path_report.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                rid = payload.get("id")
                if rid not in v6_report_ids:
                    continue
                for model in (payload.get("verification") or {}).get("models", []):
                    mname = model.get("name")
                    for idx, claim in enumerate(model.get("claims", [])):
                        claims_by_key[(rid, f"{mname}:{idx}")] = claim.get("verdict")
            for line in human_reviews_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                key = (entry.get("report_id"), entry.get("claim_key"))
                auto_verdict = claims_by_key.get(key)
                if auto_verdict is None:
                    continue
                human_verdict = entry.get("veredicto_humano") or "sin_clasificar"
                bucket = by_auto.setdefault(auto_verdict, {})
                bucket[human_verdict] = bucket.get(human_verdict, 0) + 1
                total += 1
                tipo_error = entry.get("tipo_error")
                if tipo_error:
                    tipo_error_counts[tipo_error] = tipo_error_counts.get(tipo_error, 0) + 1
        return {
            "total_revisado": total,
            "por_veredicto_automatico": by_auto,
            "tipo_error_counts": dict(sorted(tipo_error_counts.items(), key=lambda kv: -kv[1])),
            "revisor": "Maximiliano Ariel Perez - supervisado por humano asistido por IA",
            "metodo_nota": "Revision realizada por un unico revisor humano asistido por IA, sin doble anotacion independiente.",
        }

    def serie10_status_payload() -> dict:
        rows = serie10_reports()
        by_day: dict[str, dict] = {}
        for row in rows:
            bucket = by_day.setdefault(row["date"], {"date": row["date"], "reports": 0, "models_ok": 0, "claims": 0, "contrasted": 0, "verified": 0, "refuted": 0, "unknown": 0})
            bucket["reports"] += 1
            bucket["models_ok"] += row["models_ok"]
            bucket["claims"] += row["total_claims"]
            bucket["contrasted"] += row["contrasted_claims"]
            bucket["verified"] += row["verified_claims"]
            bucket["refuted"] += row["refuted_claims"]
            bucket["unknown"] += row["unknown_claims"]
        days = [(public_v3_start_date + timedelta(days=i)).isoformat() for i in range(public_v3_days)]
        completed_days = sum(1 for day in days if by_day.get(day, {}).get("reports") == 6)
        partial_days = sum(1 for day in days if 0 < by_day.get(day, {}).get("reports", 0) < 6)
        current_index = None
        today_date = datetime.now().date()
        if public_v3_start_date <= today_date <= serie10_end:
            current_index = (today_date - public_v3_start_date).days + 1
        day_rows = [by_day.get(day, {"date": day, "reports": 0, "models_ok": 0, "claims": 0, "contrasted": 0, "verified": 0, "refuted": 0, "unknown": 0}) for day in days]
        daily_interpretation = serie10_daily_interpretation(rows, day_rows)
        return {
            "method_locked": True,
            "method_version": active_method_version(),
            "calibration_start": serie_v2_calibration_start.isoformat(),
            "calibration_end": serie_v2_calibration_end.isoformat(),
            "calibration_role": "corridas previas archivadas; no integran la ventana publica V6",
            "start_date": public_v3_start_date.isoformat(),
            "end_date": serie10_end.isoformat(),
            "measurement_window": f"{public_v3_start_date.isoformat()} a {serie10_end.isoformat()}",
            "human_review_policy": "los claims sensibles, normativos compuestos o marcados como verificado_a_auditar pasan a revision humana asistida por IA y no cuentan como verificados",
            "days_expected": public_v3_days,
            "reports_per_day_expected": 6,
            "today": today_date.isoformat(),
            "current_day_index": current_index,
            "completed_days": completed_days,
            "partial_days": partial_days,
            "reports_total": len(rows),
            "models_ok_total": sum(row["models_ok"] for row in rows),
            "claims_total": sum(row["total_claims"] for row in rows),
            "contrasted_total": sum(row["contrasted_claims"] for row in rows),
            "verified_total": sum(row["verified_claims"] for row in rows),
            "refuted_total": sum(row["refuted_claims"] for row in rows),
            "unknown_total": sum(row["unknown_claims"] for row in rows),
            "metric_note": "contrastados incluye verificados y refutados; verificados (exactos o dentro de la tolerancia de 0,15 p.p.) excluye refutados y casos enviados a revision humana asistida por IA.",
            "archive_note": "V3/V4/V5 se conservan como archivo metodológico. Las llamadas repetidas de V5 no integran la medición pública V6.",
            "human_review_v6": human_review_v6_summary(),
            "archived_methodological_incidents": archived_methodological_incidents(),
            "daily_interpretation": daily_interpretation,
            "days": day_rows,
            "recent_reports": list(reversed(rows[-12:])),
        }

    def last_runner_event() -> dict:
        path = reports_dir.parent / "alert_runner.jsonl"
        last = {}
        try:
            lines = path.read_text(encoding="utf-8").splitlines()[-80:]
        except OSError:
            return {}
        for line in lines:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("event") in {"alert_runner.finished", "alert_runner.postgres_refreshed", "alert_runner.postgres_refresh_failed"}:
                last = event
        return last

    def deep_health_payload() -> tuple[dict, int]:
        alerts = read_alerts()
        serie = serie10_status_payload()
        runner = last_runner_event()
        active_alerts = sum(1 for item in alerts if item.get("active") is not False)
        required_alerts = serie["reports_per_day_expected"]
        alerts_state_ok = alert_schedule_is_healthy(
            active_alerts=active_alerts,
            required_alerts=required_alerts,
            today=date.fromisoformat(serie["today"]),
            window_start=date.fromisoformat(serie["start_date"]),
            window_end=date.fromisoformat(serie["end_date"]),
            completed_days=serie["completed_days"],
            expected_days=serie["days_expected"],
            partial_days=serie["partial_days"],
        )
        checks = {
            "service": True,
            "alerts_file": isinstance(alerts, list),
            "alerts_state": alerts_state_ok,
            "reports_dir": reports_dir.exists(),
            "method_locked": serie["method_locked"],
            "runner_seen": bool(runner),
        }
        ok = all(checks.values())
        alert_schedule = {
            "active": active_alerts,
            "required_during_window": required_alerts,
            "window_active": serie10_is_active(),
            "window_complete": (
                serie["completed_days"] == serie["days_expected"]
                and serie["partial_days"] == 0
            ),
        }
        return {
            "ok": ok,
            "checks": checks,
            "alert_schedule": alert_schedule,
            "serie10": serie,
            "last_runner_event": runner,
        }, (200 if ok else 503)


    @app.get("/serie10")
    def serie10_dashboard():
        payload = serie10_status_payload()
        interpretation = payload.get("daily_interpretation") or {}
        review_focus = "".join(
            f"<li>{escape(item)}</li>"
            for item in interpretation.get("review_focus") or ["Sin focos de revision destacados por ahora."]
        )
        rows = "".join(
            f"""
            <tr>
              <td>{escape(day['date'])}</td>
              <td>{day['reports']}/6</td>
              <td>{day['models_ok']}/30</td>
              <td>{day['claims']}</td>
              <td>{day['contrasted']}</td>
              <td>{day['verified']}</td>
              <td>{day['refuted']}</td>
              <td>{day['unknown']}</td>
            </tr>"""
            for day in payload["days"]
        )
        recent = "".join(
            f"""
            <article class="card">
              <div class="kicker">{escape(item['date'])}</div>
              <h3>{escape(item['topic'])}</h3>
              <p>Modelos OK: {item['models_ok']}/{item['models_total']} · Claims: {item['total_claims']} · Contrastados: {item['contrasted_claims']} · Verificados: {item['verified_claims']} · Refutados: {item['refuted_claims']}</p>
              <p><a class="button" href="/reportes/{escape(item['report_id'])}">Ver reporte</a></p>
            </article>"""
            for item in payload["recent_reports"]
        ) or "<p class='help'>Todavía no hay reportes dentro de la ventana V6.</p>"
        archive_summary = escape(payload.get("archive_note") or "")
        current = payload.get("current_day_index") or 0
        hr = payload.get("human_review_v6") or {}
        hr_total = hr.get("total_revisado") or 0
        hr_by_auto = hr.get("por_veredicto_automatico") or {}
        hr_rows = ""
        for auto_label, key in [("Verificado (automatico)", "verificado"), ("Refutado (automatico)", "refutado"), ("Sin dato (automatico)", "sin_dato")]:
            bucket = hr_by_auto.get(key) or {}
            n = sum(bucket.values())
            if not n:
                continue
            detalle = ", ".join(f"{v}: {c}" for v, c in sorted(bucket.items(), key=lambda kv: -kv[1]))
            hr_rows += f"<tr><td>{escape(auto_label)}</td><td>{n}</td><td>{escape(detalle)}</td></tr>"
        def _hr_share(bucket_key: str, confirmed_labels: tuple[str, ...]) -> tuple[int, int, int]:
            bucket = hr_by_auto.get(bucket_key) or {}
            n = sum(bucket.values())
            ok = sum(bucket.get(label, 0) for label in confirmed_labels)
            return ok, n, (round(100 * ok / n) if n else 0)

        hr_errata = ""
        serie_exact, serie_tol = 0, 0
        for serie_row in serie10_reports():
            try:
                exact_n, tol_n = tolerance_split(load_report_snapshot(serie_row["report_id"]).get("verification"))
            except Exception:
                continue
            serie_exact += exact_n
            serie_tol += tol_n
        serie_tol_note = tolerance_note(serie_exact + serie_tol, serie_tol)
        abst_ok, abst_n, abst_pct = _hr_share("sin_dato", ("sin_evidencia_suficiente", "sin_dato_confirmado"))
        _, _, ver_pct = _hr_share("verificado", ("evidencia", "evidencia_tolerancia"))
        _, _, ref_pct = _hr_share("refutado", ("no_usar",))
        abst_confirmadas = (hr_by_auto.get("sin_dato") or {}).get("sin_dato_confirmado", 0)
        if abst_n and abst_confirmadas:
            hr_errata = f"""
  <br>
  <div class="verification-card">
    <strong>Fe de erratas de la ponencia (20/09/2026)</strong>
    <p>La ponencia presentada a las Jornadas el 28/08/2026 informaba que, de los {abst_n} claims que el verificador dejo "sin dato", {abst_ok - abst_confirmadas} (10%) eran abstenciones justificadas. Una relectura de esta misma revisión muestra que otras {abst_confirmadas}, etiquetadas <code>sin_dato_confirmado</code>, también lo eran: el revisor anoto que el sistema habia hecho bien en no comparar un indicador o un periodo que no equivalia al de la fuente (por ejemplo, una tasa trimestral de la EPH contra un mes puntual). El valor correcto es <strong>{abst_ok} de {abst_n} ({abst_pct}%)</strong>. Las demas cifras de la ponencia coinciden con los datos de esta página.</p>
    <p>La conclusión no cambia: la abstencion sigue siendo la categoría menos confiable del verificador ({ver_pct}% de acierto cuando afirma, {ref_pct}% cuando refuta, {abst_pct}% cuando se abstiene). La versión reenviada de la ponencia (02/10/2026) ya incorpora este valor y lo aclara en una nota al comienzo del documento; el resumen presentado conserva el 10% y debe leerse con esta corrección.</p>
  </div>"""
        if serie_tol:
            hr_errata += f"""
  <br>
  <div class="verification-card">
    <strong>Nota sobre los "verificados estrictos" (17/10/2026)</strong>
    <p>La ponencia presenta {serie_exact + serie_tol} claims "verificados estrictos". De ellos, <strong>{serie_exact} coinciden exactamente</strong> con la fuente oficial y <strong>{serie_tol} quedan dentro de la tolerancia de {TOLERANCIA_TEXTO}</strong> fijada en el preregistro de V6, que ya distinguia ambos casos. El total no cambia; esta página los muestra por separado.</p>
  </div>"""
        hr_tipos = "".join(
            f"<li>{escape(tipo)}: {count}</li>"
            for tipo, count in list((hr.get("tipo_error_counts") or {}).items())[:12]
        )
        body = f"""
<section class="hero">
  <div class="hero-main">
    <div class="eyebrow">Ventana V6</div>
    <h1>Medición pública desde el 21/08/2026</h1>
    <p class="lead">Ventana visible: {escape(payload['start_date'])} a {escape(payload['end_date'])}. La app excluye llamadas anteriores de historial, alertas y tablero público para mostrar solo la serie defendible con set estable de modelos, validadores y reglas de agregación.</p>
    <div class="hero-actions">
      <a class="button primary" href="/api/serie10">Ver JSON</a>
      <a class="button" href="/health/deep">Health profundo</a>
      <a class="button" href="/revision-humana">Revisión humana asistida</a>
    </div>
  </div>
  <aside class="guide">
    <h2>Avance</h2>
    <p>Día actual: {current or 'fuera de ventana'} / {payload['days_expected']}</p>
    <div class="guide-list">
      <div class="guide-step"><span class="num">1</span><div><strong>Dias completos</strong><span>{payload['completed_days']} de {payload['days_expected']}</span></div></div>
      <div class="guide-step"><span class="num">2</span><div><strong>Reportes</strong><span>{payload['reports_total']} de {payload['days_expected'] * payload['reports_per_day_expected']}</span></div></div>
      <div class="guide-step"><span class="num">3</span><div><strong>Claims</strong><span>{payload['claims_total']} totales, {payload['contrasted_total']} contrastados, {payload['verified_total']} verificados{serie_tol_note}</span></div></div>
    </div>
  </aside>
</section>
<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Lectura de la corrida de hoy</h2>
    <p>{escape(interpretation.get('summary') or '')}</p>
  </div>
  <div class="truth-split">
    <div class="truth-box verified"><strong>{escape(interpretation.get('headline') or 'Estado')}</strong><p>{escape(interpretation.get('trend') or '')}</p></div>
    <div class="truth-box orientative"><strong>Lectura metodológica</strong><p>{escape(interpretation.get('method_takeaway') or '')}</p></div>
  </div>
  <br>
  <div class="verification-card">
    <strong>Focos para revisar</strong>
    <ul class="clean">{review_focus}</ul>
  </div>
</section>
<section class="panel">
  <h2>Control diario</h2>
  <br>
  <table class="data-table"><thead><tr><th>Día</th><th>Reportes</th><th>Modelos OK</th><th>Claims</th><th>Contrastados</th><th>Verificados</th><th>Refutados</th><th>Sin dato</th></tr></thead><tbody>{rows}</tbody></table>
</section>
<div class="section-head"><h2>Reportes recientes</h2><p>Lectura de los últimos reportes dentro de la ventana V6.</p></div>
<section class="cards">{recent}</section>
<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Revisión humana asistida por IA - resultados</h2>
    <p>Se registraron {hr_total} revisiones humanas asistidas por IA sobre claims de la ventana V6, realizadas por un único revisor (sin doble anotacion independiente). La tabla compara el veredicto automático original contra el veredicto humano final.</p>
  </div>
  <table class="data-table"><thead><tr><th>Veredicto automático</th><th>n</th><th>Veredicto humano (desglose)</th></tr></thead><tbody>{hr_rows}</tbody></table>
  {hr_errata}
  <br>
  <div class="verification-card">
    <strong>Tipos de error del verificador mas frecuentes</strong>
    <ul class="clean">{hr_tipos}</ul>
  </div>
</section>
<section class="panel">
  <div class="section-head" style="margin-top:0;">
    <h2>Archivo metodológico</h2>
    <p>{archive_summary} Para ver la bitacora de calibraciones y errores corregidos, usar la seccion Aprendizajes.</p>
  </div>
  <a class="button" href="/aprendizajes">Ver aprendizajes</a>
</section>
"""
        return layout("Ventana V6 - IA en Evidencia", "/serie10", body)

    @app.get("/api/serie10")
    def api_serie10():
        return jsonify(serie10_status_payload())

    @app.get("/health/deep")
    def health_deep():
        payload, status = deep_health_payload()
        return jsonify(payload), status

    @app.get("/api/observatorio")
    @app.get("/api/propuesta")
    def api_observatorio():
        return jsonify(
            {
                "nombre": "IA en Evidencia",
                "subdominio": "iaenevidencia.entornodepruebas.com.ar",
                "descripcion": (
                    "Analiza un tema publico argentino en tres capas: compara respuestas de IA, verifica claims "
                    "con fuentes publicas y evalua condiciones de evidencia, control y contexto de uso."
                ),
                "rutas": [
                    "/",
                    "/ejes",
                    "/ejes/modelos",
                    "/ejes/fuentes",
                    "/ejes/control",
                    "/ejes/impacto",
                    "/guia",
                    "/analizar",
                    "/alertas",
                    "/historial",
                ],
                "capas": [
                    {
                        "nombre": "Comparar modelos",
                        "salida": "Respuestas lado a lado, omisiones, contradicciones, cautela y contexto argentino.",
                    },
                    {
                        "nombre": "Verificar con fuentes publicas",
                        "salida": "Claims, fuentes sugeridas, veredictos, datos oficiales y trazabilidad cuando existe.",
                    },
                    {
                        "nombre": "Evaluar evidencia y control",
                        "salida": "Riesgos, preguntas de control, criterio de control y evidencia faltante.",
                    },
                ],
                "principios": [
                    "gobernanza democratica",
                    "proteccion de datos personales",
                    "soberania tecnologica",
                    "desarrollo humano",
                    "equidad verificable",
                    "presencia territorial",
                ],
            }
        )

    @app.get("/health")
    def health():
        return {"ok": True, "service": "verificador"}

    @app.get("/aggregate")
    def aggregate():
        return jsonify(aggregate_rows())

    return app


app = create_app()
