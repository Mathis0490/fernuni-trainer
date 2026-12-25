#!/usr/bin/env python3
"""
anforderungen.py – Klausur-Anforderungen (Altklausuren & Einsendearbeiten) und eigene Punkte je Thema.

Liefert die Daten für die Dashboard-Seite „Anforderungen & Statistik“ und die drei Zusatzdiagramme
(Punkte-Replay, 3D-Themenraum, Sankey).

Quellen:
  - 00_tools/anforderungen.json oder <Modul>/00_start/altklausur_statistik.md (siehe reihenfolge.lade_teile)
  - */02_klausuren/*/korrektur.md (erste Tabelle „Aufgabe | Thema | max | erreicht“)
  - */01_status/fehlerlog.md      (nur, um Fehler-IDs einem Thema zuzuordnen)

Auf einem Server ohne korrektur.md wird 00_tools/dashboard/themen_scores.json gelesen (schreibt build_dashboard.py).

Aufruf zum Prüfen:
    .venv/bin/python 00_tools/anforderungen.py
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import json
import math
import re
from pathlib import Path
from typing import Any

from config_loader import load_semester_config, themen_muster, themen_zeilen
from md_tabellen import bereich, parse_md_table
from reihenfolge import lade_teile

TOOLS_DIR = Path(__file__).resolve().parent
CACHE_PATH = TOOLS_DIR / "dashboard" / "themen_scores.json"
FEHLER_ID = re.compile(r"\b([A-Z]\d{2,3})\b")
ORDNER_MUSTER = re.compile(r"^(\d{4}-\d{2}-\d{2})_(K\d+)")


def _zahl(text: str) -> float | None:
    t = re.sub(r"[*`\s]", "", text or "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _zellen(zeile: str) -> list[str]:
    z = zeile.strip()
    if z.startswith("|"):
        z = z[1:]
    if z.endswith("|"):
        z = z[:-1]
    return [c.strip() for c in z.split("|")]


def _md_tabellen(text: str) -> list[list[list[str]]]:
    tabellen, akt = [], []
    for zeile in text.splitlines():
        if zeile.strip().startswith("|"):
            akt.append(_zellen(zeile))
        elif akt:
            tabellen.append(akt)
            akt = []
    if akt:
        tabellen.append(akt)
    return tabellen


def _fehler_zeilen(mod: dict[str, Any]) -> list[dict[str, str]]:
    pfad = mod["dir"] / "01_status" / "fehlerlog.md"
    return [r for r in parse_md_table(pfad, include_archive=True) if FEHLER_ID.fullmatch((r.get("ID") or "").strip("` "))]


def _fehler_zu_thema(mod: dict[str, Any]) -> dict[str, str]:
    """Fehler-ID → Themen-ID über gleichen Bereich (KE) und Wortüberschneidung im Thema."""
    themen = themen_zeilen(mod)

    def woerter(s: str) -> set[str]:
        return {w for w in re.split(r"[^a-zäöüß0-9]+", s.lower()) if len(w) >= 3}

    bereiche = {bereich(t) for t in themen}
    out: dict[str, str] = {}
    for row in _fehler_zeilen(mod):
        b = bereich(row)
        w = woerter(row.get("Thema", ""))
        beste, best_score = None, 0
        for t in themen:
            if b in bereiche and bereich(t) != b:
                continue
            score = len(w & woerter(t.get("Thema", "")))
            if score > best_score:
                beste, best_score = t["ID"].strip(), score
        if beste:
            out[row["ID"].strip("` ")] = beste
    return out


def scan_korrekturen() -> list[dict[str, Any]]:
    """Je Korrektur: Datum, Nr, Modul und Punkte je Themen-ID (aus der Ergebnistabelle)."""
    events: list[dict[str, Any]] = []
    for mod in load_semester_config()["modules_list"]:
        modul = mod["code"]
        basis = mod["dir"] / "02_klausuren"
        if not basis.exists():
            continue
        thema_id = themen_muster([mod])
        fehler_ids = {r["ID"].strip("` ") for r in _fehler_zeilen(mod)}
        gelernt: dict[str, str] = {}
        roh: list[tuple[str, str, list[tuple[list[str], list[str], float, float]]]] = []
        for pfad in sorted(basis.glob("*/korrektur.md")):
            m = ORDNER_MUSTER.match(pfad.parent.name)
            if not m:
                continue
            zeilen = []
            for tab in _md_tabellen(pfad.read_text(encoding="utf-8")):
                kopf = [c.lower() for c in tab[0]]
                if not kopf or not kopf[0].startswith("aufgabe"):
                    continue
                i_max = next((i for i, c in enumerate(kopf) if c.startswith("max")), None)
                i_err = next((i for i, c in enumerate(kopf) if c.startswith("erreicht")), None)
                if i_max is None or i_err is None:
                    continue
                for z in tab[2:]:
                    aufg_nr = re.sub(r"^aufgabe\s+", "", z[0].strip("*_` "), flags=re.IGNORECASE)
                    if len(z) <= max(i_max, i_err) or not re.fullmatch(r"\d+[a-z]?", aufg_nr):
                        continue
                    mx, er = _zahl(z[i_max]), _zahl(z[i_err])
                    if mx is None or er is None or mx <= 0:
                        continue
                    text = " ".join(z[1:])
                    tids = list(dict.fromkeys(thema_id.findall(text)))
                    fids = [f for f in dict.fromkeys(FEHLER_ID.findall(text)) if f in fehler_ids]
                    if len(tids) == 1:
                        for f in fids:
                            gelernt.setdefault(f, tids[0])
                    zeilen.append((tids, fids, mx, er))
                break  # nur die erste Ergebnistabelle
            if zeilen:
                roh.append((m.group(1), m.group(2), zeilen))

        fallback = _fehler_zu_thema(mod)
        for datum, nr, zeilen in roh:
            punkte: dict[str, dict[str, float]] = {}
            for tids, fids, mx, er in zeilen:
                if not tids:
                    tids = list(dict.fromkeys(gelernt.get(f) or fallback.get(f) for f in fids))
                    tids = [t for t in tids if t]
                if not tids:
                    continue
                for t in tids:  # Punkte gleichmäßig auf mehrere Themen der Aufgabe verteilen
                    p = punkte.setdefault(t, {"max": 0.0, "erreicht": 0.0})
                    p["max"] += mx / len(tids)
                    p["erreicht"] += er / len(tids)
            events.append({
                "modul": modul, "nr": nr, "datum": datum,
                "punkte": {k: {"max": round(v["max"], 3), "erreicht": round(v["erreicht"], 3)} for k, v in punkte.items()},
            })
    events.sort(key=lambda e: (e["datum"], e["modul"]))
    return events


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    nenner = 1 + z * z / n
    mitte = (p + z * z / (2 * n)) / nenner
    halb = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / nenner
    return max(0.0, mitte - halb), min(1.0, mitte + halb)


def collect_anforderungen(write_cache: bool = False) -> dict[str, Any]:
    teile = [dict(t, themen=[dict(th) for th in t["themen"]]) for t in lade_teile()]
    events = scan_korrekturen()
    quelle = "korrekturen"
    if events:
        if write_cache:
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            CACHE_PATH.write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    elif CACHE_PATH.exists():
        events = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        quelle = "cache"
    else:
        quelle = "keine"

    gesamt: dict[str, dict[str, float]] = {}
    for e in events:
        for tid, p in e["punkte"].items():
            g = gesamt.setdefault(tid, {"max": 0.0, "erreicht": 0.0, "klausuren": 0})
            g["max"] += p["max"]
            g["erreicht"] += p["erreicht"]
            g["klausuren"] += 1
    quote = {tid: (g["erreicht"] / g["max"] if g["max"] else None) for tid, g in gesamt.items()}

    for teil in teile:
        exams = teil["exams"]
        n = len(exams)
        for t in teil["themen"]:
            if "punkte" in t:  # Punkte je Klausur bekannt
                vorkommen = [ex["key"] for ex in exams if t["punkte"].get(ex["key"])]
                summe = sum(t["punkte"].values())
                anteil = sum(t["punkte"].get(ex["key"], 0) / ex["punkte"] for ex in exams) / n if n else 0
            else:  # nur Summe und Liste der Klausuren (alle gleich groß)
                vorkommen = list(t.get("in") or [])
                summe = t.get("gesamt") or 0
                anteil = summe / sum(ex["punkte"] for ex in exams) if n else 0
            erwartung = anteil * teil["klausur_punkte"]
            if t.get("erwartung_fest") is not None:
                erwartung = t["erwartung_fest"]
            k = len(vorkommen)
            if t.get("vorgekommen") and (not n or t["vorgekommen"][0] != k):
                k, n_t = t["vorgekommen"]
            else:
                n_t = n
            lo, hi = wilson(k, n_t)
            q_werte = [quote[i] for i in t["ids"] if quote.get(i) is not None]
            geuebt = sum(gesamt.get(i, {}).get("max", 0.0) for i in t["ids"])
            t.update({
                "k": k, "n": n_t, "vorkommen": vorkommen,
                "summe": summe,
                "avg_wenn": round(summe / k, 2) if k else 0,
                "erwartung": round(erwartung, 2),
                "wilson": [round(lo, 3), round(hi, 3)],
                "quote": round(sum(q_werte) / len(q_werte), 4) if q_werte else None,
                "geuebt_punkte": round(geuebt, 2),
            })
            t["potenzial"] = round(t["erwartung"] * (1 - (t["quote"] or 0)), 2)
        teil["erwartung_summe"] = round(sum(t["erwartung"] for t in teil["themen"]), 2)

    return {
        "teile": teile,
        "events": events,
        "quote_je_id": {k: round(v, 4) for k, v in quote.items() if v is not None},
        "geuebt_je_id": {k: round(v["max"], 2) for k, v in gesamt.items()},
        "score_quelle": quelle,
    }


if __name__ == "__main__":
    d = collect_anforderungen()
    print(f"Quelle Punkte: {d['score_quelle']} · {len(d['events'])} Korrekturen")
    for e in d["events"]:
        print(" ", e["datum"], e["modul"], e["nr"], {k: f"{v['erreicht']:.2f}/{v['max']:.2f}" for k, v in e["punkte"].items()})
    for teil in d["teile"]:
        print(f"\n{teil['label']}: Σ Erwartung {teil['erwartung_summe']} von {teil['klausur_punkte']}")
        for t in sorted(teil["themen"], key=lambda x: -x["potenzial"])[:6]:
            q = "–" if t["quote"] is None else f"{100 * t['quote']:.0f} %"
            print(f"  {t['thema'][:44]:44s} {t['k']}/{t['n']}  E={t['erwartung']:5.2f}  Quote {q:>5}  Potenzial {t['potenzial']:5.2f}")
