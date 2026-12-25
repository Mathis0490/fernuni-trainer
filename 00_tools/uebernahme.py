#!/usr/bin/env python3
"""
uebernahme.py – holt die Daten eines alten FernUni-Trainers in diesen Ordner, damit es nahtlos weitergeht.

Der alte Ordner wird nur gelesen, nie verändert. Übernommen wird in einen frisch eingerichteten Ordner; stehen hier
schon eigene Module, bricht das Programm ab. Gesperrte Generalproben (Tresor) werden nie geöffnet oder kopiert,
nur ihr Ablageort wird übernommen. Programme und Regeln kommen aus dieser neuen Fassung.

Aufruf:
    .venv/bin/python 00_tools/uebernahme.py --suche                       # alte Trainer auf diesem Rechner finden
    .venv/bin/python 00_tools/uebernahme.py --von PFAD --pruefen          # zeigen, was übernommen würde
    .venv/bin/python 00_tools/uebernahme.py --von PFAD                    # alles: Module, Ergebnisse, Logs, Einstellungen
    .venv/bin/python 00_tools/uebernahme.py --von PFAD --nur-einstellungen  # neues Semester: nur Dienste und Vorlieben
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import ast
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

from config_loader import CONFIG_PATH, ROOT, lade_rohdaten, schreibe_rohdaten, teil_kurz
from md_tabellen import bereich, parse_md_table

PLATZHALTER = {"MOD1", "MOD2"}
NIE = {".git", ".venv", "__pycache__", "node_modules", "_archiv", ".pytest_cache", ".idea", ".vscode"}
# Einstellungen ohne Bezug zu einem bestimmten Semester
EINSTELLUNGEN = ("PERSOENLICH.md", "00_tools/drive_config.json", "data/bot.env", "data/server.env")
ALLGEMEINE_FELDER = ("max_bloecke_pro_tag", "notenschluessel", "sitzt_pct", "werkzeuge", "holdout_suchpfade")


# ------------------------------------------------------------------ Suchen
def ist_trainer(p: Path) -> bool:
    return (p / "00_tools" / "stats.py").is_file() and any(p.glob("*/01_status/klausur_log.md"))


def kurzinfo(p: Path) -> dict[str, Any]:
    raw = lies_config(p)
    codes = [str(m.get("code")) for m in raw["modules"]]
    logs = [parse_md_table(p / m["folder"] / "01_status" / "klausur_log.md") for m in raw["modules"]]
    dateien = [f for f in p.glob("*/01_status/*.md")]
    letzte = max((f.stat().st_mtime for f in dateien), default=p.stat().st_mtime)
    return {"pfad": p, "semester": raw.get("semester") or "?", "module": codes, "klausuren": sum(map(len, logs)),
            "stand": datetime.fromtimestamp(letzte).strftime("%d.%m.%Y"), "leer": set(codes) <= PLATZHALTER}


def suche(max_tiefe: int = 4) -> list[dict[str, Any]]:
    """Alte Trainer neben diesem Ordner und im Benutzerordner. Es werden nur Ordnernamen angesehen."""
    gefunden: dict[Path, dict[str, Any]] = {}
    auslassen = NIE | {"fernuni_tresor", "Library", "AppData", "snap"}
    for start in dict.fromkeys((ROOT.parent, ROOT.parent.parent, Path.home())):
        for wurzel, ordner, _ in os.walk(start):
            w = Path(wurzel)
            if "00_tools" in ordner:
                if w.resolve() != ROOT and ist_trainer(w):
                    try:
                        gefunden.setdefault(w.resolve(), kurzinfo(w))
                    except (OSError, ValueError, KeyError):
                        pass
                ordner[:] = []
            elif len(w.relative_to(start).parts) >= max_tiefe:
                ordner[:] = []
            ordner[:] = [o for o in ordner if not o.startswith(".") and o not in auslassen]
    return sorted((k for k in gefunden.values() if not k["leer"]), key=lambda k: (-k["klausuren"], str(k["pfad"])))


# ------------------------------------------------------------------ Alten Stand lesen
def lies_config(alt: Path) -> dict[str, Any]:
    """semester_config.json des alten Trainers; ältere Fassungen ohne diese Datei werden aus den Ordnern erschlossen."""
    f = alt / "semester_config.json"
    if f.is_file():
        raw = json.loads(f.read_text(encoding="utf-8"))
        raw["modules"] = [{**m, "folder": m.get("folder") or f"{m['code']}_{m.get('short', 'Modul')}"}
                          for m in raw.get("modules") or []]
        for m in raw["modules"]:
            if Path(m["folder"]).is_absolute() or ".." in Path(m["folder"]).parts:
                raise ValueError(f"Modulordner liegt außerhalb des Trainers: {m['folder']}")
        return raw
    module = []
    for log in sorted(alt.glob("*/01_status/klausur_log.md")):
        ordner = log.parent.parent
        status = ordner / "01_status" / "themen_status.md"
        text = (status.read_text(encoding="utf-8") if status.is_file() else "") + log.read_text(encoding="utf-8")
        m_datum = re.search(r"Klausur:\s*(\d{2})\.(\d{2})\.(\d{4})", text)
        m_pkt = re.search(r"(\d+)\s*P\.\s*/\s*(\d+)\s*Min", text)
        code, _, kurz = ordner.name.partition("_")
        module.append({"code": code, "short": kurz or code, "folder": ordner.name, "name": kurz or code,
                       "exam_date": "-".join(reversed(m_datum.groups())) if m_datum else date.today().isoformat(),
                       "exam_points": int(m_pkt.group(1)) if m_pkt else 50,
                       "exam_minutes": int(m_pkt.group(2)) if m_pkt else 60,
                       "has_glossar": (ordner / "04_quellen" / "glossar.md").is_file(), "parts": [], "holdout_exams": [],
                       "_erraten": True})
    return {"modules": module}


def konstante(datei: Path, name: str) -> Any:
    """Liest eine feste Liste/Zahl aus altem Python-Code, ohne ihn auszuführen (ast.literal_eval)."""
    if not datei.is_file():
        return None
    try:
        baum = ast.parse(datei.read_text(encoding="utf-8"))
    except SyntaxError:
        return None
    for knoten in ast.walk(baum):
        ziele = knoten.targets if isinstance(knoten, ast.Assign) else (
            [knoten.target] if isinstance(knoten, ast.AnnAssign) and knoten.value else [])
        if any(isinstance(z, ast.Name) and z.id == name for z in ziele):
            try:
                return ast.literal_eval(knoten.value)
            except ValueError:
                continue
    return None


def teile_zuordnen(alt: Path, m: dict[str, Any], offen: list[str]) -> list[dict[str, Any]]:
    """Ergänzt je Klausurteil `kurz` und `ids` (Vorsilben der Themen-IDs), falls sie fehlen."""
    parts = [dict(p) for p in m.get("parts") or []]
    if not parts:
        return []
    themen = [r for r in parse_md_table(alt / m["folder"] / "01_status" / "themen_status.md") if r.get("ID")]
    vorsilbe = {r["ID"].strip(): re.match(r"[A-Za-z]*", r["ID"].strip()).group(0) for r in themen}
    treffer: dict[str, set[str]] = {}
    anf = alt / "00_tools" / "anforderungen.json"
    if anf.is_file():
        for t in json.loads(anf.read_text(encoding="utf-8")).get("teile", []):
            if str(t.get("modul")) == str(m["code"]):
                name = str(t.get("key", "")).split("-", 1)[-1].lower()
                treffer.setdefault(name, set()).update(vorsilbe.get(i, "") for th in t["themen"] for i in th["ids"])
    for r in themen:
        treffer.setdefault(bereich(r).lower(), set()).add(vorsilbe[r["ID"].strip()])
    for p in parts:
        p.setdefault("kurz", teil_kurz(p))
        if p.get("ids"):
            continue
        k = p["kurz"].lower()
        ids = (treffer.get(k, set()) | {v for v in vorsilbe.values() if v.lower() == k}) - {""}
        p["ids"] = sorted(ids)
    vergeben = [i for p in parts for i in p["ids"]]
    if len(vergeben) != len(set(vergeben)) or any(not p["ids"] for p in parts):
        offen.append(f"{m['code']}: Zuordnung der Themen zu den Klausurteilen prüfen (`parts[].ids` in semester_config.json)")
    return parts


def alte_festwerte(alt: Path, raw: dict[str, Any], offen: list[str]) -> None:
    """Werte, die in älteren Fassungen fest im Programm standen, in die Konfiguration übernehmen."""
    tools = alt / "00_tools"
    vorher = konstante(tools / "reihenfolge.py", "VORAUSSETZUNGEN") or {}
    for m in raw["modules"]:
        if not m.get("voraussetzungen") and vorher.get(str(m["code"])):
            m["voraussetzungen"] = [{"vor": a, "nach": b, "grund": g} for a, b, g in vorher[str(m["code"])]]
    phasen = {p.get("end_iso"): p for p in konstante(tools / "stats.py", "WOCHENPLAN") or []}
    for p in raw.get("wochenplan") or []:
        a = phasen.get(str(p.get("bis")))
        if a:
            p.setdefault("name", a.get("name", ""))
            p.setdefault("kurz", a.get("short", ""))
            p.setdefault("ziel", a.get("goal", ""))
    vorhanden = {(str(x.get("date")), x.get("title")) for x in raw.get("milestones") or []}
    for iso, titel, text, art in konstante(tools / "stats.py", "milestone_defs") or []:
        automatisch = art == "exam" or titel.startswith("Lernstopp") or titel == "Holdout-Freigabe"
        if not automatisch and (iso, titel) not in vorhanden:
            raw.setdefault("milestones", []).append({"date": iso, "title": titel, "desc": text, "kind": art})
    raw["milestones"] = sorted(raw.get("milestones") or [], key=lambda x: str(x.get("date")))
    sitzt = konstante(tools / "check_logs.py", "SITZT_PCT")
    if sitzt and "sitzt_pct" not in raw:
        raw["sitzt_pct"] = sitzt
    elif "sitzt_pct" not in raw and (tools / "check_logs.py").is_file():
        m = re.search(r"p < (\d+)", (tools / "check_logs.py").read_text(encoding="utf-8"))
        if m:
            raw["sitzt_pct"] = int(m.group(1))
    if (tools / "stats.py").is_file() and not phasen and not raw.get("wochenplan"):
        offen.append("Wochenplan fehlt: Feld `wochenplan` in semester_config.json ausfüllen")


def neue_config(alt: Path, offen: list[str], nur_einstellungen: bool) -> dict[str, Any]:
    neu, roh = lade_rohdaten(), lies_config(alt)
    if nur_einstellungen:
        alte_festwerte(alt, roh, [])
        neu.update({k: roh[k] for k in ALLGEMEINE_FELDER if k in roh})
        return neu
    raw = {k: v for k, v in neu.items() if k not in ("modules", "milestones", "wochenplan", "holdout_unlock_date", "semester")}
    raw.update(roh)
    alte_festwerte(alt, raw, offen)
    for m in raw["modules"]:
        m["parts"] = teile_zuordnen(alt, m, offen)
        if m.pop("_erraten", False):
            offen.append(f"{m['code']}: Klausurtermin, Punkte und Klausurteile prüfen (alter Trainer hatte keine semester_config.json)")
    raw.setdefault("semester", "Übernommenes Semester")
    raw.setdefault("wochenplan", neu.get("wochenplan", []))
    raw.setdefault("milestones", [])
    raw.setdefault("holdout_unlock_date", "")
    # Die heutigen Prüfregeln gelten nur für neue Einträge, alte Blätter blockieren keinen Commit
    raw.setdefault("regeln_ab", raw.get("ursache_pflicht_ab") or date.today().isoformat())
    return raw


# ------------------------------------------------------------------ Kopieren
class Kopie:
    def __init__(self, alt: Path, gesperrt: set[str], ablage: Path) -> None:
        self.alt, self.gesperrt, self.ablage = alt, {g.lower() for g in gesperrt}, ablage
        self.kopiert: list[Path] = []
        self.hinweise: list[str] = []

    def datei(self, rel: Path, ueberschreiben: bool = False) -> None:
        quelle, ziel = self.alt / rel, ROOT / rel
        if quelle.is_symlink():
            self.hinweise.append(f"Verknüpfung nicht übernommen: {rel}")
            return
        if quelle.name.lower() in self.gesperrt:
            self.hinweise.append(f"Generalprobe nicht kopiert, gehört in den Tresor: {rel}")
            return
        if ziel.exists() and not ueberschreiben and not filecmp.cmp(quelle, ziel, shallow=False):
            ziel = self.ablage / rel
            self.hinweise.append(f"Gab es hier schon, alte Fassung liegt in {ziel.relative_to(ROOT)}")
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(quelle, ziel)
        self.kopiert.append(rel)

    def baum(self, rel: Path, ueberschreiben: bool = False) -> None:
        if (self.alt / rel).is_symlink():
            self.hinweise.append(f"Verknüpfung nicht übernommen: {rel}")
            return
        for wurzel, ordner, dateien in os.walk(self.alt / rel):
            for o in [o for o in ordner if (Path(wurzel) / o).is_symlink()]:
                self.hinweise.append(f"Verknüpfung nicht übernommen: {(Path(wurzel) / o).relative_to(self.alt)}")
                ordner.remove(o)
            ordner[:] = sorted(o for o in ordner if o not in NIE)
            for d in sorted(dateien):
                self.datei((Path(wurzel) / d).relative_to(self.alt), ueberschreiben)

    def kontrolle(self) -> list[str]:
        """Dateien, deren Inhalt nach dem Kopieren abweicht (muss leer sein)."""
        return [str(r) for r in self.kopiert
                if not any(z.is_file() and filecmp.cmp(self.alt / r, z, shallow=False) for z in (ROOT / r, self.ablage / r))]


def git_verlauf_sichern(alt: Path, codes_ordner: list[dict[str, Any]]) -> int:
    """Alten Git-Verlauf (nur Betreff, Datum, Dateinamen) für die Zeitleiste im Dashboard ablegen."""
    from stats import GIT_ALT_PATH, lies_git_commits
    commits = lies_git_commits(alt, codes_ordner, 400)
    if commits:
        GIT_ALT_PATH.parent.mkdir(parents=True, exist_ok=True)
        GIT_ALT_PATH.write_text(json.dumps(commits, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(commits)


def uebernehmen(alt: Path, nur_einstellungen: bool, nur_pruefen: bool) -> int:
    alt = alt.expanduser().resolve()
    if not ist_trainer(alt):
        print(f"Kein FernUni-Trainer gefunden in: {alt}\nErwartet werden die Ordner 00_tools/ und <Modul>/01_status/.")
        return 2
    if alt == ROOT or ROOT in alt.parents or alt in ROOT.parents:
        print("Der alte Trainer muss ein eigener Ordner sein, nicht dieser und nicht darin.")
        return 2
    hier = {str(m["code"]) for m in lade_rohdaten().get("modules", [])}
    if not hier <= PLATZHALTER:
        print(f"Hier stehen schon eigene Module ({', '.join(sorted(hier))}). Damit nichts überschrieben wird, "
              "bitte die Vorlage frisch in einen neuen Ordner laden und dort übernehmen.")
        return 2

    offen: list[str] = []
    raw = neue_config(alt, offen, nur_einstellungen)
    module = lies_config(alt)["modules"]
    print(f"Alter Trainer: {alt}")
    if not nur_einstellungen:
        for m in module:
            st = alt / m["folder"] / "01_status"
            print(f"  {m['code']} {m.get('name', '')}: {len(parse_md_table(st / 'klausur_log.md'))} Klausuren, "
                  f"{len(parse_md_table(st / 'lernblock_log.md'))} Lernblock-Zeilen, "
                  f"{len(parse_md_table(st / 'themen_status.md'))} Themen")
    dienste = [e for e in EINSTELLUNGEN if (alt / e).is_file()]
    print("  Eigene Einstellungen: " + (", ".join(dienste) or "keine"))
    if nur_pruefen:
        print("Nur geprüft, nichts verändert." + "".join(f"\n  Danach prüfen: {o}" for o in offen))
        return 0

    ablage = ROOT / "_archiv" / f"uebernahme_{date.today().isoformat()}"
    gesperrt = {Path(d).name for m in module for h in m.get("holdout_exams") or []
                for d in [*(h.get("dateien") or []), h.get("datei") or ""] if d}
    k = Kopie(alt, gesperrt, ablage)
    for e in dienste:
        k.datei(Path(e))
    if not nur_einstellungen:
        for m in module:
            k.baum(Path(m["folder"]))
        for o in ("00_wiederholung", "01_EINGANG_PDFs", "data"):
            if (alt / o).is_dir():
                k.baum(Path(o))
        for rel in [Path("00_reflexion/verlauf.md"), Path("00_tools/anforderungen.json"),
                    *(p.relative_to(alt) for p in sorted((alt / "kommandos").glob("fachregeln_*.md")))]:
            if (alt / rel).is_file():
                k.datei(rel, ueberschreiben=rel.name == "verlauf.md")
        if (alt / "00_reflexion" / "reviews").is_dir():
            k.baum(Path("00_reflexion/reviews"))
    # Alte Regeln nur zum Nachschlagen: persönliche Zusätze trägt die KI nach Rückfrage in PERSOENLICH.md ein
    for f in [alt / n for n in ("GEMINI.md", "AGENTS.md", "CLAUDE.md", "ANTIGRAVITY_PROMPT.md")] + sorted((alt / "kommandos").glob("*.md")):
        if f.is_file() and not f.is_symlink():
            ziel = ablage / "alte_regeln" / f.relative_to(alt)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, ziel)

    abweichend = k.kontrolle()
    if abweichend:
        print(f"ABBRUCH: {len(abweichend)} Datei(en) wurden nicht richtig kopiert, z. B. {abweichend[0]}. "
              "Der alte Trainer ist unverändert, die Konfiguration hier auch.")
        return 1
    raw["uebernahme"] = {"am": date.today().isoformat(), "umfang": "einstellungen" if nur_einstellungen else "alles"}
    shutil.copy2(CONFIG_PATH, ablage / "semester_config_vorlage.json")
    schreibe_rohdaten(raw)
    if subprocess.call([sys.executable, str(ROOT / "00_tools" / "init_semester.py")]) != 0:
        return 1
    commits = 0 if nur_einstellungen else git_verlauf_sichern(alt, module)

    print(f"\nÜbernommen: {len(k.kopiert)} Dateien, Inhalt alt = neu geprüft." + (f" Git-Verlauf: {commits} Einträge." if commits else ""))
    bericht = [f"# Übernahme vom {date.today():%d.%m.%Y}", "", f"- Quelle: `{alt}` (unverändert)",
               f"- Dateien: {len(k.kopiert)}, Inhalt nach dem Kopieren verglichen", ""]
    bericht += ["## Noch prüfen", *(f"- [ ] {o}" for o in offen + k.hinweise),
                "- [ ] Persönliche Regeln aus `alte_regeln/` (vor allem `AGENTS.md` und `GEMINI.md`: Arbeitszeiten, Kalender, Google Drive, RemNote-Ordner, eigene Dienste) nach Rückfrage in `PERSOENLICH.md` übernehmen", ""]
    (ablage / "BERICHT.md").write_text("\n".join(bericht), encoding="utf-8")
    for z in offen + k.hinweise:
        print("  Noch prüfen: " + z)
    print(f"Bericht: {(ablage / 'BERICHT.md').relative_to(ROOT)}")
    print("Persönliche Zusatzregeln (z. B. Drive, RemNote, Schichten) trägt die KI beim nächsten `Status` mit dir ein.")
    print("Ab jetzt nur noch in diesem Ordner arbeiten. Der alte bleibt als Sicherung liegen.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Alten FernUni-Trainer übernehmen")
    ap.add_argument("--suche", action="store_true", help="alte Trainer auf diesem Rechner suchen")
    ap.add_argument("--von", type=Path, help="Ordner des alten Trainers")
    ap.add_argument("--pruefen", action="store_true", help="nur zeigen, nichts verändern")
    ap.add_argument("--nur-einstellungen", action="store_true", help="neues Semester: ohne Module und Ergebnisse")
    a = ap.parse_args()
    if a.von:
        return uebernehmen(a.von, a.nur_einstellungen, a.pruefen)
    if a.suche:
        treffer = suche()
        for i, t in enumerate(treffer, 1):
            print(f"{i}. {t['pfad']}\n   {t['semester']} · Module {', '.join(t['module'])} · {t['klausuren']} Klausuren · Stand {t['stand']}")
        if not treffer:
            print("Keinen ausgefüllten Trainer gefunden. Pfad mit --von angeben.")
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
