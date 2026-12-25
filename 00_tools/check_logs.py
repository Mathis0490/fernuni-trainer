#!/usr/bin/env python3
"""
check_logs.py – Prüft Logs und Blätter vor jedem Commit (Git-Hook 00_tools/hooks/pre-commit).

Zwei Stufen:
  FEHLER   (Exit 1, Commit blockiert)
    holdout     Generalprobe (Holdout) im Projektordner vor holdout_unlock_date
    frei        Frei = ja ohne Nachweis ≥ 60 % (letztes Ergebnis)
    sitzt       Status `sitzt` ohne 2× hintereinander ≥ 90 % (W2/W3/Klausur)
    punkte      Punkteschema-Summe ≠ Aufgabenpunkte (loesung.md ↔ aufgaben.md)
    spoiler     Spoiler-Check schlägt bei einer aufgaben.md an
    ursache     Punktverlust ohne Ursache in korrektur.md/auswertung.md (ab URSACHE_AB)
  WARNUNG  (Exit 0)
    nummer      Lücken in LXX/WXX/KXX
    zu_frueh    Wiederholung vor dem Mindestabstand (2/5/10 Tage)
    ueberfaellig  W1/W2/W3 überfällig
    tageslimit  mehr Blöcke an einem Tag als max_bloecke_pro_tag
    fehlerlog   mehr als 10 offene Fehlerlog-Einträge

Ausgaben nennen nur Datei, Zeile, ID und Regel – nie Aufgaben- oder Lösungsinhalte.

Aufruf:
    .venv/bin/python 00_tools/check_logs.py            # Logs + alle Blätter (wie --alle)
    .venv/bin/python 00_tools/check_logs.py --staged   # Logs + nur die für den Commit vorgemerkten Blätter
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import csv
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

from stats import RELEARN_ABSTAND, faelligkeit, split_md_row  # noqa: E402

URSACHEN = ("Konzeptlücke", "Fachsprache fehlt", "Prozedur/Arbeitsgedächtnis", "Flüchtigkeit")
EINTRAG_RE = re.compile(r"\b([WK]\d+)\s*\((\d{4}-\d{2}-\d{2})\)[^·]*?\((\d+(?:[.,]\d+)?)\s*%\)")
PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
PUNKTE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*P\.?")
AUSSCHLUSS = {".git", ".venv", "__pycache__", "node_modules"}


class Befunde:
    def __init__(self) -> None:
        self.fehler: list[str] = []
        self.warnungen: list[str] = []

    def f(self, regel: str, ort: str, text: str) -> None:
        self.fehler.append(f"FEHLER  [{regel}] {ort} – {text}")

    def w(self, regel: str, ort: str, text: str) -> None:
        self.warnungen.append(f"WARNUNG [{regel}] {ort} – {text}")


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def zahl(s: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", (s or "").replace("*", ""))
    return float(m.group(0).replace(",", ".")) if m else None


def cfg() -> dict:
    p = ROOT / "semester_config.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


# Ursachen-Regel gilt für Korrekturen/Auswertungen ab diesem Datum (ältere Blätter haben keine Ursachen-Tabelle)
URSACHE_AB = date.fromisoformat(cfg().get("ursache_pflicht_ab") or "2000-01-01")


def module() -> list[tuple[str, Path]]:
    return [(m["code"], ROOT / m["folder"]) for m in cfg().get("modules", []) if (ROOT / m["folder"]).is_dir()]


def tabelle(path: Path, kopf_beginnt: str) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """Erste Tabelle, deren Kopfzeile mit kopf_beginnt beginnt: (Kopf, [(Zeilennr, Zellen)])."""
    kopf: list[str] = []
    zeilen: list[tuple[int, list[str]]] = []
    for nr, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not kopf:
            if line.startswith(kopf_beginnt):
                kopf = [c.strip() for c in split_md_row(line)]
            continue
        if not line.startswith("|"):
            break
        zellen = [c.strip() for c in split_md_row(line)]
        if all(re.match(r"^:?-+:?$", c) for c in zellen if c):
            continue
        zeilen.append((nr, zellen))
    return kopf, zeilen


def ergebnisse(zelle: str) -> list[tuple[date, float, str]]:
    return [(date.fromisoformat(d), float(p.replace(",", ".")), nr) for nr, d, p in EINTRAG_RE.findall(zelle or "")]


# --------------------------------------------------------------------------- FEHLER
def pruefe_holdouts(b: Befunde, heute: date) -> None:
    c = cfg()
    unlock = c.get("holdout_unlock_date")
    if not unlock or heute >= date.fromisoformat(unlock):
        return
    namen = {d for m in c.get("modules", []) for h in m.get("holdout_exams", []) for d in h.get("dateien", [])}
    groessen: set[int] = set()
    tresor = Path(os.path.expanduser(c.get("tresor") or "~/fernuni_tresor"))
    manifest = tresor / "MANIFEST.tsv"
    if manifest.is_file():
        with manifest.open(encoding="utf-8") as fh:
            for z in csv.DictReader(fh, delimiter="\t"):
                p = Path(z.get("tresor") or "")
                namen.add(p.name)
                if p.is_file():  # nur Dateigröße (stat), Inhalt wird nicht geöffnet
                    groessen.add(p.stat().st_size)
    for wurzel, ordner, dateien in os.walk(ROOT):
        ordner[:] = [o for o in ordner if o not in AUSSCHLUSS]
        for d in dateien:
            p = Path(wurzel) / d
            if d in namen:
                b.f("holdout", rel(p), f"Generalprobe vor {unlock} im Projektordner – zurück in den Tresor {tresor}")
            elif p.suffix.lower() == ".pdf" and p.stat().st_size in groessen and p.stat().st_size > 10_000:
                b.f("holdout", rel(p), "gleiche Dateigröße wie eine Generalprobe im Tresor (Kopie unter anderem Namen?)")


def lernblock_zeilen(mdir: Path) -> list[tuple[int, dict[str, str]]]:
    path = mdir / "01_status" / "lernblock_log.md"
    if not path.is_file():
        return []
    kopf, zeilen = tabelle(path, "| ID")
    keys = [k.lower() for k in kopf]
    out = []
    for nr, z in zeilen:
        if len(z) == len(keys) and re.match(r"^[A-Z]+\d+$", z[0]):
            out.append((nr, dict(zip(keys, z))))
    return out


def pruefe_frei(b: Befunde, code: str, mdir: Path) -> None:
    ort = rel(mdir / "01_status" / "lernblock_log.md")
    for nr, r in lernblock_zeilen(mdir):
        if not r.get("frei", "").lower().startswith("ja"):
            continue
        werte: list[tuple[date, float]] = []
        for k in ("w1", "w2", "w3"):
            werte += [(d, p) for d, p, _ in ergebnisse(r.get(k, ""))]
        m_lb = re.search(r"(\d{4}-\d{2}-\d{2})", r.get("lernblock / nacharbeit", ""))
        m_s3 = PCT_RE.search(r.get("stufe 3", ""))
        if m_lb and m_s3:
            werte.append((date.fromisoformat(m_lb.group(1)), float(m_s3.group(1).replace(",", "."))))
        if werte:
            letzter = max(werte)[1]
            if letzter < 60:
                b.f("frei", f"{ort}:{nr}", f"{r['id']}: Frei = ja, letztes Ergebnis {letzter:.0f} % (< 60 %)")
        elif not any(float(p.replace(",", ".")) >= 60 for p in PCT_RE.findall(r.get("nachweis", ""))):
            b.f("frei", f"{ort}:{nr}", f"{r['id']}: Frei = ja ohne Nachweis ≥ 60 %")


def klausur_ergebnisse(mdir: Path) -> dict[str, list[tuple[date, float]]]:
    out: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for f in sorted((mdir / "02_klausuren").glob("*/korrektur.md")):
        try:
            d = date.fromisoformat(f.parent.name[:10])
        except ValueError:
            continue
        kopf, zeilen = tabelle(f, "| Aufgabe")
        low = [k.lower() for k in kopf]
        if "id" not in low:
            continue
        i_id = low.index("id")
        i_err = next((i for i, k in enumerate(low) if k.startswith("erreicht")), None)
        i_max = next((i for i, k in enumerate(low) if k.startswith("max")), None)
        if i_err is None or i_max is None:
            continue
        for _, z in zeilen:
            if len(z) != len(low):
                continue
            err, mx = zahl(z[i_err]), zahl(z[i_max])
            for tid in re.findall(r"[A-Z]+\d+", z[i_id]):
                if err is not None and mx:
                    out[tid].append((d, 100 * err / mx))
    return out


def pruefe_sitzt(b: Befunde, code: str, mdir: Path) -> None:
    path = mdir / "01_status" / "themen_status.md"
    if not path.is_file():
        return
    kopf, zeilen = tabelle(path, "| ID")
    low = [k.lower() for k in kopf]
    if "status" not in low:
        return
    i_st = low.index("status")
    res = klausur_ergebnisse(mdir)
    for _, r in lernblock_zeilen(mdir):  # W1 zählt nicht
        for k in ("w2", "w3"):
            res[r["id"]] += [(d, p) for d, p, _ in ergebnisse(r.get(k, ""))]
    for nr, z in zeilen:
        if len(z) > i_st and z[i_st].strip().lower().startswith("sitzt"):
            letzte = sorted(res.get(z[0], []))[-2:]
            if len(letzte) < 2 or any(p < 90 for _, p in letzte):
                txt = ", ".join(f"{p:.0f} %" for _, p in letzte) or "keine"
                b.f("sitzt", f"{rel(path)}:{nr}", f"{z[0]}: `sitzt` ohne 2× hintereinander ≥ 90 % (letzte: {txt})")


def aufgaben_punkte(path: Path) -> tuple[dict[int, float], float | None]:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^punkte:\s*([\d.,]+)", text, re.M)
    gesamt = float(m.group(1).replace(",", ".")) if m else None
    pkt: dict[int, float] = {}
    for line in text.splitlines():
        m = re.match(r"^##\s+Aufgabe\s+(\d+)\b.*?\(`?(\d+(?:[.,]\d+)?)\s*P\.?`?\)", line)
        if m:
            pkt[int(m.group(1))] = float(m.group(2).replace(",", "."))
    return pkt, gesamt


def pruefe_punkte(b: Befunde, loesung: Path) -> None:
    """Je `## Aufgabe N` in loesung.md: Punkteschema-Summe (Zeile `Summe Aufgabe N`/`Summe`, sonst Summe der
    Teil-Summen `Summe Na`, `Summe Nb` …) = Punkte der Aufgabe in aufgaben.md. Kriterientabellen (Kopf mit
    `Punkte`) müssen außerdem in sich aufgehen (Kriterien = Summe-Zeile)."""
    aufgaben = loesung.parent / "aufgaben.md"
    if not aufgaben.is_file():
        return
    pkt, gesamt = aufgaben_punkte(aufgaben)
    if pkt and gesamt is not None and abs(sum(pkt.values()) - gesamt) > 0.01:
        b.f("punkte", rel(aufgaben), f"Summe der Aufgabenpunkte {sum(pkt.values()):g} ≠ punkte: {gesamt:g}")
    if not pkt:
        return
    aufgabe = None
    gesamt_zeile: dict[int, float] = {}
    teil_summen: dict[int, float] = defaultdict(float)
    kopf: list[str] = []
    krit = 0.0
    for nr, line in enumerate(loesung.read_text(encoding="utf-8").splitlines(), 1):
        m = re.match(r"^##\s+Aufgabe\s+(\d+)\b", line)
        if m:
            aufgabe = int(m.group(1))
            continue
        if re.match(r"^##\s", line):
            aufgabe = None
            continue
        if not line.startswith("|"):
            kopf, krit = [], 0.0
            continue
        zellen = [c.strip() for c in split_md_row(line)]
        if not kopf:
            kopf = [c.lower() for c in zellen]
            continue
        if all(re.match(r"^:?-+:?$", c) for c in zellen if c):
            continue
        punkte_tab = any("punkte" in k for k in kopf)
        erste = zellen[0].replace("*", "").strip()
        wert = zahl(zellen[-1])
        m_s = re.match(r"^Summe(?:\s+Aufgabe)?\s*(\d+)?([a-z])?\b", erste)
        if m_s and wert is not None:
            n = int(m_s.group(1)) if m_s.group(1) else aufgabe
            if punkte_tab and krit and abs(krit - wert) > 0.01:
                b.f("punkte", f"{rel(loesung)}:{nr}", f"Kriterien ergeben {krit:g} P., Summe-Zeile sagt {wert:g}")
            if n is not None:
                if m_s.group(2):
                    teil_summen[n] += wert
                else:
                    gesamt_zeile[n] = wert
            krit = 0.0
        elif punkte_tab and wert is not None and not erste.lower().startswith("gesamt"):
            krit += wert
    for n, soll in sorted(pkt.items()):
        ist = gesamt_zeile.get(n, teil_summen.get(n))
        if ist is None:
            b.f("punkte", rel(loesung), f"Aufgabe {n}: kein Punkteschema mit Summe-Zeile gefunden")
        elif abs(ist - soll) > 0.01:
            b.f("punkte", rel(loesung), f"Aufgabe {n}: Punkteschema {ist:g} P. ≠ aufgaben.md {soll:g} P.")


def pruefe_spoiler(b: Befunde, aufgaben: Path) -> None:
    try:
        from build_tablet_pdf import check_spoilers, parse_front_matter
    except SystemExit:
        b.w("spoiler", rel(aufgaben), "Spoiler-Check nicht verfügbar (Pakete fehlen)")
        return
    meta, body = parse_front_matter(aufgaben.read_text(encoding="utf-8"))
    for hit in check_spoilers(body, meta.get("typ", "klausur").strip().lower()):
        nur_ort = hit.split(":", 1)[0]  # „Zeile N“ – Inhalt nicht ausgeben
        b.f("spoiler", rel(aufgaben), f"{nur_ort}: möglicher Lösungshinweis")


def blatt_datum(ordner: Path) -> date | None:
    a = ordner / "aufgaben.md"
    if a.is_file():
        m = re.search(r"^machen_am:\s*(\d{4}-\d{2}-\d{2})", a.read_text(encoding="utf-8"), re.M)
        if m:
            return date.fromisoformat(m.group(1))
    try:
        return date.fromisoformat(ordner.name[:10])
    except ValueError:
        return None


def pruefe_ursache(b: Befunde, datei: Path) -> None:
    d = blatt_datum(datei.parent)
    try:
        d_ordner = date.fromisoformat(datei.parent.name[:10])
    except ValueError:
        d_ordner = d
    if not d_ordner or d_ordner < URSACHE_AB:
        return
    text = datei.read_text(encoding="utf-8")
    if "## Punktverlust nach Ursache" not in text:
        b.f("ursache", rel(datei), "Abschnitt `## Punktverlust nach Ursache` fehlt")
        return
    abschnitt = text.split("## Punktverlust nach Ursache", 1)[1].split("\n## ", 1)[0]
    verlust, summen = 0.0, 0.0
    tab = 0
    for block in re.split(r"\n\s*\n", abschnitt):
        zeilen = [l for l in block.splitlines() if l.startswith("|")]
        if not zeilen:
            continue
        tab += 1
        kopf = [c.strip().lower() for c in split_md_row(zeilen[0])]
        for line in zeilen[1:]:
            z = [c.strip() for c in split_md_row(line)]
            if all(re.match(r"^:?-+:?$", c) for c in z if c) or len(z) != len(kopf):
                continue
            if kopf[0].startswith("aufgabe"):
                i_v = next((i for i, k in enumerate(kopf) if k.startswith("verloren")), None)
                i_u = next((i for i, k in enumerate(kopf) if k.startswith("ursache")), None)
                if i_v is None or i_u is None:
                    b.f("ursache", rel(datei), "Tabelle braucht Spalten `verloren (P.)` und `Ursache`")
                    break
                if z[0].strip("* ").lower().startswith("summe"):
                    continue
                n_ur = sum(u in z[i_u] for u in URSACHEN)
                if n_ur != 1:
                    b.f("ursache", rel(datei), f"Aufgabe {z[0]}: genau 1 Ursache nötig (gefunden: {n_ur})")
                verlust += zahl(z[i_v]) or 0.0
            elif kopf[0].startswith("ursache"):
                if z[0].strip("* ").lower().startswith("summe"):
                    continue
                summen += zahl(z[-1]) or 0.0
    if tab < 2:
        b.f("ursache", rel(datei), "Verlusttabelle und Summentabelle je Ursache nötig")
    elif abs(verlust - summen) > 0.01:
        b.f("ursache", rel(datei), f"Verluste {verlust:g} P. ≠ Summentabelle {summen:g} P.")


# --------------------------------------------------------------------------- WARNUNGEN
def bloecke(mdir_oder_root: Path, muster: str) -> list[Path]:
    return sorted(p for p in mdir_oder_root.glob(muster) if p.is_dir())


def pruefe_nummern(b: Befunde) -> None:
    w_global: set[int] = set()
    for code, mdir in module():
        for art, unter in (("K", "02_klausuren"), ("L", "05_lernbloecke")):
            nrn = {int(m.group(1)) for p in bloecke(mdir / unter, "20*")
                   for m in [re.search(rf"_{art}(\d+)(?:_|$)", p.name)] if m}
            fehlend = sorted(set(range(1, max(nrn) + 1)) - nrn) if nrn else []
            if fehlend:
                b.w("nummer", f"{code}/{unter}", f"Lücke: {', '.join(f'{art}{n:02d}' for n in fehlend)}")
        for p in bloecke(mdir / "05_lernbloecke", "20*_W*"):
            m = re.search(r"_W(\d+)(?:_|$)", p.name)
            if m:
                w_global.add(int(m.group(1)))
    for p in bloecke(ROOT / "00_wiederholung", "20*_W*"):
        m = re.search(r"_W(\d+)(?:_|$)", p.name)
        if m:
            w_global.add(int(m.group(1)))
    if w_global:
        fehlend = sorted(set(range(1, max(w_global) + 1)) - w_global)
        if fehlend:
            b.w("nummer", "Wiederholungen", f"Lücke: {', '.join(f'W{n:02d}' for n in fehlend)}")


def pruefe_relearning(b: Befunde, code: str, mdir: Path, heute: date) -> None:
    ort = rel(mdir / "01_status" / "lernblock_log.md")
    for nr, r in lernblock_zeilen(mdir):
        m_lb = re.search(r"(\d{4}-\d{2}-\d{2})", r.get("lernblock / nacharbeit", ""))
        vorher = date.fromisoformat(m_lb.group(1)) if m_lb else None
        for stufe in ("W1", "W2", "W3"):
            e = ergebnisse(r.get(stufe.lower(), ""))
            if not e:
                break
            d = e[-1][0]
            if vorher and e[-1][2].startswith("W") and 0 <= (d - vorher).days < RELEARN_ABSTAND[stufe][0]:
                b.w("zu_frueh", f"{ort}:{nr}", f"{r['id']} {stufe} nach {(d - vorher).days} Tagen (Minimum {RELEARN_ABSTAND[stufe][0]})")
            vorher = d
        zeile = {"w1": r.get("w1", ""), "w2": r.get("w2", ""), "w3": r.get("w3", ""),
                 "lernblock": r.get("lernblock / nacharbeit", ""), "stufe3": r.get("stufe 3", "")}
        zeile |= {"W1": zeile["w1"], "W2": zeile["w2"], "W3": zeile["w3"],  # Spaltennamen der Vorlage
                  "Lernblock / Nacharbeit": zeile["lernblock"], "Stufe 3": zeile["stufe3"]}
        f = faelligkeit(zeile, heute)
        if f and f["status"] == "ueberfaellig":
            b.w("ueberfaellig", f"{ort}:{nr}", f"{r['id']} {f['stufe']} überfällig (Fenster {f['von']}–{f['bis']})")


def pruefe_tageslimit(b: Befunde) -> None:
    limit = int(cfg().get("max_bloecke_pro_tag") or 3)
    tage: dict[date, float] = defaultdict(float)
    ordner = [p for _, mdir in module() for p in bloecke(mdir, "0[235]_*/20*")] + bloecke(ROOT / "00_wiederholung", "20*")
    for o in ordner:
        d = blatt_datum(o)
        if not d:
            continue
        a = o / "aufgaben.md"
        dauer = None
        if a.is_file():
            m = re.search(r"^dauer:\s*(\d+)", a.read_text(encoding="utf-8"), re.M)
            dauer = int(m.group(1)) if m else None
        tage[d] += max(1, round((dauer or 45) / 60))
    for d, n in sorted(tage.items()):
        if n > limit:
            b.w("tageslimit", d.isoformat(), f"{n:g} Blöcke geplant/bearbeitet (max_bloecke_pro_tag = {limit})")


def pruefe_fehlerlog(b: Befunde, code: str, mdir: Path) -> None:
    path = mdir / "01_status" / "fehlerlog.md"
    if not path.is_file():
        return
    kopf, zeilen = tabelle(path, "| ID")
    low = [k.lower() for k in kopf]
    i_st = low.index("stand") if "stand" in low else None
    offen = [z for _, z in zeilen if re.match(r"^[A-Z]\d{2,}$", z[0]) and (i_st is None or len(z) <= i_st or z[i_st] != "3/3")]
    if len(offen) > 10:
        b.w("fehlerlog", rel(path), f"{len(offen)} offene Einträge (> 10) – zusammenfassen")


# --------------------------------------------------------------------------- Ablauf
def staged() -> list[Path]:
    out = subprocess.run(["git", "-c", "core.quotepath=off", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False).stdout
    return [ROOT / z for z in out.splitlines() if z]


def main() -> int:
    ap = argparse.ArgumentParser(description="Logs und Blätter prüfen (FEHLER blockieren den Commit)")
    ap.add_argument("--staged", action="store_true", help="Blätter nur prüfen, wenn sie im Commit sind")
    ap.add_argument("--alle", action="store_true", help="alle Blätter prüfen (Standard ohne --staged)")
    ap.add_argument("--heute", default=None, help="Datum YYYY-MM-DD (Test)")
    args = ap.parse_args()
    heute = date.fromisoformat(args.heute) if args.heute else date.today()
    b = Befunde()

    pruefe_holdouts(b, heute)
    for code, mdir in module():
        pruefe_frei(b, code, mdir)
        pruefe_sitzt(b, code, mdir)
        pruefe_relearning(b, code, mdir, heute)
        pruefe_fehlerlog(b, code, mdir)
    pruefe_nummern(b)
    pruefe_tageslimit(b)

    if args.staged and not args.alle:
        dateien = staged()
        ordner = {p.parent for p in dateien if p.name in ("aufgaben.md", "loesung.md", "korrektur.md", "auswertung.md")}
    else:
        ordner = {p.parent for p in ROOT.glob("**/aufgaben.md") if not (set(p.parts) & AUSSCHLUSS)}
        ordner |= {p.parent for n in ("korrektur.md", "auswertung.md") for p in ROOT.glob(f"**/{n}") if not (set(p.parts) & AUSSCHLUSS)}
    for o in sorted(ordner):
        if o.name == "beispiel" or "00_tools" in o.parts:
            continue
        if (o / "aufgaben.md").is_file():
            pruefe_spoiler(b, o / "aufgaben.md")
        if (o / "loesung.md").is_file():
            pruefe_punkte(b, o / "loesung.md")
        for n in ("korrektur.md", "auswertung.md"):
            if (o / n).is_file():
                pruefe_ursache(b, o / n)

    for z in b.fehler + b.warnungen:
        print(z)
    print(f"check_logs: {len(b.fehler)} Fehler, {len(b.warnungen)} Warnungen")
    if b.fehler:
        print("Commit blockiert. Ursache beheben – niemals --no-verify / -n.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
