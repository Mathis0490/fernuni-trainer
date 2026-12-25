#!/usr/bin/env python3
"""
prognose.py – erwartete Klausurpunkte je Modul aus Klausurgewicht × Beherrschung (modulunabhängig).

    Prognose = Σ_Thema (Klausurgewicht × Beherrschung)
    - Klausurgewicht: Spalte `Anteil` (Durchschnitt der Punktanteile, %) in
      <Modul>/00_start/altklausur_statistik.md, Abschnitt 2 (Tabelle mit Spalten `ID` und `Anteil`)
      → erwartete Punkte = Anteil / 100 × exam_points.
    - Beherrschung: Mittel der letzten 2 Ergebnisse je Thema (Prozent), aus
        * Punktetabellen in <Modul>/02_klausuren/*/korrektur.md (Spalten `Aufgabe | ID | … | Erreicht | Max.`;
          mehrere IDs in einer Zeile teilen sich das Ergebnis),
        * W1/W2/W3-Zellen in <Modul>/01_status/lernblock_log.md (`WXX (YYYY-MM-DD): a / b P. (p %)`).
      Nie geprüfte Themen zählen mit 0 % („ungeprüft“).
    - Möglicher Punktgewinn je Thema = Klausurgewicht × (1 − Beherrschung).
    - Mit --profil: Einteilung Kern/Basis/Rand laut `zielprofil` (kommandos/zielprofile.md).

Aufruf:
    .venv/bin/python 00_tools/prognose.py [--profil]
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "semester_config.json"
EINTRAG_RE = re.compile(r"\b([WK]\d+)\s*\((\d{4}-\d{2}-\d{2})\)[^·]*?\((\d+(?:[.,]\d+)?)\s*%\)")
ID_RE = re.compile(r"[A-Za-z]+\d+")
# Zielprofil → (Kern bis, Basis bis) als kumulierter Anteil der erwarteten Punkte (Faustregel)
PROFIL_GRENZEN = {1: (1.0, 1.0), 2: (0.80, 0.95), 3: (0.65, 0.85)}


def _zahl(text: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", text.replace("*", ""))
    return float(m.group(0).replace(",", ".")) if m else None


def _zellen(zeile: str) -> list[str]:
    return [c.strip() for c in zeile.strip().strip("|").split("|")]


def gewichte(modul_dir: Path, exam_points: float) -> dict[str, dict[str, Any]]:
    """{ID: {"e": erwartete Punkte, "name": Thema}} aus altklausur_statistik.md (Spalten per Kopfzeile)."""
    f = modul_dir / "00_start" / "altklausur_statistik.md"
    if not f.exists():
        return {}
    out: dict[str, dict[str, Any]] = {}
    lines = f.read_text(encoding="utf-8").split("\n")
    for i, l in enumerate(lines):
        if not l.startswith("|"):
            continue
        kopf = [c.lower() for c in _zellen(l)]
        if "id" not in kopf or "anteil" not in kopf:
            continue
        i_id, i_ant = kopf.index("id"), kopf.index("anteil")
        i_name = kopf.index("thema") if "thema" in kopf else None
        for zeile in lines[i + 2:]:
            if not zeile.startswith("|"):
                break
            c = _zellen(zeile)
            if len(c) <= max(i_id, i_ant) or not ID_RE.fullmatch(c[i_id]):
                continue
            ant = _zahl(c[i_ant])
            if ant is not None:
                out[c[i_id]] = {"e": ant / 100 * exam_points,
                                "name": c[i_name] if i_name is not None and i_name < len(c) else c[i_id]}
        break
    return out


def ergebnisse_klausuren(modul_dir: Path) -> list[tuple[date, str, float, str]]:
    """(Datum, ID, Prozent, Quelle) je Aufgabe aus den Punktetabellen der Korrekturen."""
    out = []
    for f in sorted((modul_dir / "02_klausuren").glob("*/korrektur.md")):
        try:
            d = date.fromisoformat(f.parent.name[:10])
        except ValueError:
            continue
        aufg = f.parent / "aufgaben.md"
        if aufg.exists():
            m = re.search(r"^machen_am:\s*(\d{4}-\d{2}-\d{2})", aufg.read_text(encoding="utf-8"), re.M)
            if m:
                d = date.fromisoformat(m.group(1))
        lines = f.read_text(encoding="utf-8").split("\n")
        i = next((i for i, l in enumerate(lines) if re.match(r"^\|\s*Aufgabe\s*\|(.*\|)?\s*ID\s*\|", l)), None)
        if i is None:
            continue
        kopf = [c.lower() for c in _zellen(lines[i])]
        i_id = kopf.index("id")
        i_err = next((k for k, c in enumerate(kopf) if c.startswith("erreicht")), None)
        i_max = next((k for k, c in enumerate(kopf) if c.startswith("max")), None)
        if i_err is None or i_max is None:
            continue
        nr = f.parent.name[11:14]
        for zeile in lines[i + 2:]:
            if not zeile.startswith("|"):
                break
            c = _zellen(zeile)
            if len(c) <= max(i_id, i_err, i_max):
                continue
            ids = ID_RE.findall(c[i_id])
            err, mx = _zahl(c[i_err]), _zahl(c[i_max])
            if ids and err is not None and mx:
                for tid in ids:
                    out.append((d, tid, 100 * err / mx, nr))
    return out


def ergebnisse_wiederholungen(modul_dir: Path) -> list[tuple[date, str, float, str]]:
    f = modul_dir / "01_status" / "lernblock_log.md"
    if not f.exists():
        return []
    out = []
    for zeile in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*([A-Za-z]+\d+)\s*\|", zeile)
        if not m:
            continue
        for zelle in _zellen(zeile)[4:7]:  # W1, W2, W3
            for nr, iso, pct in EINTRAG_RE.findall(zelle):
                if nr.startswith("W"):  # K-Einträge stehen schon in den Korrekturen
                    out.append((date.fromisoformat(iso), m.group(1), float(pct.replace(",", ".")), nr))
    return out


def prognose(mod: dict[str, Any], schluessel: list[list[Any]] | None = None) -> dict[str, Any]:
    modul_dir = ROOT / mod["folder"]
    exam_points = float(mod.get("exam_points") or 0)
    ziel_pct = mod.get("ziel_pct")
    gew = gewichte(modul_dir, exam_points)
    ergebnisse = defaultdict(list)
    for d, tid, pct, quelle in ergebnisse_klausuren(modul_dir) + ergebnisse_wiederholungen(modul_dir):
        ergebnisse[tid].append((d, pct, quelle))
    themen = []
    for tid, g in gew.items():
        letzte = sorted(ergebnisse.get(tid, []))[-2:]
        beh = min(sum(p for _, p, _ in letzte) / len(letzte) / 100, 1.0) if letzte else 0.0
        themen.append({"id": tid, "name": g["name"], "gewicht": round(g["e"], 2),
                       "beherrschung_pct": round(100 * beh, 1), "erwartet": round(g["e"] * beh, 2),
                       "gewinn": round(g["e"] * (1 - beh), 2), "ungeprueft": not letzte,
                       "basis": [f"{q} ({d:%d.%m.}): {p:.0f} %" for d, p, q in letzte]})
    erwartet = sum(t["erwartet"] for t in themen)
    pct = 100 * erwartet / exam_points if exam_points else 0.0
    note = next((n for ab, n in (schluessel or []) if pct >= ab), None)
    return {
        "punkte": round(erwartet, 1), "max": exam_points, "pct": round(pct, 1), "note": note,
        "ziel_pct": ziel_pct, "abstand_pct": round(pct - ziel_pct, 1) if ziel_pct is not None else None,
        "summe_gewichte": round(sum(g["e"] for g in gew.values()), 1),
        "top_gewinn": sorted(themen, key=lambda t: -t["gewinn"])[:3],
        "themen": sorted(themen, key=lambda t: -t["gewicht"]),
        "ungeprueft": [t["id"] for t in themen if t["ungeprueft"]],
    }


def einteilung(themen: list[dict[str, Any]], profil: int | None) -> dict[str, list[str]] | None:
    """Kern/Basis/Rand nach kumuliertem Anteil der erwarteten Punkte (kommandos/zielprofile.md)."""
    if profil not in PROFIL_GRENZEN or not themen:
        return None
    kern_bis, basis_bis = PROFIL_GRENZEN[profil]
    summe = sum(t["gewicht"] for t in themen) or 1.0
    out: dict[str, list[str]] = {"Kern": [], "Basis": [], "Rand": []}
    kum = 0.0
    for t in themen:  # absteigend nach Gewicht
        stufe = "Kern" if kum < kern_bis - 1e-9 else ("Basis" if kum < basis_bis - 1e-9 else "Rand")
        out[stufe].append(t["id"])
        kum += t["gewicht"] / summe
    return out


def alle() -> dict[str, dict[str, Any]]:
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    schluessel = (cfg.get("notenschluessel") or {}).get("stufen_ab_pct")
    out = {}
    for m in cfg["modules"]:
        p = prognose(m, schluessel)
        p["zielprofil"] = m.get("zielprofil")
        out[m["code"]] = p
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Prognose je Modul (Klausurgewicht × Beherrschung)")
    ap.add_argument("--profil", action="store_true", help="zusätzlich Kern/Basis/Rand laut zielprofil ausgeben")
    args = ap.parse_args()
    for code, p in alle().items():
        if not p["themen"]:
            print(f"## {code}: keine Gewichte – Tabelle mit Spalten `ID` und `Anteil` in "
                  f"00_start/altklausur_statistik.md (Abschnitt 2) ausfüllen.")
            continue
        ziel = (f"Ziel {p['ziel_pct']:.0f} % → Abstand {p['abstand_pct']:+.1f} Prozentpunkte"
                if p["ziel_pct"] is not None else "Ziel offen (zielprofil festlegen, kommandos/zielprofile.md)")
        print(f"## {code}: Prognose {p['punkte']:.1f} / {p['max']:.0f} P. = {p['pct']:.1f} % "
              f"(Note {p['note'] or '–'}) · {ziel}")
        if p["max"] and abs(p["summe_gewichte"] - p["max"]) > 0.1 * p["max"]:
            print(f"   Hinweis: Gewichte summieren sich auf {p['summe_gewichte']:.1f} statt {p['max']:.0f} P. "
                  "(Spalte `Anteil` prüfen).")
        print("   Größter möglicher Punktgewinn: " + " | ".join(
            f"{t['id']} +{t['gewinn']:.1f} P. (Beherrschung {t['beherrschung_pct']:.0f} %)" for t in p["top_gewinn"]))
        if p["ungeprueft"]:
            print(f"   Ungeprüft (zählen 0 %): {', '.join(p['ungeprueft'])}")
        if args.profil:
            e = einteilung(p["themen"], p["zielprofil"])
            if e is None:
                print("   Kern/Basis/Rand: zielprofil fehlt (1, 2 oder 3 in semester_config.json).")
            else:
                print(f"   Profil {p['zielprofil']} – Kern: {', '.join(e['Kern']) or '–'} | "
                      f"Basis: {', '.join(e['Basis']) or '–'} | Rand: {', '.join(e['Rand']) or '–'} "
                      "(Voraussetzungen, die in der Lernreihenfolge vorgezogen sind, zählen zur Stufe des Folgethemas)")


if __name__ == "__main__":
    main()
