#!/usr/bin/env python3
"""
reihenfolge.py – Lernreihenfolge nach erwarteten Klausurpunkten + Machbarkeitsrechnung (modulunabhängig).

Quelle der Gewichte, je Modul die erste, die etwas enthält:
    1. 00_tools/anforderungen.json (ausführlich: Punkte je Thema und Klausur, Fragearten; Aufbau: kommandos/dateiformate.md)
    2. <Modul>/00_start/altklausur_statistik.md, Abschnitt 2 (Spalten `ID` und `Anteil`, dazu Punkte je Klausur)

Erwartete Punkte je Thema (auf echte Klausurlänge normiert):
    E = Häufigkeit × mittlere Punkte = (Σ Punkte in den Altklausuren, in denen es vorkam) / Anzahl Altklausuren
    - Altklausuren mit anderer Punktzahl werden auf die Punkte der echten Klausur umgerechnet.
    - Ein Thema der Statistik mit mehreren IDs wird zu gleichen Teilen verteilt (markiert).
    - Themen ohne Punkte in der Statistik: nur Häufigkeit, markiert „unsicher“.
Fachliche Voraussetzungen (`voraussetzungen` je Modul in semester_config.json: `vor`, `nach`, `grund`) ziehen ein
Thema direkt vor das Thema, das es braucht.

Aufruf:
    .venv/bin/python 00_tools/reihenfolge.py                 # Rangliste aller Module
    .venv/bin/python 00_tools/reihenfolge.py --machbarkeit   # zusätzlich Machbarkeit
    .venv/bin/python 00_tools/reihenfolge.py --zeile         # nur die Zeilen „Lernreihenfolge: …“
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import json
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from config_loader import ID_RE, ROOT, load_semester_config, teil_von_id, themen_zeilen
from md_tabellen import parse_md_table, spalte

ANF = ROOT / "00_tools" / "anforderungen.json"
FRIST_TAGE = 21  # alle Themen einmal `Frei = ja` bis 3 Wochen vor der Klausur


def zahl(text: str | None) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", (text or "").replace("*", ""))
    return float(m.group(0).replace(",", ".")) if m else None


# ------------------------------------------------------------------ Quelle 1: anforderungen.json
def ohne_holdouts(teile: list[dict]) -> list[dict]:
    """Teile ohne Generalproben (exams mit holdout=true). Ausnahme: Teil mit `holdout_ausnahme`.
    Themen mit Punkten je Klausur verlieren die Holdout-Einträge; Themen nur mit `gesamt` über `in` werden anteilig
    gekürzt (Annahme: gleiche Punkte je Vorkommen) und danach gemeinsam so hochgerechnet, dass ihr Anteil an den
    verbleibenden Klausurpunkten gleich bleibt wie vorher."""
    out = []
    for teil in teile:
        hold = {e["key"] for e in teil["exams"] if e.get("holdout")}
        if not hold or teil.get("holdout_ausnahme"):
            out.append(teil)
            continue
        t = dict(teil, exams=[e for e in teil["exams"] if e["key"] not in hold], themen=[])
        for th in teil["themen"]:
            th = dict(th)
            if th.get("punkte"):
                th["punkte"] = {k: v for k, v in th["punkte"].items() if k not in hold}
            if th.get("in"):
                rest = [k for k in th["in"] if k not in hold]
                if th.get("gesamt") is not None:
                    th["gesamt"] = th["gesamt"] * len(rest) / len(th["in"])
                th["in"] = rest
            t["themen"].append(th)
        g_alt = sum(a["gesamt"] for a in teil["themen"] if a.get("in") and a.get("gesamt"))
        mit_gesamt = [n for n in t["themen"] if n.get("in") and n.get("gesamt")]
        g_neu = sum(n["gesamt"] for n in mit_gesamt)
        p_alt = sum(e["punkte"] for e in teil["exams"])
        p_neu = sum(e["punkte"] for e in t["exams"])
        if g_neu and p_alt:
            faktor = g_alt * p_neu / p_alt / g_neu
            for n in mit_gesamt:
                n["gesamt"] = n["gesamt"] * faktor
        out.append(t)
    return out


# ------------------------------------------------------------------ Quelle 2: altklausur_statistik.md
def teile_aus_statistik(mod: dict[str, Any]) -> list[dict]:
    """Baut dieselbe Struktur wie anforderungen.json aus <Modul>/00_start/altklausur_statistik.md (+ einsendearbeiten.md)."""
    start = mod["dir"] / "00_start"
    zeilen = parse_md_table(start / "altklausur_statistik.md")
    themen_roh = [r for r in zeilen if "Anteil" in r and ID_RE.fullmatch((r.get("ID") or "").strip())]
    themen_roh = [r for r in themen_roh if zahl(r["Anteil"]) is not None]
    if not themen_roh:
        return []
    kopf = {r["Kürzel"].strip(): r for r in zeilen if (r.get("Kürzel") or "").strip()}
    fest = {"id", "thema", "kurseinheit", "bereich", "vorgekommen", "anteil", "abfrageart", "fundstelle"}
    keys = [k for k in themen_roh[0] if k.strip().lower() not in fest and any(zahl(r.get(k)) for r in themen_roh)]

    rows = {r["ID"].strip(): r for r in themen_zeilen(mod)}
    gruppen: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in themen_roh:
        tid = r["ID"].strip()
        gruppen[teil_von_id(mod, tid, rows.get(tid, {}))].append(r)

    ea = [r for r in parse_md_table(start / "einsendearbeiten.md") if "Bezug" in r and (r.get("Aufgabe") or "").strip()]
    teile = []
    reihen = [(p["kurz"], p["punkte"]) for p in mod["parts"]] if mod["parts"] else []
    reihen = [x for x in reihen if x[0] in gruppen] + ([("", float(mod["exam_points"]))] if "" in gruppen else [])
    for kurz, punkte in reihen:
        rs = gruppen[kurz]
        summen = {k: sum(zahl(r.get(k)) or 0 for r in rs) for k in keys}
        exams = []
        for k in keys:
            if not summen[k]:
                continue
            z = kopf.get(k, {})
            laut = zahl(z.get("Punkte laut Klausur"))
            exams.append({"key": k, "label": k, "punkte": laut if (laut and not kurz) else summen[k],
                          "info": " · ".join(x for x in (z.get("Datum", ""), z.get("Art (echt / Übung)", "")) if x)})
        themen = []
        for r in rs:
            m = re.search(r"(\d+)\s*/\s*(\d+)", r.get("Vorgekommen", ""))
            themen.append({
                "thema": (r.get("Thema") or r["ID"]).strip(), "bereich": spalte(r, "Kurseinheit", "Bereich"),
                "ids": [r["ID"].strip()],
                "punkte": {e["key"]: zahl(r.get(e["key"])) for e in exams if zahl(r.get(e["key"]))},
                "erwartung_fest": zahl(r["Anteil"]) / 100 * mod["exam_points"],
                "vorgekommen": [int(m.group(1)), int(m.group(2))] if m else None,
                "abfrage": (r.get("Abfrageart") or "").strip(), "fundstelle": (r.get("Fundstelle") or "").strip(),
            })
        aufgaben = [{"ea": r["Aufgabe"].strip(), "thema": (r.get("Thema") or "").strip(), "punkte": zahl(r.get("Punkte")) or 0,
                     "bezug": (r.get("Bezug") or "").strip("* ").lower() or "offen"} for r in ea
                    if teil_von_id(mod, (r.get("Themen-ID") or "").strip()) == kurz]
        teile.append({
            "key": f"{mod['code']}-{kurz}" if kurz else mod["code"], "modul": mod["code"], "teil": kurz,
            "label": f"{mod['code']} · {kurz or mod['short']}", "klausur_punkte": punkte, "einheit": "Altklausuren",
            "exams": exams, "themen": themen, "abfragearten": [], "fakten": [],
            "aufgaben_titel": "Einsendearbeiten", "aufgaben": aufgaben,
        })
    return teile


def lade_teile(cfg: dict[str, Any] | None = None) -> list[dict]:
    """Klausur-Anforderungen aller Module ohne Generalproben, `teil` = Kurzname des Klausurteils."""
    cfg = cfg or load_semester_config()
    roh = json.loads(ANF.read_text(encoding="utf-8")).get("teile", []) if ANF.is_file() else []
    out: list[dict] = []
    for mod in cfg["modules_list"]:
        eigene = ohne_holdouts([t for t in roh if str(t.get("modul")) == mod["code"] and t.get("themen") and t.get("exams")])
        if not eigene:
            out += teile_aus_statistik(mod)
            continue
        for t in eigene:
            t = dict(t)
            if "teil" not in t:
                ids = [i for th in t["themen"] for i in th["ids"]]
                treffer = [teil_von_id(mod, i) for i in ids] if mod["parts"] else []
                treffer = [x for x in treffer if x]
                t["teil"] = max(set(treffer), key=treffer.count) if treffer else ""
            out.append(t)
    return out


def lade_themen_status(mod: dict[str, Any]) -> dict[str, str]:
    """ID -> Themenname aus themen_status.md."""
    return {r["ID"].strip(): (r.get("Thema") or r["ID"]).strip() for r in themen_zeilen(mod)}


def erwartete_punkte(cfg: dict[str, Any] | None = None) -> dict[str, dict[str, dict]]:
    res: dict[str, dict[str, dict]] = defaultdict(dict)
    for teil in lade_teile(cfg):
        exams = {e["key"]: e for e in teil["exams"]}
        n = len(exams)
        for th in teil["themen"]:
            unsicher = False
            anzahl = n
            if th.get("erwartung_fest") is not None:  # altklausur_statistik.md: `Anteil` ist schon der Mittelwert
                e = th["erwartung_fest"]
                vorkommen = set(th.get("punkte") or {})
                if th.get("vorgekommen"):
                    k, anzahl = th["vorgekommen"]
                    vorkommen = vorkommen if len(vorkommen) == k else set(range(k))
            elif th.get("punkte"):
                norm = {k: v * teil["klausur_punkte"] / exams[k]["punkte"] for k, v in th["punkte"].items()}
                vorkommen, e = set(norm), sum(norm.values()) / n
            elif th.get("gesamt") is not None and th.get("in"):
                vorkommen, e = set(th["in"]), float(th["gesamt"]) / n
            else:
                vorkommen, e, unsicher = set(th.get("in") or []), 0.0, True
            for tid in th["ids"]:
                r = res[teil["modul"]].setdefault(tid, {"e": 0.0, "vorkommen": set(), "n": anzahl, "unsicher": False,
                                                        "geteilt": False, "teil": teil["teil"]})
                r["e"] += e / len(th["ids"])
                r["vorkommen"] |= vorkommen
                r["unsicher"] |= unsicher
                r["geteilt"] |= len(th["ids"]) > 1
    return res


def rangliste(mod: dict[str, Any], ep: dict[str, dict]) -> list[dict]:
    zeilen = []
    for tid, name in lade_themen_status(mod).items():
        r = ep.get(tid)
        if r is None:
            zeilen.append({"id": tid, "name": name, "e": 0.0, "haeufigkeit": "0/–", "unsicher": True,
                           "hinweis": "nicht in der Altklausur-Statistik"})
            continue
        hinweise = []
        if r["unsicher"]:
            hinweise.append("unsicher: Punkte fehlen")
        if r["geteilt"]:
            hinweise.append("Punkte mit anderer ID geteilt")
        zeilen.append({"id": tid, "name": name, "e": r["e"], "haeufigkeit": f"{len(r['vorkommen'])}/{r['n'] or '–'}",
                       "unsicher": r["unsicher"], "hinweis": "; ".join(hinweise)})
    zeilen.sort(key=lambda z: (-z["e"], z["id"]))
    for i, z in enumerate(zeilen):
        z["rang_punkte"] = i + 1
    # Voraussetzungen: vorher-Thema direkt vor das nachher-Thema ziehen
    for v in mod["voraussetzungen"]:
        vor, nach, grund = v.get("vor"), v.get("nach"), v.get("grund", "")
        ids = [z["id"] for z in zeilen]
        if vor in ids and nach in ids and ids.index(vor) > ids.index(nach):
            z_vor = zeilen.pop(ids.index(vor))
            z_vor["vorgezogen"] = f"vor {nach}: {grund}"
            zeilen.insert([z["id"] for z in zeilen].index(nach), z_vor)
    return zeilen


# ------------------------------------------------------------------ Machbarkeit
def frei_ids(mod: dict[str, Any]) -> tuple[set[str], set[str]]:
    """(IDs, bei denen alle Teilthemen `Frei = ja` haben, IDs mit mindestens einem Eintrag)."""
    status: dict[str, list[bool]] = defaultdict(list)
    for r in parse_md_table(mod["dir"] / "01_status" / "lernblock_log.md"):
        if ID_RE.fullmatch((r.get("ID") or "").strip()) and "Frei" in r:
            status[r["ID"].strip()].append(r["Frei"].strip().lower().startswith("ja"))
    return {k for k, v in status.items() if v and all(v)}, set(status)


def erledigte_bloecke(von: date, bis: date) -> list[tuple[date, str, str]]:
    """Bearbeitete Blöcke (Ordner mit Auswertung) mit Datum im Zeitraum. Datum = machen_am, sonst Ordnerdatum."""
    out = []
    for ordner in sorted(ROOT.glob("*/0[235]_*/20??-??-??_*")):
        if not ordner.is_dir() or not any((ordner / f).exists() for f in ("korrektur.md", "auswertung.md")):
            continue
        d = date.fromisoformat(ordner.name[:10])
        for f in ("aufgaben.md", "nacharbeit_blatt.md", "lernblock_blatt.md"):
            p = ordner / f
            if p.exists():
                m = re.search(r"^machen_am:\s*(\d{4}-\d{2}-\d{2})", p.read_text(encoding="utf-8"), re.M)
                if m:
                    d = date.fromisoformat(m.group(1))
                break
        if von <= d <= bis:
            out.append((d, ordner.parent.parent.name, ordner.parent.name))
    return out


def pflichtbloecke(heute: date, frist: date, wochenplan: list[dict]) -> int:
    """Klausuren + Nacharbeiten laut Wochenplan zwischen heute und der Frist."""
    summe, start = 0.0, heute
    for i, p in enumerate(wochenplan):
        ende = frist if i == len(wochenplan) - 1 else min(frist, date.fromisoformat(str(p["bis"])))
        if ende > start:
            summe += (ende - start).days / 7 * (int(p.get("klausuren") or 0) + int(p.get("nacharbeiten") or 0))
            start = ende
    return round(summe)


def machbarkeit(heute: date, cfg: dict[str, Any]) -> list[str]:
    von, bis = heute - timedelta(days=14), heute - timedelta(days=1)
    bloecke = erledigte_bloecke(von, bis)
    tempo = len(bloecke) / 14
    L = [f"Tempo {von:%d.%m.}–{bis:%d.%m.}: {len(bloecke)} bearbeitete Blöcke in 14 Tagen = {tempo:.2f} Blöcke/Tag"]
    art: dict[str, int] = defaultdict(int)
    for _, _, b in bloecke:
        art[b] += 1
    L.append(f"  davon Klausuren {art['02_klausuren']}, Nacharbeiten {art['03_nacharbeit']}, "
             f"Lernblöcke/Wiederholungen {art['05_lernbloecke']}")
    fristen = []
    for m in cfg["modules_list"]:
        frist = m["exam"] - timedelta(days=FRIST_TAGE)
        namen = lade_themen_status(m)
        frei, mit_eintrag = frei_ids(m)
        offen = [t for t in namen if t not in frei]
        angefangen = [t for t in offen if t in mit_eintrag]
        # Annahme: neues Thema = Lernblock + Nachschärfen + W1 (3 Blöcke), angefangenes Thema = 2 Blöcke
        bedarf = 3 * (len(offen) - len(angefangen)) + 2 * len(angefangen)
        fristen.append((frist, m["code"], bedarf))
        L.append(f"{m['code']}: {len(namen)} Themen, Frei = ja: {len(frei)}, offen: {len(offen)} "
                 f"(davon angefangen {len(angefangen)}) → Bedarf ≈ {bedarf} Blöcke bis {frist:%d.%m.%Y}")
    if not bloecke:
        L.append("Noch kein Tempo messbar (keine ausgewerteten Blöcke in den letzten 14 Tagen). Benötigt werden:")
    ok, kumuliert = True, 0
    for frist, code, bedarf in sorted(fristen):
        kumuliert += bedarf
        tage = (frist - heute).days
        pflicht = pflichtbloecke(heute, frist, cfg["wochenplan"])
        if tage <= 0:
            L.append(f"Bis {frist:%d.%m.} ({code}): Frist ist vorbei, noch {bedarf} Blöcke offen.")
            ok &= bedarf == 0
            continue
        if not bloecke:
            L.append(f"Bis {frist:%d.%m.} ({tage} Tage): {kumuliert} Blöcke für Themen + {pflicht} Pflichtblöcke "
                     f"= {(kumuliert + pflicht) / tage:.1f} Blöcke pro Tag")
            continue
        kap = tempo * tage - pflicht
        ok &= kap >= kumuliert
        L.append(f"Bis {frist:%d.%m.} ({tage} Tage): Kapazität {tempo:.2f} × {tage} − {pflicht} Pflichtblöcke "
                 f"(Klausuren + Nacharbeiten) = {kap:.0f} Blöcke für Themen; nötig kumuliert {kumuliert} → "
                 f"{'reicht' if kap >= kumuliert else 'REICHT NICHT'}")
    if not ok:
        L.append("ACHTUNG: Beim jetzigen Tempo erreichen nicht alle Themen rechtzeitig einmal Frei = ja.")
    return L


def main() -> None:
    ap = argparse.ArgumentParser(description="Lernreihenfolge nach erwarteten Klausurpunkten")
    ap.add_argument("--machbarkeit", action="store_true")
    ap.add_argument("--zeile", action="store_true")
    ap.add_argument("--heute", default=None, help="Stichtag YYYY-MM-DD (Standard: heute)")
    a = ap.parse_args()
    heute = date.fromisoformat(a.heute) if a.heute else date.today()
    cfg = load_semester_config()
    ep = erwartete_punkte(cfg)
    for m in cfg["modules_list"]:
        zeilen = rangliste(m, ep.get(m["code"], {}))
        if a.zeile:
            print(f"{m['code']}: Lernreihenfolge: " + " → ".join(z["id"] for z in zeilen))
            continue
        print(f"\n## {m['code']} – erwartete Punkte je Thema ({m['exam_points']}-P.-Klausur)\n")
        if not ep.get(m["code"]):
            print("Noch keine Gewichte: `00_start/altklausur_statistik.md`, Abschnitt 2, ausfüllen (Spalten `ID`, `Anteil`).\n")
        print("| Platz | ID | Thema | Häufigkeit | erw. Punkte | Hinweis |")
        print("|---:|---|---|:---:|---:|---|")
        for i, z in enumerate(zeilen, 1):
            hinweis = z["hinweis"]
            if z.get("vorgezogen"):
                hinweis = (hinweis + "; " if hinweis else "") + f"vorgezogen (Punkte-Rang {z['rang_punkte']}) {z['vorgezogen']}"
            print(f"| {i} | {z['id']} | {z['name'][:60]} | {z['haeufigkeit']} | {z['e']:.1f} | {hinweis} |")
    if a.machbarkeit:
        print("\n## Machbarkeit (alle Themen einmal Frei = ja bis 3 Wochen vor der Klausur)\n")
        for zeile in machbarkeit(heute, cfg):
            print("- " + zeile)


if __name__ == "__main__":
    main()
