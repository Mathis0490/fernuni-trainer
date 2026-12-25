#!/usr/bin/env python3
"""
server.py – Dashboard und Telegram-Bot auf einem eigenen Server (z. B. Raspberry Pi) laufen lassen und den ganzen
Trainer dort täglich sichern. Freiwillig (Auswahl `werkzeuge.server`).

Voraussetzung: Linux oder macOS mit ssh und rsync, unter Windows nur in WSL. Auf dem Server: Linux mit systemd,
Python 3.10 oder neuer und rsync, Anmeldung per SSH-Schlüssel. Zugangsdaten stehen nur in data/server.env (nicht in Git).

Aufruf:
    .venv/bin/python 00_tools/server.py einrichten                    # einmalig: Server eintragen und prüfen
    .venv/bin/python 00_tools/server.py hochladen                     # Dashboard und Bot aktualisieren
    .venv/bin/python 00_tools/server.py sichern                       # ganzen Ordner sichern (90 Stände)
    .venv/bin/python 00_tools/server.py staende                       # vorhandene Sicherungen zeigen
    .venv/bin/python 00_tools/server.py zurueck STAND ZIELORDNER      # Sicherung in einen NEUEN Ordner holen
    .venv/bin/python 00_tools/server.py zeitplan [--aus]              # täglich um 20:30 sichern (nur Linux)

Schutz vor Verwechslung: Beide Ordner auf dem Server bekommen eine Kennungsdatei. In fremde, nicht leere Ordner wird
nie geschrieben, und gelöscht wird nur in Ordnern mit der eigenen Kennung.
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe)

import argparse
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

from config_loader import ROOT, load_semester_config

ENV_PATH = ROOT / "data" / "server.env"
ERFOLG = ROOT / "data" / "letzte_sicherung.txt"
KENNDATEI = ".fernuni_trainer_kennung"
FELDER = ("SERVER_HOST", "SERVER_USER", "SERVER_ORDNER", "SICHERUNG_ORDNER", "SERVER_PORT", "SERVER_KENNUNG")
BEHALTEN = 90
STAND_RE = re.compile(r"\d{4}-\d{2}-\d{2}_\d{6}")
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15"]
ORDNER_REGELN = ("Pfad auf dem Server, z. B. /home/pi/fernuni_neu: mit / beginnen, mindestens 3 Ebenen, nur Buchstaben, Ziffern, "
                 "Punkt, Minus, Unterstrich")

# Was der Server für Dashboard und Bot braucht. Lösungen, Abgaben, Skripte und Altklausuren bleiben hier.
FILTER = [
    "- __pycache__/", "- .venv/", "- .git/", "P /data/", "- /data/", f"P /{KENNDATEI}",
    "+ /semester_config.json",
    "+ /00_tools/", "- /00_tools/beispiel/", "- /00_tools/hooks/",
    "+ /00_tools/*.py", "+ /00_tools/*.css", "+ /00_tools/*.js", "+ /00_tools/*.json", "+ /00_tools/dashboard/", "+ /00_tools/dashboard/*",
    "+ /00_wiederholung/", "+ /00_wiederholung/*/", "+ /00_wiederholung/*/aufgaben.md", "+ /00_wiederholung/*/auswertung.md",
]
JE_MODUL = [
    "+ /{m}/", "+ /{m}/00_start/", "+ /{m}/00_start/*.md", "+ /{m}/01_status/", "+ /{m}/01_status/*.md",
    "+ /{m}/04_quellen/", "+ /{m}/04_quellen/glossar.md", "+ /{m}/03_nacharbeit/", "+ /{m}/03_nacharbeit/remnote_export.md",
    "+ /{m}/02_klausuren/", "+ /{m}/05_lernbloecke/",
    *(f"+ /{{m}}/{o}/{x}" for o in ("02_klausuren", "03_nacharbeit", "05_lernbloecke")
      for x in ("*/", "*/aufgaben.md", "*/korrektur.md", "*/nacharbeit_blatt.md", "*/auswertung.md")),
]


class Abbruch(Exception):
    pass


# ------------------------------------------------------------------ Einstellungen
def pruefe_werte(w: dict[str, str]) -> dict[str, str]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", w.get("SERVER_HOST", "")):
        raise Abbruch("Serveradresse fehlt oder enthält unerlaubte Zeichen.")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9._-]*", w.get("SERVER_USER", "")):
        raise Abbruch("Benutzername fehlt oder enthält unerlaubte Zeichen.")
    for feld in ("SERVER_ORDNER", "SICHERUNG_ORDNER"):
        p = w.get(feld, "").rstrip("/")
        if not re.fullmatch(r"(/[A-Za-z0-9_-][A-Za-z0-9._-]*){3,}", p):
            raise Abbruch(f"{feld} ungültig. {ORDNER_REGELN}.")
        w[feld] = p
    a, b = w["SERVER_ORDNER"] + "/", w["SICHERUNG_ORDNER"] + "/"
    if a.startswith(b) or b.startswith(a):
        raise Abbruch("Trainer-Ordner und Sicherungs-Ordner auf dem Server müssen getrennt sein.")
    if not (w.get("SERVER_PORT", "").isdigit() and 1024 <= int(w["SERVER_PORT"]) <= 65535):
        raise Abbruch("Port muss eine Zahl zwischen 1024 und 65535 sein.")
    if not re.fullmatch(r"[0-9a-f]{8}", w.get("SERVER_KENNUNG", "")):
        raise Abbruch("Kennung fehlt. Bitte `einrichten` ausführen.")
    return w


def lies_env() -> dict[str, str]:
    if not ENV_PATH.is_file():
        raise Abbruch("Noch kein Server eingetragen. Zuerst: 00_tools/server.py einrichten")
    paare = (z.partition("=") for z in ENV_PATH.read_text(encoding="utf-8").splitlines() if "=" in z and not z.startswith("#"))
    return pruefe_werte({k.strip(): v.strip() for k, _, v in paare})


def programme() -> None:
    fehlt = [p for p in ("ssh", "rsync") if not shutil.which(p)]
    if fehlt:
        raise Abbruch(f"Es fehlt: {', '.join(fehlt)}. " + ("Unter Windows geht das nur in WSL." if os.name == "nt" else "Bitte installieren."))


class Server:
    def __init__(self, w: dict[str, str]) -> None:
        self.w = w
        self.ziel = f"{w['SERVER_USER']}@{w['SERVER_HOST']}"

    def ssh(self, befehl: str, pruefen: bool = True) -> str:
        p = subprocess.run([*SSH, self.ziel, befehl], capture_output=True, text=True, encoding="utf-8")
        if pruefen and p.returncode != 0:
            raise Abbruch(f"Befehl auf dem Server fehlgeschlagen: {(p.stderr or p.stdout).strip()[-400:]}")
        return p.stdout.strip()

    def erreichbar(self, versuche: int = 1, pause: int = 60) -> None:
        for i in range(versuche):
            p = subprocess.run([*SSH, self.ziel, "true"], capture_output=True, text=True)
            if p.returncode == 0:
                return
            if i + 1 < versuche:
                time.sleep(pause)
        raise Abbruch(f"Server nicht erreichbar oder Anmeldung ohne Passwort nicht eingerichtet: {p.stderr.strip()[-300:]}\n"
                      f"Einmal von Hand im Terminal:  ssh-copy-id {self.ziel}   und danach   ssh {self.ziel}")

    def rsync(self, *args: str) -> None:
        if subprocess.call(["rsync", "-e", " ".join(SSH), *args]) != 0:
            raise Abbruch("Übertragung mit rsync fehlgeschlagen (Meldung oben).")

    def ordner_sichern(self, pfad: str) -> None:
        """Legt den Ordner mit Kennung an. Fremde, nicht leere Ordner werden nie benutzt."""
        q, k = shlex.quote(pfad), shlex.quote(self.w["SERVER_KENNUNG"])
        self.ssh(f"set -e; if [ -e {q}/{KENNDATEI} ]; then [ \"$(cat {q}/{KENNDATEI})\" = {k} ] || "
                 f"{{ echo 'gehört zu einem anderen Trainer: '{q} >&2; exit 9; }}; "
                 f"elif [ -d {q} ] && [ -n \"$(ls -A {q})\" ]; then echo 'Ordner ist nicht leer und gehört nicht zu diesem Trainer: '{q} >&2; exit 9; "
                 f"else mkdir -p {q}; chmod 700 {q}; echo {k} > {q}/{KENNDATEI}; fi")

    def ordner_pruefen(self, pfad: str) -> None:
        """Vor jedem Löschen auf dem Server: Der Ordner muss die eigene Kennung haben."""
        if self.ssh(f"cat {shlex.quote(pfad)}/{KENNDATEI} 2>/dev/null", pruefen=False) != self.w["SERVER_KENNUNG"]:
            raise Abbruch(f"{pfad} auf dem Server gehört nicht zu diesem Trainer. Nichts verändert. Bitte `einrichten` ausführen.")


# ------------------------------------------------------------------ Kommandos
def einrichten(a: argparse.Namespace) -> None:
    programme()
    alt: dict[str, str] = {}
    if ENV_PATH.is_file():
        alt = dict(z.split("=", 1) for z in ENV_PATH.read_text(encoding="utf-8").splitlines() if "=" in z)
    fragen = (("SERVER_HOST", a.host, "Adresse des Servers (Name oder IP)"), ("SERVER_USER", a.user, "Benutzername auf dem Server"),
              ("SERVER_ORDNER", a.ordner, "Neuer Ordner für Dashboard und Bot auf dem Server (z. B. /home/pi/fernuni_neu)"),
              ("SICHERUNG_ORDNER", a.sicherung, "Neuer Ordner für die Sicherungen auf dem Server (z. B. /home/pi/fernuni_sicherung)"),
              ("SERVER_PORT", a.port, "Port für das Dashboard (z. B. 8772)"))
    w = {"SERVER_KENNUNG": alt.get("SERVER_KENNUNG") or secrets.token_hex(4)}
    for feld, wert, frage in fragen:
        vorschlag = alt.get(feld, "")
        if not wert and sys.stdin.isatty():
            wert = input(f"{frage}{f' [{vorschlag}]' if vorschlag else ''}: ").strip()
        w[feld] = wert or vorschlag
    pruefe_werte(w)
    s = Server(w)
    s.erreichbar()
    fehlt = s.ssh("command -v rsync >/dev/null || echo rsync; command -v systemctl >/dev/null || echo systemd; "
                  "python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || echo 'Python 3.10 oder neuer'")
    if fehlt:
        raise Abbruch("Auf dem Server fehlt: " + ", ".join(fehlt.splitlines()))
    s.ordner_sichern(w["SERVER_ORDNER"])
    s.ordner_sichern(w["SICHERUNG_ORDNER"])
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENV_PATH.touch(mode=0o600, exist_ok=True)
    os.chmod(ENV_PATH, 0o600)
    ENV_PATH.write_text("".join(f"{f}={w[f]}\n" for f in FELDER), encoding="utf-8")
    print("OK: Server eingetragen und geprüft (data/server.env, kommt nicht in Git).\n"
          "Weiter: `hochladen` für Dashboard und Bot, `sichern` für eine Sicherung, `zeitplan` für die tägliche Sicherung.")


def einheit(name: str, befehl: str, ordner: str) -> str:
    return (f"[Unit]\nDescription=FernUni-Trainer: {name}\nAfter=network-online.target\n\n[Service]\nWorkingDirectory={ordner}\n"
            f"ExecStart=/usr/bin/env python3 -B {befehl}\nRestart=on-failure\nRestartSec=15\nRestartPreventExitStatus=3\n\n[Install]\nWantedBy=default.target\n")


def hochladen() -> None:
    programme()
    w, cfg = lies_env(), load_semester_config()
    s = Server(w)
    s.erreichbar()
    ordner, kennung = w["SERVER_ORDNER"], w["SERVER_KENNUNG"]
    s.ordner_pruefen(ordner)
    if subprocess.call([sys.executable, str(ROOT / "00_tools" / "build_dashboard.py")]) != 0:
        raise Abbruch("Dashboard konnte nicht gebaut werden, nichts übertragen.")
    regeln = [*FILTER, *(z.format(m=m["folder"]) for m in cfg["modules_list"] for z in JE_MODUL), "- *"]
    s.rsync("-az", "--delete", "--prune-empty-dirs", *(f"--filter={z}" for z in regeln), f"{ROOT}/", f"{s.ziel}:{ordner}/")

    dienste = {f"fernuni-{kennung}-web": einheit("Dashboard", f"00_tools/build_dashboard.py --serve {w['SERVER_PORT']} --host 0.0.0.0", ordner)}
    bot, env = f"fernuni-{kennung}-bot", ROOT / "data" / "bot.env"
    if cfg["werkzeuge"]["telegram_bot"]:
        if env.is_file():
            s.ssh(f"mkdir -p {shlex.quote(ordner)}/data && chmod 700 {shlex.quote(ordner)}/data")
            s.rsync("-a", "--chmod=F600", str(env), f"{s.ziel}:{ordner}/data/bot.env")
            stand = ROOT / "data" / "bot_state.json"
            if stand.is_file():  # Verknüpfung und Lernstand der Karten nur beim ersten Mal mitnehmen
                s.rsync("-a", "--ignore-existing", "--chmod=F600", str(stand), f"{s.ziel}:{ordner}/data/bot_state.json")
            dienste[bot] = einheit("Telegram-Bot", "00_tools/uni_bot.py", ordner)
        else:
            print("Hinweis: Der Bot hat noch keinen Token (00_tools/uni_bot.py --einrichten) und wurde nicht gestartet.")
    ud = '"$HOME/.config/systemd/user"'
    s.ssh(f"mkdir -p {ud}")
    if bot not in dienste:
        s.ssh(f"if [ -e {ud}/{bot}.service ]; then systemctl --user disable --now {bot}.service; rm -f {ud}/{bot}.service; fi")
    for name, text in dienste.items():
        s.ssh(f"printf %s {shlex.quote(text)} > {ud}/{name}.service")
    namen = " ".join(f"{n}.service" for n in dienste)
    s.ssh(f"set -e; systemctl --user daemon-reload; systemctl --user enable {namen}; systemctl --user restart {namen}")
    if s.ssh('loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null', pruefen=False) != "yes":
        s.ssh('loginctl enable-linger "$(id -un)" 2>/dev/null', pruefen=False)
        if s.ssh('loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null', pruefen=False) != "yes":
            print("Hinweis: Damit alles auch nach einem Neustart läuft, einmal auf dem Server: sudo loginctl enable-linger " + w["SERVER_USER"])
    probe = (f"python3 -c \"import time, urllib.request as u\nfor i in range(20):\n    try:\n        u.urlopen('http://127.0.0.1:{w['SERVER_PORT']}/health', timeout=3); break\n"
             "    except OSError: time.sleep(1)\nelse: raise SystemExit(1)\"")
    s.ssh(f"{probe} || {{ echo 'Dashboard antwortet nicht. Port belegt? journalctl --user -u fernuni-{kennung}-web' >&2; exit 1; }}")
    print(f"OK: Dashboard unter http://{w['SERVER_HOST']}:{w['SERVER_PORT']}/ (ohne Passwort für alle im Heimnetz sichtbar, "
          "deshalb am Router nie nach außen freigeben).")
    if bot in dienste:
        aktiv = s.ssh(f"systemctl --user is-active {bot}.service", pruefen=False)
        code = s.ssh(f"cd {shlex.quote(ordner)}/data && sleep 2 && python3 -c \"import json; print(json.load(open('bot_state.json')).get('kopplungscode') or '')\" 2>/dev/null", pruefen=False)
        print(f"Telegram-Bot: {'läuft' if aktiv == 'active' else 'läuft NICHT (' + (aktiv or 'unbekannt') + ')'}"
              + (f". Zum Verknüpfen in Telegram schreiben:  /start {code}" if code else "")
              + "\nEin Bot läuft immer nur an einer Stelle: auf diesem Rechner oder im alten Trainer jetzt nicht mehr starten.")


def reihe(w: dict[str, str]) -> str:
    """Eigene Sicherungsreihe je Ordnername, damit ein neues Semester die Stände des alten nicht verdrängt."""
    return f"{w['SICHERUNG_ORDNER']}/{re.sub(r'[^A-Za-z0-9_-]+', '_', ROOT.name).strip('_') or 'trainer'}"


def liste(s: Server, ort: str) -> list[str]:
    return sorted(z for z in s.ssh(f"ls -1 {shlex.quote(ort)} 2>/dev/null", pruefen=False).splitlines() if STAND_RE.fullmatch(z))


def sichern(versuche: int) -> None:
    programme()
    w = lies_env()
    for pflicht in ("semester_config.json", "00_tools", *(f"{m['folder']}/01_status" for m in load_semester_config()["modules_list"])):
        if not (ROOT / pflicht).exists():
            raise Abbruch(f"Ordner unvollständig, es fehlt: {pflicht}. Keine Sicherung angelegt.")
    s, ort = Server(w), reihe(w)
    s.erreichbar(versuche)
    s.ordner_pruefen(w["SICHERUNG_ORDNER"])
    q = shlex.quote(ort)
    s.ssh(f"mkdir -p {q}")
    if s.ssh(f"mkdir {q}/.laeuft 2>/dev/null && echo frei || find {q}/.laeuft -maxdepth 0 -mmin +180 | sed 's/.*/alt/'") == "":
        raise Abbruch("Es läuft schon eine Sicherung.")
    try:
        staende = liste(s, ort)
        link = [f"--link-dest={ort}/{staende[-1]}"] if staende else []
        s.rsync("-a", "--delete", "--delete-excluded", "--exclude=.venv/", "--exclude=__pycache__/", *link, f"{ROOT}/", f"{s.ziel}:{ort}/.unfertig/")
        neu = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        s.ssh(f"mv {q}/.unfertig {q}/{neu}")  # erst der vollständige Stand bekommt einen Namen
        staende = liste(s, ort)
        for alt in staende[:-BEHALTEN]:
            s.ssh(f"rm -rf -- {q}/{alt}")
    finally:
        s.ssh(f"rmdir {q}/.laeuft", pruefen=False)
    ERFOLG.parent.mkdir(parents=True, exist_ok=True)
    ERFOLG.write_text(neu + "\n", encoding="utf-8")
    print(f"OK: {neu} gesichert ({min(len(staende), BEHALTEN)} Stände). Der Tresor ~/fernuni_tresor ist nicht dabei.")


def warnung_bei_fehler() -> None:
    """Desktop-Hinweis, wenn seit 3 Tagen keine Sicherung geklappt hat (für den täglichen Lauf)."""
    letzte = ERFOLG.read_text(encoding="utf-8").strip()[:10] if ERFOLG.is_file() else ""
    tage = (date.today() - date.fromisoformat(letzte)).days if re.fullmatch(r"\d{4}-\d{2}-\d{2}", letzte) else None
    if (tage is None or tage >= 3) and shutil.which("notify-send"):
        seit = f"Seit {tage} Tagen keine Sicherung" if tage is not None else "Noch keine Sicherung"
        subprocess.call(["notify-send", "-u", "critical", "FernUni-Trainer", f"{seit} auf dem Server."], stderr=subprocess.DEVNULL)


def zurueck(stand: str, ziel: str) -> None:
    programme()
    if not STAND_RE.fullmatch(stand):
        raise Abbruch("Ungültiger Stand, siehe `staende`.")
    neu = Path(ziel).expanduser().resolve()
    if neu.exists():
        raise Abbruch(f"Zielordner gibt es schon, nichts überschrieben: {neu}")
    w = lies_env()
    s, ort = Server(w), reihe(w)
    s.erreichbar()
    if stand not in liste(s, ort):
        raise Abbruch(f"Stand nicht gefunden: {stand}")
    neu.mkdir(parents=True)
    s.rsync("-a", f"{s.ziel}:{ort}/{stand}/", f"{neu}/")
    print(f"OK: Stand {stand} liegt in {neu}")


def zeitplan(aus: bool) -> None:
    if not sys.platform.startswith("linux") or not shutil.which("systemctl"):
        raise Abbruch("Der automatische Zeitplan geht nur unter Linux mit systemd. Sonst `sichern` im Sonntags-Loop ausführen.")
    w = lies_env()
    ud, name = Path.home() / ".config" / "systemd" / "user", f"fernuni-{w['SERVER_KENNUNG']}-sicherung"
    dienst, timer = ud / f"{name}.service", ud / f"{name}.timer"
    if aus:
        subprocess.call(["systemctl", "--user", "disable", "--now", timer.name])
        dienst.unlink(missing_ok=True)
        timer.unlink(missing_ok=True)
        print("OK: tägliche Sicherung ausgeschaltet.")
        return
    if any(z in str(ROOT) for z in '"%\n\\'):
        raise Abbruch("Der Ordnername enthält Zeichen, die der Zeitplan nicht verträgt (\" % \\).")
    ud.mkdir(parents=True, exist_ok=True)
    dienst.write_text(f'[Unit]\nDescription=FernUni-Trainer: tägliche Sicherung\n\n[Service]\nType=oneshot\n'
                      f'ExecStart="{sys.executable}" "{ROOT}/00_tools/server.py" sichern --versuche 5\nNice=10\nTimeoutStartSec=30min\n', encoding="utf-8")
    timer.write_text("[Unit]\nDescription=FernUni-Trainer: Sicherung täglich um 20:30, verpasste Läufe werden nachgeholt\n\n"
                     "[Timer]\nOnCalendar=*-*-* 20:30:00\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n", encoding="utf-8")
    if subprocess.call(["systemctl", "--user", "daemon-reload"]) or subprocess.call(["systemctl", "--user", "enable", "--now", timer.name]):
        raise Abbruch("Zeitplan konnte nicht gestartet werden (Meldung oben).")
    print("OK: Sicherung täglich um 20:30. Nach dem Umbenennen oder Verschieben des Ordners `zeitplan` neu ausführen.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Trainer auf einem eigenen Server: Dashboard, Bot, Sicherung")
    sub = ap.add_subparsers(dest="was", required=True)
    e = sub.add_parser("einrichten", help="Server eintragen und prüfen")
    for opt in ("host", "user", "ordner", "sicherung", "port"):
        e.add_argument(f"--{opt}", default="")
    sub.add_parser("hochladen", help="Dashboard und Bot aktualisieren")
    si = sub.add_parser("sichern", help="ganzen Ordner sichern")
    si.add_argument("--versuche", type=int, default=1, help="Verbindungsversuche im Abstand von 1 Minute")
    sub.add_parser("staende", help="Sicherungen zeigen")
    z = sub.add_parser("zurueck", help="Sicherung in einen neuen Ordner holen")
    z.add_argument("stand")
    z.add_argument("ziel")
    p = sub.add_parser("zeitplan", help="täglich sichern (Linux)")
    p.add_argument("--aus", action="store_true")
    a = ap.parse_args()
    try:
        if a.was == "einrichten":
            einrichten(a)
        elif a.was == "hochladen":
            hochladen()
        elif a.was == "sichern":
            sichern(max(1, a.versuche))
        elif a.was == "staende":
            w = lies_env()
            s = Server(w)
            s.erreichbar()
            print("\n".join(liste(s, reihe(w))) or "Noch keine Sicherung.")
        elif a.was == "zurueck":
            zurueck(a.stand, a.ziel)
        else:
            zeitplan(a.aus)
    except Abbruch as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        if a.was == "sichern":
            warnung_bei_fehler()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
