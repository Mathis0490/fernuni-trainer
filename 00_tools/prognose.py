#!/usr/bin/env python3
"""
prognose.py – erwartete Klausurpunkte je Modul aus Klausurgewicht × Beherrschung (modulunabhängig).

Rechnung:
    Prognose = Σ über alle Themen (Klausurgewicht des Themas × aktuelle Beherrschung des Themas)
    - Klausurgewicht: erwartete Punkte je Thema aus 00_tools/reihenfolge.py (Summe ≈ Klausurpunkte). Quelle:
      00_tools/anforderungen.json oder <Modul>/00_start/altklausur_statistik.md (Spalten `ID` und `Anteil`).
    - Beherrschung je Teilthema (Zeile ID + Teilthema in lernblock_log.md): Mittel der letzten 2 Ergebnisse aus
      Punktetabellen in <Modul>/02_klausuren/*/korrektur.md (Spalten `Aufgabe | ID | … | Erreicht | Max.`) und
      W1/W2/W3-Zellen in lernblock_log.md. Beherrschung eines Themas = Mittel seiner Teilthemen (Annahme: gleich
      gewichtet); Themen ohne Zeile im lernblock_log werden je ID gerechnet. Zuordnung: ergebnisse_je_teilthema().
      Nie geprüfte Themen/Teilthemen zählen mit 0 % („ungeprüft“).
    - Note: Notenschlüssel aus semester_config.json (`notenschluessel`), Ziel: `ziel_pct` je Modul.
    - Mit --profil: Einteilung Kern/Basis/Rand laut `zielprofil` (kommandos/zielprofile.md).

Aufruf:
    .venv/bin/python 00_tools/prognose.py [--profil]
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse

import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import reihenfolge as rf
from config_loader import ID_RE, load_semester_config
from md_tabellen import split_md_row

EINTRAG_RE = re.compile(r"\b([WK]\d+)\s*\((\d{4}-\d{2}-\d{2})\)[^·]*?\((\d+(?:[.,]\d+)?)\s*%\)")
# Zielprofil → (Kern bis, Basis bis) als kumulierter Anteil der erwarteten Punkte (Faustregel)
PROFIL_GRENZEN = {1: (1.0, 1.0), 2: (0.80, 0.95), 3: (0.65, 0.85)}


def _zahl(text: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", text.replace("*", ""))
    return float(m.group(0).replace(",", ".")) if m else None


def _zellen(zeile: str) -> list[str]:
    return [c.strip() for c in zeile.strip().strip("|").split("|")]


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


def lernblock_zeilen(modul_dir: Path) -> list[dict[str, str]]:
    """Zeilen der Tabelle in lernblock_log.md als {spalte (klein): zelle}, Spalten über die Kopfzeile."""
    path = modul_dir / "01_status" / "lernblock_log.md"
    if not path.is_file():
        return []
    kopf: list[str] = []
    out = []
    for zeile in path.read_text(encoding="utf-8").splitlines():
        if zeile.startswith("| ID"):
            kopf = [c.strip().lower() for c in split_md_row(zeile)]
            continue
        if not zeile.startswith("|"):
            kopf = []
            continue
        z = [c.strip() for c in split_md_row(zeile)]
        if kopf and len(z) == len(kopf) and ID_RE.fullmatch(z[0]):
            out.append(dict(zip(kopf, z)))
    return out


def ergebnisse_je_teilthema(modul_dir: Path) -> dict[tuple[str, str | None], list[tuple[date, float, str, str]]]:
    """Ergebnisse (Datum, Prozent, Quelle, Stufe W1/W2/W3/K) je Einheit (ID, Teilthema).
    - ID ohne Zeile im lernblock_log: (ID, None) mit allen Klausurergebnissen der ID.
    - ID mit genau 1 Zeile: Klausurergebnisse der ID + W-Einträge der Zeile (wie bisher je ID).
    - ID mit mehreren Zeilen (mehrere Teilthemen): jede Zeile nur mit ihren eigenen W1/W2/W3-Einträgen
      (auch `KXX`-Einträge dort, mit dem Teilthema-Prozent). Zeilen ohne eigene Einträge bekommen die
      Klausurergebnisse der ID, die keine andere Zeile für sich verbucht hat."""
    klausur = ergebnisse_klausuren(modul_dir)
    je_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in lernblock_zeilen(modul_dir):
        je_id[r["id"]].append(r)
    out: dict[tuple[str, str | None], list[tuple[date, float, str, str]]] = defaultdict(list)
    for d, tid, pct, nr in klausur:
        if tid not in je_id:
            out[(tid, None)].append((d, pct, nr, "K"))
    for tid, zeilen in je_id.items():
        eigene: dict[str, list[tuple[date, float, str, str]]] = {}
        for r in zeilen:
            e = []
            for spalte in ("w1", "w2", "w3"):
                for nr, iso, p in EINTRAG_RE.findall(r.get(spalte, "")):
                    e.append((date.fromisoformat(iso), float(p.replace(",", ".")), nr,
                              "K" if nr.startswith("K") else spalte.upper()))
            eigene[r.get("teilthema", "")] = eigene.get(r.get("teilthema", ""), []) + e
        k_id = [(d, pct, nr, "K") for d, t, pct, nr in klausur if t == tid]
        if len(zeilen) == 1:
            name = zeilen[0].get("teilthema", "")
            out[(tid, name)] = k_id + [x for x in eigene[name] if x[3] != "K"]  # K stehen schon in k_id
        else:
            verbucht = {x[2] for e in eigene.values() for x in e if x[3] == "K"}
            frei = [x for x in k_id if x[2] not in verbucht]
            for name, e in eigene.items():
                out[(tid, name)] = e if e else list(frei)
    return out


def prognose(mod: dict[str, Any], gewichte: dict[str, dict], schluessel: list[list[Any]] | None = None) -> dict[str, Any]:
    exam_points, ziel_pct = mod["exam_points"], mod.get("ziel_pct")
    namen = rf.lade_themen_status(mod)
    einheiten: dict[str, list[tuple[str | None, list]]] = defaultdict(list)
    for (tid, teil_name), e in ergebnisse_je_teilthema(mod["dir"]).items():
        einheiten[tid].append((teil_name, e))
    themen = []
    teile: dict[str, dict[str, float]] = defaultdict(lambda: {"prognose": 0.0, "max": 0.0})
    for tid, g in gewichte.items():
        teilthemen = []
        for teil_name, e in einheiten.get(tid, []):
            letzte = sorted(e)[-2:]
            b = min(sum(x[1] for x in letzte) / len(letzte) / 100, 1.0) if letzte else 0.0
            teilthemen.append({"teilthema": teil_name, "beherrschung_pct": round(100 * b, 1),
                               "ungeprueft": not letzte,
                               "basis": [f"{x[2]} ({x[0]:%d.%m.}): {x[1]:.0f} %" for x in letzte]})
        geprueft = [x for x in teilthemen if not x["ungeprueft"]]
        beh = sum(x["beherrschung_pct"] for x in teilthemen) / len(teilthemen) / 100 if geprueft else 0.0
        themen.append({"id": tid, "name": namen.get(tid, tid), "gewicht": round(g["e"], 2),
                       "beherrschung_pct": round(100 * beh, 1), "erwartet": round(g["e"] * beh, 2),
                       "gewinn": round(g["e"] * (1 - beh), 2), "ungeprueft": not geprueft,
                       "basis": [f"{x['teilthema'] or tid}: " + ", ".join(x["basis"]) for x in teilthemen if x["basis"]],
                       "teilthemen": [x for x in teilthemen if x["teilthema"]]})
        teile[g["teil"]]["prognose"] += g["e"] * beh
        teile[g["teil"]]["max"] += g["e"]
    erwartet = sum(t["erwartet"] for t in themen)
    pct = 100 * erwartet / exam_points if exam_points else 0.0
    note = next((n for ab, n in (schluessel or []) if pct >= ab), None)
    huerde = {p["kurz"]: p["hurdle_pct"] for p in mod["parts"]}
    top = sorted(themen, key=lambda t: -t["gewinn"])[:3]
    return {
        "punkte": round(erwartet, 1), "max": exam_points, "pct": round(pct, 1), "note": note,
        "ziel_pct": ziel_pct, "abstand_pct": round(pct - ziel_pct, 1) if ziel_pct is not None else None,
        "teile": {k: {"punkte": round(v["prognose"], 1), "max": round(v["max"], 1),
                      "pct": round(100 * v["prognose"] / v["max"], 1) if v["max"] else 0.0,
                      "huerde": huerde.get(k)}
                  for k, v in teile.items() if k},
        "summe_gewichte": round(sum(g["e"] for g in gewichte.values()), 1),
        "top_gewinn": top,
        "themen": sorted(themen, key=lambda t: -t["gewicht"]),
        "ungeprueft": [t["id"] for t in themen if t["ungeprueft"]],
    }


def unter_huerde(teil: dict[str, Any]) -> bool:
    return bool(teil.get("huerde")) and teil["pct"] < teil["huerde"]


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
    cfg = load_semester_config()
    schluessel = (cfg.get("notenschluessel") or {}).get("stufen_ab_pct")
    ep = rf.erwartete_punkte(cfg)
    out = {}
    for m in cfg["modules_list"]:
        out[m["code"]] = prognose(m, ep.get(m["code"], {}), schluessel)
        out[m["code"]]["zielprofil"] = m.get("zielprofil")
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
        print(f"## {code}: Prognose {p['punkte']:.1f} / {p['max']} P. = {p['pct']:.1f} % (Note {p['note'] or '–'}) · {ziel}")
        if p["max"] and abs(p["summe_gewichte"] - p["max"]) > 0.1 * p["max"]:
            print(f"   Hinweis: Gewichte summieren sich auf {p['summe_gewichte']:.1f} statt {p['max']} P. "
                  "(Spalte `Anteil` bzw. Punkte in der Statistik prüfen).")
        for teil, t in p["teile"].items():
            warn = f"  ← unter {t['huerde']:g}-%-Hürde" if unter_huerde(t) else ""
            print(f"   Teil {teil}: {t['punkte']:.1f} / {t['max']:.0f} P. = {t['pct']:.1f} %{warn}")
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
