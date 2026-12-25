#!/usr/bin/env python3
"""Erzeugt das modulunabhängige HTML-Fortschritts-Dashboard unter 00_tools/dashboard/index.html."""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import html
from pathlib import Path
from typing import Any

from config_loader import ROOT
from stats import collect_stats, export_git_history_cache

OUT_HTML = ROOT / "00_tools" / "dashboard" / "index.html"


def render_chart_svg(klausuren: list[dict[str, Any]], hurdle_pct: int | None = None) -> str:
    pts = [(k.get("Nr") or f"K{i+1}", k.get("pct")) for i, k in enumerate(klausuren) if k.get("pct") is not None]
    if not pts:
        return '<div class="empty">Noch keine geschriebene Klausur eingetragen.</div>'

    w, h, pad_l, pad_r, pad_t, pad_b = 520, 190, 38, 18, 16, 28
    iw, ih = w - pad_l - pad_r, h - pad_t - pad_b

    def y_of(v: float) -> float:
        return pad_t + ih * (1.0 - max(0.0, min(100.0, v)) / 100.0)

    def x_of(i: int) -> float:
        return pad_l + (iw / 2 if len(pts) == 1 else iw * i / (len(pts) - 1))

    lines = [f'<svg viewBox="0 0 {w} {h}" class="chart">']
    for g in (0, 25, 50, 75, 100):
        gy = y_of(g)
        cls = "grid goal" if g == 50 else "grid"
        lines.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" class="{cls}"/>')
        lines.append(f'<text x="{pad_l - 6}" y="{gy + 4:.1f}" class="axis">{g}%</text>')

    if hurdle_pct:
        hy = y_of(hurdle_pct)
        lines.append(f'<line x1="{pad_l}" y1="{hy:.1f}" x2="{w - pad_r}" y2="{hy:.1f}" class="hurdle"/>')

    poly = " ".join(f"{x_of(i):.1f},{y_of(v):.1f}" for i, (_, v) in enumerate(pts))
    lines.append(f'<polyline points="{poly}" class="line"/>')
    for i, (lbl, v) in enumerate(pts):
        cx, cy = x_of(i), y_of(v)
        lines.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" class="dot"/>')
        lines.append(f'<text x="{cx:.1f}" y="{cy - 8:.1f}" class="val">{v:.0f}%</text>')
        lines.append(f'<text x="{cx:.1f}" y="{h - 8}" class="xlab">{html.escape(lbl)}</text>')
    lines.append("</svg>")
    return "".join(lines)


def build_html(data: dict[str, Any]) -> str:
    cards_kpi: list[str] = []
    charts_sec: list[str] = []
    fehler_sec: list[str] = []
    themen_sec: list[str] = []
    frei_sec: list[str] = []

    for code in data["module_order"]:
        m = data["modules"][code]
        s = m["summary"]
        avg_str = f"{s['avg_all']:.1f} %" if s["avg_all"] is not None else "–"
        hurdle = next((p.get("hurdle_pct") for p in m["part_avgs"] if p.get("hurdle_pct")), None)

        split_html = ""
        if m["part_avgs"] and s["klausuren_count"] > 0:
            chips = [
                f"{html.escape(p['label'])}: {p['avg']:.1f} %" if p["avg"] is not None else f"{html.escape(p['label'])}: –"
                for p in m["part_avgs"]
            ]
            split_html = f'<div class="sub">{" · ".join(chips)}</div>'

        cards_kpi.append(
            f"""
            <div class="card">
              <div class="k-head">{html.escape(code)} · {html.escape(m['name'])}</div>
              <div class="k-big">{avg_str}</div>
              <div class="sub">Klausur am <b>{html.escape(m['exam_display'])}</b> ({m['days_left']} Tage) · {s['klausuren_count']} geschrieben</div>
              <div class="sub">Themen: {s['themen_sitzt']}/{s['themen_total']} sitzen · {s['themen_aufbau']} im Aufbau · {s['themen_offen']} offen</div>
              <div class="sub">Offene Fehler (&lt; 3/3): <b>{s['fehler_open_count']}</b></div>
              {split_html}
            </div>"""
        )

        charts_sec.append(
            f"""
            <div class="card">
              <h2>{html.escape(code)} · Klausurverlauf</h2>
              {render_chart_svg(m['klausuren'], hurdle)}
            </div>"""
        )

        f_rows_html = "".join(
            f"<tr><td><code>{html.escape(f.get('ID',''))}</code></td>"
            f"<td>{html.escape(f.get('Thema',''))}</td>"
            f"<td>{html.escape(f.get('Konkreter Fehler / Falle') or f.get('Falle → richtig ist') or '')}</td>"
            f"<td><b>{html.escape(f.get('Stand',''))}</b></td></tr>"
            for f in m["fehler_open"]
        ) or '<tr><td colspan="4" class="empty">Keine offenen Fehlerlog-Einträge.</td></tr>'

        fehler_sec.append(
            f"""
            <div class="card">
              <h2>{html.escape(code)} · Offene Fehler ({s['fehler_open_count']})</h2>
              <table>
                <thead><tr><th>ID</th><th>Thema</th><th>Falle / Fokus</th><th>Stand</th></tr></thead>
                <tbody>{f_rows_html}</tbody>
              </table>
            </div>"""
        )

        def w_zelle(r: dict) -> str:
            werte = [r.get(k, "") for k in ("W1", "W2", "W3") if r.get(k, "-") not in ("", "-")]
            text = " · ".join(werte) or "-"
            f = r.get("faellig")
            return text + (f" → {f['stufe']} ab {f['von']}" if f else "")

        l_rows_html = "".join(
            f"<tr><td><code>{html.escape(r.get('ID',''))}</code></td>"
            f"<td>{html.escape(r.get('Teilthema',''))}</td>"
            f"<td>{html.escape(r.get('Stufe 3',''))}</td>"
            f"<td>{html.escape(w_zelle(r))}</td>"
            f"<td><span class='badge {'st-sitzt' if r['frei'] else 'st-offen'}'>{'ja' if r['frei'] else 'nein'}</span></td></tr>"
            for r in m["lernblock_log"]
        ) or '<tr><td colspan="5" class="empty">Noch kein Lernblock eingetragen.</td></tr>'

        frei_sec.append(
            f"""
            <div class="card">
              <h2>{html.escape(code)} · Frei für Klausuren ({sum(r['frei'] for r in m['lernblock_log'])}/{len(m['lernblock_log'])})</h2>
              <table>
                <thead><tr><th>ID</th><th>Teilthema</th><th>Stufe 3</th><th>W1 · W2 · W3 → fällig</th><th>Frei</th></tr></thead>
                <tbody>{l_rows_html}</tbody>
              </table>
            </div>"""
        )

        t_rows_html = "".join(
            f"<tr><td><code>{html.escape(t.get('ID',''))}</code></td>"
            f"<td>{html.escape(t.get('Thema',''))}</td>"
            f"<td><span class='badge st-{html.escape((t.get('Status','') or '').lower().replace(' ','-'))}'>{html.escape(t.get('Status',''))}</span></td>"
            f"<td>{html.escape(t.get('Zuletzt geübt',''))}</td></tr>"
            for t in m["themen"]
        ) or '<tr><td colspan="4" class="empty">Noch keine Themen eingetragen.</td></tr>'

        themen_sec.append(
            f"""
            <div class="card">
              <h2>{html.escape(code)} · Themen-Status ({s['themen_total']})</h2>
              <table>
                <thead><tr><th>ID</th><th>Thema</th><th>Status</th><th>Zuletzt geübt</th></tr></thead>
                <tbody>{t_rows_html}</tbody>
              </table>
            </div>"""
        )

    git_rows = "".join(
        f"<tr><td><code>{html.escape(c['hash'])}</code></td><td>{html.escape(c['date'])}</td><td>{html.escape(c['subject'])}</td></tr>"
        for c in data["git_history"][:15]
    ) or '<tr><td colspan="3" class="empty">Noch keine Git-Commits.</td></tr>'

    nxt = data["next_module"]
    wc = data["week_cap"]
    week_html = ""
    if wc:
        week_html = f"<br/>{html.escape(wc['iso_week'])}: {wc['count']}/{wc['limit']} Klausuren" + (
            " — <b>Wochenlimit erreicht, diese Woche keine weitere Klausur</b>" if wc["reached"] else ""
        )
    return f"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>FernUni-Trainer · {html.escape(data['semester'])}</title>
  <style>
    :root {{ --bg:#0f172a; --card:#1e293b; --ink:#f1f5f9; --muted:#94a3b8; --acc:#38bdf8; --goal:#22c55e; --warn:#f59e0b; --border:#334155; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; padding:24px; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--ink); }}
    .wrap {{ max-width:1200px; margin:0 auto; }}
    header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:baseline; gap:12px; margin-bottom:20px; }}
    h1 {{ margin:0; font-size:1.55rem; }}
    h2 {{ margin:0 0 12px; font-size:1.05rem; color:var(--acc); }}
    .sub {{ color:var(--muted); font-size:0.86rem; margin-top:4px; }}
    .next-banner {{ background:#172554; border:1px solid #1d4ed8; padding:12px 16px; border-radius:10px; margin-bottom:20px; font-size:0.95rem; }}
    .grid-2 {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(340px,1fr)); gap:16px; margin-bottom:18px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px; }}
    .k-head {{ font-weight:600; color:var(--acc); font-size:0.95rem; }}
    .k-big {{ font-size:2rem; font-weight:700; margin:6px 0; }}
    table {{ width:100%; border-collapse:collapse; font-size:0.85rem; }}
    th, td {{ text-align:left; padding:7px 8px; border-bottom:1px solid var(--border); vertical-align:top; }}
    th {{ color:var(--muted); font-weight:600; }}
    .badge {{ padding:2px 8px; border-radius:999px; font-size:0.76rem; background:#334155; }}
    .st-sitzt {{ background:#14532d; color:#86efac; }}
    .st-im-aufbau {{ background:#1e3a8a; color:#93c5fd; }}
    .st-offen {{ background:#334155; color:#cbd5e1; }}
    .empty {{ color:var(--muted); font-style:italic; padding:8px 0; }}
    .chart {{ width:100%; height:auto; }}
    .chart .grid {{ stroke:#334155; stroke-width:1; }}
    .chart .grid.goal {{ stroke:var(--goal); stroke-dasharray:4 4; }}
    .chart .hurdle {{ stroke:var(--warn); stroke-dasharray:3 3; stroke-width:1.2; }}
    .chart .line {{ fill:none; stroke:var(--acc); stroke-width:2.5; }}
    .chart .dot {{ fill:var(--acc); }}
    .chart .axis, .chart .xlab {{ fill:var(--muted); font-size:10px; text-anchor:middle; }}
    .chart .axis {{ text-anchor:end; }}
    .chart .val {{ fill:var(--ink); font-size:10px; font-weight:600; text-anchor:middle; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>FernUni-Trainer · {html.escape(data['semester'])}</h1>
      <div class="sub">Stand: {html.escape(data['generated_at'])} · erklären → üben → prüfen</div>
    </header>
    <div class="next-banner">
      Nächstes Modul laut 1:1-Takt: <b>{html.escape(nxt['code'])}</b> — {html.escape(nxt['reason'])}{week_html}
    </div>
    <section class="grid-2">{''.join(cards_kpi)}</section>
    <section class="grid-2">{''.join(charts_sec)}</section>
    <section class="grid-2">{''.join(frei_sec)}</section>
    <section class="grid-2">{''.join(fehler_sec)}</section>
    <section class="grid-2">{''.join(themen_sec)}</section>
    <section class="card">
      <h2>Git-Verlauf (letzte Aktivitäten)</h2>
      <table>
        <thead><tr><th>Commit</th><th>Datum</th><th>Änderung</th></tr></thead>
        <tbody>{git_rows}</tbody>
      </table>
    </section>
  </div>
</body>
</html>
"""


def main() -> None:
    if (ROOT / ".git").exists():
        export_git_history_cache()
    data = collect_stats()
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(build_html(data), encoding="utf-8")
    print(f"OK: {OUT_HTML}")


if __name__ == "__main__":
    main()
