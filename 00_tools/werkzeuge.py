#!/usr/bin/env python3
"""
werkzeuge.py – fragt einmal, welche Werkzeuge du haben möchtest und ob es einen alten Trainer gibt.

Die Antworten stehen im Feld `werkzeuge` in semester_config.json (null = noch nicht gefragt) und lassen sich jederzeit ändern.

Aufruf:
    .venv/bin/python 00_tools/werkzeuge.py                                            # Fragen im Terminal
    .venv/bin/python 00_tools/werkzeuge.py --stand                                    # aktuelle Auswahl zeigen
    .venv/bin/python 00_tools/werkzeuge.py --dashboard gross --bot nein --server nein  # Antworten eintragen (für die KI)
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe)

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import uebernahme
from config_loader import ROOT, WERKZEUGE_STANDARD, lade_rohdaten, load_semester_config, schreibe_rohdaten

TOOLS = ROOT / "00_tools"
JA, NEIN = ("j", "ja"), ("n", "nein")
AN_AUS = {True: "ja", False: "nein"}


def frage(text: str, erlaubt: dict[str, Any], standard: str) -> Any:
    """Fragt, bis eine erlaubte Antwort kommt. Enter = `standard`."""
    while True:
        a = input(f"{text} [{standard}]: ").strip().lower() or standard
        if a in erlaubt:
            return erlaubt[a]
        print("  Bitte eine dieser Antworten: " + ", ".join(dict.fromkeys(erlaubt)))


def ja_nein(text: str, standard: bool) -> bool:
    return frage(text + " (j/n)", {**dict.fromkeys(JA, True), **dict.fromkeys(NEIN, False)}, "j" if standard else "n")


def alte_werkzeuge(alt: Path) -> dict[str, Any]:
    """Was der alte Trainer schon hatte. Dient nur als Vorschlag für die Fragen."""
    raw = uebernahme.lies_config(alt)
    if raw.get("werkzeuge"):
        return dict(raw["werkzeuge"])
    return {"dashboard": "gross", "telegram_bot": (alt / "00_tools" / "uni_bot.py").is_file(),
            "server": any((alt / p).is_file() for p in ("deploy_to_pi.sh", "00_tools/backup_to_pi.sh", "data/server.env"))}


def speichern(w: dict[str, Any]) -> None:
    raw = lade_rohdaten()
    raw["werkzeuge"] = {**WERKZEUGE_STANDARD, **w}
    schreibe_rohdaten(raw)


def stand() -> str:
    cfg = load_semester_config()
    if not cfg["werkzeuge_gefragt"]:
        return "Noch nicht gefragt."
    w = cfg["werkzeuge"]
    return (f"Dashboard: {'groß' if w['dashboard'] == 'gross' else 'einfach'} · Telegram-Bot: {AN_AUS[w['telegram_bot']]} · "
            f"Server und Sicherung: {AN_AUS[w['server']]}")


def frage_alter_trainer() -> dict[str, Any]:
    """Bietet die Übernahme an. Rückgabe: Vorschläge für die Werkzeug-Fragen."""
    if not {str(m["code"]) for m in lade_rohdaten().get("modules", [])} <= uebernahme.PLATZHALTER:
        return {}
    print("\n1) Hast du schon einen FernUni-Trainer? Dann kannst du hier nahtlos weitermachen.")
    print("   Der alte Ordner wird nur gelesen und bleibt unverändert. Ich suche auf diesem Rechner ...", flush=True)
    treffer = uebernahme.suche()
    for i, t in enumerate(treffer, 1):
        print(f"   {i} = {t['pfad']}\n       {t['semester']} · Module {', '.join(t['module'])} · {t['klausuren']} Klausuren · Stand {t['stand']}")
    if not treffer:
        print("   Keinen gefunden.")
    while True:
        a = input("   " + ("Nummer, " if treffer else "") + "Pfad zum alten Ordner oder Enter = neu anfangen: ").strip().strip("\"'")
        if not a:
            return {}
        alt = treffer[int(a) - 1]["pfad"] if a.isdigit() and 1 <= int(a) <= len(treffer) else Path(a).expanduser()
        if not uebernahme.ist_trainer(alt):
            print("   Dort liegt kein FernUni-Trainer (erwartet werden 00_tools/ und <Modul>/01_status/).")
            continue
        nur = frage("   1 = nahtlos weitermachen (Module, Ergebnisse, Logs, Termine), 2 = neues Semester (nur deine Einstellungen)",
                    {"1": False, "2": True}, "1")
        print()
        if uebernahme.uebernehmen(alt, nur, nur_pruefen=True) != 0:
            continue
        if not ja_nein("\n   So übernehmen?", True):
            continue
        if uebernahme.uebernehmen(alt, nur, nur_pruefen=False) != 0:
            raise SystemExit(1)
        return alte_werkzeuge(alt)


def fragen() -> None:
    print("Ein paar Fragen zur Einrichtung. Enter nimmt den Vorschlag in Klammern, ändern kannst du alles später.")
    vor = {**load_semester_config()["werkzeuge"], **frage_alter_trainer()}
    if (gewaehlt := lade_rohdaten().get("werkzeuge")):
        vor.update(gewaehlt)
    w: dict[str, Any] = {}
    print("\n2) Dashboard: Seite im Browser mit deinem Lernstand.\n"
          "   gross = alles: Prognose, Verlauf, Diagramme, Punktgewinn, Klausuranforderungen\n   einfach = nur das Wichtigste")
    w["dashboard"] = frage("   gross oder einfach?", {"gross": "gross", "groß": "gross", "g": "gross", "einfach": "einfach", "e": "einfach"},
                           vor["dashboard"])
    print("\n3) Telegram-Bot: fragt dich unterwegs auf dem Handy ab und erinnert dich. Du brauchst Telegram und legst den Bot\n"
          "   selbst an (kostenlos). Er läuft nur, solange dieser Rechner oder dein Server an ist. Karten, Fehler und\n"
          "   Ergebnisse gehen dabei über die Server von Telegram.")
    w["telegram_bot"] = ja_nein("   Telegram-Bot haben?", vor["telegram_bot"])
    print("\n4) Eigener Server, z. B. Raspberry Pi: Dashboard und Bot laufen dort dauerhaft, dazu tägliche Sicherungen.\n"
          "   Ohne eigenen Server: n." + ("\n   Unter Windows geht das nur in WSL." if os.name == "nt" else ""))
    w["server"] = ja_nein("   Server nutzen?", vor["server"])
    speichern(w)
    print("\nGespeichert. " + stand())
    # Nur anbieten: Zugangsdaten gibt der Nutzer selbst im Terminal ein
    if w["telegram_bot"] and not (ROOT / "data" / "bot.env").is_file() and ja_nein("\nTelegram-Bot jetzt einrichten?", False):
        subprocess.call([sys.executable, str(TOOLS / "uni_bot.py"), "--einrichten"])
    if w["server"] and not (ROOT / "data" / "server.env").is_file() and ja_nein("\nServer jetzt einrichten?", False):
        subprocess.call([sys.executable, str(TOOLS / "server.py"), "einrichten"])


def main() -> int:
    ap = argparse.ArgumentParser(description="Werkzeuge wählen, alten Trainer übernehmen")
    ap.add_argument("--stand", action="store_true", help="aktuelle Auswahl zeigen")
    ap.add_argument("--dashboard", choices=("gross", "einfach"))
    ap.add_argument("--bot", choices=("ja", "nein"))
    ap.add_argument("--server", choices=("ja", "nein"))
    a = ap.parse_args()
    if a.stand:
        print(stand())
        return 0
    if a.dashboard or a.bot or a.server:
        cfg = load_semester_config()
        if not cfg["werkzeuge_gefragt"] and not (a.dashboard and a.bot and a.server):
            print("Beim ersten Mal bitte alle drei angeben: --dashboard, --bot, --server.", file=sys.stderr)
            return 2
        w = dict(cfg["werkzeuge"])
        w.update({k: v for k, v in (("dashboard", a.dashboard), ("telegram_bot", a.bot and a.bot == "ja"),
                                    ("server", a.server and a.server == "ja")) if v is not None})
        speichern(w)
        print("Gespeichert. " + stand())
        return 0
    if not sys.stdin.isatty():
        print("Kein Terminal: Bitte die Fragen im Chat stellen (kommandos/werkzeuge.md) und mit --dashboard, --bot, --server eintragen.")
        return 2
    try:
        fragen()
    except (EOFError, KeyboardInterrupt):
        print("\nAbgebrochen. Die Fragen kommen beim nächsten Start wieder.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
