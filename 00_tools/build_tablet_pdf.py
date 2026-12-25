#!/usr/bin/env python3
"""
build_tablet_pdf.py – Tablet-/Druck-PDF aus Markdown erzeugen.

Aufruf:
    python 00_tools/build_tablet_pdf.py MOD1_ModulA/02_klausuren/2027-05-06_K01_Thema
    python 00_tools/build_tablet_pdf.py pfad/zu/datei.md --out pfad/zu/datei.pdf

Abhängigkeiten:  pip install weasyprint markdown

--------------------------------------------------------------------------
Aufbau von aufgaben.md / nacharbeit_blatt.md / nacharbeit_loesung.md
--------------------------------------------------------------------------
Kopfbereich (YAML-ähnlich, einfache key: value-Zeilen):

    ---
    typ: klausur                     (klausur | nacharbeit | loesung; Standard: klausur)
    modul: MOD1                      (Modulcode; sonst aus dem Pfad erkannt)
    klausur: K01
    titel: SQL + Relationale Algebra
    datum: 2026-12-06
    machen_am: 2026-12-08            (optional: wann die Klausur/Nacharbeit gemacht werden soll)
    dauer: 45
    punkte: 38                       (optional bei nacharbeit/loesung)
    fehler: F02, F05                 (optional, z. B. für Nacharbeits-Deckblatt)
    ---

Aufgaben als Überschrift 2. Ordnung mit Punktzahl in Klammern:

    ## Aufgabe 1: SQL-Abfragen (12 P.)
    ### a) Teilaufgabe (4 P.)

Antwortfelder & Blöcke (jeweils allein auf einer Zeile):

    [[LINIEN 8]]                     8 Schreiblinien (8,5 mm)
    [[CODE 10]]                      10 nummerierte Code-Zeilen (SQL, iptables, RA)
    [[KARO 120]]                     Karofläche 120 mm hoch, 5-mm-Raster (ER-Modell)
    [[TABELLE Nr,Quelle,Ziel,Port,Aktion | 6]]
                                     leere Tabelle: Spalten | Anzahl Zeilen
    [[WF]]                           w/f-Block, eine Aussage pro Zeile mit "- "
    - Aussage 1
    - Aussage 2
    [[/WF]]
    [[ABLAUF 8]]                     8 nummerierte leere Kästen mit Pfeilen
                                     (z. B. PGP-Ablauf, Zertifikatskette)
    [[FEISTEL 2]]                    Feistel-Schema mit 2 Runden, leere Wertefelder
    [[EPK]]                          EPK zeichnen (z. B. fehlerhafte EPK für M7)
    E1: Kundenauftrag eingegangen    E = Ereignis, F = Funktion,
    F1: Auftrag prüfen               K = Konnektor (XOR / OR / AND),
    K1: XOR                          O = Organisationseinheit
    O1: Vertrieb
    E1 -> F1                         -> Kontrollfluss
    O1 -- F1                         -- Zuordnung (ohne Pfeil)
    [[/EPK]]
    [[BEISPIEL Titel]]               Gerahmtes Worked Example + Checkliste (nur typ: nacharbeit)
    ...                              (Markdown, z. B. Beispiel + Checkliste)
    [[/BEISPIEL]]
    [[SICHERHEIT]]                   Kalibrierungszeile (geraten/unsicher/sicher + Selbstcheck)
    [[STOPP Text]]                   Sofort-Stopp-Banner zwischen Stufe 2 & Stufe 3 (nur typ: nacharbeit)
    [[CHECKBOXEN]]                   Abhak-Liste für Kernideen / Checklisten ("- Punkt")
    - Punkt 1
    [[/CHECKBOXEN]]
    [[BILD vorlage.svg 120]]         Bild/SVG relativ zur .md einbinden, Breite in mm
    [[SEITENUMBRUCH]]                neue Seite erzwingen

Alles andere ist normales Markdown (Tabellen, Code-Blöcke, Listen).
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import html
import re
import sys
import textwrap
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

try:
    import markdown
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher
except ImportError:  # pragma: no cover
    sys.exit("Fehlende Pakete: einrichten.py starten (siehe START_HIER.md).")
except OSError as exc:  # pragma: no cover
    sys.exit(f"PDF-Bibliothek Pango nicht gefunden ({str(exc).strip().splitlines()[0]}).\n{plattform.PANGO_HILFE}")

# --------------------------------------------------------------------------
# Layout-Konstanten (mm)
# --------------------------------------------------------------------------
LINE_MM = 8.5
GRID_MM = 5.0
CONTENT_W_MM = 180.0  # A4 210 mm minus 2 x 15 mm Rand
INK = "#9db4cc"       # Linienfarbe: hell genug, damit Handschrift dominiert
INK_GRID = "#c9d7e6"

def _load_module_titles() -> dict[str, str]:
    titles: dict[str, str] = {
        "DEMO": "Beispielblatt",
    }
    cfg_path = Path(__file__).resolve().parent.parent / "semester_config.json"
    if cfg_path.is_file():
        try:
            import json as _json
            raw = _json.loads(cfg_path.read_text(encoding="utf-8"))
            for m in raw.get("modules", []):
                code = str(m.get("code") or "").strip()
                name = str(m.get("name") or "").strip()
                if code and name:
                    titles[code] = html.escape(name)
        except Exception:
            pass
    return titles


MODULE = _load_module_titles()

PROJEKT = Path(__file__).resolve().parent.parent
BILD_ENDUNGEN = {".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp"}


class NurProjektBilder(URLFetcher):
    """Lässt im PDF nur Bilder aus dem Projekt- bzw. Blattordner zu: kein Internet, keine fremden Dateien."""

    def __init__(self, blatt_ordner: Path) -> None:
        super().__init__(allowed_protocols=("file", "data"), allow_redirects=False)
        self._erlaubt = (PROJEKT, blatt_ordner.resolve())

    def fetch(self, url, headers=None):
        teile = urlsplit(url)
        ok = teile.scheme.lower() == "data"
        if teile.scheme.lower() == "file" and teile.netloc in ("", "localhost"):
            pfad = Path(url2pathname(teile.path)).resolve()  # löst auch Verknüpfungen auf
            ok = pfad.suffix.lower() in BILD_ENDUNGEN and any(pfad.is_relative_to(o) for o in self._erlaubt)
        if not ok:
            print(f"WARNUNG: nicht ins PDF übernommen (nur Bilder aus dem Projektordner erlaubt): {url[:120]}",
                  file=sys.stderr)
            raise ValueError("Quelle nicht erlaubt")
        return super().fetch(url, headers)

SPOILER_PATTERNS = [
    r"^#+\s*(Muster)?l(ö|oe)sung",
    r"\bMusterl(ö|oe)sung\b",
    r"^\s*L(ö|oe)sung\s*:",
]

POINTS_RE = re.compile(r"\((\d+(?:[.,]\d+)?)\s*P\.?\)")
MARKER_RE = re.compile(r"^\s*\[\[(?P<name>[A-ZÄÖÜ/]+)(?P<args>[^\]]*)\]\]\s*$")


# --------------------------------------------------------------------------
# Hilfsfunktionen
# --------------------------------------------------------------------------
def parse_front_matter(text: str) -> tuple[dict, str]:
    meta: dict[str, str] = {}
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip()
            text = parts[2]
    return meta, text


def check_spoilers(text: str, doc_type: str = "klausur") -> list[str]:
    """Prüft auf unerlaubte Lösungshinweise.

    - doc_type == 'loesung': immer erlaubt.
    - doc_type == 'nacharbeit': Inhalte innerhalb [[BEISPIEL]]...[[/BEISPIEL]] erlaubt,
      alles außerhalb weiterhin strikt prüfen.
    - doc_type == 'klausur': alles strikt prüfen ([[BEISPIEL]] nicht erlaubt).
    """
    if doc_type == "loesung":
        return []
    hits = []
    in_example = False
    for i, line in enumerate(text.splitlines(), 1):
        m = MARKER_RE.match(line)
        if m:
            name = m.group("name")
            if doc_type == "nacharbeit":
                if name == "BEISPIEL":
                    in_example = True
                    continue
                if name == "/BEISPIEL":
                    in_example = False
                    continue
                if name in ("STOPP", "FEYNMAN"):
                    continue
            elif doc_type == "klausur" and name in ("BEISPIEL", "STOPP", "FEYNMAN"):
                hits.append(f"Zeile {i}: [[{name}]] ist in einer Klausur nicht erlaubt")
                continue
        if doc_type == "nacharbeit" and in_example:
            continue
        for pat in SPOILER_PATTERNS:
            if re.search(pat, line, flags=re.IGNORECASE):
                hits.append(f"Zeile {i}: {line.strip()}")
                break
    return hits


def to_float(s: str) -> float:
    return float(s.replace(",", "."))


def fmt_pts(p: float) -> str:
    return (f"{p:.1f}".rstrip("0").rstrip(".")).replace(".", ",")


def collect_tasks(body: str) -> list[tuple[str, float]]:
    """Alle '## Aufgabe ...'-Überschriften mit Punkten."""
    tasks = []
    for line in body.splitlines():
        if line.startswith("## ") and not line.startswith("### "):
            m = POINTS_RE.search(line)
            title = POINTS_RE.sub("", line[3:]).strip().rstrip(":")
            tasks.append((title, to_float(m.group(1)) if m else 0.0))
    return tasks


# --------------------------------------------------------------------------
# Antwortfelder
# --------------------------------------------------------------------------
def block_lines(n: int) -> str:
    rows = "".join('<div class="wl"></div>' for _ in range(n))
    return f'<div class="lines">{rows}</div>'


def block_code(n: int) -> str:
    rows = "".join(f'<div class="wl code"><span class="ln">{i}</span></div>'
                   for i in range(1, n + 1))
    return f'<div class="lines code-block">{rows}</div>'


def block_grid(height_mm: float) -> str:
    w, h = CONTENT_W_MM, height_mm
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" '
             f'viewBox="0 0 {w} {h}">']
    x = 0.0
    while x <= w + 0.01:
        parts.append(f'<line x1="{x}" y1="0" x2="{x}" y2="{h}" stroke="{INK_GRID}" stroke-width="0.15"/>')
        x += GRID_MM
    y = 0.0
    while y <= h + 0.01:
        parts.append(f'<line x1="0" y1="{y}" x2="{w}" y2="{y}" stroke="{INK_GRID}" stroke-width="0.15"/>')
        y += GRID_MM
    parts.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="none" stroke="{INK}" stroke-width="0.4"/>')
    parts.append("</svg>")
    return f'<div class="grid">{"".join(parts)}</div>'


def block_table(args: str) -> str:
    if "|" in args:
        cols_s, rows_s = args.split("|", 1)
        rows = int(rows_s.strip() or 5)
    else:
        cols_s, rows = args, 5
    cols = [c.strip() for c in cols_s.split(",") if c.strip()] or ["", ""]
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join("<td></td>" for _ in cols) + "</tr>" for _ in range(rows))
    return f'<table class="fill"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def block_wf(statements: list[str]) -> str:
    rows = []
    for i, s in enumerate(statements, 1):
        inner = markdown.markdown(s, extensions=["extra"])
        inner = re.sub(r"^<p>(.*)</p>$", r"\1", inner.strip(), flags=re.S)
        rows.append(f'<tr><td class="nr">{i}</td><td class="st">{inner}</td>'
                    f'<td class="cb"><span class="box"></span></td>'
                    f'<td class="cb"><span class="box"></span></td></tr>')
    return ('<table class="wf"><thead><tr><th class="nr">#</th><th class="st">Aussage</th>'
            '<th class="cb">w</th><th class="cb">f</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def block_flow(n: int) -> str:
    """n nummerierte leere Kästen, zwei Reihen, Pfeile in Leserichtung (Schlange)."""
    per_row = (n + 1) // 2
    bw, bh, gap = 34.0, 22.0, 10.0
    total_w = per_row * bw + (per_row - 1) * gap
    off = (CONTENT_W_MM - total_w) / 2
    h = 2 * bh + 18
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{CONTENT_W_MM}mm" height="{h}mm" '
           f'viewBox="0 0 {CONTENT_W_MM} {h}">',
           '<defs><marker id="ar" markerWidth="4" markerHeight="4" refX="3.5" refY="2" orient="auto">'
           '<path d="M0,0 L4,2 L0,4 z" fill="#555"/></marker></defs>']
    pos = []
    for i in range(n):
        row = 0 if i < per_row else 1
        col = i if row == 0 else (per_row - 1 - (i - per_row))
        x = off + col * (bw + gap)
        y = 2 + row * (bh + 14)
        pos.append((x, y))
        out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="2" fill="none" '
                   f'stroke="#555" stroke-width="0.4"/>')
        out.append(f'<circle cx="{x + 3.5}" cy="{y + 3.5}" r="2.6" fill="#555"/>')
        out.append(f'<text x="{x + 3.5}" y="{y + 4.6}" font-size="3.2" fill="#fff" '
                   f'text-anchor="middle" font-family="sans-serif">{i + 1}</text>')
    for i in range(n - 1):
        (x1, y1), (x2, y2) = pos[i], pos[i + 1]
        if abs(y1 - y2) < 0.1:
            if x2 > x1:
                a, b = (x1 + bw, y1 + bh / 2), (x2 - 0.8, y2 + bh / 2)
            else:
                a, b = (x1, y1 + bh / 2), (x2 + bw + 0.8, y2 + bh / 2)
        else:
            a, b = (x1 + bw / 2, y1 + bh), (x2 + bw / 2, y2 - 0.8)
        out.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#555" '
                   f'stroke-width="0.4" marker-end="url(#ar)"/>')
    out.append("</svg>")
    return f'<div class="diagram">{"".join(out)}</div>'


def block_feistel(rounds: int) -> str:
    """Klassisches Feistel-Netz: L_{i+1} = R_i, R_{i+1} = L_i XOR F(R_i, K_i)."""
    bw, bh = 40.0, 10.0
    xl, xr = 25.0, CONTENT_W_MM - 25.0 - bw
    fx, fw = (CONTENT_W_MM - 30) / 2, 30.0
    step = 42.0
    h = 8 + rounds * step + bh + 6
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{CONTENT_W_MM}mm" height="{h}mm" '
         f'viewBox="0 0 {CONTENT_W_MM} {h}">',
         '<defs><marker id="fa" markerWidth="4" markerHeight="4" refX="3.5" refY="2" orient="auto">'
         '<path d="M0,0 L4,2 L0,4 z" fill="#555"/></marker></defs>']

    def box(x, y, label):
        s.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="none" stroke="#555" stroke-width="0.4"/>')
        s.append(f'<text x="{x - 2}" y="{y + 6.5}" font-size="3.6" text-anchor="end" '
                 f'font-family="serif" font-style="italic" fill="#333">{label}</text>')

    def line(x1, y1, x2, y2, arrow=True):
        m = ' marker-end="url(#fa)"' if arrow else ""
        s.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#555" stroke-width="0.4"{m}/>')

    y = 4.0
    for r in range(rounds):
        box(xl, y, f"L{r}")
        box(xr, y, f"R{r}")
        fy = y + bh + 8
        cx_l, cx_r = xl + bw / 2, xr + bw / 2
        # F-Box
        s.append(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{bh}" fill="none" stroke="#555" stroke-width="0.4"/>')
        s.append(f'<text x="{fx + fw / 2}" y="{fy + 6.5}" font-size="4" text-anchor="middle" font-family="serif">F</text>')
        # Schlüssel
        s.append(f'<rect x="{fx + 6}" y="{fy - 7}" width="{fw - 12}" height="5.5" fill="none" stroke="#999" stroke-width="0.3"/>')
        s.append(f'<text x="{fx + 4}" y="{fy - 2.8}" font-size="3.2" text-anchor="end" font-family="serif" font-style="italic">K{r + 1}</text>')
        line(fx + fw / 2, fy - 1.5, fx + fw / 2, fy - 0.6)
        # R -> F
        line(cx_r, y + bh, cx_r, fy + bh / 2, arrow=False)
        line(cx_r, fy + bh / 2, fx + fw + 0.8, fy + bh / 2)
        # XOR auf linker Seite
        xo_y = fy + bh / 2
        s.append(f'<circle cx="{cx_l}" cy="{xo_y}" r="3" fill="none" stroke="#555" stroke-width="0.4"/>')
        line(cx_l - 3, xo_y, cx_l + 3, xo_y, arrow=False)
        line(cx_l, xo_y - 3, cx_l, xo_y + 3, arrow=False)
        line(fx, fy + bh / 2, cx_l + 3.8, xo_y)
        line(cx_l, y + bh, cx_l, xo_y - 3.8)
        # Kreuzung zur nächsten Runde
        ny = y + step
        line(cx_l, xo_y + 3, cx_l, xo_y + 7, arrow=False)
        line(cx_l, xo_y + 7, cx_r, ny - 0.8)
        line(cx_r, fy + bh / 2, cx_r, xo_y + 7, arrow=False)
        line(cx_r, xo_y + 7, cx_l, ny - 0.8)
        y = ny
    box(xl, y, f"L{rounds}")
    box(xr, y, f"R{rounds}")
    s.append("</svg>")
    return f'<div class="diagram">{"".join(s)}</div>'


def _wrap(text: str, width: int) -> list[str]:
    return textwrap.wrap(text, width=width, break_long_words=True) or [""]


def parse_epk(lines: list[str]) -> tuple[dict, list]:
    """Knoten 'ID: Text' (E=Ereignis, F=Funktion, K=Konnektor, O=Org.-Einheit),
    Kanten 'A -> B' (Kontrollfluss) oder 'A -- B' (Zuordnung, z. B. Org.-Einheit)."""
    nodes: dict[str, tuple[str, str]] = {}
    edges: list[tuple[str, str, bool]] = []
    for raw in lines:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^(\S+)\s*(->|--)\s*(\S+)$", s)
        if m:
            edges.append((m.group(1), m.group(3), m.group(2) == "->"))
            continue
        m = re.match(r"^([A-Za-z]\w*)\s*:\s*(.+)$", s)
        if m:
            nid, text = m.group(1), m.group(2).strip()
            kind = nid[0].upper()
            if kind not in "EFKO":
                raise ValueError(f"EPK: Knoten-ID muss mit E/F/K/O beginnen: {nid}")
            nodes[nid] = (kind, text)
            continue
        raise ValueError(f"EPK: Zeile nicht verstanden: {s}")
    for a, b, _ in edges:
        for n in (a, b):
            if n not in nodes:
                raise ValueError(f"EPK: Kante verweist auf unbekannten Knoten {n}")
    return nodes, edges


def block_epk(lines: list[str]) -> str:
    """Einfaches Schichten-Layout (Sugiyama-light) für EPKs, ohne Graphviz."""
    nodes, edges = parse_epk(lines)
    flow = [(a, b) for a, b, d in edges if d and nodes[a][0] != "O" and nodes[b][0] != "O"]
    assoc = [(a, b) for a, b, d in edges if not d or nodes[a][0] == "O" or nodes[b][0] == "O"]
    main = [n for n in nodes if nodes[n][0] != "O"]

    # Zyklen brechen (Rücksprünge, z. B. Nacharbeit-Schleifen)
    succ = {n: [] for n in main}
    for a, b in flow:
        succ[a].append(b)
    state, back = {}, set()

    def dfs(u):
        state[u] = 1
        for v in succ[u]:
            if state.get(v) == 1:
                back.add((u, v))
            elif v not in state:
                dfs(v)
        state[u] = 2

    indeg = {n: 0 for n in main}
    for a, b in flow:
        indeg[b] += 1
    for n in [n for n in main if indeg[n] == 0] + main:
        if n not in state:
            dfs(n)
    dag = [(a, b) for a, b in flow if (a, b) not in back]

    # Schichten: längster Pfad
    layer = {n: 0 for n in main}
    for _ in range(len(main)):
        changed = False
        for a, b in dag:
            if layer[b] < layer[a] + 1:
                layer[b] = layer[a] + 1
                changed = True
        if not changed:
            break

    # Dummy-Knoten für lange Kanten
    segs: list[tuple[str, str]] = []
    chains: dict[tuple[str, str], list[str]] = {}
    dummy_i = 0
    for a, b in dag:
        prev, chain = a, [a]
        for L in range(layer[a] + 1, layer[b]):
            d = f"__d{dummy_i}"
            dummy_i += 1
            layer[d] = L
            segs.append((prev, d))
            chain.append(d)
            prev = d
        segs.append((prev, b))
        chain.append(b)
        chains[(a, b)] = chain

    nlayers = max(layer.values(), default=0) + 1
    order: list[list[str]] = [[] for _ in range(nlayers)]
    seen = set()
    for n in list(main) + [d for d in layer if d.startswith("__d")]:
        if n not in seen:
            order[layer[n]].append(n)
            seen.add(n)
    preds = {n: [] for n in layer}
    succs = {n: [] for n in layer}
    for a, b in segs:
        preds[b].append(a)
        succs[a].append(b)

    for _ in range(4):  # Barycenter-Sweeps gegen Kreuzungen
        for L in range(1, nlayers):
            pos = {n: i for i, n in enumerate(order[L - 1])}
            order[L].sort(key=lambda n: sum(pos[p] for p in preds[n]) / len(preds[n]) if preds[n] else 1e9)
        for L in range(nlayers - 2, -1, -1):
            pos = {n: i for i, n in enumerate(order[L + 1])}
            order[L].sort(key=lambda n: sum(pos[s] for s in succs[n]) / len(succs[n]) if succs[n] else 1e9)

    # Organisationseinheiten rechts neben "ihre" Funktion
    org_of: dict[str, list[str]] = {}
    for a, b in assoc:
        o, f = (a, b) if nodes[a][0] == "O" else (b, a)
        if nodes[o][0] == "O" and f in layer:
            org_of.setdefault(f, []).append(o)
    placed_orgs = set()
    for L in range(nlayers):
        new = []
        for n in order[L]:
            new.append(n)
            for o in org_of.get(n, []):
                if o not in placed_orgs:
                    layer[o] = L
                    new.append(o)
                    placed_orgs.add(o)
        order[L] = new

    # Maße
    W = {"E": 40.0, "F": 40.0, "K": 9.0, "O": 32.0, "D": 0.0}
    H = {"E": 13.0, "F": 13.0, "K": 9.0, "O": 11.0, "D": 0.0}
    GAP_X, ROW = 8.0, 24.0

    def kind(n):
        return "D" if n.startswith("__d") else nodes[n][0]

    x: dict[str, float] = {}
    for L in range(nlayers):
        cur = 0.0
        for n in order[L]:
            w = max(W[kind(n)], 2.0)
            x[n] = cur + w / 2
            cur += w + GAP_X
    # Ausrichtung an Vorgängern (gerade Ketten)
    for _ in range(3):
        for L in range(1, nlayers):
            want = {n: (sum(x[p] for p in preds[n]) / len(preds[n]) if preds.get(n) else x[n]) for n in order[L]}
            for n in order[L]:
                if kind(n) == "O":
                    f = next((f for f, os_ in org_of.items() if n in os_), None)
                    if f:
                        want[n] = want.get(f, x[f]) + W[kind(f)] / 2 + GAP_X + W["O"] / 2
            prev_right = -1e9
            for n in order[L]:
                w = max(W[kind(n)], 2.0)
                x[n] = max(want[n], prev_right + GAP_X + w / 2)
                prev_right = x[n] + w / 2
    xs = [x[n] - max(W[kind(n)], 2) / 2 for n in x] + [x[n] + max(W[kind(n)], 2) / 2 for n in x]
    minx = min(xs)
    for n in x:
        x[n] -= minx - 2
    width = max(xs) - minx + 4
    height = nlayers * ROW + 2
    y = {n: 2 + layer[n] * ROW + H["F"] / 2 for n in x}
    for a, b in back:
        width = max(width, max(x[a] + W[kind(a)] / 2, x[b] + W[kind(b)] / 2) + 14)

    scale =min(1.0, CONTENT_W_MM / width, 235.0 / height)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width * scale:.1f}mm" '
           f'height="{height * scale:.1f}mm" viewBox="0 0 {width:.1f} {height:.1f}">',
           '<defs><marker id="ea" markerWidth="4" markerHeight="4" refX="3.6" refY="2" orient="auto">'
           '<path d="M0,0 L4,2 L0,4 z" fill="#444"/></marker></defs>']

    def top(n):
        return (x[n], y[n] - H[kind(n)] / 2 - (0.6 if kind(n) != "D" else 0))

    def bottom(n):
        return (x[n], y[n] + H[kind(n)] / 2)

    for (a, b), chain in chains.items():
        pts = [bottom(chain[0])] + [(x[d], y[d]) for d in chain[1:-1]] + [top(chain[-1])]
        p = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        out.append(f'<polyline points="{p}" fill="none" stroke="#444" stroke-width="0.4" marker-end="url(#ea)"/>')
    for a, b in back:  # Rücksprung: Bogen rechts außen
        (x1, y1), (x2, y2) = (x[a] + W[kind(a)] / 2, y[a]), (x[b] + W[kind(b)] / 2 + 0.6, y[b])
        bx = max(x1, x2) + 10
        out.append(f'<path d="M{x1:.1f},{y1:.1f} C{bx:.1f},{y1:.1f} {bx:.1f},{y2:.1f} {x2:.1f},{y2:.1f}" '
                   f'fill="none" stroke="#444" stroke-width="0.4" stroke-dasharray="1.5,1" marker-end="url(#ea)"/>')
    for a, b in assoc:
        if a in x and b in x:
            l, r = (a, b) if x[a] < x[b] else (b, a)
            out.append(f'<line x1="{x[l] + W[kind(l)] / 2:.1f}" y1="{y[l]:.1f}" '
                       f'x2="{x[r] - W[kind(r)] / 2:.1f}" y2="{y[r]:.1f}" stroke="#444" stroke-width="0.4"/>')

    for n in x:
        k = kind(n)
        if k == "D":
            continue
        cx, cy, w, h = x[n], y[n], W[k], H[k]
        text = nodes[n][1]
        if k == "E":
            pts = [(cx - w / 2 + 3, cy - h / 2), (cx + w / 2 - 3, cy - h / 2), (cx + w / 2, cy),
                   (cx + w / 2 - 3, cy + h / 2), (cx - w / 2 + 3, cy + h / 2), (cx - w / 2, cy)]
            out.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" '
                       f'fill="#f4dcef" stroke="#7a3d6e" stroke-width="0.4"/>')
        elif k == "F":
            out.append(f'<rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}" rx="2.5" '
                       f'fill="#dcefd8" stroke="#3d6e3f" stroke-width="0.4"/>')
        elif k == "O":
            out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{w / 2}" ry="{h / 2}" '
                       f'fill="#fff6cc" stroke="#8a7a2a" stroke-width="0.4"/>')
        if k == "K":
            sym = {"XOR": "XOR", "OR": "∨", "ODER": "∨", "AND": "∧", "UND": "∧"}.get(text.upper(), text)
            out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{w / 2}" fill="#fff" stroke="#444" stroke-width="0.4"/>')
            fs = 2.4 if len(sym) > 1 else 4.2
            out.append(f'<text x="{cx:.1f}" y="{cy + fs * 0.35:.1f}" font-size="{fs}" text-anchor="middle" '
                       f'font-family="DejaVu Sans, sans-serif">{html.escape(sym)}</text>')
            continue
        tl = _wrap(text, 22 if k != "O" else 18)[:3]
        fs = 2.9
        y0 = cy - (len(tl) - 1) * fs * 0.6 + fs * 0.35
        for i, t in enumerate(tl):
            out.append(f'<text x="{cx:.1f}" y="{y0 + i * fs * 1.2:.1f}" font-size="{fs}" text-anchor="middle" '
                       f'font-family="DejaVu Sans, sans-serif">{html.escape(t)}</text>')
    out.append("</svg>")
    return f'<div class="diagram epk">{"".join(out)}</div>'


def block_image(args: str, base: Path) -> str:
    parts = args.split()
    if not parts:
        return '<p class="warn">[[BILD]] ohne Dateipfad</p>'
    src = (base / parts[0]).resolve()
    w = parts[1] if len(parts) > 1 else "120"
    return f'<div class="diagram"><img src="{src.as_uri()}" style="width:{w}mm"></div>'


def block_example(title: str, lines: list[str], base: Path) -> str:
    """Gerahmtes Lösungsbeispiel (Worked Example) für Nacharbeitsblätter."""
    inner_html = render_body("\n".join(lines), base)
    heading = html.escape(title or "Muster-Durchgang")
    return (
        f'<section class="example">'
        f'<div class="ex-head">Lösungsbeispiel · {heading}</div>'
        f'<div class="ex-body">{inner_html}</div>'
        f'</section>'
    )


def block_feynman(title: str, lines: list[str], base: Path) -> str:
    """Kompakte Feynman-Empfehlung (3–5 Min.) am Ende eines Nacharbeitsblatts."""
    inner_html = render_body("\n".join(lines), base)
    heading = html.escape(title or "Feynman-Empfehlung (3–5 Min.)")
    return (
        f'<section class="feynman">'
        f'<div class="feyn-head">{heading}</div>'
        f'<div class="feyn-body">{inner_html}</div>'
        f'</section>'
    )


def block_confidence() -> str:
    """Metakognitions-/Kalibrierungszeile vor dem Blick ins Lösungsblatt."""
    return (
        '<div class="conf">'
        '<span><strong>Vor Lösungskontrolle:</strong>'
        '<span class="cbox"></span> geraten'
        '<span class="cbox"></span> unsicher'
        '<span class="cbox"></span> sicher'
        '</span>'
        '<span><strong>Selbstcheck:</strong> _____ / _____ P.</span>'
        '</div>'
    )


def block_stop(text: str, has_solution: bool = False) -> str:
    """Unübersehbarer Zwischen-Stopp für sofortige Lösungskontrolle (nur Nacharbeit)."""
    msg = text.strip() or (
        "JETZT Lösungsblatt für diesen Block prüfen, Fehler abhaken & verstehen – "
        "erst danach weiter zu Stufe 3!"
    )
    jump = (
        '<br><a class="jump-sol" href="#loesung-anhang">'
        '&rarr; Direkt zum L&ouml;sungs- &amp; Pr&uuml;fblatt am Ende dieses PDFs springen'
        '</a>'
        if has_solution
        else ""
    )
    return f'<div class="stop-banner"><strong>STOPP · Sofort-Kontrolle:</strong> {html.escape(msg)}{jump}</div>'


def block_checkboxes(items: list[str]) -> str:
    """Abhak-Liste mit Kästchen für Kernpunkte und Abschluss-Checklisten."""
    lis = []
    for s in items:
        inner = markdown.markdown(s, extensions=["extra"])
        inner = re.sub(r"^<p>(.*)</p>$", r"\1", inner.strip(), flags=re.S)
        lis.append(f'<li><span class="cbox"></span><span>{inner}</span></li>')
    return f'<ul class="chk">{"".join(lis)}</ul>'


# --------------------------------------------------------------------------
# Markdown -> HTML mit Markern
# --------------------------------------------------------------------------
def heading_points(html_text: str) -> str:
    """'(12 P.)' in Überschriften durch Punktekasten '__ / 12' ersetzen."""
    def repl(m):
        tag, inner = m.group(1), m.group(2)
        pm = POINTS_RE.search(inner)
        if not pm:
            return m.group(0)
        title = POINTS_RE.sub("", inner).strip()
        pts = fmt_pts(to_float(pm.group(1)))
        return (f'<{tag} class="task"><span class="t">{title}</span>'
                f'<span class="pts"><span class="got"></span>/ {pts} P.</span></{tag}>')
    return re.sub(r"<(h[23])>(.*?)</\1>", repl, html_text, flags=re.S)


def render_body(body: str, base: Path, has_solution: bool = False) -> str:
    out: list[str] = []
    buf: list[str] = []
    lines = body.splitlines()
    i = 0

    def flush():
        if buf:
            md = markdown.markdown("\n".join(buf), extensions=["extra", "sane_lists"])
            out.append(heading_points(md))
            buf.clear()

    while i < len(lines):
        m = MARKER_RE.match(lines[i])
        if not m:
            buf.append(lines[i])
            i += 1
            continue
        flush()
        name, args = m.group("name"), m.group("args").strip()
        if name == "LINIEN":
            out.append(block_lines(int(args or 6)))
        elif name == "CODE":
            out.append(block_code(int(args or 8)))
        elif name == "KARO":
            out.append(block_grid(float(args or 100)))
        elif name == "TABELLE":
            out.append(block_table(args))
        elif name == "ABLAUF":
            out.append(block_flow(int(args or 8)))
        elif name == "FEISTEL":
            out.append(block_feistel(int(args or 2)))
        elif name == "EPK":
            block = []
            i += 1
            while i < len(lines) and not MARKER_RE.match(lines[i]):
                block.append(lines[i])
                i += 1
            out.append(block_epk(block))
        elif name == "BILD":
            out.append(block_image(args, base))
        elif name == "SEITENUMBRUCH":
            out.append('<div class="pb"></div>')
        elif name == "WF":
            stmts = []
            i += 1
            while i < len(lines) and not MARKER_RE.match(lines[i]):
                s = lines[i].strip()
                if s.startswith(("- ", "* ")):
                    stmts.append(s[2:].strip())
                elif s and stmts:
                    stmts[-1] += " " + s
                i += 1
            out.append(block_wf(stmts))
            # schließendes [[/WF]] überspringen
        elif name == "BEISPIEL":
            block = []
            i += 1
            while i < len(lines):
                sub = MARKER_RE.match(lines[i])
                if sub and sub.group("name") == "/BEISPIEL":
                    break
                block.append(lines[i])
                i += 1
            out.append(block_example(args, block, base))
        elif name == "FEYNMAN":
            block = []
            i += 1
            while i < len(lines):
                sub = MARKER_RE.match(lines[i])
                if sub and sub.group("name") == "/FEYNMAN":
                    break
                block.append(lines[i])
                i += 1
            out.append(block_feynman(args, block, base))
        elif name == "SICHERHEIT":
            out.append(block_confidence())
        elif name == "STOPP":
            out.append(block_stop(args, has_solution))
        elif name == "CHECKBOXEN":
            items = []
            i += 1
            while i < len(lines) and not MARKER_RE.match(lines[i]):
                s = lines[i].strip()
                if s.startswith(("- ", "* ")):
                    items.append(s[2:].strip())
                elif s and items:
                    items[-1] += " " + s
                i += 1
            out.append(block_checkboxes(items))
        elif name in ("/WF", "/EPK", "/BEISPIEL", "/FEYNMAN", "/CHECKBOXEN"):
            pass
        else:
            out.append(f'<p class="warn">Unbekannter Marker: [[{html.escape(name)}]]</p>')
        i += 1
    flush()
    return "\n".join(out)


def _due_text(meta: dict) -> str:
    due = meta.get("machen_am", "").strip()
    if not due:
        return ""
    slot = meta.get("tageszeit", "").strip()
    return f"{due} ({slot})" if slot else due


def cover(meta: dict, tasks: list[tuple[str, float]]) -> str:
    total = sum(p for _, p in tasks)
    rows = "".join(f"<tr><td>{html.escape(t)}</td><td class='c'>{fmt_pts(p)}</td><td></td></tr>"
                   for t, p in tasks)
    due = _due_text(meta)
    due_span = f"<span><strong>Machen am: {html.escape(due)}</strong></span>" if due else ""
    return f"""
<header class="cover">
  <div class="kicker">Modul {meta.get('modul', '')} · {MODULE.get(meta.get('modul', ''), '')}</div>
  <h1>{html.escape(meta.get('klausur', ''))} – {html.escape(meta.get('titel', 'Übungsklausur'))}</h1>
  <div class="meta">
    <span>Datum: {html.escape(meta.get('datum', ''))}</span>
    {due_span}
    <span>Bearbeitungszeit: {html.escape(meta.get('dauer', '45'))} Min.</span>
    <span>Start: ____:____</span><span>Ende: ____:____</span>
  </div>
  <table class="score">
    <thead><tr><th>Aufgabe</th><th class="c">max.</th><th class="c">erreicht</th></tr></thead>
    <tbody>{rows}</tbody>
    <tfoot><tr><td>Summe</td><td class="c">{fmt_pts(total)}</td><td></td></tr></tfoot>
  </table>
</header>"""


def cover_nacharbeit(meta: dict, has_solution: bool = False) -> str:
    modul = meta.get("modul", "")
    fehler = meta.get("fehler", "").strip()
    fehler_span = f"<span>Fokus-Fehler: {html.escape(fehler)}</span>" if fehler else ""
    vorholen = meta.get("vorholen", "").strip()
    vorholen_span = f"<span>Vorholen: <strong>{html.escape(vorholen)}</strong></span>" if vorholen else ""
    due = _due_text(meta)
    due_span = f"<span><strong>Machen am: {html.escape(due)}</strong></span>" if due else ""
    step3 = (
        "3. STOPP: sofort im L&ouml;sungsteil am Ende dieses PDFs pr&uuml;fen"
        if has_solution
        else "3. STOPP: sofort L&ouml;sung pr&uuml;fen"
    )
    return f"""
<header class="cover">
  <div class="kicker">Modul {html.escape(modul)} · {MODULE.get(modul, '')} · Nacharbeit (Papier)</div>
  <h1>{html.escape(meta.get('klausur', 'Nacharbeit'))} – {html.escape(meta.get('titel', 'Übungsblatt'))}</h1>
  <div class="meta">
    <span>Datum: {html.escape(meta.get('datum', ''))}</span>
    {due_span}
    <span>Zielzeit: {html.escape(meta.get('dauer', '45'))} Min.</span>
    {fehler_span}
    {vorholen_span}
  </div>
  <div class="steps">1. Vokabel-Warmup (RemNote) &rarr; 2. Beispiel, Stufe 1 (Gef&uuml;hrt) &amp; Stufe 2 (Blind) l&ouml;sen &rarr; {step3} &rarr; 4. Stufe 3 (Best&auml;tigung) sauber aus dem Kopf l&ouml;sen</div>
</header>"""


def cover_loesung(meta: dict) -> str:
    modul = meta.get("modul", "")
    fehler = meta.get("fehler", "").strip()
    fehler_span = f"<span>Fokus-Fehler: {html.escape(fehler)}</span>" if fehler else ""
    vorholen = meta.get("vorholen", "").strip()
    vorholen_span = f"<span>Vorholen: <strong>{html.escape(vorholen)}</strong></span>" if vorholen else ""
    due = _due_text(meta)
    due_span = f"<span><strong>Machen am: {html.escape(due)}</strong></span>" if due else ""
    return f"""
<header class="cover">
  <div class="kicker">Modul {html.escape(modul)} · {MODULE.get(modul, '')} · Lösungs- &amp; Prüfblatt</div>
  <h1>{html.escape(meta.get('klausur', 'Nacharbeit'))} – {html.escape(meta.get('titel', 'Musterlösungen'))}</h1>
  <div class="meta">
    <span>Datum: {html.escape(meta.get('datum', ''))}</span>
    {due_span}
    {fehler_span}
    {vorholen_span}
  </div>
  <div class="sol-banner">Erst nach eigenem handschriftlichem Versuch aufschlagen! Jeden Kernpunkt einzeln abhaken – fehlt ein Kernpunkt, zählt das Kriterium nicht.</div>
</header>"""


CSS = f"""
@page {{
  size: A4; margin: 15mm 15mm 16mm 15mm;
  @bottom-left {{ content: string(kid); font: 8pt sans-serif; color: #888; }}
  @bottom-right {{ content: "Seite " counter(page) " / " counter(pages); font: 8pt sans-serif; color: #888; }}
}}
html {{ font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif; font-size: 10.5pt; color: #222; }}
.cover {{ string-set: kid attr(data-kid); margin-bottom: 6mm; }}
.kicker {{ font-size: 8.5pt; color: #666; letter-spacing: .03em; }}
h1 {{ font-size: 16pt; margin: 1mm 0 3mm; }}
.meta {{ display: flex; flex-wrap: wrap; gap: 2mm 6mm; font-size: 9.5pt; color: #444; margin-bottom: 4mm; }}
table.score {{ border-collapse: collapse; width: 110mm; font-size: 9.5pt; }}
table.score th, table.score td {{ border: 0.3mm solid #999; padding: 1.6mm 2.5mm; }}
table.score td:last-child {{ width: 24mm; }}
table.score tfoot td {{ font-weight: bold; }}
.c {{ text-align: center; }}
h2.task, h3.task {{ display: flex; justify-content: space-between; align-items: baseline; }}
h2 {{ font-size: 13pt; border-bottom: 0.4mm solid #333; padding-bottom: 1mm; margin: 7mm 0 3mm;
      break-after: avoid; }}
h3 {{ font-size: 11pt; margin: 5mm 0 2mm; break-after: avoid; }}
.pts {{ font-size: 9.5pt; font-weight: normal; white-space: nowrap; }}
.pts .got {{ display: inline-block; width: 14mm; height: 7mm; border: 0.3mm solid #555;
             vertical-align: middle; margin-right: 1.5mm; }}
p, ul, ol {{ margin: 1.5mm 0; line-height: 1.4; }}
code {{ font-family: "DejaVu Sans Mono", monospace; font-size: 9.5pt; }}
pre {{ background: #f4f6f8; padding: 2mm 3mm; font-size: 9pt; break-inside: avoid; }}
table {{ border-collapse: collapse; margin: 2mm 0; }}
th, td {{ border: 0.3mm solid #aaa; padding: 1.2mm 2mm; font-size: 9.5pt; }}
th {{ background: #eef2f6; }}
.lines {{ margin: 2mm 0 4mm; }}
.wl {{ height: {LINE_MM}mm; border-bottom: 0.25mm solid {INK}; position: relative; }}
.wl.code {{ border-left: 0.25mm solid {INK_GRID}; margin-left: 7mm; }}
.wl .ln {{ position: absolute; left: -7mm; bottom: 1mm; width: 5.5mm; text-align: right;
           font: 7pt "DejaVu Sans Mono", monospace; color: #aaa; }}
.code-block {{ break-inside: avoid; }}
.grid {{ margin: 2mm 0 4mm; break-inside: avoid; line-height: 0; }}
.diagram {{ margin: 3mm 0 4mm; break-inside: avoid; line-height: 0; }}
table.fill {{ width: 100%; break-inside: avoid; }}
table.fill td {{ height: {LINE_MM + 1.5}mm; }}
table.wf {{ width: 100%; }}
table.wf tr {{ break-inside: avoid; }}
table.wf td {{ padding: 2.2mm 2mm; vertical-align: middle; }}
table.wf .nr {{ width: 7mm; text-align: center; color: #666; }}
table.wf .cb {{ width: 14mm; text-align: center; }}
.box {{ display: inline-block; width: 8mm; height: 8mm; border: 0.4mm solid #444; border-radius: 1mm; }}
.pb {{ break-after: page; }}
.warn {{ color: #b00; font-weight: bold; }}
.steps, .sol-banner {{
  font-size: 8.8pt; line-height: 1.35; border-left: 1mm solid #4a6b8a;
  background: #f4f7fa; padding: 2mm 3mm; margin-bottom: 4mm; break-inside: avoid;
}}
.sol-banner {{ border-left-color: #8a5a2b; background: #fbf6f0; }}
.stop-banner {{
  font-size: 9.2pt; line-height: 1.35; border: 0.45mm solid #b53d2e; border-left: 1.8mm solid #b53d2e;
  background: #fdf3f2; color: #5c1911; padding: 2.2mm 3.2mm; margin: 3mm 0 4mm;
  border-radius: 1mm; break-inside: avoid;
}}
.jump-sol {{
  display: inline-block; margin-top: 1mm; color: #8c2318; font-weight: bold; text-decoration: underline;
}}
.example {{
  border: 0.4mm solid #5b7896; background: #f7f9fc; padding: 3mm 4mm;
  margin: 3mm 0 4mm; border-radius: 1mm;
}}
.ex-head {{
  font-weight: bold; font-size: 9.8pt; color: #2b4764;
  border-bottom: 0.3mm solid #c5d4e3; padding-bottom: 1.2mm; margin-bottom: 2mm;
  break-after: avoid;
}}
.example pre {{ background: #fff; border: 0.25mm solid #d5dfe9; }}
.feynman {{
  border: 0.4mm solid #2c6e63; background: #f3faf8; padding: 3mm 4mm;
  margin: 3mm 0 4mm; border-radius: 1mm; break-inside: avoid;
}}
.feyn-head {{
  font-weight: bold; font-size: 9.8pt; color: #1d5249;
  border-bottom: 0.3mm solid #b7dcd4; padding-bottom: 1.2mm; margin-bottom: 2mm;
  break-after: avoid;
}}
.conf {{
  display: flex; justify-content: space-between; align-items: center;
  border: 0.3mm solid {INK}; background: #fafbfd; padding: 1.8mm 3mm;
  margin: 2mm 0 5mm; font-size: 8.8pt; break-inside: avoid;
}}
.cbox {{
  display: inline-block; width: 3.6mm; height: 3.6mm; border: 0.35mm solid #444;
  vertical-align: -0.5mm; margin: 0 1mm 0 2.5mm; flex-shrink: 0;
}}
ul.chk {{ list-style: none; padding-left: 0; margin: 2mm 0 4mm; }}
ul.chk li {{ display: flex; align-items: flex-start; gap: 2.2mm; margin: 1.2mm 0; break-inside: avoid; }}
ul.chk .cbox {{ margin: 0.8mm 0 0 0; }}
"""


def build(
    md_path: Path,
    pdf_path: Path,
    allow_spoilers: bool = False,
    with_loesung: str | None = None,
    no_loesung: bool = False,
) -> Path:
    raw = md_path.read_text(encoding="utf-8")
    meta, body = parse_front_matter(raw)
    doc_type = meta.get("typ", "klausur").strip().lower()

    spoilers = check_spoilers(body, doc_type)
    if spoilers and not allow_spoilers:
        sys.exit("ABBRUCH – mögliche Lösungen in aufgaben.md gefunden:\n  " + "\n  ".join(spoilers)
                 + "\n(Lösungen gehören in loesung.md. Mit --allow-spoilers erzwingen.)")

    if not meta.get("modul"):
        codes_pat = "|".join(re.escape(k) for k in sorted(MODULE.keys(), key=len, reverse=True))
        m = re.search(rf"({codes_pat})", str(md_path.resolve())) if codes_pat else None
        meta["modul"] = m.group(1) if m else ""
    tasks = collect_tasks(body)
    total = sum(p for _, p in tasks)
    if "punkte" in meta and abs(to_float(meta["punkte"]) - total) > 0.01:
        print(f"WARNUNG: Kopf sagt {meta['punkte']} P., Aufgaben ergeben {fmt_pts(total)} P.",
              file=sys.stderr)

    solution_html = ""
    has_solution = False
    if doc_type == "nacharbeit" and not no_loesung:
        loesung_path = Path(with_loesung) if with_loesung else (md_path.parent / "nacharbeit_loesung.md")
        if loesung_path.is_file():
            l_raw = loesung_path.read_text(encoding="utf-8")
            l_meta, l_body = parse_front_matter(l_raw)
            if not l_meta.get("modul"):
                l_meta["modul"] = meta.get("modul", "")
            has_solution = True
            solution_html = (
                '<div class="pb"></div>'
                '<section id="loesung-anhang" class="sol-appendix">'
                f'{cover_loesung(l_meta)}'
                f'{render_body(l_body, loesung_path.parent)}'
                '</section>'
            )

    if doc_type == "nacharbeit":
        header_html = cover_nacharbeit(meta, has_solution)
    elif doc_type == "loesung":
        header_html = cover_loesung(meta)
    else:
        header_html = cover(meta, tasks)

    kid = f"{meta.get('modul', '')} · {meta.get('klausur', '')} · {meta.get('datum', '')}"
    doc = f"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<style>{CSS}</style></head><body>
{header_html.replace('class="cover"', f'class="cover" data-kid="{html.escape(kid)}"', 1)}
{render_body(body, md_path.parent, has_solution)}
{solution_html}
</body></html>"""
    HTML(string=doc, base_url=str(md_path.parent), url_fetcher=NurProjektBilder(md_path.parent)).write_pdf(pdf_path)
    suffix = " inkl. Lösungsteil" if has_solution else ""
    print(f"OK: {pdf_path}  ({len(tasks)} Aufgaben, {fmt_pts(total)} Punkte{suffix})")
    return pdf_path


def main() -> None:
    ap = argparse.ArgumentParser(description="Tablet-PDF aus aufgaben.md erzeugen")
    ap.add_argument("ziel", help="Klausurordner (mit aufgaben.md) oder Pfad zu einer .md-Datei")
    ap.add_argument("--out", help="Ausgabe-PDF (Standard: aufgaben_tablet.pdf im Ordner)")
    ap.add_argument("--allow-spoilers", action="store_true", help="Spoiler-Prüfung überspringen")
    ap.add_argument("--with-loesung", help="Optionaler Pfad zu nacharbeit_loesung.md (Standard: im selben Ordner)")
    ap.add_argument("--no-loesung", action="store_true", help="Nacharbeit ohne eingebetteten Lösungsteil bauen")
    a = ap.parse_args()

    p = Path(a.ziel)
    md = p / "aufgaben.md" if p.is_dir() else p
    if not md.exists():
        sys.exit(f"Nicht gefunden: {md}")
    out = Path(a.out) if a.out else (md.parent / "aufgaben_tablet.pdf" if p.is_dir()
                                     else md.with_suffix(".pdf"))
    build(md, out, a.allow_spoilers, a.with_loesung, a.no_loesung)


if __name__ == "__main__":
    main()
