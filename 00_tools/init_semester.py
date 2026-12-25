#!/usr/bin/env python3
"""Initialisiert oder setzt die Modul-Ordnerstruktur laut semester_config.json auf 0 auf."""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import re
import shutil
from pathlib import Path

from config_loader import CONFIG_PATH, ROOT, load_semester_config


def make_klausur_log(mod: dict) -> str:
    code = mod["code"]
    exam_disp = mod["exam"].strftime("%d.%m.%Y")
    pts = mod["exam_points"]
    mins = mod["exam_minutes"]
    parts = mod.get("parts") or []
    if parts:
        part_cols = " | ".join(p["column"] for p in parts)
        part_align = " | ".join(":---:" for _ in parts)
        header = f"| Nr | Datum | Fokus | Dauer | {part_cols} | Gesamt | Prozent | Nacharbeit erledigt |\n"
        sep = f"| :--- | :--- | :--- | :---: | {part_align} | :---: | :---: | :---: |\n"
    else:
        header = "| Nr | Datum | Fokus | Dauer | Punkte | Prozent | Nacharbeit erledigt |\n"
        sep = "| :--- | :--- | :--- | :---: | :---: | :---: | :---: |\n"

    return (
        f"# Klausur-Verlauf {code}\n\n"
        f"Echte Klausur: {exam_disp} · {pts} P. / {mins} Min. · Übungsklausur: 37–38 P. / 45 Min.\n\n"
        + header
        + sep
    )


def make_fehlerlog(mod: dict) -> str:
    code = mod["code"]
    return (
        f"# Fehlerlog Modul {code}\n\n"
        "Ursache (Pflicht): `Konzeptlücke` · `Fachsprache fehlt` · `Prozedur/Arbeitsgedächtnis` · `Flüchtigkeit`.\n\n"
        "Regel: Start `0/3`. Mindestens 80 % der Punkte zu genau diesem Fehler in einer späteren Klausur "
        "erhöhen um `+1`. Unter 80 % → zurück auf `0/3`. Bei `3/3` ins Archiv verschieben.\n\n"
        "| ID | Bereich | Thema | Konkreter Fehler / Falle | Ursache | Stand | Zuletzt geprüft |\n"
        "| :--- | :--- | :--- | :--- | :--- | :---: | :--- |\n\n"
        "## Flüchtigkeit je Klausur\n\n"
        "Ziel: **< 2 P. pro Klausur**. 2 Klausuren in Folge ≥ 2 P. → fester Kontrollschritt in der nächsten Nacharbeit.\n\n"
        "| Klausur | Datum | Flüchtigkeit (P.) | Ziel erreicht |\n"
        "| :--- | :--- | :---: | :---: |\n\n"
        "## Archiv (3/3 erreicht)\n\n"
        "| ID | Bereich | Thema | Fehler | Beherrscht seit |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
    )


def make_lernblock_log(mod: dict) -> str:
    return (
        f"# Lernblock-Log Modul {mod['code']}\n\n"
        "Regel (Successive Relearning): Nur Teilthemen mit `Frei = ja` kommen in eine Klausur. **W1** 2–3 Tage nach dem "
        "Lernblock (≥ 60 % → `Frei = ja`; ersatzweise ≥ 60 % in einer Klausur), **W2** 5–7 Tage nach W1, **W3** 10–14 Tage "
        "nach W2, danach alle 10–14 Tage (in der W3-Zelle mit `·` anhängen, letzte zählt). Zellformat: "
        "`WXX (YYYY-MM-DD): a / b P. (p %)`. < 60 % → `Frei = nein`, neuer Lernblock ab Stufe 1. `sitzt` erst bei "
        f"2× hintereinander ≥ {mod['sitzt_pct']} % in W2/W3 oder Klausur. Abläufe: `kommandos/neue_klausur.md`, `kommandos/neues_thema.md`, `kommandos/wiederholung.md`.\n\n"
        "| ID | Teilthema | Lernblock / Nacharbeit | Stufe 3 | W1 | W2 | W3 | Frei | Nachweis |\n"
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |\n"
    )


def vorsilben(mods: list[dict]) -> list[str]:
    """Je Modul eine eigene Vorsilbe für die Themen-IDs, damit IDs über alle Module eindeutig bleiben."""
    out: list[str] = []
    for mod in mods:
        b = re.sub(r"[^A-Z]", "", mod["short"].upper()) or "T"
        for kandidat in [b[:3], b[:2] + b[-1], *(b[:n] for n in range(4, len(b) + 1)), *(b[:2] + chr(c) for c in range(65, 91))]:
            if kandidat not in out and not any(m["code"].upper().startswith(kandidat) for m in mods):  # „MOD1“ ist schon ein Modul
                out.append(kandidat)
                break
    return out


def make_themen_status(mod: dict, vorsilbe: str) -> str:
    code = mod["code"]
    name = mod["name"]
    exam_disp = mod["exam"].strftime("%d.%m.%Y")
    return (
        f"# Themen-Status Modul {code} – {name} (Klausur: {exam_disp})\n\n"
        "Status-Stufen: `offen` | `im Aufbau` | `sitzt`\n\n"
        "| ID | Bereich | Thema | Klausur-Gewicht | Status | Zuletzt geübt |\n"
        "| :--- | :--- | :--- | :---: | :--- | :--- |\n"
        f"| {vorsilbe}1 | KE1 | Beispielthema 1 (durch Agenten aus Skripten/Altklausuren füllen lassen) | 1/1 | offen | - |\n\n"
        "Lernreihenfolge: (wird in Schritt 7 des Semesterstarts festgelegt)\n"
    )


def make_remnote_export(mod: dict) -> str:
    code = mod["code"]
    return (
        f"# RemNote-Export {code}\n\n"
        "Copy-Paste-Struktur (2 Leerzeichen Einrückung):\n"
        f"- Ebene 1: `- Modul {code} · Nacharbeit KXX (YYYY-MM-DD)`\n"
        "- Ebene 2: `  - <Thema> · <Gewicht> (<Fehler-ID>)`\n"
        "- Ebene 3: `    - <Karte>`\n"
    )


def make_glossar(mod: dict) -> str:
    code = mod["code"]
    return (
        f"# Glossar {code} (Lehrstuhl-Wortlaut)\n\n"
        "Regel: Nur Definitionen mit Fundstelle aus `04_quellen/`. Wortlaut nicht frei paraphrasieren.\n\n"
        "| Begriff | Definition (Wortlaut Skript / Musterklausur) | Fundstelle (KE, Seite) | Abgrenzung zu |\n"
        "| :--- | :--- | :--- | :--- |\n"
    )


def make_quellen_readme(mod: dict) -> str:
    code = mod["code"]
    name = mod["name"]
    return (
        f"# Quellenordner Modul {code} – {name}\n\n"
        "Lege hier deine PDFs ab (werden durch `.gitignore` automatisch **nicht** in Git eingecheckt):\n"
        "- Kurseinheiten / Skripte (`KE1.pdf`, `KE2.pdf`, …)\n"
        "- Übungs-, Muster- und Altklausuren inkl. Musterlösungen\n"
    )


START_VORLAGEN = ROOT / "00_semesterstart" / "vorlagen"


def make_start_files(mod: dict) -> list[tuple[Path, str]]:
    """Checkliste und Ausfülltabellen für den Semesterstart (Ziel: <Modul>/00_start/)."""
    ersetzen = {
        "{{CODE}}": mod["code"],
        "{{NAME}}": mod["name"],
        "{{KLAUSUR}}": mod["exam"].strftime("%d.%m.%Y"),
        "{{PUNKTE}}": str(mod["exam_points"]),
        "{{MINUTEN}}": str(mod["exam_minutes"]),
    }
    files: list[tuple[Path, str]] = []
    for vorlage in sorted(START_VORLAGEN.glob("*.md")):
        text = vorlage.read_text(encoding="utf-8")
        for platzhalter, wert in ersetzen.items():
            text = text.replace(platzhalter, wert)
        files.append((mod["dir"] / "00_start" / vorlage.name, text))
    return files


def init_from_config(preset: str | None = None, force: bool = False) -> None:
    preset_dir: Path | None = None
    if preset:
        preset_dir = ROOT / "presets" / preset
        if not preset_dir.is_dir():
            raise SystemExit(f"Preset nicht gefunden: {preset_dir}")
        shutil.copyfile(preset_dir / "semester_config.json", CONFIG_PATH)
        print(f"==> Preset '{preset}' nach semester_config.json übernommen.")

    cfg = load_semester_config()
    active_folders = {m["folder"] for m in cfg["modules_list"]}

    # Platzhalter-Ordner ins Archiv verschieben, sobald echte Module eingetragen sind
    for ph in ("MOD1_ModulA", "MOD2_ModulB"):
        ph_dir = ROOT / ph
        if ph not in active_folders and ph_dir.is_dir():
            # Nie löschen: Es könnten schon eigene Dateien darin liegen.
            ziel = ROOT / "_archiv" / f"platzhalter_{ph}"
            nr = 2
            while ziel.exists():
                ziel = ROOT / "_archiv" / f"platzhalter_{ph}_{nr}"
                nr += 1
            ziel.parent.mkdir(exist_ok=True)
            shutil.move(str(ph_dir), str(ziel))
            print(f"==> Platzhalter-Ordner verschoben: {ph} → {ziel.relative_to(ROOT)}")
            eigene = [p for p in ziel.rglob("*") if p.is_file() and p.suffix.lower() != ".md" and p.name != ".gitkeep"]
            if eigene:
                print(f"    ACHTUNG: {len(eigene)} eigene Datei(en) darin. Bitte in den richtigen Modulordner legen.")

    for mod, vorsilbe in zip(cfg["modules_list"], vorsilben(cfg["modules_list"])):
        mod["sitzt_pct"] = cfg["sitzt_pct"]
        mdir: Path = mod["dir"]
        code = mod["code"]
        (mdir / "00_start").mkdir(parents=True, exist_ok=True)
        (mdir / "01_status").mkdir(parents=True, exist_ok=True)
        (mdir / "02_klausuren").mkdir(parents=True, exist_ok=True)
        (mdir / "03_nacharbeit").mkdir(parents=True, exist_ok=True)
        (mdir / "04_quellen").mkdir(parents=True, exist_ok=True)
        (mdir / "05_lernbloecke").mkdir(parents=True, exist_ok=True)

        keep_k = mdir / "02_klausuren" / ".gitkeep"
        if not keep_k.exists():
            keep_k.write_text("", encoding="utf-8")

        files_to_create: list[tuple[Path, str]] = [
            (mdir / "01_status" / "klausur_log.md", make_klausur_log(mod)),
            (mdir / "01_status" / "fehlerlog.md", make_fehlerlog(mod)),
            (mdir / "01_status" / "lernblock_log.md", make_lernblock_log(mod)),
            (mdir / "03_nacharbeit" / "remnote_export.md", make_remnote_export(mod)),
            (mdir / "04_quellen" / "README.md", make_quellen_readme(mod)),
        ]
        if mod.get("has_glossar"):
            files_to_create.append((mdir / "04_quellen" / "glossar.md", make_glossar(mod)))

        preset_themen = preset_dir / f"{code}_themen_status.md" if preset_dir else None
        if preset_themen and preset_themen.is_file():
            themen_content = preset_themen.read_text(encoding="utf-8")
        else:
            themen_content = make_themen_status(mod, vorsilbe)
        files_to_create.append((mdir / "01_status" / "themen_status.md", themen_content))

        # Von Hand ausgefüllte Start-Dateien auch mit --force nie überschreiben
        for fpath, content in make_start_files(mod):
            if not fpath.exists():
                fpath.write_text(content, encoding="utf-8")
                print(f"  + {fpath.relative_to(ROOT)}")

        for fpath, content in files_to_create:
            if force or not fpath.exists():
                fpath.write_text(content, encoding="utf-8")
                print(f"  + {fpath.relative_to(ROOT)}")

    (ROOT / "00_reflexion" / "reviews").mkdir(parents=True, exist_ok=True)
    print(f"==> Semester '{cfg['semester']}' bereit ({len(cfg['modules_list'])} Module).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Initialisiert Modulordner laut semester_config.json.")
    ap.add_argument("--preset", help="Optionaler Preset-Name unter presets/, z. B. blank_2_module")
    ap.add_argument("--force", action="store_true", help="Bestehende Status-Dateien auf 0 zurücksetzen (00_start/ bleibt erhalten)")
    args = ap.parse_args()
    init_from_config(preset=args.preset, force=args.force)


if __name__ == "__main__":
    main()
