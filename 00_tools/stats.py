#!/usr/bin/env python3
"""
stats.py – Deterministische Lern- und Klausurstatistik (modulunabhängig, gesteuert über semester_config.json).

Liest klausur_log.md, fehlerlog.md, themen_status.md und lernblock_log.md aus allen Modulordnern
(für den 1:1-Takt zusätzlich die Köpfe von 02_klausuren/*/aufgaben.md), berechnet Durchschnitte, Trends
(letzte 3 Klausuren), die Ergebnisse je Klausurteil und gibt eine kompakte Übersicht (optional --json) aus.

Aufruf:
    .venv/bin/python 00_tools/stats.py
    .venv/bin/python 00_tools/stats.py --json
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import json
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from config_loader import ID_RE, ROOT, load_semester_config, teil_von_id, themen_muster
from md_tabellen import bereich, falle, gewicht, parse_archive_table, parse_md_table, split_md_row  # noqa: F401

GIT_CACHE_PATH = ROOT / "00_tools" / "dashboard" / "git_history.json"
GIT_ALT_PATH = ROOT / "00_tools" / "dashboard" / "git_history_alt.json"  # Verlauf eines übernommenen Trainers


def load_holdouts(today: date) -> list[dict[str, Any]]:
    """Gesperrte Generalproben je Modul aus semester_config.json (nur Titel, nie Inhalte)."""
    cfg = load_semester_config()
    unlock_iso = cfg["holdout_unlock_date"]
    unlocked = bool(unlock_iso) and today >= date.fromisoformat(unlock_iso)
    out: list[dict[str, Any]] = []
    for m in cfg["modules_list"]:
        for h in m["holdout_exams"]:
            out.append({
                "modul": m["code"],
                "bereich": h.get("bereich", ""),
                "titel": h.get("titel", ""),
                "dateien": list(h.get("dateien") or []),
                "unlock_iso": unlock_iso,
                "unlocked": unlocked,
            })
    return out


DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_")
FOLDER_NR_RE = re.compile(r"(?:^|_)(K\d+)(?:_|$)", re.IGNORECASE)


def parse_front_matter(text: str) -> dict[str, str]:
    """Liest ausschließlich den YAML-artigen Kopfbereich zwischen '---'."""
    meta: dict[str, str] = {}
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip()
    return meta


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def scan_created_exams(mdir: Path) -> list[dict[str, Any]]:
    """Erfasst alle erstellten Klausuren in 02_klausuren/ inkl. Front-Matter."""
    result: list[dict[str, Any]] = []
    kdir = mdir / "02_klausuren"
    if not kdir.is_dir():
        return result
    for folder in sorted(kdir.iterdir()):
        if not folder.is_dir():
            continue
        meta: dict[str, str] = {}
        aufgaben = folder / "aufgaben.md"
        if aufgaben.is_file():
            meta = parse_front_matter(aufgaben.read_text(encoding="utf-8", errors="replace"))
        m_folder_date = DATE_RE.match(folder.name)
        folder_date = m_folder_date.group(1) if m_folder_date else ""
        datum_d = _parse_iso_date(meta.get("datum")) or _parse_iso_date(folder_date)
        machen_d = _parse_iso_date(meta.get("machen_am"))
        eff_d = machen_d or datum_d

        nr = (meta.get("klausur") or "").strip().upper()
        if not nr:
            m_nr = FOLDER_NR_RE.search(folder.name)
            nr = m_nr.group(1).upper() if m_nr else ""

        result.append(
            {
                "nr": nr,
                "titel": (meta.get("titel") or folder.name).strip(),
                "datum": datum_d.isoformat() if datum_d else "",
                "machen_am": machen_d.isoformat() if machen_d else "",
                "tageszeit": (meta.get("tageszeit") or "").strip(),
                "punkte": (meta.get("punkte") or "").strip(),
                "dauer": (re.match(r"\d+", meta.get("dauer") or "") or [""])[0],
                "folder": folder.name,
                "effective_date": eff_d.isoformat() if eff_d else None,
            }
        )
    return result


def _parse_exam_num(nr: str) -> int:
    m = re.search(r"(\d+)", nr or "")
    return int(m.group(1)) if m else 0


def scan_nacharbeiten(mdir: Path, klausuren: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Erfasst alle Nacharbeiten in 03_nacharbeit/ inkl. Front-Matter und Vorholen-Felder."""
    result: list[dict[str, Any]] = []
    ndir = mdir / "03_nacharbeit"
    if not ndir.is_dir():
        return result

    done_nrs = {
        (r.get("Nr") or "").strip().upper()
        for r in klausuren
        if r.get("nacharbeit_done") and (r.get("Nr") or "").strip()
    }

    for folder in sorted(ndir.iterdir()):
        if not folder.is_dir():
            continue
        blatt = folder / "nacharbeit_blatt.md"
        if not blatt.is_file():
            continue
        meta = parse_front_matter(blatt.read_text(encoding="utf-8", errors="replace"))
        m_folder_date = DATE_RE.match(folder.name)
        folder_date = m_folder_date.group(1) if m_folder_date else ""
        datum_d = _parse_iso_date(meta.get("datum")) or _parse_iso_date(folder_date)
        machen_d = _parse_iso_date(meta.get("machen_am"))
        eff_d = machen_d or datum_d

        nr = ""
        for cand in (meta.get("klausur") or "", folder.name):
            m_nr = FOLDER_NR_RE.search(cand)
            if m_nr:
                nr = m_nr.group(1).upper()
                break

        vorholen_raw = (meta.get("vorholen") or "").strip()
        vorholen = [x.strip().upper() for x in re.split(r"[,;\s]+", vorholen_raw) if x.strip()]

        result.append(
            {
                "nr": nr,
                "titel": (meta.get("titel") or folder.name).strip(),
                "datum": datum_d.isoformat() if datum_d else "",
                "machen_am": machen_d.isoformat() if machen_d else "",
                "tageszeit": (meta.get("tageszeit") or "").strip(),
                "dauer": (meta.get("dauer") or "45").strip(),
                "fehler": (meta.get("fehler") or "").strip(),
                "vorholen": vorholen,
                "done": bool(nr and nr in done_nrs),
                "folder": folder.name,
                "effective_date": eff_d.isoformat() if eff_d else None,
            }
        )

    result.sort(key=lambda x: (x.get("effective_date") or "", x.get("nr") or "", x.get("folder") or ""))
    return result


PHASEN_NAMEN = ("Aufbau", "Festigen", "Generalproben")


def phasen(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Phasen des Wochenplans aus semester_config.json (`bis`, Anzahlen, wahlweise `name`, `kurz`, `ziel`)."""
    out: list[dict[str, Any]] = []
    start = ""
    plan = cfg["wochenplan"]
    for i, p in enumerate(plan):
        kurz = p.get("kurz") or (PHASEN_NAMEN[i] if len(plan) == 3 else f"Phase {i + 1}")
        neu, wdh, kl, na = (int(p.get(k) or 0) for k in ("neue_themen", "wiederholungen", "klausuren", "nacharbeiten"))
        out.append({
            "start_iso": start, "end_iso": str(p["bis"]), "short": kurz,
            "name": p.get("name") or (f"Phase {i + 1} · {kurz}" if len(plan) == 3 else kurz),
            "goal": p.get("ziel") or "Pro Woche " + ", ".join(
                f"{n} {ez if n == 1 else mz}" for n, ez, mz in (
                    (neu, "neues Thema", "neue Themen"), (wdh, "Wiederholung", "Wiederholungen"),
                    (kl, "Klausur", "Klausuren"), (na, "Nacharbeit", "Nacharbeiten")) if n) + ".",
            "neu": neu, "wiederholung": wdh, "klausuren": kl, "nacharbeit": na,
        })
        start = (date.fromisoformat(str(p["bis"])) + timedelta(days=1)).isoformat()
    return out


def lade_lernreihenfolge(mod: dict[str, Any], gewichte: dict[str, dict]) -> list[dict[str, Any]]:
    """Reihenfolge aus der Zeile „Lernreihenfolge:“ in <Modul>/01_status/themen_status.md (einzige Quelle).
    punkte = erwartete Punkte in der echten Klausur (00_tools/reihenfolge.py)."""
    import reihenfolge as rf  # liegt neben stats.py

    path = mod["dir"] / "01_status" / "themen_status.md"
    m = re.search(r"^Lernreihenfolge:\s*(.+)$", path.read_text(encoding="utf-8"), re.M) if path.is_file() else None
    info = {z["id"]: z for z in rf.rangliste(mod, gewichte)}
    ids = [i for i in ID_RE.findall(m.group(1)) if i in info] if m else []
    out = []
    for tid in ids:
        z = info[tid]
        name = re.sub(r"\s*\(.*?\)", "", z["name"]).strip() or z["name"]
        item: dict[str, Any] = {"id": tid, "name": name, "punkte": round(z["e"], 1)}
        if z.get("vorgezogen"):
            item["hinweis"] = "vorgezogen: " + z["vorgezogen"].split(":")[0]
        out.append(item)
    return out


# ------------------------------------------------------------ Successive Relearning (W1/W2/W3)
EINTRAG_RE = re.compile(r"\b([WK]\d+)\s*\((\d{4}-\d{2}-\d{2})\)[^·]*?\((\d+(?:[.,]\d+)?)\s*%\)")
# Abstand in Tagen (von, bis) bis zur nächsten Wiederholung, abhängig von der zuletzt erreichten Stufe
RELEARN_ABSTAND = {"W1": (2, 3), "W2": (5, 7), "W3": (10, 14), "W3+": (10, 14)}


def letzter_eintrag(zelle: str) -> dict[str, Any] | None:
    """Letzter Eintrag `WXX (YYYY-MM-DD): … (p %)` einer W-Zelle."""
    treffer = EINTRAG_RE.findall(zelle or "")
    if not treffer:
        return None
    nr, iso, pct = treffer[-1]
    return {"nr": nr, "datum": date.fromisoformat(iso), "pct": float(pct.replace(",", "."))}


def faelligkeit(row: dict[str, Any], today: date, klausur: date | None = None) -> dict[str, Any] | None:
    """Nächste Wiederholung eines Teilthemas (Stufe, Fenster, Status) oder None (erst neuer Lernblock nötig).
    Jede Stufe (W1, W2, W3) entfällt, wenn ihr frühester Termin am oder nach dem Klausurtag liegt;
    liegt nur das Fensterende danach, endet das Fenster am Vortag der Klausur."""
    w = {k: letzter_eintrag(row.get(k.lower(), "")) for k in ("W1", "W2", "W3")}
    stufe, basis = None, None
    if w["W3"]:
        if w["W3"]["pct"] >= 60:
            stufe, basis = "W3+", w["W3"]["datum"]
    elif w["W2"]:
        if w["W2"]["pct"] >= 60:
            stufe, basis = "W3", w["W2"]["datum"]
    elif w["W1"]:
        if w["W1"]["pct"] >= 60:
            stufe, basis = "W2", w["W1"]["datum"]
    else:
        m_lb = re.search(r"(\d{4}-\d{2}-\d{2})", row.get("lernblock", ""))
        m_s3 = re.search(r"(\d+(?:[.,]\d+)?)\s*%", row.get("stufe3", ""))
        if m_lb and m_s3 and float(m_s3.group(1).replace(",", ".")) >= 60:
            stufe, basis = "W1", date.fromisoformat(m_lb.group(1))
    if not stufe:
        return None
    lo, hi = RELEARN_ABSTAND[stufe]
    von, bis = basis + timedelta(days=lo), basis + timedelta(days=hi)
    if klausur:
        if von >= klausur:
            return None  # Wiederholung passt nicht mehr vor die Klausur → entfällt
        bis = min(bis, klausur - timedelta(days=1))
    status = "ueberfaellig" if today > bis else ("faellig" if today >= von else "spaeter")
    return {"stufe": "W3" if stufe == "W3+" else stufe, "von": von.isoformat(), "bis": bis.isoformat(), "status": status}


def scan_lernbloecke(mod: dict[str, Any]) -> list[dict[str, Any]]:
    """Lernblöcke (LXX) und Wiederholungen (WXX) aus 05_lernbloecke/; erledigt, sobald auswertung.md existiert."""
    result: list[dict[str, Any]] = []
    # Gemeinsame Wiederholungsblätter mehrerer Module liegen in 00_wiederholung/ (Kopf: `module: <Code>, <Code>`)
    ordner = sorted((mod["dir"] / "05_lernbloecke").glob("*/")) + sorted((ROOT / "00_wiederholung").glob("*/"))
    for folder in ordner:
        is_wdh = (folder / "aufgaben.md").is_file()
        blatt = folder / ("aufgaben.md" if is_wdh else "nacharbeit_blatt.md")
        if not blatt.is_file():
            continue
        meta = parse_front_matter(blatt.read_text(encoding="utf-8", errors="replace"))
        if folder.parent.name == "00_wiederholung" and mod["code"] not in re.split(r"[,;\s]+", meta.get("module") or ""):
            continue
        m_date = DATE_RE.match(folder.name)
        dauer = (meta.get("dauer") or ("45" if is_wdh else "60")).strip()
        punkte = (meta.get("punkte") or "").strip()
        result.append(
            {
                "kind": "wiederholung" if is_wdh else "lernblock",
                "nr": (meta.get("klausur") or "").strip().upper(),
                "thema": (meta.get("thema") or "").strip().upper(),
                "titel": (meta.get("titel") or folder.name).strip(),
                "datum": (meta.get("datum") or (m_date.group(1) if m_date else "")).strip(),
                "machen_am": (meta.get("machen_am") or "").strip(),
                "meta_info": f"{dauer} Min." + (f" · {punkte} P." if punkte else ""),
                "done": (folder / "auswertung.md").is_file(),
            }
        )
    return result


def _auswertung_kopf(ordner: Path) -> tuple[str, float | None, float | None]:
    """Aus auswertung.md: Tag der Bearbeitung, Gesamt-Prozent und Prozent in Stufe 3 (None, wenn nicht angegeben)."""
    zeilen = (ordner / "auswertung.md").read_text(encoding="utf-8", errors="replace").splitlines()
    tag, gesamt, stufe3 = "", None, None
    for z in zeilen[:40]:
        if not tag and re.search(r"\*\*(Bearbeitet am|Abgabe-Datum|Datum)", z):
            m = re.search(r"\d{4}-\d{2}-\d{2}", z)
            tag = m.group(0) if m else ""
        if gesamt is None and re.search(r"\*\*(Ergebnis gesamt|Gesamtergebnis|Erreichte Punkte|Gesamt\*\*)", z):
            gesamt = _quote(z)
        if stufe3 is None and re.match(r"\s*(- \*\*Stufe 3|\| \*\*Stufe 3)", z):
            stufe3 = _quote(z)
    return tag, gesamt, stufe3


def _quote(zeile: str) -> float | None:
    """Erstes „a / b“ (auch als Tabellenzellen „a | b“) einer Zeile in Prozent."""
    m = re.search(r"(\d+(?:,\d+)?)\*{0,2}\s*[/|]\s*\*{0,2}(\d+(?:,\d+)?)", zeile)
    if not m:
        return None
    a, b = (float(x.replace(",", ".")) for x in m.groups())
    return round(100 * a / b, 2) if b else None


def scan_geschafft(mods: list[dict[str, Any]], klausuren: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Alle erledigten Blöcke aller Module in zeitlicher Folge (Diagramm „Was du schon geschafft hast“).

    Klausuren aus dem Klausur-Log, sonst jeder Ordner mit auswertung.md. Ein gemeinsames Wiederholungsblatt
    mehrerer Module zählt einmal (`modul` = "beide").
    """
    result: list[dict[str, Any]] = []
    muster = themen_muster(mods)
    for code, rows in klausuren.items():
        for r in rows:
            if _parse_iso_date(r.get("Datum")):
                result.append({"art": "klausur", "modul": code, "nr": (r.get("Nr") or "").strip(), "thema": "",
                               "titel": (r.get("Fokus") or "").strip(), "datum": r["Datum"].strip(),
                               "pct": r.get("pct_num"), "stufe3": None})
    ordner = [(m["code"], p) for m in mods for u in ("03_nacharbeit", "05_lernbloecke")
              for p in sorted((m["dir"] / u).glob("*/"))]
    ordner += [("beide", p) for p in sorted((ROOT / "00_wiederholung").glob("*/"))]
    for code, p in ordner:
        is_wdh = (p / "aufgaben.md").is_file()
        blatt = p / ("aufgaben.md" if is_wdh else "nacharbeit_blatt.md")
        if not blatt.is_file() or not (p / "auswertung.md").is_file():
            continue
        meta = parse_front_matter(blatt.read_text(encoding="utf-8", errors="replace"))
        tag, gesamt, stufe3 = _auswertung_kopf(p)
        titel = (meta.get("titel") or p.name).strip()
        m_id = muster.search(f"{meta.get('thema') or ''} {titel}")
        m_nr = re.search(r"[KLW]\d{2}", f"{meta.get('klausur') or ''} {p.name}")
        result.append({
            "art": "nacharbeit" if p.parent.name == "03_nacharbeit" else ("wiederholung" if is_wdh else "lernblock"),
            "modul": code, "nr": m_nr.group(0) if m_nr else "", "thema": m_id.group(0) if m_id else "",
            "titel": titel, "datum": tag or (meta.get("machen_am") or p.name[:10]).strip(),
            "pct": gesamt, "stufe3": stufe3,
        })
    result.sort(key=lambda b: (b["datum"], b["modul"], b["nr"]))
    return result


_PROGNOSE_CACHE: dict[str, Any] = {}


def lade_prognose() -> dict[str, Any]:
    """Prognose je Modul (00_tools/prognose.py): Σ Klausurgewicht × Beherrschung der letzten 2 Ergebnisse."""
    if not _PROGNOSE_CACHE:
        import prognose as pg  # liegt neben stats.py
        _PROGNOSE_CACHE.update(pg.alle())
    return _PROGNOSE_CACHE


def build_lernreihenfolge(
    mod: dict[str, Any], gewichte: dict[str, dict], log: list[dict[str, Any]], lernbloecke: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Themen der Reihenfolge mit Stand: frei, wiederholen (Stufe 3 ≥ 60 %), arbeit oder offen."""
    result: list[dict[str, Any]] = []
    for item in lade_lernreihenfolge(mod, gewichte):
        rows = [
            r for r in log
            if r["id"] == item["id"]
        ]
        geplant = next((b for b in lernbloecke if not b["done"] and b["kind"] == "lernblock" and b["thema"] == item["id"]), None)
        row = rows[-1] if rows else None
        m_pct = re.search(r"(\d+(?:[.,]\d+)?)\s*%", row["stufe3"]) if row else None
        jetzt = [r["faellig"] for r in rows if r.get("faellig") and r["faellig"]["status"] != "spaeter"]
        if jetzt:
            stand, text = "wiederholen", f"{jetzt[0]['stufe']} fällig"
        elif rows and all(r["frei"] for r in rows):
            stand, text = "frei", "frei für Klausuren"
        elif geplant:
            stand, text = "arbeit", f"{geplant['nr']} geplant"
        elif m_pct and float(m_pct.group(1).replace(",", ".")) >= 60:
            stand, text = "wiederholen", "Wiederholung fällig"
        elif row:
            stand, text = "arbeit", "in Arbeit"
        else:
            stand, text = "offen", "offen"
        result.append(item | {"stand": stand, "text": text})
    naechstes = next((r for r in result if r["stand"] == "offen"), None)
    if naechstes:
        naechstes["text"] = "als Nächstes neu"
    return result


def build_vorhol_queue(
    mod: dict[str, Any],
    themen: list[dict[str, str]],
    prepped: set[str],
    planned_vorholen: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Priorisierte Warteschlange noch ungeprüfter Themen nach Klausurgewicht."""
    planned_set = planned_vorholen or set()
    queue: list[dict[str, Any]] = []
    for t in themen:
        st = (t.get("Status") or "").strip().lower()
        practiced = (t.get("Zuletzt geübt") or "").strip()
        if st != "im aufbau" or practiced not in ("", "-", "–"):
            continue
        tid = (t.get("ID") or "").strip().upper()
        thema = (t.get("Thema") or "").strip()
        weight = gewicht(t)

        ratio = 0.0
        ratio_pct = 0
        m_frac = re.search(r"(\d+)\s*/\s*(\d+)", weight)
        if m_frac and int(m_frac.group(2)) > 0:
            ratio = int(m_frac.group(1)) / int(m_frac.group(2))
            ratio_pct = round(100.0 * ratio)

        max_pts = 0
        m_pts = re.search(r"(?:(\d+)\s*[–-]\s*)?(\d+)\s*P\.", weight)
        if m_pts:
            max_pts = int(m_pts.group(2))

        is_special = "nicht im kurstext" in f"{thema} {weight}".lower()
        area = teil_von_id(mod, tid, t) or bereich(t)

        queue.append(
            {
                "id": tid,
                "area": area,
                "thema": thema,
                "weight": weight,
                "ratio": round(ratio, 3),
                "ratio_pct": ratio_pct,
                "max_pts": max_pts,
                "is_special": is_special,
                "prepped": tid in prepped,
                "planned_vorholen": tid in planned_set,
            }
        )

    queue.sort(key=lambda x: (x["is_special"], -x["ratio"], -x["max_pts"], x["id"]))
    return queue


def created_exam_dates(mdir: Path) -> list[date]:
    """Termine aller erstellten Klausuren (auch noch nicht geschriebener).

    Pro Ordner in 02_klausuren/ zählt machen_am aus dem Kopf von aufgaben.md,
    sonst datum, sonst das Datum im Ordnernamen.
    """
    dates: list[date] = []
    for exam in scan_created_exams(mdir):
        d = _parse_iso_date(exam.get("effective_date"))
        if d is not None:
            dates.append(d)
    return dates


def parse_fraction(val: str) -> tuple[float, float] | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)", val or "")
    if not m:
        return None
    return float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))


def parse_pct(val: str) -> float | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", val or "")
    return float(m.group(1).replace(",", ".")) if m else None


def trend_label(pcts: list[float]) -> str:
    if len(pcts) < 2:
        return "noch zu wenig Daten"
    recent = pcts[-3:]
    diff = recent[-1] - recent[0]
    if diff >= 5.0:
        return f"steigend (+{diff:.1f} Pp.)"
    if diff <= -5.0:
        return f"fallend ({diff:.1f} Pp.)"
    return f"stabil ({diff:+.1f} Pp.)"


_GIT_TAGS_ORDER = ("regeln", "tools", "klausur", "nacharbeit", "status")
_SYSTEM_META_FILES = {"einrichten.py", "einrichten_windows.bat", "START_HIER.md", "AGENTS.md", ".gitignore", "README.md",
                      "LICENSE"}
_REGEL_DATEIEN = ("GEMINI.md", "CLAUDE.md", "PERSOENLICH.md", "ANTIGRAVITY_PROMPT.md")
_DASHBOARD_GEN_FILES = {"00_tools/dashboard/index.html", "00_tools/dashboard/git_history.json"}
_KEY_CONTENT_FILES = (
    "korrektur.md",
    "auswertung.md",
    "aufgaben.md",
    "nacharbeit_blatt.md",
    "klausur_log.md",
    "fehlerlog.md",
    "themen_status.md",
)


def _classify_commit(
    subject: str, files: list[dict[str, Any]], mods: list[dict[str, Any]]
) -> tuple[list[str], str, list[str], list[str]]:
    """Ordnet einem Git-Commit Tags, Hauptkategorie, betroffene Module und bis zu 4 Schlüsseldateien zu."""
    paths = [str(f.get("path") or "") for f in files]

    raw_tags: set[str] = set()
    if any(p in _REGEL_DATEIEN or p.startswith("kommandos/") for p in paths):
        raw_tags.add("regeln")
    if any(
        (p.startswith("00_tools/") and p not in _DASHBOARD_GEN_FILES) or p in _SYSTEM_META_FILES
        for p in paths
    ):
        raw_tags.add("tools")
    if any("/02_klausuren/" in p for p in paths):
        raw_tags.add("klausur")
    if any("/03_nacharbeit/" in p for p in paths):
        raw_tags.add("nacharbeit")
    if any("/01_status/" in p or "/04_quellen/" in p for p in paths):
        raw_tags.add("status")
    if not raw_tags:
        raw_tags.add("tools")
    tags = [t for t in _GIT_TAGS_ORDER if t in raw_tags]

    def _is_tool_line_file(p: str) -> bool:
        return (
            (p.startswith("00_tools/") and p.endswith(".py"))
            or (p.startswith("00_tools/") and p.endswith((".sh", ".js", ".css")))
            or p in ("einrichten.py", "AGENTS.md")
        )

    tools_lines = sum(int(f.get("added", 0)) + int(f.get("deleted", 0)) for f in files if _is_tool_line_file(str(f.get("path") or "")))
    content_lines = sum(
        int(f.get("added", 0)) + int(f.get("deleted", 0))
        for f in files
        if "/02_klausuren/" in str(f.get("path") or "") or "/03_nacharbeit/" in str(f.get("path") or "")
    )

    if "regeln" in tags:
        category = "tools" if ("tools" in tags and tools_lines > 150) else "regeln"
    elif "tools" in tags:
        if ("klausur" in tags or "nacharbeit" in tags) and content_lines > tools_lines:
            category = "klausur" if "klausur" in tags else "nacharbeit"
        else:
            category = "tools"
    elif "klausur" in tags:
        category = "klausur"
    elif "nacharbeit" in tags:
        category = "nacharbeit"
    else:
        category = "status"

    modules = [m["code"] for m in mods if any(p.startswith(m["folder"] + "/") for p in paths)]
    if not modules:
        modules = [m["code"] for m in mods if m["code"] in subject]

    key_files: list[str] = []

    def _add_key(lbl: str) -> None:
        if len(key_files) < 4 and lbl not in key_files:
            key_files.append(lbl)

    for regel in _REGEL_DATEIEN:
        if regel in paths:
            _add_key(regel)
    if "AGENTS.md" in paths:
        _add_key("AGENTS.md")
    for p in paths:
        pp = Path(p)
        if pp.parent == Path("00_tools") and pp.suffix == ".py":
            _add_key(pp.name)
    if "einrichten.py" in paths:
        _add_key("einrichten.py")

    content_cands: list[tuple[int, str, str]] = []
    for p in paths:
        name = Path(p).name
        if name in _KEY_CONTENT_FILES:
            code = next((m["code"] for m in mods if p.startswith(m["folder"] + "/")), "")
            lbl = f"{code} {name}".strip()
            content_cands.append((_KEY_CONTENT_FILES.index(name), p, lbl))
    content_cands.sort(key=lambda item: (item[0], item[1]))
    for _, _, lbl in content_cands:
        _add_key(lbl)

    if not key_files and "00_tools/dashboard/index.html" in paths:
        _add_key("index.html")

    return tags, category, modules, key_files


def _build_git_history_payload(commits: list[dict[str, Any]], source: str) -> dict[str, Any]:
    """Berechnet Aggregatzähler und chronologische Tagesstatistik für die Git-Timeline."""
    by_tag = {t: sum(1 for c in commits if t in (c.get("tags") or [])) for t in _GIT_TAGS_ORDER}
    daily_map: dict[str, dict[str, Any]] = {}
    for c in commits:
        d = str(c.get("date") or "")
        if not d:
            continue
        if d not in daily_map:
            try:
                disp = date.fromisoformat(d).strftime("%d.%m.")
            except ValueError:
                disp = d
            daily_map[d] = {
                "date": d,
                "display": disp,
                "total": 0,
                "regeln": 0,
                "tools": 0,
                "klausur": 0,
                "nacharbeit": 0,
                "status": 0,
            }
        entry = daily_map[d]
        entry["total"] += 1
        cat = str(c.get("category") or "tools")
        if cat in _GIT_TAGS_ORDER:
            entry[cat] += 1

    return {
        "source": source,
        "total": len(commits),
        "by_tag": by_tag,
        "daily": [daily_map[k] for k in sorted(daily_map)],
        "commits": commits,
    }


def lies_git_commits(root: Path, mods: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Commits eines Ordners mit Dateiliste und Einordnung (neueste zuerst); leer ohne Git."""
    if not (root / ".git").exists() or not shutil.which("git"):
        return []
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", "log", f"-n{limit}", "--numstat", "--date=iso-strict",
         "--format=__COMMIT__\x1f%H\x1f%h\x1f%aI\x1f%s"],
        cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if proc.returncode != 0:
        return []
    commits: list[dict[str, Any]] = []
    for raw_line in proc.stdout.splitlines():
        if raw_line.startswith("__COMMIT__\x1f"):
            _, full_hash, short_hash, ts, subject = raw_line.split("\x1f", 4)
            commits.append({"hash": full_hash, "short_hash": short_hash, "timestamp": ts, "date": ts[:10],
                            "time": ts[11:16], "subject": subject, "files": []})
            continue
        cols = raw_line.split("\t", 2)
        if commits and len(cols) == 3:
            added, deleted, path_str = cols
            commits[-1]["files"].append({
                "path": path_str, "added": 0 if added == "-" else int(added), "deleted": 0 if deleted == "-" else int(deleted),
                "binary": "-" in (added, deleted)})
    for c in commits:
        c["files_count"] = len(c["files"])
        c["insertions"] = sum(f["added"] for f in c["files"])
        c["deletions"] = sum(f["deleted"] for f in c["files"])
        c["tags"], c["category"], c["modules"], c["key_files"] = _classify_commit(c["subject"], c["files"], mods)
    return commits


def _lies_json_liste(path: Path) -> list[dict[str, Any]]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    d = d.get("commits") if isinstance(d, dict) else d
    return [c for c in d if isinstance(c, dict) and "files" in c] if isinstance(d, list) else []


def collect_git_history(limit: int = 200) -> dict[str, Any]:
    """Git-Verlauf live aus `.git`, sonst aus `git_history.json` (Server). Nach einer Übernahme kommt der Verlauf
    des alten Trainers (`git_history_alt.json`) dahinter."""
    commits = lies_git_commits(ROOT, load_semester_config()["modules_list"], limit)
    if commits:
        return _build_git_history_payload((commits + _lies_json_liste(GIT_ALT_PATH))[:limit], "git")
    cached = _lies_json_liste(GIT_CACHE_PATH) or _lies_json_liste(GIT_ALT_PATH)
    return _build_git_history_payload(cached, "cache" if cached else "empty")


def export_git_history_cache(history: dict[str, Any] | None = None) -> Path:
    """Schreibt den Git-Verlauf als statischen JSON-Cache für Hosts ohne `.git/`."""
    data = history if history is not None else collect_git_history()
    GIT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    GIT_CACHE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return GIT_CACHE_PATH


LERNSTOPP_TAGE = 7  # letzte Woche vor jeder Klausur: keine neuen Themen


def _zahl_de(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def build_milestones(cfg: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """Meilensteine aus semester_config.json plus Klausurtage, Lernstopp und Freigabe der Generalproben.
    Automatische Einträge entfallen, wenn am selben Tag schon ein eigener mit demselben Sinn steht."""
    defs = [(str(m["date"]), str(m.get("title", "")), str(m.get("desc") or m.get("detail") or ""), str(m.get("kind") or "phase"))
            for m in cfg["milestones"] if m.get("date")]
    eigene = list(defs)
    unlock = cfg["holdout_unlock_date"]
    if unlock and any(m["holdout_exams"] for m in cfg["modules_list"]) and not any(d[0] == unlock for d in eigene):
        defs.append((unlock, "Holdout-Freigabe", "Generalproben aus dem Tresor zurückholen (MANIFEST.tsv)", "phase"))
    for m in cfg["modules_list"]:
        code = m["code"]
        stopp = (m["exam"] - timedelta(days=LERNSTOPP_TAGE)).isoformat()
        if not any(d[0] == stopp and "lernstopp" in d[1].lower() and code in d[1] for d in eigene):
            defs.append((stopp, f"Lernstopp neue Themen {code}", "Nur noch Wiederholungen, Fehlerlog, Karteikarten", "phase"))
        if not any(d[0] == m["exam_date"] and d[3] == "exam" and code in d[1] for d in eigene):
            teile = " + ".join(f"{_zahl_de(p['punkte'])} P. {p['kurz']}" for p in m["parts"])
            huerden = sorted({p["hurdle_pct"] for p in m["parts"] if p["hurdle_pct"]})
            detail = " · ".join(x for x in (
                teile or m["name"],
                f"je {_zahl_de(huerden[0])}-%-Hürde" if len(huerden) == 1 else "",
                f"{_zahl_de(round(m['exam_minutes'] / m['exam_points'], 1))} Min./P." if m["exam_points"] else "") if x)
            defs.append((m["exam_date"], f"Echte Klausur {code} ({m['exam_points']} P. / {m['exam_minutes']} Min.)", detail, "exam"))
    return sorted(defs, key=lambda d: (d[0], d[3] == "exam"))


def week_cap(cfg: dict[str, Any], modules: dict[str, Any], today: date) -> dict[str, Any]:
    """Klausuren dieser Kalenderwoche (geschriebene und fest eingeplante) gegen das Limit der laufenden Phase."""
    week = today.isocalendar()[:2]
    limit = next((p["klausuren"] for p in phasen(cfg) if today.isoformat() <= p["end_iso"]), None)
    geschrieben: dict[str, int] = {}
    geplant: dict[str, int] = {}
    for code, m in modules.items():
        dates = [_parse_iso_date(k.get("Datum")) for k in m["klausuren"]]
        geschrieben[code] = sum(1 for d in dates if d and d.isocalendar()[:2] == week)
        dates = [_parse_iso_date(e.get("effective_date")) for e in m["planned_exams"]]
        geplant[code] = sum(1 for d in dates if d and d.isocalendar()[:2] == week)
    count = sum(geschrieben.values()) + sum(geplant.values())
    return {
        "iso_week": f"KW {week[1]:02d}/{week[0]}",
        "week_count": count,
        "week_limit": limit,
        "reached": limit is not None and count >= limit,
        "by_module": {c: geschrieben[c] + geplant[c] for c in modules},
        "geplant": sum(geplant.values()),
    }


def next_module(cfg: dict[str, Any], last_dates: dict[str, date | None], counts: dict[str, int]) -> tuple[str, str]:
    """1:1-Takt über beliebig viele Module: zuerst ohne Klausur, dann die am längsten zurückliegende."""
    mods = sorted(cfg["modules_list"], key=lambda m: (last_dates[m["code"]] is not None, last_dates[m["code"]] or date.min,
                                                      counts[m["code"]], m["exam"]))
    if not mods:
        return "-", "keine Module in semester_config.json"
    code, termin = mods[0]["code"], mods[0]["exam"].strftime("%d.%m.%Y")
    if len(mods) == 1:
        return code, "einziges Modul"
    d = last_dates[code]
    if d is None:
        return code, f"noch keine {code}-Klausur erstellt (Prüfung am {termin})"
    gleich = [m["code"] for m in mods[1:] if last_dates[m["code"]] == d]
    if not gleich:
        return code, f"letzte erstellte/geschriebene {code}-Klausur ({d}) liegt am längsten zurück"
    if any(counts[c] == counts[code] for c in gleich):
        return code, f"Gleichstand beim letzten Termin ({d}) und bei der Klausurenzahl – früherer Prüfungstermin ({termin})"
    return code, f"Gleichstand beim letzten Termin ({d}) – {code} hat weniger reguläre Klausuren ({counts[code]})"


def build_roadmap(
    today: date,
    cfg: dict[str, Any],
    modules_data: dict[str, Any],
    created_by_mod: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Erstellt Roadmap, aktuelle Blöcke, 1:1-Takt-Vorschau, Tempo und Holdout-Übersicht."""
    all_iso: list[str] = []
    for code, mod in modules_data.items():
        for k in mod["klausuren"]:
            if _parse_iso_date(k.get("Datum")):
                all_iso.append(str(k["Datum"]))
        for e in created_by_mod[code]:
            for key in ("datum", "machen_am"):
                if _parse_iso_date(e.get(key)):
                    all_iso.append(str(e[key]))
        for n in mod["nacharbeiten"]:
            for key in ("datum", "machen_am"):
                if _parse_iso_date(n.get(key)):
                    all_iso.append(str(n[key]))

    start_iso = min(all_iso) if all_iso else today.isoformat()
    milestone_defs = build_milestones(cfg)
    milestones = []
    for iso, title, detail, kind in milestone_defs:
        d = date.fromisoformat(iso)
        milestones.append(
            {
                "iso": iso,
                "display": d.strftime("%d.%m."),
                "title": title,
                "detail": detail,
                "kind": kind,
                "days_left": (d - today).days,
                "passed": d < today,
            }
        )

    phases = [
        {
            **p,
            "start_iso": p["start_iso"] or start_iso,
            "active": date.fromisoformat(p["start_iso"] or start_iso) <= today <= date.fromisoformat(p["end_iso"]),
        }
        for p in phasen(cfg)
    ]

    slot_rank = {"vormittag": 0, "nachmittag": 1, "abend": 2, "": 3}
    current_blocks: list[dict[str, Any]] = []
    for code, mod in modules_data.items():
        for n in mod["open_nacharbeiten"]:
            dauer_str = n["dauer"] or "45"
            parts = [f"{dauer_str} Min."]
            if n["fehler"]:
                parts.append(f"Fokus: {n['fehler']}")
            if n["vorholen"]:
                parts.append(f"Vorholen: {', '.join(n['vorholen'])}")
            current_blocks.append(
                {
                    "kind": "nacharbeit",
                    "modul": code,
                    "nr": n["nr"],
                    "titel": n["titel"],
                    "datum": n["machen_am"] or n["datum"],
                    "tageszeit": n["tageszeit"],
                    "dauer": dauer_str,
                    "fehler": n["fehler"],
                    "vorholen": n["vorholen"],
                    "meta_info": " · ".join(parts),
                }
            )
        for b in mod["lernbloecke"]:
            if not b["done"]:
                current_blocks.append({**b, "modul": code, "datum": b["machen_am"] or b["datum"], "tageszeit": ""})
        for e in mod["planned_exams"]:
            pts = e.get("punkte") or "38"
            current_blocks.append(
                {
                    "kind": "klausur",
                    "modul": code,
                    "nr": e["nr"],
                    "titel": e["titel"],
                    "datum": e.get("machen_am") or e.get("datum") or "",
                    "tageszeit": e.get("tageszeit") or "",
                    "dauer": e.get("dauer") or "45",
                    "punkte": pts,
                    "meta_info": f"{pts} P. / {e.get('dauer') or '45'} Min.",
                }
            )

    current_blocks.sort(
        key=lambda b: (
            b["datum"] or "9999-99-99",
            slot_rank.get((b["tageszeit"] or "").strip().lower(), 3),
            0 if b["kind"] == "nacharbeit" else 1,
            b["modul"],
        )
    )

    holdouts = load_holdouts(today)

    return {
        "start_iso": start_iso,
        "milestones": milestones,
        "phases": phases,
        "current_blocks": current_blocks,
        "holdouts": holdouts,
    }


def collect_stats() -> dict[str, Any]:
    import reihenfolge as rf  # liegt neben stats.py

    sem = load_semester_config()
    gewichte = rf.erwartete_punkte(sem)
    today = date.today()
    now_iso = datetime.now().isoformat(timespec="seconds")
    modules_data: dict[str, Any] = {}
    last_dates: dict[str, date | None] = {}
    regular_counts: dict[str, int] = {}
    created_by_mod: dict[str, list[dict[str, Any]]] = {}

    for cfg in sem["modules_list"]:
        code, mdir = cfg["code"], cfg["dir"]
        days_left = (cfg["exam"] - today).days
        k_rows = parse_md_table(mdir / "01_status/klausur_log.md")
        # nur echte Fehlereinträge (F01, B01 …), nicht die Tabelle „Flüchtigkeit je Klausur“
        f_rows = [r for r in parse_md_table(mdir / "01_status/fehlerlog.md")
                  if re.match(r"^[A-Z]\d{2,}$", (r.get("ID") or "").strip())]
        f_arch = parse_archive_table(mdir / "01_status/fehlerlog.md")
        for r in f_rows + f_arch:
            r["bereich"], r["falle"] = bereich(r), falle(r)
        t_rows = [r for r in parse_md_table(mdir / "01_status/themen_status.md") if (r.get("ID") or "").strip()]
        for r in t_rows:
            r["teil"] = teil_von_id(cfg, r["ID"].strip(), r)
            r["bereich"], r["gewicht"] = bereich(r) or r["teil"], gewicht(r)
        lb_rows_raw = parse_md_table(mdir / "01_status/lernblock_log.md")
        lernblock_log: list[dict[str, Any]] = []
        for r in lb_rows_raw:
            frei_str = (r.get("Frei") or "").strip().lower()
            lernblock_log.append({
                "modul": code,
                "id": (r.get("ID") or "").strip(),
                "teilthema": (r.get("Teilthema") or "").strip(),
                "lernblock": (r.get("Lernblock / Nacharbeit") or "-").strip(),
                "stufe3": (r.get("Stufe 3") or "-").strip(),
                "w1": (r.get("W1") or "-").strip(),
                "w2": (r.get("W2") or "-").strip(),
                "w3": (r.get("W3") or "-").strip(),
                "frei": frei_str == "ja",
                "nachweis": (r.get("Nachweis") or "-").strip(),
            })
            row = lernblock_log[-1]
            row["wiederholung"] = " · ".join(
                f"{k.upper()}: {row[k]}" for k in ("w1", "w2", "w3") if row[k] not in ("", "-")) or "-"
            row["faellig"] = faelligkeit(row, today, cfg["exam"])

        klausuren: list[dict[str, Any]] = []
        pcts: list[float] = []
        dates: list[date] = []
        teil_pcts: dict[str, list[float]] = {p["kurz"]: [] for p in cfg["parts"]}

        for r in k_rows:
            pct = parse_pct(r.get("Prozent", ""))
            if pct is not None:
                pcts.append(pct)
            try:
                dates.append(datetime.strptime(r.get("Datum", ""), "%Y-%m-%d").date())
            except ValueError:
                pass
            item: dict[str, Any] = dict(r)
            item["pct_num"] = pct
            item["nacharbeit_done"] = "[x]" in (r.get("Nacharbeit erledigt", "") or "").lower()
            item["parts_pct"] = {}
            for p in cfg["parts"]:
                f = parse_fraction(r.get(p["column"], ""))
                p_pct = round(100.0 * f[0] / f[1], 1) if f and f[1] > 0 else parse_pct(r.get(p["column"], ""))
                item["parts_pct"][p["kurz"]] = p_pct
                if p_pct is not None:
                    teil_pcts[p["kurz"]].append(p_pct)
            klausuren.append(item)

        created = scan_created_exams(mdir)
        created_by_mod[code] = created
        logged_nrs = {(r.get("Nr", "") or "").strip().upper() for r in k_rows if (r.get("Nr", "") or "").strip()}
        created_nrs = {e["nr"].upper() for e in created if e.get("nr")}
        planned_exams = [e for e in created if e.get("nr") and e["nr"].upper() not in logged_nrs]
        regular_counts[code] = len((logged_nrs | created_nrs) - {"K00"})

        created_dates = [d for d in (_parse_iso_date(e.get("effective_date")) for e in created) if d is not None]
        all_dates = dates + created_dates
        last_dates[code] = max(all_dates) if all_dates else None

        open_f = [r for r in f_rows if r.get("Stand", "").strip() != "3/3"]
        sitzt_t = [r for r in t_rows if r.get("Status", "").strip().lower() == "sitzt"]
        aufbau_t = [r for r in t_rows if r.get("Status", "").strip().lower() == "im aufbau"]
        aufbau_geuebt = [r for r in aufbau_t if (r.get("Zuletzt geübt", "") or "").strip() not in ("", "-", "–")]
        aufbau_ungeprueft = [r for r in aufbau_t if (r.get("Zuletzt geübt", "") or "").strip() in ("", "-", "–")]
        open_t = [r for r in t_rows if r.get("Status", "").strip().lower() == "offen"]

        nacharbeiten = scan_nacharbeiten(mdir, klausuren)
        lernbloecke = scan_lernbloecke(cfg)
        open_nacharbeiten = [n for n in nacharbeiten if not n["done"]]
        untested_ids = {
            (r.get("ID") or "").strip().upper()
            for r in aufbau_ungeprueft
            if (r.get("ID") or "").strip()
        }
        prepped_set = {
            tid
            for n in nacharbeiten
            if n["done"]
            for tid in n.get("vorholen", [])
            if tid in untested_ids
        }
        planned_vorhol_set = {
            tid
            for n in nacharbeiten
            if not n["done"]
            for tid in n.get("vorholen", [])
            if tid in untested_ids
        } - prepped_set
        vorhol_queue = build_vorhol_queue(cfg, t_rows, prepped_set, planned_vorhol_set)

        avg_all = round(sum(pcts) / len(pcts), 1) if pcts else None
        avg_3 = round(sum(pcts[-3:]) / len(pcts[-3:]), 1) if pcts else None
        teile = [{k: p[k] for k in ("kurz", "label", "column", "hurdle_pct", "punkte")}
                 | {"avg": round(sum(v) / len(v), 1) if (v := teil_pcts[p["kurz"]]) else None} for p in cfg["parts"]]

        modules_data[code] = {
            "code": code,
            "short": cfg["short"],
            "folder": cfg["folder"],
            "index": cfg["index"],
            "has_glossar": cfg["has_glossar"],
            "teile": teile,
            "name": cfg["name"],
            "exam_iso": cfg["exam"].isoformat(),
            "exam_display": cfg["exam"].strftime("%d.%m.%Y"),
            "exam_points": cfg["exam_points"],
            "exam_minutes": cfg["exam_minutes"],
            "days_left": days_left,
            "klausuren": klausuren,
            "planned_exams": planned_exams,
            "nacharbeiten": nacharbeiten,
            "open_nacharbeiten": open_nacharbeiten,
            "lernblock_log": lernblock_log,
            "lernbloecke": lernbloecke,
            "lernreihenfolge": build_lernreihenfolge(cfg, gewichte.get(code, {}), lernblock_log, lernbloecke),
            "prognose": lade_prognose().get(code),
            "frei_count": sum(1 for x in lernblock_log if x["frei"]),
            "prepped_topics": sorted(prepped_set),
            "planned_vorhol_topics": sorted(planned_vorhol_set),
            "vorhol_queue": vorhol_queue,
            "fehler_open": open_f,
            "fehler_archived": f_arch,
            "themen": t_rows,
            "summary": {
                "klausuren_count": len(k_rows),
                "planned_count": len(planned_exams),
                "avg_all": avg_all,
                "avg_last3": avg_3,
                "trend": trend_label(pcts),
                "last_exam": (
                    f"{k_rows[-1].get('Nr')} ({k_rows[-1].get('Datum')}) – {k_rows[-1].get('Prozent')}"
                    if k_rows
                    else None
                ),
                "themen_total": len(t_rows),
                "themen_sitzt": len(sitzt_t),
                "themen_aufbau": len(aufbau_t),
                "themen_aufbau_geuebt": len(aufbau_geuebt),
                "themen_aufbau_ungeprueft": len(aufbau_ungeprueft),
                "themen_offen": len(open_t),
                "fehler_open_count": len(open_f),
                "fehler_archived_count": len(f_arch),
            },
        }

    nxt, reason = next_module(sem, last_dates, regular_counts)
    roadmap = build_roadmap(today, sem, modules_data, created_by_mod)
    return {
        "semester": sem["semester"],
        "date": today.isoformat(),
        "generated_at": now_iso,
        "regeln": {"max_bloecke_pro_tag": sem["max_bloecke_pro_tag"], "sitzt_pct": sem["sitzt_pct"]},
        "werkzeuge": sem["werkzeuge"],
        "module_order": [m["code"] for m in sem["modules_list"]],
        "geschafft": scan_geschafft(sem["modules_list"], {c: m["klausuren"] for c, m in modules_data.items()}),
        "modules": modules_data,
        "next_module": {"code": nxt, "reason": reason, "weekly_cap": week_cap(sem, modules_data, today)},
        "roadmap": roadmap,
        "git_history": collect_git_history(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="FernUni-Trainer Statistik")
    parser.add_argument("--json", action="store_true", help="Statistik als JSON ausgeben")
    parser.add_argument(
        "--write-git-cache",
        action="store_true",
        help="Git-Verlauf-Cache (00_tools/dashboard/git_history.json) schreiben",
    )
    args = parser.parse_args()

    if args.write_git_cache:
        cache_path = export_git_history_cache()
        if not args.json:
            print(f"OK: {cache_path}")
            return

    data = collect_stats()
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    sem = load_semester_config()
    print(f"# FernUni-Trainer Statistik · {data['semester']} (Stand: {data['date']})\n")
    if not sem["werkzeuge_gefragt"]:
        print("OFFEN: Werkzeuge noch nicht gewählt und nicht nach einem alten Trainer gefragt (kommandos/werkzeuge.md)\n")
    for bericht in sorted((ROOT / "_archiv").glob("uebernahme_*/BERICHT.md")):
        if offen := bericht.read_text(encoding="utf-8").count("- [ ]"):
            print(f"OFFEN: Übernahme des alten Trainers noch nicht fertig, {offen} Punkt(e) in {bericht.relative_to(ROOT).as_posix()} "
                  "(kommandos/werkzeuge.md, Abschnitt B1)\n")
    for code, m in data["modules"].items():
        s = m["summary"]
        print(f"## Modul {code} – {m['name']} (Klausur: {m['exam_display']} · noch {m['days_left']} Tage)")
        print(f"- Klausuren geschrieben: {s['klausuren_count']}")
        if m["planned_exams"]:
            planned_str = ", ".join(
                f"{e['nr']} (Machen am {e['machen_am'] or e['datum']})" for e in m["planned_exams"]
            )
            print(f"- Geplant / erstellt (noch nicht geschrieben): {planned_str}")
        if s["avg_all"] is not None:
            mcfg = sem["modules"][code]
            ziel = mcfg.get("ziel_pct")
            ziel_txt = f"Ziel {ziel:.0f} %" if ziel is not None else "Ziel offen"
            if mcfg.get("ziel_teil_pct") is not None:
                ziel_txt += f", je Teil {mcfg['ziel_teil_pct']:.0f} %"
            print(f"- Schnitt gesamt: {s['avg_all']:.1f} % ({ziel_txt}) | Letzte 3: {s['avg_last3']:.1f} % | Trend: {s['trend']}")
            print(f"- Letzte Klausur: {s['last_exam']}")
        else:
            print("- Noch keine Klausur eingetragen.")

        if m["teile"] and s["klausuren_count"] > 0:
            print(f"- Teile {code}: " + " | ".join(
                f"{p['label']} Ø " + (f"{p['avg']:.1f} %" if p["avg"] is not None else "–")
                + (f" (Hürde {p['hurdle_pct']:g} %)" if p["hurdle_pct"] else "") for p in m["teile"]))

        print(
            f"- Themen: {s['themen_sitzt']}/{s['themen_total']} sitzen, "
            f"{s['themen_aufbau_geuebt']} geübt / {s['themen_aufbau_ungeprueft']} ungeprüft (im Aufbau), "
            f"{s['themen_offen']} offen"
        )
        vorhol_parts: list[str] = []
        if m["prepped_topics"]:
            vorhol_parts.append(f"vorgeholt ([x], frei): {', '.join(m['prepped_topics'])}")
        if m["planned_vorhol_topics"]:
            vorhol_parts.append(f"geplant (offen): {', '.join(m['planned_vorhol_topics'])}")
        if vorhol_parts:
            print(f"- Vorholen: {' | '.join(vorhol_parts)}")
        pg = m.get("prognose")
        if pg and pg["themen"]:
            ziel = (f"Ziel {pg['ziel_pct']:.0f} %, Abstand {pg['abstand_pct']:+.1f} Prozentpunkte"
                    if pg["ziel_pct"] is not None else "Ziel offen")
            teile = " · ".join(f"{k} {v['pct']:.0f} %" + (f" (unter {v['huerde']:g}-%-Hürde!)" if v["huerde"] and v["pct"] < v["huerde"] else "")
                               for k, v in pg["teile"].items())
            print(f"- Prognose: {pg['punkte']:.1f} / {pg['max']} P. = {pg['pct']:.1f} % (Note {pg['note'] or '–'}) · {ziel}"
                  + (f" · {teile}" if teile else ""))
            print("- Größter möglicher Punktgewinn: " + " | ".join(
                f"{t['id']} +{t['gewinn']:.1f} P." for t in pg["top_gewinn"]))
        frei = [f"{r['id']} {r['teilthema']}".strip() for r in m["lernblock_log"] if r["frei"]]
        print(f"- Frei für Klausuren: {len(frei)}/{len(m['lernblock_log'])} Teilthemen" + (f" ({'; '.join(frei)})" if frei else ""))
        print(f"- Offene Fehlerlog-Einträge (< 3/3): {s['fehler_open_count']}")
        faellig = [r for r in m.get("lernblock_log", []) if r.get("faellig")]
        if faellig:
            teile = [f"{r['id']} {r['teilthema'][:30]}: {r['faellig']['stufe']} {r['faellig']['von']}–{r['faellig']['bis']}"
                     f" ({ {'faellig': 'fällig', 'ueberfaellig': 'ÜBERFÄLLIG', 'spaeter': 'später'}[r['faellig']['status']] })"
                     for r in sorted(faellig, key=lambda r: r["faellig"]["von"])]
            print("- Wiederholungen (W1/W2/W3): " + " | ".join(teile))
        print()

    nxt = data["next_module"]
    wc = nxt["weekly_cap"]
    phase = next((p for p in data["roadmap"]["phases"] if p["active"]), None)
    if phase:
        print(f"==> Wochenplan bis {phase['end_iso']}: {phase['neu']} neue Themen · {phase['wiederholung']} Wiederholung(en) · "
              f"{phase['klausuren']} Klausur(en) · {phase['nacharbeit']} Nacharbeit(en)")
    else:
        print("==> Kein aktueller Wochenplan in semester_config.json (Feld `wochenplan`).")
    if wc.get("reached"):
        bm = wc.get("by_module", {})
        print(
            f"==> Wochenlimit erreicht ({wc['iso_week']}: {wc['week_count']}/{wc['week_limit']} Klausuren · "
            f"{', '.join(f'{c}: {n}' for c, n in bm.items())}"
            + (f"; {wc['geplant']} davon noch zu schreiben" if wc["geplant"] else "")
            + ") — **diese Woche keine weitere Klausur!**"
        )
        print(f"    Nächstes Modul ab nächster Woche (1:1-Takt): **{nxt['code']}** ({nxt['reason']})")
    else:
        print(f"==> Nächstes Modul laut 1:1-Takt: **{nxt['code']}** ({nxt['reason']})")


if __name__ == "__main__":
    main()
