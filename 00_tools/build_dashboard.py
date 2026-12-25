#!/usr/bin/env python3
"""
build_dashboard.py – Baut das Fortschritts-Dashboard (00_tools/dashboard/index.html) aus den
Live-Daten von stats.py. Module, Klausurteile, Farben und Termine kommen aus semester_config.json.

`werkzeuge.dashboard` in semester_config.json: "gross" (alles) oder "einfach" (Kernzahlen und Tabellen).

Aufruf:
    .venv/bin/python 00_tools/build_dashboard.py
    .venv/bin/python 00_tools/build_dashboard.py --serve        # nur auf diesem Rechner, Port 8771
    .venv/bin/python 00_tools/build_dashboard.py --serve 8888   # eigener Port
    .venv/bin/python 00_tools/build_dashboard.py --serve --host 0.0.0.0   # im ganzen Heimnetz sichtbar
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
from datetime import date
import html
import http.server
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from stats import collect_stats, export_git_history_cache  # noqa: E402
from anforderungen import collect_anforderungen  # noqa: E402

OUT_DIR = TOOLS_DIR / "dashboard"
OUT_HTML = OUT_DIR / "index.html"
DRIVE_CONFIG_PATH = TOOLS_DIR / "drive_config.json"
EXTRAS_CSS_PATH = TOOLS_DIR / "dashboard_extras.css"
EXTRAS_JS_PATH = TOOLS_DIR / "dashboard_extras.js"


def teil_farben(teile: list[dict], modules: dict) -> list[dict]:
    """Erster Klausurteil eines Moduls in der Modulfarbe, weitere aus dem Zusatzvorrat."""
    vorrat, out, gesehen = ["var(--cyan)", "var(--purple)", "var(--amber)", "var(--green)"], [], set()
    for t in teile:
        if t["modul"] not in gesehen:
            farbe = f"var(--mod-{modules[t['modul']]['index'] % MOD_FARBEN})"
            gesehen.add(t["modul"])
        else:
            farbe = vorrat.pop(0) if vorrat else "var(--muted)"
        kurz = t.get("teil") or modules[t["modul"]]["short"]
        out.append(dict(t, farbe=farbe, kurz=kurz))
    return out


def load_extras(modules: dict) -> tuple[str, str, dict | None]:
    """Zusatzdiagramme + Seite „Anforderungen“: CSS, JS und Daten (fehlertolerant)."""
    try:
        css = EXTRAS_CSS_PATH.read_text(encoding="utf-8")
        js = EXTRAS_JS_PATH.read_text(encoding="utf-8").replace("</", "<\\/")
        anf = collect_anforderungen()
        anf["teile"] = teil_farben(anf["teile"], modules)
        return css, js, anf
    except (OSError, ValueError, KeyError) as exc:
        print(f"Hinweis: Zusatzdiagramme deaktiviert ({exc})", file=sys.stderr)
        return "", "", None

# Farben: je Modul eine Hauptfarbe (CSS-Variablen --mod-0 …), weitere Klausurteile aus dem Zusatzvorrat
MOD_FARBEN = 6


def mod_cls(mod: dict) -> str:
    return f"mi{mod['index'] % MOD_FARBEN}"


def zahl_de(x: float, nk: int = 1) -> str:
    return f"{x:.{nk}f}".removesuffix(".0").replace(".", ",")


def liste_de(namen: list[str], wort: str = "und") -> str:
    return namen[0] if len(namen) == 1 else f"{', '.join(namen[:-1])} {wort} {namen[-1]}" if namen else ""


def phasen_bloecke(ph: dict) -> int:
    return ph["neu"] + ph["wiederholung"] + ph["klausuren"] + ph["nacharbeit"]


def aktive_phase(data: dict) -> dict | None:
    phasen = data["roadmap"]["phases"]
    return next((p for p in phasen if p["active"]), phasen[0] if phasen else None)


def load_drive_links() -> dict[str, object]:
    """Liest Drive-Ordner-URLs aus drive_config.json (falls vorhanden)."""
    if not DRIVE_CONFIG_PATH.exists():
        return {}
    try:
        raw = json.loads(DRIVE_CONFIG_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def fmt_pct_de(val: float | None) -> str:
    if val is None:
        return "–"
    return f"{val:.1f}".replace(".", ",") + " %"


def fmt_date_short(iso: str) -> str:
    parts = (iso or "").split("-")
    if len(parts) == 3:
        return f"{parts[2]}.{parts[1]}."
    return iso


def render_chart_svg(mod: dict) -> str:
    """Erzeugt ein eigenständiges Inline-SVG-Verlaufsdiagramm für ein Modul (Gesamt und Klausurteile)."""
    code, klausuren, teile = mod["code"], mod["klausuren"], mod["teile"]
    huerden = {t["hurdle_pct"] for t in teile if t["hurdle_pct"]} - {50}
    w, h = 560, 215
    pad_l, pad_r, pad_t, pad_b = 44, 20, 20, 36
    pw = w - pad_l - pad_r
    ph = h - pad_t - pad_b
    grad_id = f"areaGrad_{mod['index']}"

    def y_of(pct: float) -> float:
        pct_c = max(0.0, min(100.0, pct))
        return pad_t + ph * (1.0 - pct_c / 100.0)

    parts = [
        f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Klausurverlauf Modul {html.escape(code)}">',
        "<defs>",
        f'<linearGradient id="{grad_id}" x1="0" y1="0" x2="0" y2="1">',
        '<stop offset="0%" stop-color="var(--accent)" stop-opacity="0.24"/>',
        '<stop offset="100%" stop-color="var(--accent)" stop-opacity="0.01"/>',
        "</linearGradient>",
        "</defs>",
    ]

    # Gitterlinien alle 25 %, Bestehensgrenze 50 %, Hürden der Klausurteile
    linien = [(0, "grid"), (25, "grid"), (50, "h50"), (75, "grid"), (100, "grid")] + [(h_, "h40") for h_ in sorted(huerden)]
    for val, cls in linien:
        label = f"{val:.0f}%"
        yy = y_of(val)
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{w - pad_r}" y2="{yy:.1f}" class="svg-{cls}"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{yy + 3.5:.1f}" class="svg-axis" text-anchor="end">{label}</text>')

    n = len(klausuren)
    if n == 0:
        parts.append(
            f'<text x="{w/2:.1f}" y="{h/2:.1f}" class="svg-empty" text-anchor="middle">'
            "Noch keine Klausuren eingetragen</text>"
        )
        parts.append("</svg>")
        return "".join(parts)

    def x_of(idx: int) -> float:
        if n == 1:
            return pad_l + pw / 2
        return pad_l + (pw * idx / (n - 1))

    def draw_series(
        points: list[tuple[int, float | None, str]],
        color_cls: str,
        dashed: bool = False,
        area_grad: str | None = None,
    ) -> None:
        valid = [(x_of(i), y_of(v), v, tip) for i, v, tip in points if v is not None]
        if not valid:
            return
        if area_grad and len(valid) >= 2:
            y0 = y_of(0.0)
            area_pts = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in valid)
            area_pts += f" {valid[-1][0]:.1f},{y0:.1f} {valid[0][0]:.1f},{y0:.1f}"
            parts.append(f'<polygon points="{area_pts}" fill="url(#{area_grad})"/>')
        if len(valid) >= 2:
            pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in valid)
            dash_attr = ' stroke-dasharray="5 4"' if dashed else ""
            parts.append(f'<polyline points="{pts_str}" fill="none" class="svg-line {color_cls}"{dash_attr}/>')
        for x, y, v, tip in valid:
            lbl = f"{v:.1f}".replace(".", ",") + "%"
            parts.append(
                f'<g class="svg-pt"><title>{html.escape(tip)}</title>'
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.8" class="svg-dot {color_cls}"/>'
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="transparent"/></g>'
            )
            if not dashed:  # Teil A/B stehen im Hinweisfeld, sonst überlappen die Zahlen
                parts.append(f'<text x="{x:.1f}" y="{y - 10:.1f}" class="svg-val {color_cls}" text-anchor="middle">{lbl}</text>')

    for ti, teil in enumerate(teile):
        draw_series(
            [
                (
                    i,
                    k["parts_pct"].get(teil["kurz"]),
                    f"{k.get('Nr', '')} ({k.get('Datum', '')}) · {teil['label']}: {k.get(teil['column'], '–')} ({fmt_pct_de(k['parts_pct'].get(teil['kurz']))})",
                )
                for i, k in enumerate(klausuren)
            ],
            f"s-p{ti % 4}",
            dashed=True,
        )
    draw_series(
        [
            (
                i,
                k.get("pct_num"),
                f"{k.get('Nr', '')} ({k.get('Datum', '')}) · Gesamt: {k.get('Gesamt') or k.get('Punkte') or '–'} ({k.get('Prozent', '–')}) · {k.get('Fokus', '')}",
            )
            for i, k in enumerate(klausuren)
        ],
        "s-main",
        dashed=False,
        area_grad=grad_id,
    )

    for i, k in enumerate(klausuren):
        xx = x_of(i)
        nr = html.escape(str(k.get("Nr", f"K{i}")))
        dt = html.escape(fmt_date_short(str(k.get("Datum", ""))))
        parts.append(
            f'<text x="{xx:.1f}" y="{h - 15}" class="svg-axis" text-anchor="middle">{nr}</text>'
        )
        parts.append(
            f'<text x="{xx:.1f}" y="{h - 3}" class="svg-sub" text-anchor="middle">{dt}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)


def render_roadmap_svg(roadmap: dict, today_iso: str) -> str:
    """Erzeugt den kalendertreuen Phasen- & Meilenstein-Zeitstrahl als Inline-SVG."""
    W, H = 1120, 200
    pad_l, pad_r = 44, 44
    pw = W - pad_l - pad_r

    milestones = roadmap.get("milestones") or []
    phases = roadmap.get("phases") or []
    today_d = date.fromisoformat(today_iso)
    start_d = date.fromisoformat(roadmap.get("start_iso") or today_iso)
    pruefungen = [m["iso"] for m in milestones if m["kind"] == "exam"]
    end_d = max([date.fromisoformat(i) for i in pruefungen or [p["end_iso"] for p in phases]] + [start_d])
    total_days = max(1, (end_d - start_d).days)

    def x_of(iso: str) -> float:
        d = date.fromisoformat(iso)
        clamped = max(0, min(total_days, (d - start_d).days))
        return pad_l + (pw * clamped / total_days)

    parts = [
        f'<svg viewBox="0 0 {W} {H}" class="chart-svg roadmap-svg" role="img" aria-label="Prüfungs-Roadmap bis {end_d:%d.%m.%Y}">',
    ]

    phase_colors = ["var(--purple)", "var(--amber)", "var(--green)"]
    for idx, ph in enumerate(phases):
        if ph["start_iso"] > end_d.isoformat():
            continue
        x1 = x_of(ph["start_iso"])
        x2 = x_of(ph["end_iso"])
        bw = max(8.0, x2 - x1 - 3.0)
        col = phase_colors[idx % len(phase_colors)]
        op = "0.24" if ph.get("active") else "0.10"
        sw = "1.6" if ph.get("active") else "1.0"
        tip = f"{ph['name']} ({fmt_date_short(ph['start_iso'])} – {fmt_date_short(ph['end_iso'])})\n{ph['goal']}"
        parts.append(f'<g class="svg-pt"><title>{html.escape(tip)}</title>')
        parts.append(
            f'<rect x="{x1:.1f}" y="18" width="{bw:.1f}" height="24" rx="6" '
            f'fill="{col}" fill-opacity="{op}" stroke="{col}" stroke-width="{sw}"/>'
        )
        cx = x1 + bw / 2
        label = ph["short"] if ph["short"].startswith("Phase") else f"Phase {idx + 1}: {ph['short']}"
        if len(label) * 6.4 > bw:
            label = f"P{idx + 1}" if bw > 24 else ""
        parts.append(
            f'<text x="{cx:.1f}" y="34" font-size="11" font-weight="700" fill="{col}" text-anchor="middle">'
            f"{html.escape(label)}</text>"
        )
        parts.append("</g>")

    y_line = 88
    x_start = x_of(start_d.isoformat())
    x_end = x_of(end_d.isoformat())
    x_today = x_of(today_d.isoformat())

    parts.append(
        f'<line x1="{x_start:.1f}" y1="{y_line}" x2="{x_end:.1f}" y2="{y_line}" '
        f'stroke="var(--border)" stroke-width="6" stroke-linecap="round"/>'
    )
    if x_today > x_start:
        parts.append(
            f'<line x1="{x_start:.1f}" y1="{y_line}" x2="{x_today:.1f}" y2="{y_line}" '
            f'stroke="var(--accent)" stroke-width="6" stroke-linecap="round"/>'
        )

    # Heute-Markierung
    parts.append(
        f'<line x1="{x_today:.1f}" y1="46" x2="{x_today:.1f}" y2="{y_line + 14}" '
        f'stroke="var(--cyan)" stroke-width="1.8" stroke-dasharray="4 3"/>'
    )
    parts.append(
        f'<circle cx="{x_today:.1f}" cy="{y_line}" r="5.5" fill="var(--cyan)" stroke="var(--card)" stroke-width="2"/>'
    )
    today_bx = max(pad_l, min(W - pad_r - 96, x_today - 48))
    parts.append(
        f'<rect x="{today_bx:.1f}" y="53" width="96" height="19" rx="9.5" '
        f'fill="var(--cyan)" fill-opacity="0.18" stroke="var(--cyan)" stroke-width="1.1"/>'
    )
    parts.append(
        f'<text x="{today_bx + 48:.1f}" y="66" font-size="10.5" font-weight="700" fill="var(--cyan)" text-anchor="middle">'
        f"HEUTE {html.escape(fmt_date_short(today_iso))}</text>"
    )

    kind_col = {"deadline": "var(--amber)", "phase": "var(--purple)", "exam": "var(--red)"}
    # Beschriftungen auf bis zu 3 Zeilen verteilen; was nicht passt, steht im Hinweisfeld des Punkts
    zeilen_y = [122, 151, 180]
    wichtig = sorted(milestones, key=lambda m: (m["kind"] != "exam", m["iso"]))
    platz: dict[int, tuple[int, float, str]] = {}
    belegt: list[tuple[int, float, float]] = []
    for ms in wichtig:
        mx = x_of(ms["iso"])
        anchor = "end" if mx > W - 130 else ("start" if mx < 95 else "middle")
        text = f"{ms['display']} · {ms['title'].split(' (')[0]}"
        breite = len(text) * 6.1
        links = mx - breite / 2 if anchor == "middle" else (mx - breite if anchor == "end" else mx)
        for zeile in range(len(zeilen_y)):
            if all(z != zeile or links > r2 + 8 or links + breite < l2 - 8 for z, l2, r2 in belegt):
                belegt.append((zeile, links, links + breite))
                platz[id(ms)] = (zeile, mx, anchor)
                break

    for ms in milestones:
        mx = x_of(ms["iso"])
        col = kind_col.get(ms.get("kind", "phase"), "var(--accent)")
        d_txt = f"in {ms['days_left']} T." if ms["days_left"] >= 0 else f"vor {-ms['days_left']} T."
        tip = f"{ms['display']} · {ms['title']} ({d_txt})\n{ms['detail']}"
        parts.append(f'<g class="svg-pt"><title>{html.escape(tip)}</title>')
        if id(ms) in platz:
            zeile, _, anchor = platz[id(ms)]
            row_y = zeilen_y[zeile]
            tx = mx if anchor == "middle" else (min(W - 14, mx + 6) if anchor == "end" else max(14, mx - 6))
            parts.append(f'<line x1="{mx:.1f}" y1="{y_line + 6}" x2="{mx:.1f}" y2="{row_y - 11}" stroke="{col}" stroke-width="1.2" opacity="0.45"/>')
            parts.append(
                f'<text x="{tx:.1f}" y="{row_y}" font-size="11" font-weight="700" fill="{col}" text-anchor="{anchor}" class="rm-text">'
                f"{html.escape(ms['display'])} · {html.escape(ms['title'].split(' (')[0])}</text>"
            )
            parts.append(
                f'<text x="{tx:.1f}" y="{row_y + 12}" font-size="9.5" fill="var(--muted)" text-anchor="{anchor}" class="rm-text">'
                f"{html.escape(d_txt)}</text>"
            )
        parts.append(f'<circle cx="{mx:.1f}" cy="{y_line}" r="6" fill="{col}" stroke="var(--card)" stroke-width="2"/>')
        parts.append("</g>")

    parts.append("</svg>")
    return "".join(parts)


def render_cycle_svg(data: dict) -> str:
    """Erzeugt das Flussdiagramm für das 4-Schritte-Lernsystem (Erst erklären -> Üben -> Wiederholung -> Klausur)."""
    W, H = 1120, 192
    phasen = data["roadmap"]["phases"]
    takt = " · ".join(f"bis {fmt_date_short(p['end_iso'])}: {p['klausuren']}/Wo" for p in phasen[:2]) or "Klausuren laut Wochenplan"
    regeln = data["regeln"]
    unlock = next((h["unlock_iso"] for h in data["roadmap"]["holdouts"] if h["unlock_iso"]), "")
    glossar = [m["code"] for m in data["modules"].values() if m["has_glossar"]]
    boxes = [
        (16, 14, 244, 100, "var(--cyan)", "1 · Neues Thema (60 Min.)",
         ["Genau 1 Teilthema von null", "Stufe 0 → 1 → 2 → STOPP → 3", "Stufe 3 ≥ 60 % → 5–8 Karten"]),
        (292, 14, 244, 100, "var(--green)", "2 · Wiederholung (2–3 Tage)",
         ["Kurzer Test ohne Unterlagen", "≥ 60 % → Frei = ja (Freigabe)", "zählt NICHT fürs Wochenlimit"]),
        (568, 14, 266, 100, "var(--purple)", "3 · Klausur (nur freie Themen)",
         [takt, "≥ 80 % → Fehlerlog +1 (0/3→3/3)", "< 60 % → Frei wieder auf nein"]),
        (866, 14, 238, 100, "var(--accent)", "4 · Nacharbeit (1-Thema)",
         ["Genau 1 Baustelle bis Stufe 3", "45–60 Min. · 1 PDF + Feynman", f"höchstens {regeln['max_bloecke_pro_tag']} Blöcke am Tag"]),
    ]

    parts = [
        f'<svg viewBox="0 0 {W} {H}" class="chart-svg cycle-svg" role="img" aria-label="Lernablauf in 4 Schritten">',
        "<defs>",
        '<marker id="cycArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="var(--muted)"/>',
        "</marker>",
        "</defs>",
    ]

    for x, y, bw, bh, col, title, lines in boxes:
        parts.append(
            f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="10" '
            f'fill="{col}" fill-opacity="0.09" stroke="{col}" stroke-width="1.5"/>'
        )
        parts.append(
            f'<text x="{x + 12}" y="{y + 24}" font-size="12.5" font-weight="700" fill="{col}">'
            f"{html.escape(title)}</text>"
        )
        parts.append(f'<line x1="{x + 12}" y1="{y + 33}" x2="{x + bw - 12}" y2="{y + 33}" stroke="{col}" stroke-opacity="0.35" stroke-width="1"/>')
        for idx, line in enumerate(lines):
            parts.append(
                f'<text x="{x + 12}" y="{y + 52 + idx * 18}" font-size="11" fill="var(--text)">'
                f"• {html.escape(line)}</text>"
            )

    # Pfeile zwischen den 4 Boxen
    for x1, x2 in [(260, 290), (536, 566), (834, 864)]:
        parts.append(
            f'<line x1="{x1}" y1="64" x2="{x2}" y2="64" stroke="var(--muted)" '
            f'stroke-width="2" marker-end="url(#cycArrow)"/>'
        )

    # Reparierte Baustelle geht zurück in die Wiederholung
    parts.append(
        '<path d="M 985 114 L 985 127 L 414 127 L 414 116" fill="none" stroke="var(--cyan)" '
        'stroke-width="1.5" stroke-dasharray="5 4" marker-end="url(#cycArrow)"/>'
    )
    parts.append(
        '<rect x="560" y="117" width="280" height="18" rx="4" fill="var(--card)"/>'
    )
    parts.append(
        '<text x="700" y="130" font-size="10.5" font-weight="600" fill="var(--cyan)" text-anchor="middle">'
        'Baustelle bis Stufe 3 geübt → Wiederholung</text>'
    )

    # Begleitschiene unten
    rails = [
        (16, 144, 530, 40, "var(--amber)", "Täglich (10–15 Min.):",
         "Fällige Karteikarten auf 0" + (f" · Fachbegriffe ({liste_de(glossar)}) in eigenen Worten erklären" if glossar else "")),
        (568, 144, 536, 40, "var(--red)", f"Generalproben-Tresor{f' (bis {fmt_date_short(unlock)})' if unlock else ''}:",
         "Gesperrte Altklausuren liegen in ~/fernuni_tresor und kommen erst als echte Vollzeit-Generalprobe zurück"),
    ]
    for x, y, rw, rh, col, head, sub in rails:
        parts.append(
            f'<rect x="{x}" y="{y}" width="{rw}" height="{rh}" rx="8" '
            f'fill="var(--card-2)" stroke="{col}" stroke-opacity="0.45" stroke-width="1.1"/>'
        )
        parts.append(
            f'<text x="{x + 12}" y="{y + 17}" font-size="11" font-weight="700" fill="{col}">'
            f"{html.escape(head)}</text>"
        )
        parts.append(
            f'<text x="{x + 12}" y="{y + 32}" font-size="10.5" fill="var(--muted)">'
            f"{html.escape(sub)}</text>"
        )

    parts.append("</svg>")
    return "".join(parts)


def render_prognose(data: dict) -> str:
    """Prognose je Modul: Punkte, Abstand zu ziel_pct, Teilhürden, Top-3-Punktgewinn."""
    out = []
    for code, mod in data["modules"].items():
        pg = mod.get("prognose")
        if not pg:
            continue
        ziel = (f"Ziel {pg['ziel_pct']:.0f} % · Abstand {pg['abstand_pct']:+.1f} Prozentpunkte".replace(".", ",")
                if pg["ziel_pct"] is not None else "Ziel offen")
        chip = "ok" if pg["abstand_pct"] is not None and pg["abstand_pct"] >= 0 else "bad"
        teile = "".join(
            f'<div class="str-text">Teil {html.escape(k)}: {zahl_de(v["punkte"])} / {v["max"]:.0f} P. = {v["pct"]:.0f} %'
            + (f' <span class="chip bad">unter {v["huerde"]:.0f}-%-Hürde</span>' if v["huerde"] and v["pct"] < v["huerde"] else "") + "</div>"
            for k, v in pg["teile"].items())
        top = "".join(
            f'<li><span class="str-nr">{i}</span><div><div class="str-thema">{html.escape(t["name"][:60])} <code>{html.escape(t["id"])}</code></div>'
            f'<div class="str-text">+{zahl_de(t["gewinn"])} P. möglich · Beherrschung {t["beherrschung_pct"]:.0f} %'
            f'{" (ungeprüft)" if t["ungeprueft"] else ""}</div></div></li>'
            for i, t in enumerate(pg["top_gewinn"], 1))
        out.append(
            f'<div data-mod="{html.escape(code)}"><div class="sub-head">{html.escape(code)}</div>'
            f'<div class="str-thema">{zahl_de(pg["punkte"])} / {pg["max"]} P. = {zahl_de(pg["pct"])} % · Note {html.escape(pg["note"] or "–")}</div>'
            f'<div class="str-text"><span class="chip {chip}">{html.escape(ziel)}</span></div>{teile}'
            f'<div class="str-text">Größter möglicher Punktgewinn:</div><ol class="str-liste">{top}</ol></div>' if pg["themen"] else
            f'<div data-mod="{html.escape(code)}"><div class="sub-head">{html.escape(code)}</div>'
            '<div class="str-text">Noch keine Themen mit Klausurgewicht. Die Prognose kommt, sobald Themen eingetragen sind.</div></div>')
    return "".join(out)


def render_strategie(data: dict) -> str:
    """Wochenplan (Blöcke je Phase) und Lernreihenfolge mit Klausurpunkten und Stand."""
    arten = [("neu", "Neues Thema"), ("wiederholung", "Wiederholung"), ("klausuren", "Klausur"), ("nacharbeit", "Nacharbeit")]
    plan_html = []
    for ph in data["roadmap"]["phases"]:
        ende = fmt_date_short(ph["end_iso"])
        zeit = f"{fmt_date_short(ph['start_iso'])} – {ende}" if plan_html else f"bis {ende}"
        bloecke = "".join(f'<i class="b-{key}"></i>' * ph[key] for key, _ in arten)
        text = " · ".join(f"{ph[key]}× {name}" for key, name in arten if ph[key]) or ph["goal"]
        plan_html.append(
            f'<div class="str-phase{" active" if ph["active"] else ""}">'
            f'<div class="str-zeit"><strong>{html.escape(ph["short"])}</strong><span>{zeit}</span></div>'
            f'<div><div class="str-bloecke" aria-hidden="true">{bloecke}</div><div class="str-text">{html.escape(text)}</div></div></div>'
        )
    legende = "".join(f'<span><i class="b-{key}"></i>{name}</span>' for key, name in arten)

    def komma(x: float) -> str:
        return f"{x:.1f}".replace(".", ",")

    spalten = []
    for code, mod in data["modules"].items():
        gesamt, items = mod["exam_points"], mod["lernreihenfolge"]
        hoch = max((i["punkte"] for i in items), default=0) or 1
        stand = {t["id"]: t for t in (mod.get("prognose") or {}).get("themen", [])}
        zeilen = []
        for nr, it in enumerate(items, 1):
            # Balkenlänge = Punkte in der Klausur, gefüllter Teil = heutige Prognose, Rest = noch zu holen
            pkt = it["punkte"]
            t = stand.get(it["id"], {})
            hab = min(round(t.get("erwartet", 0.0), 1), pkt)
            if t.get("ungeprueft", True):
                text = f"noch kein Klausurergebnis · <b>{komma(pkt)}</b> Punkte zu holen"
            else:
                text = f"etwa {komma(hab)} von {komma(pkt)} Punkten · <b>{komma(pkt - hab)}</b> zu holen"
            if it.get("hinweis"):
                text += f" · {html.escape(it['hinweis'])}"
            chip = {"frei": "ok", "wiederholen": "warn", "arbeit": "prio2"}.get(it["stand"], "")
            if it["text"] == "als Nächstes neu":
                chip = "prio1"
            zeilen.append(
                f'<li><span class="str-nr">{nr}</span><div><div class="str-thema">{html.escape(it["name"])} '
                f'<code>{html.escape(it["id"])}</code></div><div class="str-bar" aria-hidden="true" style="width:{100 * pkt / hoch:.1f}%">'
                f'<i style="width:{100 * hab / pkt if pkt else 0:.1f}%"></i></div>'
                f'<div class="str-text">{text}</div></div>'
                f'<span class="chip {chip}">{html.escape(it["text"])}</span></li>'
            )
        spalten.append(
            f'<div class="str-mod {mod_cls(mod)}" data-mod="{html.escape(code)}"><div class="sub-head">{html.escape(code)} · Klausur {gesamt} Punkte</div>'
            f'<div class="str-legende"><span><i class="str-hab"></i>holst du heute etwa</span>'
            f'<span><i class="str-rest"></i>noch zu holen</span></div>'
            + (f'<ol class="str-liste">{"".join(zeilen)}</ol></div>' if zeilen else
               '<p class="muted">Noch keine Lernreihenfolge in <code>01_status/themen_status.md</code>.</p></div>'))

    akt = aktive_phase(data)
    titel = f"Deine Strategie: {phasen_bloecke(akt)} Blöcke pro Woche" if akt and phasen_bloecke(akt) else "Deine Strategie"
    limit = data["regeln"]["max_bloecke_pro_tag"]
    return f"""<section class="card str-card nur-gross" id="strategieCard">
      <div class="chart-head">
        <h2>{html.escape(titel)}</h2>
        <div class="str-legende">{legende}</div>
      </div>
      {"".join(plan_html)}
      <div class="str-regel">Höchstens {limit} Blöcke am Tag (<code>max_bloecke_pro_tag</code>). Fällt ein Block aus, zuerst die Klausur streichen, nicht die Wiederholung.</div>
      <h2 class="str-h2">Prognose (Klausurgewicht × Beherrschung der letzten 2 Ergebnisse)</h2>
      <div class="rules-grid">{render_prognose(data)}</div>
      <h2 class="str-h2">Welche Themen zuerst?</h2>
      <div class="str-text str-erkl">Je länger der Balken, desto mehr Punkte bringt das Thema in der Klausur. Geschätzt aus deinen letzten zwei Ergebnissen in Klausuren und Wiederholungen, Lernblöcke zählen noch nicht mit.</div>
      <div class="rules-grid">{"".join(spalten)}</div>
    </section>"""


def build_html(data: dict) -> str:
    mods = list(data["modules"].values())
    codes = [m["code"] for m in mods]
    e = html.escape

    def summe(feld: str) -> int:
        return sum(m["summary"][feld] for m in mods)

    total_open_err = summe("fehler_open_count")
    total_arch_err = summe("fehler_archived_count")
    total_topics = summe("themen_total")
    total_sitzt = summe("themen_sitzt")
    total_geuebt = summe("themen_aufbau_geuebt")
    total_ungeprueft = summe("themen_aufbau_ungeprueft")
    total_offen = summe("themen_offen")
    tested_topics = total_sitzt + total_geuebt
    tested_pct = round(100.0 * tested_topics / total_topics, 1) if total_topics else 0.0
    sitzt_pct = round(100.0 * total_sitzt / total_topics, 1) if total_topics else 0.0
    geuebt_pct = round(100.0 * total_geuebt / total_topics, 1) if total_topics else 0.0
    ungeprueft_pct = round(100.0 * total_ungeprueft / total_topics, 1) if total_topics else 0.0

    def planned_chip_html(mod: dict) -> str:
        planned = mod.get("planned_exams") or []
        if not planned:
            return ""
        items = []
        for ex in planned:
            dt_s = fmt_date_short(str(ex.get("machen_am") or ex.get("datum") or ""))
            nr = str(ex.get("nr") or "")
            items.append(f"{nr} ({dt_s})" if dt_s else nr)
        return (
            f'<span class="chip info" title="Erstellt, noch nicht geschrieben">'
            f'Geplant: {html.escape(", ".join(items))}</span>'
        )

    sub_offen = f" · {total_offen} noch offen" if total_offen else ""

    def teil_chip(t: dict) -> str:
        h = t["hurdle_pct"]
        cls = "" if t["avg"] is None or not h else " ok" if t["avg"] >= h else " bad"
        return f'<span class="chip{cls}">{e(t["kurz"])} Ø {fmt_pct_de(t["avg"])}</span>'

    kpi_module, charts_module = [], []
    for m in mods:
        sm = m["summary"]
        huerden = sorted({t["hurdle_pct"] for t in m["teile"] if t["hurdle_pct"]})
        huerde_txt = "Hürde 50 %" + (f" ges. / {liste_de([zahl_de(h) for h in huerden], 'bzw.')} % je Teil" if huerden else "")
        avg_cls = "" if sm["avg_all"] is None else " ok" if sm["avg_all"] >= 50 else " bad"
        offen_chip = f'<span class="chip bad">{sm["themen_offen"]} offen</span>' if sm["themen_offen"] else ""
        kl = f'{sm["klausuren_count"]} Klausur{"" if sm["klausuren_count"] == 1 else "en"}'
        kpi_module.append(f"""<div class="card" data-mod="{e(m['code'])}">
        <div class="kpi-kicker">
          <span>{e(m['code'])} · {e(m['name'])}</span>
          <span class="chip info">{f"noch {m['days_left']} Tage" if m['days_left'] >= 0 else "vorbei"}</span>
        </div>
        <div class="kpi-val">{fmt_pct_de(sm['avg_all'])}</div>
        <div class="kpi-sub">Klausur {e(m['exam_display'])} ({m['exam_points']} P. / {m['exam_minutes']} Min.) · {kl} · Trend: {e(sm['trend'])}</div>
        <div class="split-row">
          <span class="chip{avg_cls}">{huerde_txt}</span>
          {"".join(teil_chip(t) for t in m['teile'])}
          <span class="chip {'ok' if sm['themen_sitzt'] else 'warn'}">{sm['themen_sitzt']}/{sm['themen_total']} sitzen</span>
          <span class="chip warn">{sm['themen_aufbau_geuebt']} geübt</span>
          <span class="chip info">{sm['themen_aufbau_ungeprueft']} ungeprüft</span>
          {offen_chip}
        </div>
      </div>""")
        titel = "Verlauf &amp; 50-%-Ziel" + (f" ({liste_de([zahl_de(h) for h in huerden])}-%-Hürde je Teil)" if huerden else "")
        legende = "".join(f'<span class="l-p{ti % 4}">{e(t["label"])}</span>' for ti, t in enumerate(m["teile"]))
        charts_module.append(f"""<div class="card" data-mod="{e(m['code'])}">
        <div class="chart-head">
          <h2>{e(m['code'])} · {titel}</h2>
          <div class="chart-head-right">
            {planned_chip_html(m)}
            <div class="legend">
              <span class="l-main">Gesamt</span>
              {legende}
            </div>
          </div>
        </div>
        {render_chart_svg(m)}
      </div>""")
    roadmap = data.get("roadmap") or {}
    svg_roadmap = render_roadmap_svg(roadmap, data["date"])
    svg_cycle = render_cycle_svg(data)

    phase_cards_parts: list[str] = []
    for ph in roadmap.get("phases") or []:
        active = bool(ph.get("active"))
        cls = "phase-box active" if active else "phase-box"
        badge = '<span class="chip ok">AKTIV</span>' if active else f'<span class="chip">{fmt_date_short(ph["start_iso"])}–{fmt_date_short(ph["end_iso"])}</span>'
        pill = f"{total_ungeprueft} ungeprüft · {total_open_err} offene Fehler" if active else ""
        phase_cards_parts.append(
            f'<div class="{cls}">'
            f'<div class="kpi-kicker"><span>{html.escape(ph["name"])}</span>{badge}</div>'
            f'<div class="kpi-sub">{html.escape(ph["goal"])}</div>'
            f'<div class="split-row"><span class="chip info">{fmt_date_short(ph["start_iso"])} – {fmt_date_short(ph["end_iso"])}</span>'
            + (f'<span class="chip warn">{html.escape(pill)}</span>' if pill else "")
            + "</div></div>"
        )
    phase_cards_html = "".join(phase_cards_parts)

    # Payload sicher ins HTML einbetten (</script> escapen)
    extras_css, extras_js, anforderungen = load_extras(data["modules"])
    payload = {
        "stats": data,
        "anforderungen": anforderungen,
        "naechste": [f"{m['code']}:{i['id']}" for m in mods for i in m["lernreihenfolge"] if i["text"] == "als Nächstes neu"],
    }
    json_safe = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")

    nxt = data["next_module"]
    drive_cfg = load_drive_links()
    druck_url = str(drive_cfg.get("jetzt_drucken_url") or "")
    drive_btn_html = (
        f'<a class="drive-btn" href="{html.escape(druck_url)}" target="_blank" rel="noopener" '
        f'title="Google Drive Ordner 00_JETZT_DRUCKEN öffnen">Drive · Druckordner ↗</a>'
        if druck_url
        else ""
    )
    git_history = data.get("git_history") or {}
    git_total = int(git_history.get("total") or 0)
    git_nav_html = (
        f'<a class="nav-pill nur-gross" href="#vizChangelogCard" title="Zum Git-Änderungs-Verlauf springen">'
        f'Git-Timeline ({git_total})</a>'
        if git_total > 0
        else ""
    )

    akt = aktive_phase(data)
    bloecke_txt = f"{phasen_bloecke(akt)} Blöcke pro Woche · " if akt and phasen_bloecke(akt) else ""
    max_bloecke = data["regeln"]["max_bloecke_pro_tag"]
    letzte = max((m["exam_iso"] for m in mods), default="")
    letzte_txt = date.fromisoformat(letzte).strftime("%d.%m.%Y") if letzte else ""
    unlock = next((h["unlock_iso"] for h in roadmap.get("holdouts") or [] if h["unlock_iso"]), "")
    alle_txt = {1: codes[0] if codes else "", 2: "Beide Module"}.get(len(mods), "Alle Module")
    mod_legende = "".join(f'<span class="l-{mod_cls(m)}">{e(m["code"])}</span>' for m in mods)
    teil_legende = "".join(f'<span class="l-teil" style="--teil:{t["farbe"]}">{e(t["label"])}</span>'
                           for t in (anforderungen or {}).get("teile", []))
    hat_anf = bool((anforderungen or {}).get("teile"))
    phasen_farben = ("purple", "amber", "green")
    phasen_legende = "".join(f'<span class="l-teil" style="--teil:var(--{phasen_farben[i % 3]})">{e(ph["name"])}</span>'
                             for i, ph in enumerate(roadmap.get("phases") or []))
    body_cls = " ".join(x for x in ("einfach" if data["werkzeuge"].get("dashboard") == "einfach" else "",
                                    "" if hat_anf else "ohne-anf") if x)

    return f"""<!DOCTYPE html>
<html lang="de" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>FernUni-Trainer · Fortschritt {e(liste_de(codes))}</title>
  <style>
    :root {{
      --bg: #0f141c;
      --card: #161d28;
      --card-2: #1c2533;
      --border: #283447;
      --text: #e6edf6;
      --muted: #93a4ba;
      --accent: #58a6ff;
      --green: #3fb950;
      --amber: #d29922;
      --red: #f85149;
      --purple: #bc8cff;
      --mod-0: #dc6db8;
      --mod-1: #58a6ff;
      --mod-2: #2bb88a;
      --mod-3: #d29922;
      --mod-4: #bc8cff;
      --mod-5: #39c5cf;
      --cyan: #39c5cf;
      --shadow: 0 6px 20px rgba(0, 0, 0, 0.25);
    }}
    html[data-theme="light"] {{
      --bg: #f4f6f9;
      --card: #ffffff;
      --card-2: #f8fafc;
      --border: #dce3ec;
      --text: #1b2430;
      --muted: #5c6c80;
      --accent: #0969da;
      --green: #1a7f37;
      --amber: #9a6700;
      --red: #cf222e;
      --purple: #8250df;
      --mod-0: #b0308f;
      --mod-1: #0969da;
      --mod-2: #17805d;
      --mod-3: #9a6700;
      --mod-4: #8250df;
      --mod-5: #0b7c86;
      --cyan: #0b7c86;
      --shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Ubuntu, Cantarell, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
    }}
    .wrap {{
      max-width: 1220px;
      margin: 0 auto;
      padding: 20px 18px 48px;
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 14px;
      margin-bottom: 20px;
      padding-bottom: 14px;
      border-bottom: 1px solid var(--border);
    }}
    .title-block h1 {{
      margin: 0 0 4px;
      font-size: 1.45rem;
      letter-spacing: -0.01em;
    }}
    .subtitle {{
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .header-actions {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }}
    .next-badge {{
      background: rgba(88, 166, 255, 0.14);
      border: 1px solid rgba(88, 166, 255, 0.4);
      color: var(--accent);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 600;
    }}
    .drive-btn {{
      background: rgba(63, 185, 80, 0.14);
      border: 1px solid rgba(63, 185, 80, 0.45);
      color: var(--green);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 600;
      text-decoration: none;
      transition: background 0.15s, border-color 0.15s;
    }}
    .drive-btn:hover {{
      background: rgba(63, 185, 80, 0.24);
      border-color: var(--green);
    }}
    .nav-pill {{
      background: rgba(188, 140, 255, 0.14);
      border: 1px solid rgba(188, 140, 255, 0.45);
      color: var(--purple);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 600;
      text-decoration: none;
      transition: background 0.15s, border-color 0.15s;
    }}
    .nav-pill:hover {{
      background: rgba(188, 140, 255, 0.24);
      border-color: var(--purple);
    }}
    button.theme-btn, .pill {{
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--text);
      padding: 7px 12px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 0.85rem;
      font-weight: 500;
      transition: border-color 0.15s, background 0.15s;
    }}
    button.theme-btn:hover, .pill:hover {{
      border-color: var(--accent);
    }}
    .pill.active {{
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      box-shadow: var(--shadow);
    }}
    .kpi-kicker {{
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      margin-bottom: 6px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .kpi-val {{
      font-size: 1.7rem;
      font-weight: 700;
      margin-bottom: 4px;
    }}
    .kpi-sub {{
      font-size: 0.85rem;
      color: var(--muted);
    }}
    .split-row {{
      display: flex;
      gap: 8px;
      margin-top: 8px;
      flex-wrap: wrap;
    }}
    .chip {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 0.78rem;
      font-weight: 600;
      background: var(--card-2);
      border: 1px solid var(--border);
    }}
    .chip.ok {{ color: var(--green); border-color: rgba(63, 185, 80, 0.4); }}
    .chip.warn {{ color: var(--amber); border-color: rgba(210, 153, 34, 0.4); }}
    .chip.bad {{ color: var(--red); border-color: rgba(248, 81, 73, 0.4); }}
    .chip.info {{ color: var(--accent); border-color: rgba(88, 166, 255, 0.4); }}
    .chip.prio1 {{ color: var(--purple); border-color: rgba(188, 140, 255, 0.45); background: rgba(188, 140, 255, 0.1); }}
    .chip.prio2 {{ color: var(--cyan); border-color: rgba(57, 197, 207, 0.4); }}
    .progress-bar {{
      height: 9px;
      background: var(--card-2);
      border: 1px solid var(--border);
      border-radius: 999px;
      overflow: hidden;
      display: flex;
      margin: 10px 0 6px;
    }}
    .seg-sitzt {{ background: var(--green); }}
    .seg-aufbau {{ background: var(--amber); }}
    .seg-ungeprueft {{ background: var(--accent); }}
    .charts-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
      gap: 14px;
      margin-bottom: 14px;
    }}
    .viz-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 14px;
    }}
    @media (max-width: 820px) {{
      .viz-grid {{ grid-template-columns: 1fr; }}
    }}
    .chart-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 8px;
      flex-wrap: wrap;
      gap: 6px;
    }}
    .chart-head h2 {{
      margin: 0;
      font-size: 1.05rem;
    }}
    .chart-head-right {{
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      font-size: 0.78rem;
      color: var(--muted);
    }}
    .legend span::before {{
      content: "● ";
    }}
    .legend .l-main::before {{ color: var(--accent); }}
    .legend .l-p0::before {{ color: var(--purple); }}
    .legend .l-p1::before {{ color: var(--cyan); }}
    .legend .l-p2::before {{ color: var(--amber); }}
    .legend .l-p3::before {{ color: var(--green); }}
    .legend .l-teil::before {{ color: var(--teil); }}
    .legend .l-err0::before {{ color: var(--red); }}
    .legend .l-err1::before {{ color: var(--amber); }}
    .legend .l-err2::before {{ color: var(--cyan); }}
    .mi0, .l-mi0 {{ --mod: var(--mod-0); }}
    .mi1, .l-mi1 {{ --mod: var(--mod-1); }}
    .mi2, .l-mi2 {{ --mod: var(--mod-2); }}
    .mi3, .l-mi3 {{ --mod: var(--mod-3); }}
    .mi4, .l-mi4 {{ --mod: var(--mod-4); }}
    .mi5, .l-mi5 {{ --mod: var(--mod-5); }}
    .legend [class^="l-mi"]::before {{ color: var(--mod); }}
    .charts-grid .chart-svg {{ max-height: 320px; }}
    .einfach .nur-gross, .ohne-anf .braucht-anf {{ display: none !important; }}
    .rm-text {{ paint-order: stroke; stroke: var(--card); stroke-width: 4px; stroke-linejoin: round; }}
    .legend .l-plan::before {{ content: "◌ "; color: var(--muted); }}
    .legend .l-sitzt::before {{ color: var(--green); }}
    .legend .l-geuebt::before {{ color: var(--amber); }}
    .legend .l-ungepr::before {{ color: var(--accent); }}
    .legend .l-regeln::before {{ color: var(--purple); }}
    .legend .l-tools::before {{ color: var(--cyan); }}
    .legend .l-klausur::before {{ color: var(--accent); }}
    .legend .l-nacharbeit::before {{ color: var(--green); }}
    .legend .l-status::before {{ color: var(--amber); }}
    .chart-svg {{ width: 100%; height: auto; display: block; }}
    .svg-grid {{ stroke: var(--border); stroke-width: 1; }}
    .svg-h40 {{ stroke: var(--amber); stroke-width: 1.2; stroke-dasharray: 4 4; opacity: 0.7; }}
    .svg-h50 {{ stroke: var(--green); stroke-width: 1.4; stroke-dasharray: 6 4; opacity: 0.85; }}
    .svg-axis {{ fill: var(--muted); font-size: 11px; }}
    .svg-sub {{ fill: var(--muted); font-size: 9.5px; }}
    .svg-empty {{ fill: var(--muted); font-size: 13px; }}
    .svg-line {{ stroke-width: 2.6; }}
    .svg-pt {{ cursor: pointer; }}
    .svg-dot {{ stroke: var(--card); stroke-width: 2; }}
    .svg-line.s-main {{ stroke: var(--accent); }}
    .svg-dot.s-main {{ fill: var(--accent); }}
    .svg-val {{ paint-order: stroke; stroke: var(--card); stroke-width: 3.5px; stroke-linejoin: round; }}
    .svg-val.s-main {{ fill: var(--text); font-size: 10.5px; font-weight: 700; }}
    .svg-line.s-p0 {{ stroke: var(--purple); stroke-width: 2; }}
    .svg-dot.s-p0 {{ fill: var(--purple); }}
    .svg-line.s-p1 {{ stroke: var(--cyan); stroke-width: 2; }}
    .svg-dot.s-p1 {{ fill: var(--cyan); }}
    .svg-line.s-p2 {{ stroke: var(--amber); stroke-width: 2; }}
    .svg-dot.s-p2 {{ fill: var(--amber); }}
    .svg-line.s-p3 {{ stroke: var(--green); stroke-width: 2; }}
    .svg-dot.s-p3 {{ fill: var(--green); }}
    .donut-wrap {{
      display: flex;
      align-items: center;
      gap: 18px;
      flex-wrap: wrap;
      padding: 4px 0;
    }}
    .donut-svg {{
      width: 152px;
      height: 152px;
      flex-shrink: 0;
    }}
    .donut-center-val {{
      font-size: 20px;
      font-weight: 700;
      fill: var(--text);
    }}
    .donut-center-sub {{
      font-size: 10.5px;
      fill: var(--muted);
    }}
    .donut-legend {{
      flex: 1;
      min-width: 170px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .leg-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      font-size: 0.86rem;
    }}
    .leg-left {{
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .leg-dot {{
      width: 10px;
      height: 10px;
      border-radius: 3px;
      flex-shrink: 0;
    }}
    .leg-val {{
      font-weight: 600;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
    }}
    .cov-card {{
      margin-bottom: 20px;
    }}
    .cov-list {{
      display: flex;
      flex-direction: column;
      gap: 9px;
      margin-top: 6px;
    }}
    .cov-row {{
      display: grid;
      grid-template-columns: 135px 1fr 220px;
      align-items: center;
      gap: 12px;
      font-size: 0.86rem;
    }}
    @media (max-width: 760px) {{
      .cov-row {{ grid-template-columns: 115px 1fr; }}
      .cov-meta {{ grid-column: 1 / -1; text-align: left !important; }}
    }}
    .cov-label {{ font-weight: 600; }}
    .cov-bar {{
      height: 11px;
      background: var(--card-2);
      border: 1px solid var(--border);
      border-radius: 999px;
      overflow: hidden;
      display: flex;
    }}
    .cov-seg-offen {{ background: var(--border); }}
    .cov-meta {{
      color: var(--muted);
      font-size: 0.8rem;
      text-align: right;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .filter-label {{
      font-size: 0.78rem;
      color: var(--muted);
    }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin-bottom: 14px;
    }}
    .btn-group {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }}
    .section {{
      display: none;
    }}
    .section.active {{
      display: block;
    }}
    .subfilter {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 12px;
    }}
    .table-wrap {{
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }}
    th, td {{
      padding: 10px 10px;
      text-align: left;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }}
    th {{
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      background: var(--card-2);
    }}
    tr:hover td {{
      background: rgba(88, 166, 255, 0.04);
    }}
    .dots {{
      display: inline-flex;
      gap: 4px;
      align-items: center;
      font-family: monospace;
      font-weight: 600;
    }}
    .dot {{
      width: 11px;
      height: 11px;
      border-radius: 3px;
      border: 1px solid var(--border);
      background: var(--card-2);
      display: inline-block;
    }}
    .dot.on {{ background: var(--green); border-color: var(--green); }}
    .dot.zero {{ border-color: rgba(248, 81, 73, 0.5); }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.84em;
      background: var(--card-2);
      padding: 1px 5px;
      border-radius: 4px;
    }}
    .milestones {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 12px;
      margin-bottom: 20px;
    }}
    .roadmap-card {{
      margin-bottom: 20px;
    }}
    .phase-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 10px;
      margin-top: 12px;
    }}
    .phase-box {{
      background: var(--card-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 11px 12px;
    }}
    .phase-box.active {{
      border-color: var(--accent);
      background: rgba(88, 166, 255, 0.08);
    }}
    .str-card {{ margin-bottom: 20px; }}
    .str-legende {{ display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 0.8rem; color: var(--muted); }}
    .str-legende span {{ display: inline-flex; align-items: center; gap: 6px; }}
    .str-legende i, .str-bloecke i {{ display: inline-block; border-radius: 4px; }}
    .str-legende i {{ width: 11px; height: 11px; }}
    .b-neu {{ background: var(--cyan); }}
    .b-wiederholung {{ background: var(--green); }}
    .b-klausuren {{ background: var(--purple); }}
    .b-nacharbeit {{ background: var(--accent); }}
    .b-luecke {{ border: 1.5px dashed var(--muted); }}
    .str-phase {{ display: grid; grid-template-columns: 130px 1fr; gap: 14px; align-items: center; padding: 10px 12px; border: 1px solid transparent; border-radius: 10px; }}
    .str-phase.active {{ background: var(--card-2); border-color: var(--border); }}
    .str-zeit span {{ display: block; font-size: 0.78rem; color: var(--muted); }}
    .str-bloecke {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 5px; max-width: 560px; }}
    .str-bloecke i {{ height: 20px; }}
    .str-text {{ font-size: 0.8rem; color: var(--muted); margin-top: 4px; }}
    .str-regel {{ font-size: 0.84rem; margin: 10px 12px 0; }}
    .str-h2 {{ margin: 22px 0 8px; font-size: 1rem; }}
    .str-liste {{ list-style: none; margin: 0; padding: 0; }}
    .str-liste li {{ display: grid; grid-template-columns: 20px 1fr auto; gap: 10px; align-items: center; padding: 8px 0; border-top: 1px solid var(--border); }}
    .str-liste li:first-child {{ border-top: 0; }}
    .str-nr {{ color: var(--muted); font-weight: 700; font-size: 0.85rem; }}
    .str-thema {{ font-weight: 600; font-size: 0.9rem; }}
    .str-erkl {{ margin: 0 0 12px; }}

    .str-bar {{ height: 10px; border-radius: 4px; background: color-mix(in srgb, var(--mod) 26%, var(--card)); margin-top: 6px; min-width: 6px; overflow: hidden; }}
    .str-bar i {{ display: block; height: 100%; background: var(--mod); }}
    /* Etikett in fester Spalte, sonst wären die Balken je Zeile unterschiedlich gestaucht */
    .str-mod .str-liste li {{ grid-template-columns: 20px minmax(0, 1fr) 132px; }}
    .str-mod .str-liste .chip {{ justify-self: end; }}
    .str-legende .str-hab {{ background: var(--mod); }}
    .str-legende .str-rest {{ background: color-mix(in srgb, var(--mod) 26%, var(--card)); }}
    .str-liste b {{ color: var(--text); }}
    @media (max-width: 560px) {{
      .str-phase {{ grid-template-columns: 1fr; gap: 6px; }}
      .str-mod .str-liste li {{ grid-template-columns: 20px minmax(0, 1fr); gap: 6px 10px; }}
      .str-mod .str-liste .chip {{ grid-column: 2; justify-self: start; }}
    }}
    .control-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 14px;
    }}
    .stapel {{ display: flex; flex-direction: column; gap: 14px; min-width: 0; }}
    .control-grid {{ align-items: start; }}
    .rules-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr));
      gap: 14px;
      margin-top: 12px;
    }}
    @media (max-width: 860px) {{
      .control-grid, .rules-grid {{ grid-template-columns: 1fr; }}
    }}
    .sub-head {{
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      margin: 10px 0 6px;
      font-weight: 700;
    }}
    .sub-head:first-child {{ margin-top: 2px; }}
    .block-list, .vorhol-list, .rule-list, .holdout-list {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .block-item {{
      background: var(--card-2);
      border: 1px solid var(--border);
      border-left: 3px solid var(--accent);
      border-radius: 8px;
      padding: 9px 11px;
    }}
    .block-item[class*="mi"] {{ border-left-color: var(--mod); }}
    .block-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      margin-bottom: 4px;
    }}
    .block-title {{
      font-weight: 600;
      font-size: 0.9rem;
    }}
    .block-meta {{
      font-size: 0.8rem;
      color: var(--muted);
      margin-top: 2px;
    }}
    .vorhol-row {{
      display: grid;
      grid-template-columns: 112px minmax(0, 1fr) auto;
      align-items: center;
      gap: 10px;
      padding: 6px 8px;
      border-radius: 8px;
      background: var(--card-2);
      border: 1px solid var(--border);
      font-size: 0.83rem;
    }}
    @media (max-width: 620px) {{
      .vorhol-row {{ grid-template-columns: 1fr; gap: 4px; }}
    }}
    .nachweis {{ font-size: 0.77rem; color: var(--muted); line-height: 1.45; margin-top: 1px; }}
    .nachweis summary {{ cursor: pointer; }}
    .nachweis[open] summary {{ margin-bottom: 4px; color: var(--text); }}
    .vorhol-bar-wrap {{
      height: 7px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 999px;
      overflow: hidden;
      margin-top: 4px;
    }}
    .vorhol-bar {{
      height: 100%;
      background: var(--accent);
    }}
    .vorhol-bar.prepped {{ background: var(--green); }}
    .vorhol-bar.planned {{ background: var(--cyan); }}
    .vorhol-bar.special {{ background: var(--muted); }}
    .chip[class*=" mi"] {{ color: var(--mod); border-color: color-mix(in srgb, var(--mod) 45%, transparent); }}
    .pace-banner {{
      background: var(--card-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 11px;
      font-size: 0.84rem;
      margin-bottom: 10px;
      color: var(--muted);
    }}
    .pace-banner strong {{ color: var(--text); }}
    .cycle-card {{ margin-bottom: 20px; }}
    .rule-item, .holdout-item {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      background: var(--card-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 7px 10px;
      font-size: 0.83rem;
    }}
    .changelog-card {{ margin-bottom: 20px; }}
    .cl-chart-wrap {{ margin: 8px 0 4px; }}
    .cl-controls {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin: 12px 0;
    }}
    .search-input {{
      border: 1px solid var(--border);
      background: var(--card-2);
      color: var(--text);
      padding: 7px 12px;
      border-radius: 8px;
      font-size: 0.85rem;
      min-width: 220px;
      flex: 0 1 300px;
    }}
    .search-input:focus {{
      outline: none;
      border-color: var(--accent);
    }}
    .tl-day-group {{ margin-top: 14px; }}
    .tl-day-group:first-child {{ margin-top: 4px; }}
    .tl-day-head {{
      font-size: 0.82rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      margin-bottom: 8px;
    }}
    .tl-items {{
      border-left: 2px solid var(--border);
      margin-left: 8px;
      padding-left: 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .tl-item {{
      position: relative;
      background: var(--card-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
    }}
    .tl-dot {{
      position: absolute;
      left: -23px;
      top: 14px;
      width: 11px;
      height: 11px;
      border-radius: 50%;
      background: var(--accent);
      border: 2px solid var(--card);
    }}
    .tl-item.cat-regeln {{ border-left: 3px solid var(--purple); }}
    .tl-item.cat-regeln .tl-dot {{ background: var(--purple); }}
    .tl-item.cat-tools {{ border-left: 3px solid var(--cyan); }}
    .tl-item.cat-tools .tl-dot {{ background: var(--cyan); }}
    .tl-item.cat-klausur {{ border-left: 3px solid var(--accent); }}
    .tl-item.cat-klausur .tl-dot {{ background: var(--accent); }}
    .tl-item.cat-nacharbeit {{ border-left: 3px solid var(--green); }}
    .tl-item.cat-nacharbeit .tl-dot {{ background: var(--green); }}
    .tl-item.cat-status {{ border-left: 3px solid var(--amber); }}
    .tl-item.cat-status .tl-dot {{ background: var(--amber); }}
    .tl-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      margin-bottom: 5px;
      font-size: 0.8rem;
    }}
    .tl-time {{
      font-weight: 700;
      color: var(--muted);
      font-variant-numeric: tabular-nums;
    }}
    .tl-stat {{
      margin-left: auto;
      font-size: 0.78rem;
      font-variant-numeric: tabular-nums;
    }}
    .tl-subject {{
      font-weight: 600;
      font-size: 0.92rem;
      margin-bottom: 6px;
    }}
    .tl-files-chips {{
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
    }}
    .tl-details {{
      margin-top: 7px;
      font-size: 0.8rem;
    }}
    .tl-details summary {{
      cursor: pointer;
      color: var(--muted);
      user-select: none;
    }}
    .tl-details summary:hover {{ color: var(--accent); }}
    .tl-file-list {{
      margin: 6px 0 0;
      padding: 6px 8px;
      list-style: none;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 6px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .tl-file-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.78rem;
    }}
    .tl-file-path {{ word-break: break-all; }}
    .diff-add {{ color: var(--green); font-weight: 600; }}
    .diff-del {{ color: var(--red); font-weight: 600; }}
    .tl-more-wrap {{
      margin-top: 12px;
      display: flex;
      justify-content: center;
    }}
    @media (max-width: 640px) {{
      .tl-stat {{ margin-left: 0; }}
      .search-input {{ width: 100%; flex-basis: 100%; }}
    }}
    .muted {{ color: var(--muted); }}
    footer {{
      margin-top: 26px;
      color: var(--muted);
      font-size: 0.82rem;
      text-align: center;
    }}
  </style>
  <style>{extras_css}</style>
</head>
<body class="{body_cls}">
  <div class="wrap">
    <header>
      <div class="title-block">
        <h1>FernUni-Trainer · Lern- &amp; Klausur-Fortschritt</h1>
        <div class="subtitle">Stand: {html.escape(data['generated_at'])} · {bloecke_txt}{e(liste_de(codes))}</div>
      </div>
      <div class="header-actions">
        {git_nav_html}
        {drive_btn_html}
        <span class="next-badge" title="{html.escape(nxt['reason'])}">Nächste Klausur: {html.escape(nxt['code'])}</span>
        <button class="theme-btn" id="themeBtn" type="button">Theme wechseln</button>
      </div>
    </header>

    <nav class="page-nav nur-gross braucht-anf">
      <a class="pill active" href="#" data-page-link="main">Fortschritt</a>
      <a class="pill" href="#anforderungen" data-page-link="req">Anforderungen &amp; Statistik</a>
    </nav>

    <main id="pageMain">
    <section class="kpi-grid">
      {"".join(kpi_module)}

      <div class="card">
        <div class="kpi-kicker">
          <span>Fehlerlog-Status (0/3 → 3/3)</span>
          <span class="chip ok">{total_arch_err} archiviert</span>
        </div>
        <div class="kpi-val">{total_open_err} offen</div>
        <div class="kpi-sub">{" · ".join(f"{e(m['code'])}: {m['summary']['fehler_open_count']} offen" for m in mods)} (echte Klausur ≥ 80 % → +1)</div>
        <div class="split-row" id="errSummaryChips"></div>
      </div>

      <div class="card">
        <div class="kpi-kicker">
          <span>Themen-Reifegrad</span>
          <span class="chip info">{tested_pct:.0f} % geprüft</span>
        </div>
        <div class="kpi-val">{tested_topics} / {total_topics}</div>
        <div class="progress-bar" title="Grün = sitzt, Gelb = im Aufbau (geübt), Blau = im Aufbau (ungeprüft)">
          <div class="seg-sitzt" style="width: {sitzt_pct}%"></div>
          <div class="seg-aufbau" style="width: {geuebt_pct}%"></div>
          <div class="seg-ungeprueft" style="width: {ungeprueft_pct}%"></div>
        </div>
        <div class="kpi-sub">{total_sitzt} sitzen · {total_geuebt} geübt · {total_ungeprueft} noch ungeprüft{sub_offen}</div>
      </div>
    </section>

    <section class="card roadmap-card" id="roadmapCard">
      <div class="chart-head">
        <h2>Prüfungs-Roadmap &amp; Lernphasen{f" (bis {letzte_txt})" if letzte_txt else ""}</h2>
        <div class="legend">
          {phasen_legende}
        </div>
      </div>
      {svg_roadmap}
      <div class="phase-grid">{phase_cards_html}</div>
    </section>

    {render_strategie(data)}

    <div class="toolbar">
      <div class="btn-group" id="modFilter">
        <button class="pill active" data-mod="all" type="button">{e(alle_txt)}</button>
        {"".join(f'<button class="pill" data-mod="{e(m["code"])}" type="button">{e(m["code"])} ({e(m["short"])})</button>' for m in mods) if len(mods) > 1 else ""}
      </div>
      <span class="filter-label">Modul-Filter für Fahrplan, Diagramme &amp; Tabellen</span>
    </div>

    <section class="control-grid" id="controlGrid">
      <div class="stapel">
      <div class="card">
        <div class="chart-head">
          <h2>Wann kommt was dran? · Fertige Blätter</h2>
          <span class="chip info">höchstens {max_bloecke} Blöcke am Tag</span>
        </div>
        <div id="vizSchedule"></div>
      </div>
      <div class="card">
        <div class="chart-head">
          <h2>Was du schon geschafft hast</h2>
          <div class="legend" id="fxGeschafftLegende"></div>
        </div>
        <div id="fxGeschafft"></div>
      </div>
      <div class="card">
        <div class="chart-head">
          <h2>Deine letzten Blöcke · Ergebnis</h2>
          <div class="legend" id="fxLernblockLegende"></div>
        </div>
        <div id="fxLernbloecke"></div>
      </div>
      </div>
      <div class="card">
        <div class="chart-head">
          <h2>Freigabeliste · Stand je Teilthema</h2>
          <span class="chip ok">60-%-Freischaltung</span>
        </div>
        <div id="vizVorhol"></div>
      </div>
    </section>

    <section class="charts-grid" id="chartsGrid">
      {"".join(charts_module)}
    </section>

    <section class="viz-grid nur-gross" id="vizGrid">
      <div class="card">
        <div class="chart-head">
          <h2>Themen-Reifegrad</h2>
        </div>
        <div id="vizDonutTopics"></div>
      </div>
      <div class="card">
        <div class="chart-head">
          <h2>Fehlerlog-Beherrschung (0/3 → 3/3)</h2>
        </div>
        <div id="vizDonutErrors"></div>
      </div>
      <div class="card">
        <div class="chart-head">
          <h2>Fehler-Hotspots nach Bereich</h2>
          <div class="legend">
            <span class="l-err0">0/3</span>
            <span class="l-err1">1/3</span>
            <span class="l-err2">2/3</span>
          </div>
        </div>
        <div id="vizErrorHotspots"></div>
      </div>
      <div class="card">
        <div class="chart-head">
          <h2>Klausur-Takt &amp; Punkte-Vergleich</h2>
          <div class="legend">
            {mod_legende}
            <span class="l-plan">geplant</span>
          </div>
        </div>
        <div id="vizTaktBars"></div>
      </div>
    </section>

    <section class="fx-grid nur-gross braucht-anf" id="fxVizGrid">
      <div class="card">
        <div class="chart-head">
          <h2>Punkte-Replay · Quote je Thema über die Übungsklausuren</h2>
          <div class="legend">
            {teil_legende}
          </div>
        </div>
        <div id="fxReplay"></div>
        <div class="fx-note">Jede Blase ist ein Thema. <b>Rechts</b> = viele Punkte in echten Klausuren, <b>oben</b> = eigene Quote, Größe = schon geübte Punkte. Der Zähler zeigt die heute erwartbare Punktzahl (Erwartung × Quote).</div>
      </div>
      <div class="card">
        <div class="chart-head">
          <h2>3D-Themenraum · Häufigkeit × Punkte × eigener Stand</h2>
          <div class="legend">
            {teil_legende}
          </div>
        </div>
        <div id="fx3d"></div>
        <div class="fx-note">Hohl/gestrichelt = noch nicht geprüft. Grüner Rahmen = 50-%-Ebene. <b>Unten-rechts-hinten</b> heißt: kommt oft, bringt viel, sitzt noch nicht → zuerst lernen.</div>
      </div>
      <div class="card fx-wide">
        <div class="chart-head">
          <h2>Sankey · Wohin fließen die Klausurpunkte – und wie sicher sind sie?</h2>
          <a class="chip info" href="#anforderungen" style="text-decoration:none">Details: Anforderungen &amp; Statistik →</a>
        </div>
        <div id="fxSankey"></div>
        <div class="fx-note">Breite = erwartete Punkte je echter Klausur (aus Altklausuren hochgerechnet). Rechts: eigene Quote aus den korrigierten Übungsklausuren – die <b>Zeitleiste</b> darunter spielt ab, wie sich der Stand mit jeder Klausur verschiebt.</div>
      </div>
    </section>

    <section class="card cov-card nur-gross" id="vizCoverageCard">
      <div class="chart-head">
        <h2>Themen-Abdeckung nach Bereich</h2>
        <div class="legend">
          <span class="l-sitzt">sitzt</span>
          <span class="l-geuebt">geübt</span>
          <span class="l-ungepr">ungeprüft</span>
        </div>
      </div>
      <div id="vizCoverage"></div>
    </section>

    <section class="card cycle-card nur-gross" id="vizCycleCard">
      <div class="chart-head">
        <h2>Lernzyklus &amp; aktive Lernregeln</h2>
        <span class="chip ok">Kontroll-Zentrale</span>
      </div>
      {svg_cycle}
      <div class="rules-grid">
        <div>
          <div class="sub-head">Aktive Lern- &amp; Schutzregeln</div>
          <div class="rule-list" id="vizRules"></div>
        </div>
        <div>
          <div class="sub-head">Gesperrte Altklausuren im Tresor{f" (tabu bis {fmt_date_short(unlock)})" if unlock else ""}</div>
          <div class="holdout-list" id="vizHoldouts"></div>
        </div>
      </div>
    </section>

    <section class="card changelog-card nur-gross" id="vizChangelogCard">
      <div class="chart-head">
        <h2>Änderungs-Timeline (Git-Verlauf)</h2>
        <div class="chart-head-right">
          <div class="legend">
            <span class="l-regeln">Regeln &amp; Prompt</span>
            <span class="l-tools">Tools &amp; System</span>
            <span class="l-klausur">Klausuren</span>
            <span class="l-nacharbeit">Nacharbeiten</span>
            <span class="l-status">Status</span>
          </div>
          <div class="split-row" id="changelogSummary" style="margin-top:0"></div>
        </div>
      </div>
      <div class="cl-chart-wrap" id="vizChangelogChart"></div>
      <div class="cl-controls">
        <div class="subfilter" id="changelogFilter" style="margin-bottom:0">
          <button class="pill active" data-cat="all" type="button">Alle</button>
          <button class="pill" data-cat="regeln" type="button">Regeln &amp; Prompt</button>
          <button class="pill" data-cat="tools" type="button">Tools &amp; System</button>
          <button class="pill" data-cat="klausur" type="button">Klausuren</button>
          <button class="pill" data-cat="nacharbeit" type="button">Nacharbeiten</button>
          <button class="pill" data-cat="status" type="button">Status</button>
        </div>
        <input type="search" id="changelogSearch" class="search-input" placeholder="Suche in Commits &amp; Dateien …" aria-label="Git-Verlauf durchsuchen">
      </div>
      <div id="vizChangelogList"></div>
    </section>

    <div class="toolbar">
      <div class="btn-group" id="tabNav">
        <button class="pill active" data-tab="klausuren" type="button">Klausur-Verlauf</button>
        <button class="pill" data-tab="nacharbeiten" type="button">Nacharbeiten</button>
        <button class="pill" data-tab="fehler" type="button">Fehlerlog (0/3 → 3/3)</button>
        <button class="pill" data-tab="themen" type="button">Themen-Matrix</button>
      </div>
    </div>

    <section id="tab-klausuren" class="section active card">
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Modul</th>
              <th>Nr</th>
              <th>Datum</th>
              <th>Fokus / Thema</th>
              <th>Dauer</th>
              <th>Teilergebnis</th>
              <th>Gesamt</th>
              <th>Prozent</th>
              <th>Nacharbeit</th>
            </tr>
          </thead>
          <tbody id="klausurenBody"></tbody>
        </table>
      </div>
    </section>

    <section id="tab-nacharbeiten" class="section card">
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Modul</th>
              <th>Nr</th>
              <th>Termin</th>
              <th>Dauer</th>
              <th>Titel / Fokus</th>
              <th>Fokus-Fehler</th>
              <th>Vorholen</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody id="nacharbeitenBody"></tbody>
        </table>
      </div>
    </section>

    <section id="tab-fehler" class="section card">
      <div class="subfilter" id="fehlerFilter">
        <button class="pill active" data-stand="all" type="button">Alle offenen</button>
        <button class="pill" data-stand="0/3" type="button">0/3</button>
        <button class="pill" data-stand="1/3" type="button">1/3</button>
        <button class="pill" data-stand="2/3" type="button">2/3</button>
        <button class="pill" data-stand="arch" type="button">Archiv (3/3)</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Modul</th>
              <th>ID</th>
              <th>Bereich</th>
              <th>Thema</th>
              <th>Fehler / Falle</th>
              <th>Stand</th>
              <th>Zuletzt geprüft</th>
            </tr>
          </thead>
          <tbody id="fehlerBody"></tbody>
        </table>
      </div>
    </section>

    <section id="tab-themen" class="section card">
      <div class="subfilter" id="themenFilter">
        <button class="pill active" data-status="all" type="button">Alle</button>
        <button class="pill" data-status="sitzt" type="button">sitzt</button>
        <button class="pill" data-status="im aufbau" type="button">im Aufbau</button>
        <button class="pill" data-status="ungeprueft" type="button">ungeprüft</button>
        <button class="pill" data-status="vorgeholt" type="button">vorgeholt</button>
        <button class="pill" data-status="offen" type="button">offen</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Modul</th>
              <th>ID</th>
              <th>Thema</th>
              <th>Gewicht</th>
              <th>Status</th>
              <th>Zuletzt geübt</th>
            </tr>
          </thead>
          <tbody id="themenBody"></tbody>
        </table>
      </div>
    </section>

    </main>

    <main id="pageReq" hidden>
      <div id="reqContent"></div>
    </main>

    <footer>
      Generiert von <code>00_tools/build_dashboard.py</code> auf Basis von <code>00_tools/stats.py</code> · Neu bauen: Kommando <code>Status</code>
    </footer>
  </div>

  <script id="dashboardData" type="application/json">{json_safe}</script>
  <script>{extras_js}</script>
  <script>
    (function () {{
      const payload = JSON.parse(document.getElementById("dashboardData").textContent);
      const stats = payload.stats;
      const naechste = new Set(payload.naechste);
      const MODS = stats.module_order;
      const modCls = (code) => "mi" + (stats.modules[code] ? stats.modules[code].index % 6 : 0);
      const modFarbe = (code) => `var(--mod-${{stats.modules[code] ? stats.modules[code].index % 6 : 0}})`;

      const state = {{ mod: "all", tab: "klausuren", stand: "all", status: "all", clCat: "all", clQuery: "", clAll: false }};

      // Theme
      const savedTheme = localStorage.getItem("fernuni_theme");
      if (savedTheme === "light" || savedTheme === "dark") {{
        document.documentElement.setAttribute("data-theme", savedTheme);
      }}
      document.getElementById("themeBtn").addEventListener("click", () => {{
        const cur = document.documentElement.getAttribute("data-theme");
        const nxt = cur === "light" ? "dark" : "light";
        document.documentElement.setAttribute("data-theme", nxt);
        localStorage.setItem("fernuni_theme", nxt);
      }});

      function esc(str) {{
        return String(str ?? "").replace(/[&<>"']/g, (c) => (
          {{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}}[c]
        ));
      }}

      function fmtMdInline(str) {{
        return esc(str).replace(/`([^`]+)`/g, "<code>$1</code>");
      }}

      // Fehlerstand-Zusammenfassung auf KPI-Karte
      const errCounts = {{"0/3": 0, "1/3": 0, "2/3": 0}};
      for (const code of MODS) {{
        for (const f of stats.modules[code].fehler_open) {{
          const st = (f.Stand || "").trim();
          errCounts[st] = (errCounts[st] || 0) + 1;
        }}
      }}
      document.getElementById("errSummaryChips").innerHTML =
        `<span class="chip bad">0/3: ${{errCounts["0/3"]}}</span>` +
        `<span class="chip warn">1/3: ${{errCounts["1/3"]}}</span>` +
        `<span class="chip ok">2/3: ${{errCounts["2/3"]}}</span>`;

      // Älteste offene Fehler pro Modul bestimmen (Pflichtplätze für nächste Klausur)
      const mandatoryIds = new Set();
      for (const code of MODS) {{
        const sorted = [...stats.modules[code].fehler_open].sort((a, b) => {{
          const da = a["Zuletzt geprüft"] === "-" ? "0000-00-00" : (a["Zuletzt geprüft"] || "0000-00-00");
          const db = b["Zuletzt geprüft"] === "-" ? "0000-00-00" : (b["Zuletzt geprüft"] || "0000-00-00");
          if (da !== db) return da.localeCompare(db);
          return (a.ID || "").localeCompare(b.ID || "");
        }});
        for (const item of sorted.slice(0, 3)) {{
          mandatoryIds.add(code + ":" + item.ID);
        }}
      }}

      function activeMods() {{
        return state.mod === "all" ? MODS : [state.mod];
      }}

      function renderKlausuren() {{
        const rows = [];
        for (const code of activeMods()) {{
          for (const k of [...stats.modules[code].klausuren].reverse()) {{
            const split = stats.modules[code].teile
              .map((t) => `${{esc(t.kurz)}}: ${{esc(k[t.column] || "–")}}`).join(" · ") || "–";
            const done = k.nacharbeit_done;
            const badge = done
              ? '<span class="chip ok">[x] erledigt</span>'
              : '<span class="chip warn">[ ] offen</span>';
            rows.push(`<tr>
              <td>${{modChipHtml(code)}}</td>
              <td><strong>${{esc(k.Nr)}}</strong></td>
              <td>${{esc(k.Datum)}}</td>
              <td>${{esc(k.Fokus)}}</td>
              <td>${{esc(k.Dauer)}}</td>
              <td>${{split}}</td>
              <td>${{esc(k.Gesamt || k.Punkte || "–")}}</td>
              <td><strong>${{esc(k.Prozent)}}</strong></td>
              <td>${{badge}}</td>
            </tr>`);
          }}
        }}
        document.getElementById("klausurenBody").innerHTML = rows.join("") ||
          '<tr><td colspan="9" class="muted">Keine Klausuren gefunden.</td></tr>';
      }}

      function renderDots(stand) {{
        const m = /^(\\d)\\/3/.exec(stand || "");
        const n = m ? parseInt(m[1], 10) : 0;
        let html = '<span class="dots">';
        for (let i = 1; i <= 3; i++) {{
          const cls = i <= n ? "dot on" : (n === 0 ? "dot zero" : "dot");
          html += `<span class="${{cls}}"></span>`;
        }}
        html += ` <span>${{esc(stand)}}</span></span>`;
        return html;
      }}

      function renderFehler() {{
        const rows = [];
        for (const code of activeMods()) {{
          const mod = stats.modules[code];
          if (state.stand === "arch") {{
            for (const f of mod.fehler_archived) {{
              rows.push(`<tr>
                <td>${{modChipHtml(code)}}</td>
                <td><strong>${{esc(f.ID)}}</strong></td>
                <td>${{esc(f.bereich)}}</td>
                <td>${{esc(f.Thema)}}</td>
                <td>${{fmtMdInline(f.falle || f.Fehler || "")}}</td>
                <td>${{renderDots("3/3")}}</td>
                <td>${{esc(f["Beherrscht seit"] || "")}}</td>
              </tr>`);
            }}
          }} else {{
            for (const f of mod.fehler_open) {{
              const st = (f.Stand || "").trim();
              if (state.stand !== "all" && st !== state.stand) continue;
              const isMand = mandatoryIds.has(code + ":" + f.ID);
              const mandBadge = isMand ? ' <span class="chip prio1" title="Pflichtplatz für nächste passende Klausur">Pflicht</span>' : "";
              rows.push(`<tr>
                <td>${{modChipHtml(code)}}</td>
                <td><strong>${{esc(f.ID)}}</strong>${{mandBadge}}</td>
                <td>${{esc(f.bereich)}}</td>
                <td>${{esc(f.Thema)}}</td>
                <td>${{fmtMdInline(f.falle || "")}}</td>
                <td>${{renderDots(st)}}</td>
                <td>${{esc(f["Zuletzt geprüft"] || "-")}}</td>
              </tr>`);
            }}
          }}
        }}
        document.getElementById("fehlerBody").innerHTML = rows.join("") ||
          '<tr><td colspan="7" class="muted">Keine Einträge für diesen Filter.</td></tr>';
      }}

      function fmtDateShort(iso) {{
        const p = String(iso || "").split("-");
        return p.length === 3 ? `${{p[2]}}.${{p[1]}}.` : esc(iso || "");
      }}

      function isUntestedTopic(t) {{
        const stLow = (t.Status || "").trim().toLowerCase();
        const practiced = (t["Zuletzt geübt"] || "").trim();
        return stLow === "im aufbau" && (practiced === "" || practiced === "-" || practiced === "–");
      }}

      function renderDonut(containerId, segments, centerTop, centerSub) {{
        const total = segments.reduce((acc, s) => acc + s.count, 0);
        const r = 50;
        const C = 2 * Math.PI * r;
        let arcs = `<circle cx="70" cy="70" r="${{r}}" fill="none" stroke="var(--card-2)" stroke-width="18"/>`;
        let offset = 0;
        if (total > 0) {{
          for (const seg of segments) {{
            if (seg.count <= 0) continue;
            const len = (seg.count / total) * C;
            const pct = Math.round((100 * seg.count) / total);
            arcs += `<circle cx="70" cy="70" r="${{r}}" fill="none" stroke="${{seg.color}}" stroke-width="18" ` +
              `stroke-dasharray="${{len.toFixed(2)}} ${{C.toFixed(2)}}" stroke-dashoffset="${{(-offset).toFixed(2)}}" ` +
              `transform="rotate(-90 70 70)"><title>${{esc(seg.label)}}: ${{seg.count}} (${{pct}} %)</title></circle>`;
            offset += len;
          }}
        }}
        const legendRows = segments
          .filter((s) => s.always || s.count > 0)
          .map((s) => {{
            const pct = total > 0 ? Math.round((100 * s.count) / total) : 0;
            return `<div class="leg-row">` +
              `<span class="leg-left"><span class="leg-dot" style="background:${{s.color}}"></span>${{esc(s.label)}}</span>` +
              `<span class="leg-val">${{s.count}} (${{pct}} %)</span>` +
              `</div>`;
          }})
          .join("");
        document.getElementById(containerId).innerHTML = `
          <div class="donut-wrap">
            <svg viewBox="0 0 140 140" class="donut-svg" role="img" aria-label="${{esc(centerSub)}}">
              ${{arcs}}
              <text x="70" y="67" text-anchor="middle" class="donut-center-val">${{esc(centerTop)}}</text>
              <text x="70" y="85" text-anchor="middle" class="donut-center-sub">${{esc(centerSub)}}</text>
            </svg>
            <div class="donut-legend">${{legendRows}}</div>
          </div>`;
      }}

      function renderVizDonutTopics() {{
        let sitzt = 0, geuebt = 0, ungepr = 0, offen = 0;
        for (const code of activeMods()) {{
          for (const t of stats.modules[code].themen) {{
            const stLow = (t.Status || "").trim().toLowerCase();
            if (stLow === "sitzt") sitzt++;
            else if (stLow === "offen") offen++;
            else if (isUntestedTopic(t)) ungepr++;
            else geuebt++;
          }}
        }}
        const total = sitzt + geuebt + ungepr + offen;
        const tested = sitzt + geuebt;
        const pct = total > 0 ? Math.round((100 * tested) / total) : 0;
        renderDonut(
          "vizDonutTopics",
          [
            {{ label: "sitzt", count: sitzt, color: "var(--green)", always: true }},
            {{ label: "im Aufbau · geübt", count: geuebt, color: "var(--amber)", always: true }},
            {{ label: "im Aufbau · ungeprüft", count: ungepr, color: "var(--accent)", always: true }},
            {{ label: "offen", count: offen, color: "var(--red)", always: false }},
          ],
          `${{pct}} %`,
          `${{tested}}/${{total}} geprüft`
        );
      }}

      function renderVizDonutErrors() {{
        let c0 = 0, c1 = 0, c2 = 0, c3 = 0;
        for (const code of activeMods()) {{
          const mod = stats.modules[code];
          c3 += mod.fehler_archived.length;
          for (const f of mod.fehler_open) {{
            const st = (f.Stand || "").trim();
            if (st === "1/3") c1++;
            else if (st === "2/3") c2++;
            else c0++;
          }}
        }}
        const total = c0 + c1 + c2 + c3;
        renderDonut(
          "vizDonutErrors",
          [
            {{ label: "0/3 (akut)", count: c0, color: "var(--red)", always: true }},
            {{ label: "1/3", count: c1, color: "var(--amber)", always: true }},
            {{ label: "2/3 (fast geschafft)", count: c2, color: "var(--cyan)", always: true }},
            {{ label: "3/3 Archiv", count: c3, color: "var(--green)", always: true }},
          ],
          `${{c3}}/${{total}}`,
          "beherrscht"
        );
      }}

      function renderVizErrorHotspots() {{
        const groups = new Map();
        for (const code of activeMods()) {{
          for (const f of stats.modules[code].fehler_open) {{
            const area = (f.bereich || "Sonst").trim();
            const key = `${{code}}:${{area}}`;
            const label = state.mod === "all" ? `${{code}} · ${{area}}` : area;
            if (!groups.has(key)) {{
              groups.set(key, {{ label, c0: 0, c1: 0, c2: 0, total: 0, items: [] }});
            }}
            const g = groups.get(key);
            const st = (f.Stand || "").trim();
            if (st === "1/3") g.c1++;
            else if (st === "2/3") g.c2++;
            else g.c0++;
            g.total++;
            g.items.push(`${{f.ID}} (${{f.Thema || ""}})`);
          }}
        }}
        const list = [...groups.values()].sort((a, b) => (b.total - a.total) || a.label.localeCompare(b.label));
        const host = document.getElementById("vizErrorHotspots");
        if (!list.length) {{
          host.innerHTML = '<p class="muted">Keine offenen Fehler im aktuellen Filter.</p>';
          return;
        }}
        const maxVal = Math.max(...list.map((g) => g.total), 1);
        const rowH = 29;
        const svgH = Math.max(80, list.length * rowH + 10);
        const barX = 114;
        const maxW = 352;
        const parts = [`<svg viewBox="0 0 520 ${{svgH}}" class="chart-svg" role="img" aria-label="Fehler-Hotspots">`];
        list.forEach((g, idx) => {{
          const y = 6 + idx * rowH;
          const bh = 16;
          const totalW = (g.total / maxVal) * maxW;
          let curX = barX;
          const segs = [
            {{ count: g.c0, color: "var(--red)" }},
            {{ count: g.c1, color: "var(--amber)" }},
            {{ count: g.c2, color: "var(--cyan)" }},
          ];
          const tip = `${{g.label}}: ${{g.total}} offen (${{g.c0}}× 0/3, ${{g.c1}}× 1/3, ${{g.c2}}× 2/3)\n${{g.items.join(", ")}}`;
          parts.push(`<g class="svg-pt"><title>${{esc(tip)}}</title>`);
          parts.push(`<text x="4" y="${{y + 12.5}}" class="svg-axis" text-anchor="start">${{esc(g.label)}}</text>`);
          parts.push(`<rect x="${{barX}}" y="${{y}}" width="${{maxW}}" height="${{bh}}" rx="4" fill="var(--card-2)"/>`);
          for (const seg of segs) {{
            if (!seg.count) continue;
            const sw = (seg.count / maxVal) * maxW;
            parts.push(`<rect x="${{curX.toFixed(1)}}" y="${{y}}" width="${{sw.toFixed(1)}}" height="${{bh}}" rx="2" fill="${{seg.color}}"/>`);
            curX += sw;
          }}
          parts.push(`<text x="${{(barX + totalW + 8).toFixed(1)}}" y="${{y + 12.5}}" class="svg-axis" text-anchor="start">${{g.total}}</text>`);
          parts.push("</g>");
        }});
        parts.push("</svg>");
        host.innerHTML = parts.join("");
      }}

      function renderVizTaktBars() {{
        const entries = [];
        for (const code of activeMods()) {{
          const mod = stats.modules[code];
          for (const k of mod.klausuren) {{
            entries.push({{
              code,
              nr: k.Nr || "",
              datum: k.Datum || "",
              pct: k.pct_num,
              gesamt: k.Gesamt || k.Punkte || "–",
              fokus: k.Fokus || "",
              planned: false,
            }});
          }}
          for (const e of (mod.planned_exams || [])) {{
            entries.push({{
              code,
              nr: e.nr || "",
              datum: e.machen_am || e.datum || "",
              pct: null,
              gesamt: e.punkte ? `max. ${{e.punkte}} P.` : "geplant",
              fokus: e.titel || "",
              planned: true,
            }});
          }}
        }}
        entries.sort((a, b) => {{
          if (a.datum !== b.datum) return a.datum.localeCompare(b.datum);
          if (a.planned !== b.planned) return a.planned ? 1 : -1;
          if (a.code !== b.code) return a.code.localeCompare(b.code);
          return a.nr.localeCompare(b.nr);
        }});
        const host = document.getElementById("vizTaktBars");
        if (!entries.length) {{
          host.innerHTML = '<p class="muted">Noch keine Klausuren vorhanden.</p>';
          return;
        }}
        const W = 520, H = 215, padL = 38, padR = 12, padT = 22, padB = 40;
        const pw = W - padL - padR;
        const ph = H - padT - padB;
        const yOf = (p) => padT + ph * (1 - Math.max(0, Math.min(100, p)) / 100);
        const parts = [`<svg viewBox="0 0 ${{W}} ${{H}}" class="chart-svg" role="img" aria-label="Klausur-Takt und Punktevergleich">`];
        for (const [val, cls] of [[0, "grid"], [25, "grid"], [50, "h50"], [75, "grid"], [100, "grid"]]) {{
          const yy = yOf(val);
          parts.push(`<line x1="${{padL}}" y1="${{yy.toFixed(1)}}" x2="${{W - padR}}" y2="${{yy.toFixed(1)}}" class="svg-${{cls}}"/>`);
          parts.push(`<text x="${{padL - 6}}" y="${{(yy + 3.5).toFixed(1)}}" class="svg-axis" text-anchor="end">${{val}}%</text>`);
        }}
        const slotW = pw / entries.length;
        const barW = Math.min(44, Math.max(16, slotW * 0.56));
        entries.forEach((e, idx) => {{
          const cx = padL + slotW * (idx + 0.5);
          const bx = cx - barW / 2;
          const col = modFarbe(e.code);
          if (e.planned) {{
            const bh = ph * 0.5;
            const by = padT + ph - bh;
            const tip = `${{e.code}} ${{e.nr}} · Machen am ${{e.datum}} (geplant, ${{e.gesamt}})\n${{e.fokus}}`;
            parts.push(`<g class="svg-pt"><title>${{esc(tip)}}</title>`);
            parts.push(
              `<rect x="${{bx.toFixed(1)}}" y="${{by.toFixed(1)}}" width="${{barW.toFixed(1)}}" height="${{bh.toFixed(1)}}" rx="4" ` +
              `fill="${{col}}" fill-opacity="0.10" stroke="${{col}}" stroke-width="1.6" stroke-dasharray="4 3"/>`
            );
            parts.push(`<text x="${{cx.toFixed(1)}}" y="${{(by - 5).toFixed(1)}}" class="svg-sub" text-anchor="middle">geplant</text>`);
          }} else {{
            const pct = e.pct ?? 0;
            const bh = Math.max(2, (ph * Math.max(0, Math.min(100, pct))) / 100);
            const by = padT + ph - bh;
            const lbl = `${{pct.toFixed(1).replace(".", ",")}}%`;
            const tip = `${{e.code}} ${{e.nr}} · ${{e.datum}}\nErgebnis: ${{e.gesamt}} (${{lbl}})\n${{e.fokus}}`;
            parts.push(`<g class="svg-pt"><title>${{esc(tip)}}</title>`);
            parts.push(
              `<rect x="${{bx.toFixed(1)}}" y="${{by.toFixed(1)}}" width="${{barW.toFixed(1)}}" height="${{bh.toFixed(1)}}" rx="4" ` +
              `fill="${{col}}" fill-opacity="0.88"/>`
            );
            parts.push(`<text x="${{cx.toFixed(1)}}" y="${{(by - 5).toFixed(1)}}" class="svg-val s-main" text-anchor="middle">${{slotW < 40 ? Math.round(pct) : lbl}}</text>`);
          }}
          parts.push(`<text x="${{cx.toFixed(1)}}" y="${{H - 22}}" class="svg-axis" text-anchor="middle">${{esc(e.nr)}}</text>`);
          if (slotW >= 32 || idx % 2 === 0) parts.push(`<text x="${{cx.toFixed(1)}}" y="${{H - 9}}" class="svg-sub" text-anchor="middle">${{fmtDateShort(e.datum)}}</text>`);
          parts.push("</g>");
        }});
        parts.push("</svg>");
        host.innerHTML = parts.join("");
      }}

      function renderCoverage() {{
        const groups = new Map();
        for (const code of activeMods()) {{
          for (const t of stats.modules[code].themen) {{
            const area = t.bereich || t.teil || "Themen";
            const key = `${{code}}:${{area}}`;
            const label = state.mod === "all" ? `${{code}} · ${{area}}` : area;
            if (!groups.has(key)) {{
              groups.set(key, {{ key, label, sitzt: 0, geuebt: 0, ungepr: 0, offen: 0, total: 0, untestedIds: [], allIds: [] }});
            }}
            const g = groups.get(key);
            const stLow = (t.Status || "").trim().toLowerCase();
            g.total++;
            g.allIds.push(t.ID || "");
            if (stLow === "sitzt") {{
              g.sitzt++;
            }} else if (stLow === "offen") {{
              g.offen++;
              g.untestedIds.push(t.ID || "");
            }} else if (isUntestedTopic(t)) {{
              g.ungepr++;
              g.untestedIds.push(t.ID || "");
            }} else {{
              g.geuebt++;
            }}
          }}
        }}
        const list = [...groups.values()].sort((a, b) => a.key.localeCompare(b.key));
        const rows = list.map((g) => {{
          const tested = g.sitzt + g.geuebt;
          const pSitzt = (100 * g.sitzt) / g.total;
          const pGeuebt = (100 * g.geuebt) / g.total;
          const pUngepr = (100 * g.ungepr) / g.total;
          const pOffen = (100 * g.offen) / g.total;
          const note = g.untestedIds.length ? `offen: ${{g.untestedIds.join(", ")}}` : "alle geprüft";
          const tip = `${{g.label}} · ${{tested}}/${{g.total}} geübt\nThemen: ${{g.allIds.join(", ")}}` +
            (g.untestedIds.length ? `\nNoch ungeprüft: ${{g.untestedIds.join(", ")}}` : "");
          return `<div class="cov-row" title="${{esc(tip)}}">` +
            `<span class="cov-label">${{esc(g.label)}}</span>` +
            `<div class="cov-bar">` +
              `<div class="seg-sitzt" style="width:${{pSitzt.toFixed(1)}}%"></div>` +
              `<div class="seg-aufbau" style="width:${{pGeuebt.toFixed(1)}}%"></div>` +
              `<div class="seg-ungeprueft" style="width:${{pUngepr.toFixed(1)}}%"></div>` +
              `<div class="cov-seg-offen" style="width:${{pOffen.toFixed(1)}}%"></div>` +
            `</div>` +
            `<span class="cov-meta"><strong>${{tested}}/${{g.total}} geübt</strong> · ${{esc(note)}}</span>` +
            `</div>`;
        }});
        document.getElementById("vizCoverage").innerHTML = rows.length ? `<div class="cov-list">${{rows.join("")}}</div>`
          : '<p class="muted">Noch keine Themen vorhanden.</p>';
      }}

      function modChipHtml(code) {{
        return `<span class="chip ${{modCls(code)}}">${{esc(code)}}</span>`;
      }}

      function renderSchedule() {{
        const rm = stats.roadmap || {{}};
        const allowed = new Set(activeMods());
        const curBlocks = (rm.current_blocks || []).filter((b) => allowed.has(b.modul));
        let html = '<div class="sub-head">Jetzt / Offen bereit</div>';
        if (curBlocks.length) {{
          html += '<div class="block-list">';
          for (const b of curBlocks) {{
            const mCls = modCls(b.modul);
            const kindBadge = `<span class="chip">${{{{ lernblock: "Neues Thema", wiederholung: "Wiederholung", klausur: "Klausur", nacharbeit: "Nacharbeit" }}[b.kind]}}</span>`;
            const slotTxt = b.tageszeit ? `${{fmtDateShort(b.datum)}} · ${{esc(b.tageszeit)}}` : fmtDateShort(b.datum);
            const vorholBadge = (b.vorholen && b.vorholen.length)
              ? `<span class="chip prio2">Vorholen: ${{esc(b.vorholen.join(", "))}}</span>`
              : "";
            html += `<div class="block-item ${{mCls}}">` +
              `<div class="block-top"><span class="chip info">${{slotTxt}}</span>${{modChipHtml(b.modul)}}` +
              `<strong>${{esc(b.nr)}}</strong>${{kindBadge}}${{vorholBadge}}</div>` +
              `<div class="block-title">${{esc(b.titel)}}</div>` +
              `<div class="block-meta">${{esc(b.meta_info || "")}}</div>` +
              `</div>`;
          }}
          html += '</div>';
        }} else {{
          html += '<p class="muted">Keine offenen Blöcke für diesen Filter.</p>';
        }}

        document.getElementById("vizSchedule").innerHTML = html;
      }}

      function renderVorhol() {{
        const allowed = new Set(activeMods());
        const entries = [];
        for (const code of MODS) {{
          if (!allowed.has(code)) continue;
          const m = stats.modules[code] || {{}};
          for (const row of (m.lernblock_log || [])) {{
            entries.push(row);
          }}
        }}
        entries.sort((a, b) => (b.frei ? 1 : 0) - (a.frei ? 1 : 0) || (a.modul || "").localeCompare(b.modul || "") || (a.id || "").localeCompare(b.id || ""));
        const freiCount = entries.filter((e) => e.frei).length;
        const lockedCount = entries.length - freiCount;
        let html = `<div class="pace-banner"><strong>${{freiCount}} Teilthemen für Klausuren FREI (≥ 60 %)</strong> · <strong>${{lockedCount}}</strong> in Arbeit / gesperrt · erst nach Stufe 3 + Wiederholung (≥ 60 %) klausurfrei</div>`;

        if (!entries.length) {{
          html += '<p class="muted">Noch keine Einträge in <code>lernblock_log.md</code>.</p>';
          document.getElementById("vizVorhol").innerHTML = html;
          return;
        }}

        const kurzDatum = (t) => String(t).replace(/20[0-9]{{2}}-([0-9]{{2}})-([0-9]{{2}})/g, "$2.$1.");
        html += '<div class="vorhol-list">';
        for (const it of entries) {{
          const statusBadge = it.frei
            ? '<span class="chip ok">frei</span>'
            : '<span class="chip warn">gesperrt</span>';
          const metaParts = [];
          if (it.lernblock && it.lernblock !== "-") metaParts.push(it.lernblock);
          if (it.stufe3 && it.stufe3 !== "-") metaParts.push(`Stufe 3: ${{it.stufe3}}`);
          if (it.wiederholung && it.wiederholung !== "-") metaParts.push(`Wdh: ${{it.wiederholung}}`);
          const metaTxt = metaParts.length ? metaParts.join(" · ") : "direkt aus Klausur übernommen";
          html += `<div class="vorhol-row">` +
            `<div>${{modChipHtml(it.modul)}} <strong>${{esc(it.id)}}</strong></div>` +
            `<div>` +
              `<div><strong>${{fmtMdInline(it.teilthema)}}</strong></div>` +
              (it.nachweis && it.nachweis !== "-"
                ? `<details class="nachweis"><summary title="Nachweis anzeigen">${{esc(kurzDatum(metaTxt))}}</summary>${{fmtMdInline(kurzDatum(it.nachweis.replace(/[*][*]/g, "")))}}</details>`
                : `<div class="nachweis">${{esc(kurzDatum(metaTxt))}}</div>`) +
            `</div>` +
            `<div style="text-align:right">${{statusBadge}}</div>` +
            `</div>`;
        }}
        html += '</div>';
        document.getElementById("vizVorhol").innerHTML = html;
      }}

      function renderRulesAndHoldouts() {{
        const rm = stats.roadmap || {{}};
        const wc = (stats.next_module && stats.next_module.weekly_cap) || null;
        const weekBadge = wc && wc.reached
          ? `<span class="chip warn">${{esc(wc.iso_week)}}: ${{wc.week_count}}/${{wc.week_limit}} Klausuren (Limit erreicht · nächste Woche: ${{esc(stats.next_module.code)}})</span>`
          : `<span class="chip info">Nächste: ${{esc(stats.next_module.code)}}</span>`;
        const rules = [
          {{
            title: "Wochenplan: " + ((rm.phases || []).map((p) => `bis ${{fmtDateShort(p.end_iso)}} ` + ([[p.neu, "neu", "neu"], [p.wiederholung, "Wdh.", "Wdh."], [p.klausuren, "Klausur", "Klausuren"], [p.nacharbeit, "Nacharbeit", "Nacharbeiten"]].filter((x) => x[0]).map(([n, ez, mz]) => `${{n}} ${{n === 1 ? ez : mz}}`).join(", ") || p.short)).join(" · ") || "noch nicht eingetragen"),
            badge: weekBadge,
          }},
          {{
            title: `Höchstens ${{stats.regeln.max_bloecke_pro_tag}} Blöcke am Tag`,
            badge: '<span class="chip ok">Tageslimit</span>',
          }},
          {{
            title: "Nacharbeit: Genau 1 Thema pro Blatt, vollständig bis Stufe 3",
            badge: '<span class="chip ok">1-Thema-Regel</span>',
          }},
          {{
            title: "Fehlerlog-Zähler: +1 ab ≥ 80 % in echter Klausur (Deckel: max. 10 offen)",
            badge: `<span class="chip">${{MODS.map((c) => `${{esc(c)}}: ${{stats.modules[c].summary.fehler_open_count}}`).join(" · ")}}</span>`,
          }},
          {{
            title: "Freischalt-Regel (lernblock_log.md): ≥ 60 % in Wiederholung/Klausur → Frei (sonst kürzer ab 20 P.)",
            badge: `<span class="chip ok">${{MODS.map((c) => `${{esc(c)}}: ${{stats.modules[c].frei_count || 0}} frei`).join(" · ")}}</span>`,
          }},
          {{
            title: `Ein Thema „sitzt“ erst nach 2× hintereinander ≥ ${{stats.regeln.sitzt_pct}} %`,
            badge: `<span class="chip">${{MODS.map((c) => `${{esc(c)}}: ${{stats.modules[c].summary.themen_sitzt}}`).join(" · ")}}</span>`,
          }},
        ];
        document.getElementById("vizRules").innerHTML = rules
          .map((r) => `<div class="rule-item"><span>${{r.title}}</span>${{r.badge}}</div>`)
          .join("");

        const allowed = new Set(activeMods());
        const holdouts = (rm.holdouts || []).filter((h) => allowed.has(h.modul));
        document.getElementById("vizHoldouts").innerHTML = holdouts
          .map((h) => {{
            const badge = h.unlocked
              ? '<span class="chip ok">FREIGEGEBEN</span>'
              : `<span class="chip bad">gesperrt${{h.unlock_iso ? " bis " + fmtDateShort(h.unlock_iso) : ""}}</span>`;
            return `<div class="holdout-item"><span>${{modChipHtml(h.modul)}} ${{h.bereich ? `<span class="chip">${{esc(h.bereich)}}</span> ` : ""}}${{esc(h.titel)}}</span>${{badge}}</div>`;
          }})
          .join("") || '<p class="muted">Keine Altklausuren gesperrt.</p>';
      }}

      function renderNacharbeiten() {{
        const rows = [];
        for (const code of activeMods()) {{
          for (const n of [...(stats.modules[code].nacharbeiten || [])].reverse()) {{
            const dueDate = n.machen_am || n.datum || "";
            const termin = n.tageszeit ? `${{esc(dueDate)}} · ${{esc(n.tageszeit)}}` : esc(dueDate);
            const vh = (n.vorholen && n.vorholen.length)
              ? n.vorholen.map((id) => n.done
                ? `<span class="chip ok" title="Erledigt ([x]) → vorgeholt">${{esc(id)}}</span>`
                : `<span class="chip prio2" title="Offen ([ ]) → erst nach [x] freigeschaltet">${{esc(id)}} (offen)</span>`
              ).join(" ")
              : '<span class="muted">–</span>';
            const stBadge = n.done
              ? '<span class="chip ok">[x] erledigt</span>'
              : '<span class="chip warn">[ ] offen</span>';
            rows.push(`<tr>
              <td>${{modChipHtml(code)}}</td>
              <td><strong>${{esc(n.nr || "–")}}</strong></td>
              <td>${{termin}}</td>
              <td>${{esc(n.dauer || "45")}} Min.</td>
              <td>${{esc(n.titel)}}</td>
              <td>${{esc(n.fehler || "–")}}</td>
              <td>${{vh}}</td>
              <td>${{stBadge}}</td>
            </tr>`);
          }}
        }}
        document.getElementById("nacharbeitenBody").innerHTML = rows.join("") ||
          '<tr><td colspan="8" class="muted">Keine Nacharbeiten gefunden.</td></tr>';
      }}

      function renderThemen() {{
        const rows = [];
        for (const code of activeMods()) {{
          const preppedSet = new Set(stats.modules[code].prepped_topics || []);
          const plannedVorholSet = new Set(stats.modules[code].planned_vorhol_topics || []);
          for (const t of stats.modules[code].themen) {{
            const st = (t.Status || "").trim();
            const stLow = st.toLowerCase();
            const tid = (t.ID || "").trim();
            const isPrepped = preppedSet.has(tid.toUpperCase());
            const isPlannedVorhol = !isPrepped && plannedVorholSet.has(tid.toUpperCase());
            const untested = isUntestedTopic(t);
            if (state.status === "ungeprueft") {{
              if (!untested) continue;
            }} else if (state.status === "vorgeholt") {{
              if (!isPrepped) continue;
            }} else if (state.status !== "all" && stLow !== state.status) {{
              continue;
            }}
            const stCls = stLow === "sitzt" ? "ok" : (stLow === "im aufbau" ? "warn" : "bad");
            let prio = "";
            if (naechste.has(code + ":" + tid)) prio = ' <span class="chip prio1">als Nächstes</span>';
            const untestedChip = untested ? ' <span class="chip info">ungeprüft</span>' : "";
            const preppedChip = isPrepped
              ? ' <span class="chip ok" title="Nacharbeit erledigt ([x]) → für nächste Klausur freigeschaltet">vorgeholt</span>'
              : (isPlannedVorhol
                ? ' <span class="chip prio2" title="In offener Nacharbeit geplant – erst nach [x] freigeschaltet">Vorholen offen</span>'
                : "");
            const weight = t.gewicht || "";
            const extra = t.bereich ? ` (${{esc(t.bereich)}})` : "";
            rows.push(`<tr>
              <td>${{modChipHtml(code)}}</td>
              <td><strong>${{esc(tid)}}</strong>${{extra}}</td>
              <td>${{esc(t.Thema)}}${{prio}}</td>
              <td>${{esc(weight)}}</td>
              <td><span class="chip ${{stCls}}">${{esc(st)}}</span>${{untestedChip}}${{preppedChip}}</td>
              <td>${{esc(t["Zuletzt geübt"] || "-")}}</td>
            </tr>`);
          }}
        }}
        document.getElementById("themenBody").innerHTML = rows.join("") ||
          '<tr><td colspan="6" class="muted">Keine Themen für diesen Filter.</td></tr>';
      }}

      const CL_CATS = {{
        all: {{ label: "Alle", cls: "" }},
        regeln: {{ label: "Regeln & Prompt", cls: "prio1", col: "var(--purple)" }},
        tools: {{ label: "Tools & System", cls: "prio2", col: "var(--cyan)" }},
        klausur: {{ label: "Klausuren", cls: "info", col: "var(--accent)" }},
        nacharbeit: {{ label: "Nacharbeiten", cls: "ok", col: "var(--green)" }},
        status: {{ label: "Status", cls: "warn", col: "var(--amber)" }},
      }};
      const CL_CAT_ORDER = ["regeln", "tools", "klausur", "nacharbeit", "status"];

      function fmtWeekdayDate(iso) {{
        const p = String(iso || "").split("-");
        if (p.length !== 3) return String(iso || "");
        const d = new Date(iso + "T12:00:00");
        const wdays = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
        const w = Number.isNaN(d.getTime()) ? "" : (wdays[d.getDay()] + ", ");
        return `${{w}}${{p[2]}}.${{p[1]}}.${{p[0]}}`;
      }}

      function matchesModuleForCommit(c) {{
        if (state.mod === "all") return true;
        const mods = c.modules || [];
        return !mods.length || mods.includes(state.mod);
      }}

      function renderChangelogChart(modCommits) {{
        const host = document.getElementById("vizChangelogChart");
        const dayMap = new Map();
        for (const c of modCommits) {{
          const d = c.date || "";
          if (!d) continue;
          if (!dayMap.has(d)) {{
            dayMap.set(d, {{
              date: d,
              display: fmtDateShort(d),
              total: 0,
              regeln: 0,
              tools: 0,
              klausur: 0,
              nacharbeit: 0,
              status: 0,
            }});
          }}
          const entry = dayMap.get(d);
          entry.total++;
          const cat = CL_CATS[c.category] ? c.category : "tools";
          entry[cat]++;
        }}
        const days = [...dayMap.values()].sort((a, b) => a.date.localeCompare(b.date));
        if (!days.length) {{
          host.innerHTML = '<p class="muted">Noch keine Commits im aktuellen Filter.</p>';
          return;
        }}
        const W = 1120, H = 142, padL = 34, padR = 16, padT = 22, padB = 26;
        const pw = W - padL - padR;
        const ph = H - padT - padB;
        const maxVal = Math.max(...days.map((d) => d.total), 1);
        const yOf = (v) => padT + ph * (1 - v / maxVal);
        const parts = [`<svg viewBox="0 0 ${{W}} ${{H}}" class="chart-svg" role="img" aria-label="Git-Aktivität pro Tag">`];

        const ticks = [0, Math.ceil(maxVal / 2), maxVal];
        const seenTicks = new Set();
        for (const t of ticks) {{
          if (seenTicks.has(t)) continue;
          seenTicks.add(t);
          const yy = yOf(t);
          parts.push(`<line x1="${{padL}}" y1="${{yy.toFixed(1)}}" x2="${{W - padR}}" y2="${{yy.toFixed(1)}}" class="svg-grid"/>`);
          parts.push(`<text x="${{padL - 6}}" y="${{(yy + 3.5).toFixed(1)}}" class="svg-axis" text-anchor="end">${{t}}</text>`);
        }}

        const slotW = pw / days.length;
        const barW = Math.min(62, Math.max(12, slotW * 0.45));
        const labelEvery = days.length <= 20 ? 1 : Math.ceil(days.length / 18);

        days.forEach((d, idx) => {{
          const cx = padL + slotW * (idx + 0.5);
          const bx = cx - barW / 2;
          let curBottom = padT + ph;
          const tipParts = [];
          for (const cat of CL_CAT_ORDER) {{
            if (d[cat] > 0) tipParts.push(`${{CL_CATS[cat].label}}: ${{d[cat]}}`);
          }}
          const tip = `${{fmtWeekdayDate(d.date)}} · ${{d.total}} Änderung${{d.total === 1 ? "" : "en"}}\\n${{tipParts.join(" · ")}}`;
          parts.push(`<g class="svg-pt"><title>${{esc(tip)}}</title>`);
          for (const cat of CL_CAT_ORDER) {{
            const cnt = d[cat] || 0;
            if (!cnt) continue;
            const sh = (cnt / maxVal) * ph;
            const sy = curBottom - sh;
            parts.push(
              `<rect x="${{bx.toFixed(1)}}" y="${{sy.toFixed(1)}}" width="${{barW.toFixed(1)}}" height="${{Math.max(2, sh).toFixed(1)}}" rx="3" ` +
              `fill="${{CL_CATS[cat].col}}" fill-opacity="0.88" stroke="var(--card)" stroke-width="0.8"/>`
            );
            curBottom = sy;
          }}
          parts.push(
            `<text x="${{cx.toFixed(1)}}" y="${{(curBottom - 5).toFixed(1)}}" font-size="10.5" font-weight="700" fill="var(--text)" text-anchor="middle">${{d.total}}</text>`
          );
          if (idx % labelEvery === 0 || idx === days.length - 1) {{
            parts.push(`<text x="${{cx.toFixed(1)}}" y="${{H - 8}}" class="svg-axis" text-anchor="middle">${{esc(d.display)}}</text>`);
          }}
          parts.push("</g>");
        }});
        parts.push("</svg>");
        host.innerHTML = parts.join("");
      }}

      function renderChangelog() {{
        const gh = stats.git_history || {{}};
        const allCommits = gh.commits || [];
        const modCommits = allCommits.filter(matchesModuleForCommit);

        const tagCounts = {{ all: modCommits.length, regeln: 0, tools: 0, klausur: 0, nacharbeit: 0, status: 0 }};
        for (const c of modCommits) {{
          for (const t of (c.tags || [])) {{
            if (Object.prototype.hasOwnProperty.call(tagCounts, t)) tagCounts[t]++;
          }}
        }}

        document.querySelectorAll("#changelogFilter button[data-cat]").forEach((btn) => {{
          const cat = btn.dataset.cat;
          const base = (CL_CATS[cat] && CL_CATS[cat].label) || cat;
          btn.textContent = `${{base}} (${{tagCounts[cat] ?? 0}})`;
        }});

        const srcLabel = gh.source === "cache" ? "gespeicherter Verlauf" : (gh.source === "git" ? "Live aus Git" : "leer");
        document.getElementById("changelogSummary").innerHTML =
          `<span class="chip">${{modCommits.length}} Commits</span>` +
          `<span class="chip prio1">${{tagCounts.regeln}}× Regeln</span>` +
          `<span class="chip prio2">${{tagCounts.tools}}× Tools</span>` +
          `<span class="chip">${{esc(srcLabel)}}</span>`;

        renderChangelogChart(modCommits);

        const q = (state.clQuery || "").trim().toLowerCase();
        const filtered = modCommits.filter((c) => {{
          if (state.clCat !== "all" && !(c.tags || []).includes(state.clCat)) return false;
          if (!q) return true;
          const hay = [
            c.subject || "",
            c.short_hash || "",
            c.date || "",
            ...(c.files || []).map((f) => f.path || ""),
          ].join("\\n").toLowerCase();
          return hay.includes(q);
        }});

        const listHost = document.getElementById("vizChangelogList");
        if (!filtered.length) {{
          listHost.innerHTML = '<p class="muted">Keine Commits für diesen Filter oder Suchbegriff gefunden.</p>';
          return;
        }}

        const isDefaultSlice = state.clCat === "all" && !q;
        const shown = (isDefaultSlice && !state.clAll && filtered.length > 10)
          ? filtered.slice(0, 10)
          : filtered;

        const dayGroups = [];
        const byDay = new Map();
        for (const c of shown) {{
          const d = c.date || "unbekannt";
          if (!byDay.has(d)) {{
            const g = {{ date: d, items: [] }};
            byDay.set(d, g);
            dayGroups.push(g);
          }}
          byDay.get(d).items.push(c);
        }}

        const htmlParts = [];
        for (const grp of dayGroups) {{
          const cntTxt = grp.items.length === 1 ? "1 Änderung" : `${{grp.items.length}} Änderungen`;
          htmlParts.push(`<div class="tl-day-group">`);
          htmlParts.push(`<div class="tl-day-head">${{esc(fmtWeekdayDate(grp.date))}} · ${{cntTxt}}</div>`);
          htmlParts.push(`<div class="tl-items">`);
          for (const c of grp.items) {{
            const catCls = CL_CATS[c.category] ? `cat-${{c.category}}` : "cat-tools";
            const tagChips = (c.tags || []).map((t) => {{
              const meta = CL_CATS[t] || {{ label: t, cls: "" }};
              return `<span class="chip ${{meta.cls}}">${{esc(meta.label)}}</span>`;
            }}).join("");
            const modChips = (c.modules && c.modules.length)
              ? c.modules.map((m) => modChipHtml(m)).join("")
              : '<span class="chip">System</span>';
            const keyChips = (c.key_files || []).map((kf) => `<span class="chip">${{esc(kf)}}</span>`).join("");
            const fileRows = (c.files || []).map((f) => {{
              const statHtml = f.binary
                ? '<span class="muted">Binär</span>'
                : `<span><span class="diff-add">+${{f.added}}</span> <span class="diff-del">-${{f.deleted}}</span></span>`;
              return `<li class="tl-file-row"><span class="tl-file-path">${{esc(f.path)}}</span>${{statHtml}}</li>`;
            }}).join("");
            const fCount = c.files_count ?? (c.files || []).length;
            const fileLbl = fCount === 1 ? "1 geänderte Datei" : `${{fCount}} geänderte Dateien`;

            htmlParts.push(
              `<article class="tl-item ${{catCls}}">` +
                `<span class="tl-dot" aria-hidden="true"></span>` +
                `<div class="tl-top">` +
                  `<span class="tl-time">${{esc(c.time || "")}}</span>` +
                  `${{modChips}}${{tagChips}}` +
                  `<code>${{esc(c.short_hash)}}</code>` +
                  `<span class="tl-stat"><span class="diff-add">+${{c.insertions ?? 0}}</span> / <span class="diff-del">-${{c.deletions ?? 0}}</span></span>` +
                `</div>` +
                `<div class="tl-subject">${{esc(c.subject)}}</div>` +
                (keyChips ? `<div class="tl-files-chips">${{keyChips}}</div>` : "") +
                (fileRows ? `<details class="tl-details"><summary>${{fileLbl}} anzeigen</summary><ul class="tl-file-list">${{fileRows}}</ul></details>` : "") +
              `</article>`
            );
          }}
          htmlParts.push(`</div></div>`);
        }}

        if (isDefaultSlice && filtered.length > 10) {{
          const btnTxt = state.clAll
            ? "Nur neueste 10 anzeigen"
            : `Alle ${{filtered.length}} Commits anzeigen`;
          htmlParts.push(`<div class="tl-more-wrap"><button class="pill" id="clToggleAll" type="button">${{btnTxt}}</button></div>`);
        }}
        listHost.innerHTML = htmlParts.join("");
      }}

      function renderChartsVisibility() {{
        document.querySelectorAll("#chartsGrid [data-mod], #strategieCard [data-mod]").forEach((el) => {{
          el.style.display = (state.mod === "all" || el.dataset.mod === state.mod) ? "" : "none";
        }});
      }}

      function renderAll() {{
        renderChartsVisibility();
        renderSchedule();
        renderVorhol();
        renderRulesAndHoldouts();
        renderVizDonutTopics();
        renderVizDonutErrors();
        renderVizErrorHotspots();
        renderVizTaktBars();
        renderCoverage();
        if (window.FUExtras) window.FUExtras.render(state.mod);
        renderChangelog();
        renderKlausuren();
        renderNacharbeiten();
        renderFehler();
        renderThemen();
      }}

      function bindGroup(id, key, attr) {{
        const root = document.getElementById(id);
        root.addEventListener("click", (ev) => {{
          const btn = ev.target.closest("button[data-" + attr + "]");
          if (!btn) return;
          root.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          state[key] = btn.dataset[attr];
          if (key === "tab") {{
            document.querySelectorAll(".section").forEach((s) => s.classList.remove("active"));
            document.getElementById("tab-" + state.tab).classList.add("active");
          }} else if (key === "clCat") {{
            state.clAll = false;
          }}
          renderAll();
        }});
      }}

      bindGroup("modFilter", "mod", "mod");
      bindGroup("tabNav", "tab", "tab");
      bindGroup("fehlerFilter", "stand", "stand");
      bindGroup("themenFilter", "status", "status");
      bindGroup("changelogFilter", "clCat", "cat");

      document.getElementById("changelogSearch").addEventListener("input", (ev) => {{
        state.clQuery = ev.target.value || "";
        state.clAll = false;
        renderChangelog();
      }});
      document.getElementById("vizChangelogList").addEventListener("click", (ev) => {{
        if (ev.target.closest("#clToggleAll")) {{
          state.clAll = !state.clAll;
          renderChangelog();
        }}
      }});

      renderAll();
    }})();
  </script>
</body>
</html>
"""


def build() -> Path:
    data = collect_stats()
    collect_anforderungen(write_cache=True)  # Punkte je Thema für einen Server ohne korrektur.md zwischenspeichern
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(build_html(data), encoding="utf-8")
    if (data.get("git_history") or {}).get("source") == "git":
        export_git_history_cache(data["git_history"])
    return OUT_HTML


class DashboardHandler(http.server.BaseHTTPRequestHandler):
    """Liefert Dashboard, Live-JSON und Health-Check ohne externe Abhängigkeiten."""

    def _send(self, code: int, content_type: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            body = build_html(collect_stats()).encode("utf-8")
            self._send(200, "text/html; charset=utf-8", body)
        elif path == "/api/stats":
            body = json.dumps(collect_stats(), ensure_ascii=False).encode("utf-8")
            self._send(200, "application/json; charset=utf-8", body)
        elif path == "/health":
            self._send(200, "application/json; charset=utf-8", b'{"status": "ok"}')
        else:
            self._send(404, "text/plain; charset=utf-8", b"Not Found")


class ReusableThreadingHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True


def serve(host: str, port: int) -> None:
    build()
    with ReusableThreadingHTTPServer((host, port), DashboardHandler) as httpd:
        print(f"Dashboard läuft auf http://{host}:{port}/ (Strg+C zum Beenden)", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nBeendet.")


def main() -> None:
    parser = argparse.ArgumentParser(description="FernUni-Trainer Fortschritts-Dashboard erzeugen")
    parser.add_argument(
        "--serve",
        nargs="?",
        const=0,
        type=int,
        help="Dashboard per HTTP bereitstellen (optional Port direkt angeben)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind-Adresse für --serve (Standard: nur dieser Rechner; 0.0.0.0 = ganzes Heimnetz)")
    parser.add_argument("--port", default=8771, type=int, help="Port für --serve (Standard: 8771)")
    args = parser.parse_args()

    out = build()
    print(f"OK: {out}")
    if args.serve is not None:
        port = args.serve if args.serve > 0 else args.port
        serve(args.host, port)


if __name__ == "__main__":
    main()
