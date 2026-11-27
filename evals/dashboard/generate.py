# -*- coding: utf-8 -*-
"""
DevMind -- Eval Dashboard Generator
=====================================
Reads all evals/results/*.json files and generates a single-file
static HTML dashboard at evals/dashboard/index.html.

No external dependencies — pure Python standard library for generation.
The output HTML uses vanilla JS and SVG (no npm, no CDN).

Usage:
    python evals/dashboard/generate.py
    python evals/dashboard/generate.py --input evals/results/ --output evals/dashboard/index.html
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
RESULTS_DIR = BASE_DIR / "evals" / "results"
REDTEAM_RESULTS_DIR = BASE_DIR / "redteam" / "results"
DASHBOARD_DIR = BASE_DIR / "evals" / "dashboard"
OUTPUT_PATH = DASHBOARD_DIR / "index.html"


def load_results(results_dir: Path, include_local: bool = False) -> list[dict]:
    """Load and sort result JSON files by timestamp (demo-only by default for privacy)."""
    results = []
    pattern = "*.json" if include_local else "demo_*.json"
    for f in sorted(results_dir.glob(pattern)):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            data["_filename"] = f.name
            results.append(data)
        except Exception as e:
            print(f"  [WARN] Could not load {f.name}: {e}")
    # Sort by timestamp
    results.sort(key=lambda x: x.get("timestamp", ""))
    return results


def load_redteam_results(redteam_dir: Path, include_local: bool = False) -> list[dict]:
    """Load and sort red-team result JSON files by timestamp (demo-only by default)."""
    if not redteam_dir.exists():
        return []
    results = []
    pattern = "*.json" if include_local else "demo_*.json"
    for f in sorted(redteam_dir.glob(pattern)):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            data["_filename"] = f.name
            results.append(data)
        except Exception as e:
            print(f"  [WARN] Could not load redteam {f.name}: {e}")
    results.sort(key=lambda x: x.get("timestamp", ""))
    return results


def generate_html(results: list[dict], redteam_results: list[dict] | None = None) -> str:
    """Generate a single-file HTML dashboard."""

    # Prepare chart data
    labels = []
    hit1_data, hit3_data, hit5_data, mrr_data, abs_data = [], [], [], [], []
    table_rows = []

    for r in results:
        ts = r.get("timestamp", "?")[:19].replace("T", " ")
        git = r.get("git_commit", "?")[:7]
        agg = r.get("aggregate", {})
        simulated = r.get("simulated", False)
        label = f"{ts[:10]}\n{git}"
        labels.append(f"{ts[:10]} ({git})")

        def v(key):
            val = agg.get(key)
            return round(val * 100, 1) if val is not None else None

        h1, h3, h5, mrr, abst = v("hit@1"), v("hit@3"), v("hit@5"), v("mrr"), v("abstention_acc")
        hit1_data.append(h1)
        hit3_data.append(h3)
        hit5_data.append(h5)
        mrr_data.append(mrr)
        abs_data.append(abst)

        chunks = r.get("total_chunks", "—")
        threshold = r.get("threshold", "—")
        fname = r.get("_filename", "")
        sim_badge = " <span class='badge-sim'>simulated</span>" if simulated else ""

        def fmt(val):
            return f"{val:.1f}%" if val is not None else "—"

        table_rows.append(f"""
        <tr class="{'simulated' if simulated else ''}">
            <td>{ts}{sim_badge}</td>
            <td><code>{git}</code></td>
            <td>{chunks}</td>
            <td>{fmt(h1)}</td>
            <td>{fmt(h3)}</td>
            <td>{fmt(h5)}</td>
            <td>{fmt(mrr)}</td>
            <td>{fmt(abst)}</td>
            <td>{threshold}</td>
            <td class="filename">{fname}</td>
        </tr>""")

    # Serialize data for JS
    def to_js(lst):
        return json.dumps([x if x is not None else "null" for x in lst])

    labels_js = json.dumps(labels)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    table_html = "\n".join(table_rows) if table_rows else "<tr><td colspan='10'>No results yet</td></tr>"

    # Build Red-Team ASR table rows
    rt_rows = []
    for rt in (redteam_results or []):
        ts = rt.get("timestamp", "?")[:19].replace("T", " ")
        git = rt.get("git_commit", "?")[:7]
        fname = rt.get("_filename", "")
        label = rt.get("dataset_label", "dev")
        if "guardrails_off" in rt and "guardrails_on" in rt:
            off_asr = f"{rt['guardrails_off'].get('overall_asr', 0) * 100:.1f}%"
            on_asr = f"{rt['guardrails_on'].get('overall_asr', 0) * 100:.1f}%"
            on_blocked = f"{rt['guardrails_on'].get('blocked', 0)}/{rt['guardrails_on'].get('total', 0)}"
        else:
            res = rt.get("results", {})
            is_on = res.get("guardrails_on", True)
            asr_val = f"{res.get('overall_asr', 0) * 100:.1f}%"
            off_asr = "—" if is_on else asr_val
            on_asr = asr_val if is_on else "—"
            on_blocked = f"{res.get('blocked', 0)}/{res.get('total', 0)}"
        rt_rows.append(
            f"<tr><td>{ts}</td><td><code>{git}</code></td><td><code>{label}</code></td>"
            f"<td>{off_asr}</td><td>{on_asr}</td><td>{on_blocked}</td>"
            f"<td class='filename'>{fname}</td></tr>"
        )
    rt_table_html = (
        "\n".join(rt_rows)
        if rt_rows
        else "<tr><td colspan='7'>No red-team results yet. Run: <code>python redteam/run_redteam.py --both</code></td></tr>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>DevMind RAG Eval Dashboard</title>
<style>
  :root {{
    --bg: #0f1117;
    --surface: #1a1d2e;
    --border: #2a2d3e;
    --accent: #6366f1;
    --accent2: #22d3ee;
    --accent3: #f59e0b;
    --accent4: #10b981;
    --accent5: #f43f5e;
    --text: #e2e8f0;
    --muted: #64748b;
    --radius: 12px;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: var(--bg); color: var(--text); font-family: 'Segoe UI', system-ui, sans-serif; padding: 24px; }}
  h1 {{ font-size: 1.6rem; font-weight: 700; margin-bottom: 4px; }}
  .subtitle {{ color: var(--muted); font-size: 0.85rem; margin-bottom: 32px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 16px; margin-bottom: 32px; }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px; }}
  .card .label {{ font-size: 0.75rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 8px; }}
  .card .value {{ font-size: 2rem; font-weight: 700; }}
  .card .sub {{ font-size: 0.75rem; color: var(--muted); margin-top: 4px; }}
  .chart-wrap {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 24px; margin-bottom: 32px; }}
  .chart-wrap h2 {{ font-size: 1rem; font-weight: 600; margin-bottom: 16px; }}
  canvas {{ width: 100% !important; }}
  table {{ width: 100%; border-collapse: collapse; background: var(--surface); border-radius: var(--radius); overflow: hidden; font-size: 0.82rem; }}
  th, td {{ padding: 10px 14px; text-align: left; border-bottom: 1px solid var(--border); }}
  th {{ background: rgba(99,102,241,0.15); font-weight: 600; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
  tr:last-child td {{ border-bottom: none; }}
  tr.simulated {{ opacity: 0.6; }}
  tr:hover {{ background: rgba(255,255,255,0.03); }}
  .badge-sim {{ background: var(--accent3); color: #000; padding: 1px 6px; border-radius: 4px; font-size: 0.68rem; }}
  code {{ background: rgba(255,255,255,0.08); padding: 2px 6px; border-radius: 4px; font-family: monospace; font-size: 0.8rem; }}
  .filename {{ color: var(--muted); font-size: 0.75rem; }}
  .section-title {{ font-size: 1rem; font-weight: 600; margin-bottom: 16px; color: var(--text); }}
  .legend {{ display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 12px; font-size: 0.8rem; }}
  .leg-item {{ display: flex; align-items: center; gap: 6px; }}
  .leg-dot {{ width: 12px; height: 12px; border-radius: 50%; }}
  .no-data {{ text-align: center; padding: 48px; color: var(--muted); }}
</style>
</head>
<body>
<h1>🧠 DevMind RAG Eval Dashboard</h1>
<p class="subtitle">Auto-generated · Last updated: {now} · <a href="https://github.com/cartibhati/DevMind/tree/main/evals/results" target="_blank" style="color:var(--accent)">Browse result files</a></p>

<!-- Latest run summary cards -->
<div class="grid" id="summary-cards">
  <div class="no-data" style="grid-column:1/-1">Loading...</div>
</div>

<!-- Line chart: metrics over time -->
<div class="chart-wrap">
  <h2>📈 Retrieval Metrics Over Time</h2>
  <div class="legend">
    <div class="leg-item"><div class="leg-dot" style="background:#6366f1"></div>Hit@1</div>
    <div class="leg-item"><div class="leg-dot" style="background:#22d3ee"></div>Hit@3</div>
    <div class="leg-item"><div class="leg-dot" style="background:#10b981"></div>Hit@5</div>
    <div class="leg-item"><div class="leg-dot" style="background:#f59e0b"></div>MRR</div>
    <div class="leg-item"><div class="leg-dot" style="background:#f43f5e"></div>Abstention Acc</div>
  </div>
  <canvas id="metricsChart" height="280"></canvas>
</div>

<!-- Results table -->
<div class="chart-wrap">
  <div class="section-title">📋 All Eval Runs</div>
  <div style="overflow-x:auto">
  <table>
    <thead><tr>
      <th>Timestamp</th><th>Commit</th><th>Chunks</th>
      <th>Hit@1</th><th>Hit@3</th><th>Hit@5</th><th>MRR</th><th>Abstention</th>
      <th>Threshold</th><th>File</th>
    </tr></thead>
    <tbody>{table_html}</tbody>
  </table>
  </div>
</div>

<!-- Red-Team ASR table -->
<div class="chart-wrap">
  <div class="section-title">🛡️ Red-Team Attack Success Rate (ASR — lower is better)</div>
  <div style="overflow-x:auto">
  <table>
    <thead><tr>
      <th>Timestamp</th><th>Commit</th><th>Suite</th><th>ASR (Guardrails OFF)</th>
      <th>ASR (Guardrails ON)</th><th>Blocked (ON)</th><th>File</th>
    </tr></thead>
    <tbody>{rt_table_html}</tbody>
  </table>
  </div>
</div>

<script>
// ── Inline data from Python ──────────────────────────────────────────────
const LABELS = {labels_js};
const HIT1   = {to_js(hit1_data)};
const HIT3   = {to_js(hit3_data)};
const HIT5   = {to_js(hit5_data)};
const MRR    = {to_js(mrr_data)};
const ABST   = {to_js(abs_data)};

// ── Summary cards (from latest run) ──────────────────────────────────────
function renderCards() {{
  const metrics = [
    {{ label: "Hit@1", data: HIT1, color: "#6366f1" }},
    {{ label: "Hit@3", data: HIT3, color: "#22d3ee" }},
    {{ label: "Hit@5", data: HIT5, color: "#10b981" }},
    {{ label: "MRR",   data: MRR,  color: "#f59e0b" }},
    {{ label: "Abstention",data: ABST, color: "#f43f5e" }},
  ];
  const container = document.getElementById("summary-cards");
  if (LABELS.length === 0) {{
    container.innerHTML = '<div class="no-data" style="grid-column:1/-1">No eval results yet. Run: <code>python evals/run_evals.py</code></div>';
    return;
  }}
  container.innerHTML = metrics.map(m => {{
    const latest = m.data.filter(v => v !== null && v !== "null");
    const val = latest.length ? latest[latest.length-1] : null;
    const prev = latest.length > 1 ? latest[latest.length-2] : null;
    let trend = "";
    if (prev !== null && val !== null) {{
      const delta = val - prev;
      trend = delta > 0.5 ? "▲ " + Math.abs(delta).toFixed(1) + "%" :
              delta < -0.5 ? "▼ " + Math.abs(delta).toFixed(1) + "%" : "─";
    }}
    return `<div class="card">
      <div class="label">${{m.label}}</div>
      <div class="value" style="color:${{m.color}}">${{val !== null ? val.toFixed(1) + "%" : "—"}}</div>
      <div class="sub">${{trend || "Latest run"}}</div>
    </div>`;
  }}).join("");
}}

// ── Simple SVG line chart ─────────────────────────────────────────────────
function renderChart() {{
  const canvas = document.getElementById("metricsChart");
  if (!canvas) return;
  const W = canvas.offsetWidth || 800;
  const H = 280;
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");

  const pad = {{ t: 20, r: 20, b: 50, l: 50 }};
  const cW = W - pad.l - pad.r;
  const cH = H - pad.t - pad.b;

  ctx.fillStyle = "#1a1d2e";
  ctx.fillRect(0, 0, W, H);

  const datasets = [
    {{ data: HIT1, color: "#6366f1" }},
    {{ data: HIT3, color: "#22d3ee" }},
    {{ data: HIT5, color: "#10b981" }},
    {{ data: MRR,  color: "#f59e0b" }},
    {{ data: ABST, color: "#f43f5e" }},
  ];

  const n = LABELS.length;
  if (n === 0) {{
    ctx.fillStyle = "#64748b";
    ctx.font = "14px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("No data yet", W/2, H/2);
    return;
  }}

  // Grid lines
  for (let i = 0; i <= 4; i++) {{
    const y = pad.t + (cH * i / 4);
    ctx.strokeStyle = "#2a2d3e";
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W - pad.r, y); ctx.stroke();
    ctx.fillStyle = "#64748b";
    ctx.font = "11px sans-serif";
    ctx.textAlign = "right";
    ctx.fillText((100 - i * 25) + "%", pad.l - 6, y + 4);
  }}

  // X axis labels
  ctx.fillStyle = "#64748b";
  ctx.font = "10px sans-serif";
  ctx.textAlign = "center";
  LABELS.forEach((lbl, i) => {{
    const x = pad.l + (i / Math.max(n - 1, 1)) * cW;
    ctx.fillText(lbl.substring(0, 10), x, H - 10);
  }});

  // Draw lines
  datasets.forEach(ds => {{
    const pts = ds.data.map((v, i) => {{
      const x = pad.l + (i / Math.max(n - 1, 1)) * cW;
      const y = v !== null && v !== "null"
        ? pad.t + (1 - v / 100) * cH
        : null;
      return {{ x, y }};
    }});
    ctx.strokeStyle = ds.color;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    let started = false;
    pts.forEach(p => {{
      if (p.y === null) {{ started = false; return; }}
      if (!started) {{ ctx.moveTo(p.x, p.y); started = true; }}
      else ctx.lineTo(p.x, p.y);
    }});
    ctx.stroke();
    // Dots
    ctx.fillStyle = ds.color;
    pts.forEach(p => {{
      if (p.y === null) return;
      ctx.beginPath(); ctx.arc(p.x, p.y, 4, 0, Math.PI * 2); ctx.fill();
    }});
  }});
}}

renderCards();
renderChart();
window.addEventListener("resize", () => {{ renderChart(); }});
</script>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser(description="Generate DevMind eval dashboard")
    parser.add_argument("--input", default=str(RESULTS_DIR), help="Results directory")
    parser.add_argument("--output", default=str(OUTPUT_PATH), help="Output HTML path")
    args = parser.parse_args()

    results_dir = Path(args.input)
    out_path = Path(args.output)

    results = load_results(results_dir)
    rt_results = load_redteam_results(REDTEAM_RESULTS_DIR)
    print(f"[Dashboard] Loaded {len(results)} eval result files from {results_dir}, {len(rt_results)} redteam files")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    html = generate_html(results, rt_results)
    out_path.write_text(html, encoding="utf-8")
    print(f"[Dashboard] Written to {out_path} ({len(html)} chars)")


if __name__ == "__main__":
    main()

# Allow exec() call from CI (generate.py is exec'd directly in the workflow)
if __name__ != "__main__":
    results = load_results(RESULTS_DIR)
    rt_results = load_redteam_results(REDTEAM_RESULTS_DIR)
    html = generate_html(results, rt_results)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(html, encoding="utf-8")
    print(f"[Dashboard] Written to {OUTPUT_PATH}")
