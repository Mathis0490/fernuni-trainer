#!/usr/bin/env python3
"""Richtet den FernUni-Trainer ein (Windows, macOS, Linux). Kann beliebig oft gestartet werden.

    Windows:      einrichten_windows.bat doppelklicken   (oder: py einrichten.py)
    macOS/Linux:  python3 einrichten.py

Fragt im Terminal nach altem Trainer und Werkzeugen (mit --ohne-fragen stellt die KI die Fragen im Chat).
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "00_tools"))

if sys.version_info < (3, 10):
    sys.exit("Python 3.10 oder neuer wird gebraucht, gefunden: %d.%d. Siehe START_HIER.md, Schritt 1."
             % sys.version_info[:2])

from plattform import PANGO_HILFE  # noqa: E402

WINDOWS = os.name == "nt"
VENV_PY = os.path.join(ROOT, ".venv", *(("Scripts", "python.exe") if WINDOWS else ("bin", "python")))
hinweise = []


def titel(text):
    print("\n=== %s ===" % text, flush=True)


def tool(name, *args):
    return subprocess.call([VENV_PY, os.path.join("00_tools", name)] + list(args)) == 0


def frage_moeglich():
    return "--ohne-fragen" not in sys.argv and sys.stdin is not None and sys.stdin.isatty()


def push_sperren():
    """Wer die öffentliche Vorlage geklont hat, soll seine Lerndaten nicht versehentlich dorthin hochladen."""
    def git(*a):
        p = subprocess.run(["git"] + list(a), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        return p.stdout.strip()
    if git("config", "trainer.pushsperre") or not git("remote", "get-url", "origin"):
        return
    subprocess.call(["git", "remote", "set-url", "--push", "origin", "gesperrt-damit-keine-lerndaten-ins-internet-kommen"])
    subprocess.call(["git", "config", "trainer.pushsperre", "gesetzt"])
    print("Hochladen (git push) ist gesperrt, damit deine Lerndaten nicht im Internet landen.\n"
          "Eigenes PRIVATES Repository gewünscht? Dann: git remote set-url --push origin <Adresse>")


def pflicht(ok, text):
    if not ok:
        sys.exit("\nABBRUCH: " + text)


titel("1/7 Python-Umgebung (.venv)")
venv_ok = os.path.exists(VENV_PY) and subprocess.call(
    [VENV_PY, "-m", "pip", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
if not venv_ok:
    pflicht(subprocess.call([sys.executable, "-m", "venv", "--clear", ".venv"]) == 0,
            ".venv konnte nicht angelegt werden. Ubuntu/Debian: sudo apt install python3-venv")
print("OK")

titel("2/7 Pakete (weasyprint, markdown)")
pflicht(subprocess.call([VENV_PY, "-m", "pip", "install", "-q", "--disable-pip-version-check",
                         "weasyprint>=70", "markdown"]) == 0,
        "Pakete konnten nicht geladen werden. Internetverbindung prüfen und erneut starten.")
print("OK")

titel("3/7 Deine Auswahl: alter Trainer, Dashboard, Telegram-Bot, Server")
from config_loader import load_semester_config  # noqa: E402
if load_semester_config()["werkzeuge_gefragt"]:
    tool("werkzeuge.py", "--stand")
    print("Ändern: .venv/bin/python 00_tools/werkzeuge.py oder im Chat `Werkzeuge`" if not WINDOWS else
          "Ändern: .venv\\Scripts\\python.exe 00_tools\\werkzeuge.py oder im Chat `Werkzeuge`")
elif frage_moeglich():
    tool("werkzeuge.py")
else:
    print("Keine Eingabe möglich: Die KI stellt die Fragen im Chat.")
fragen_offen = not load_semester_config()["werkzeuge_gefragt"]

titel("4/7 Semester-Ordner")
pflicht(tool("init_semester.py", *[a for a in sys.argv[1:] if a != "--ohne-fragen"]), "init_semester.py ist fehlgeschlagen (Meldung oben).")

titel("5/7 PDF- und SQL-Test")
pdf_ok = tool("build_tablet_pdf.py", "00_tools/beispiel/aufgaben.md") \
    and tool("build_tablet_pdf.py", "00_tools/beispiel/nacharbeit_blatt.md")
if not pdf_ok:
    hinweise.append("PDFs lassen sich noch nicht bauen, meist fehlt Pango.\n  " + PANGO_HILFE
                    + "\n  Danach die Einrichtung noch einmal starten.")
if not tool("sql_check.py", "--db", "00_tools/beispiel/testdb.sql", "--md", "00_tools/beispiel/loesung.md"):
    hinweise.append("Der SQL-Prüfer meldet einen Fehler (siehe oben).")

titel("6/7 Git und Prüf-Hook")
if not shutil.which("git"):
    hinweise.append("Git fehlt. Installieren (START_HIER.md, Schritt 1) und die Einrichtung noch einmal starten.")
else:
    if not os.path.exists(".git"):
        subprocess.call(["git", "init", "-q"])
        subprocess.call(["git", "symbolic-ref", "HEAD", "refs/heads/main"])
        print("Neues Git-Repository angelegt.")
    subprocess.call(["git", "config", "core.hooksPath", "00_tools/hooks"])
    if not WINDOWS:
        os.chmod("00_tools/hooks/pre-commit", 0o755)
    if any(subprocess.call(["git", "config", k], stdout=subprocess.DEVNULL) for k in ("user.name", "user.email")):
        # Nur für diesen Ordner, nicht global. Es wird nichts hochgeladen.
        subprocess.call(["git", "config", "user.name", "FernUni-Trainer"])
        subprocess.call(["git", "config", "user.email", "trainer@localhost"])
    push_sperren()
    print("OK")

titel("7/7 Statistik und Dashboard")
for skript, args in (("stats.py", ()), ("build_dashboard.py", ()), ("prognose.py", ("--profil",))):
    pflicht(tool(skript, *args), skript + " ist fehlgeschlagen (Meldung oben).")

print("\n" + "=" * 60)
if hinweise:
    print("FAST FERTIG. Noch offen:\n")
    for h in hinweise:
        print("- " + h + "\n")
else:
    print("FERTIG! Alles läuft.")
if fragen_offen:
    print("Noch offen: Welche Werkzeuge, und gibt es einen alten Trainer? Die KI fragt dich im Chat (Kommando `Werkzeuge`).")
if (load_semester_config().get("uebernahme") or {}).get("umfang") == "alles":
    print("Dein alter Trainer ist übernommen. Öffne ab jetzt diesen Ordner in deiner KI (START_HIER.md, Schritt 4) und schreib `Status`.")
else:
    print("Weiter mit START_HIER.md, Schritt 3.")
sys.exit(0 if pdf_ok else 1)
