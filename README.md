# FernUni-Trainer — Blaupause für das Klausurtraining (für jedes Semester)

Diese Blaupause ist ein **Projektordner für deine KI**, gedacht für dein gesamtes Klausurtraining auf Papier/Tablet:
- **Drop-in-Eingangskorb (`01_EINGANG_PDFs/`):** Skripte, Altklausuren & Einsendearbeiten reinwerfen → `Aufbauen` schreiben → die KI analysiert alles, sperrt zuerst deine Generalproben, erstellt Altklausur-Statistik, Themenliste, Lernreihenfolge, Glossar & Dashboard.
- **Evidenzbasiertes 4-Schritte-Lernsystem:** `Neues Thema` (erklären → Stufe 0–3, bei Blockaden Chunking/3-Kästchen) → `Wiederholung` (nach 2–3 Tagen, ab 60 % `Frei = ja`) → `Neue Klausur` (45 Min. im echten Klausurtempo, 100 % verifiziert, ohne Spoiler) → `Nacharbeit V2` + Karteikarten.
- **`Sonntags-Loop` (`00_reflexion/SONNTAGS_LOOP.md`, 10 Min.):** Jeden Sonntag Bilanz + Prognose, Punktverlust nach Ursache, 3-Fragen-Check-in, Karteikarten-Check, Wochenplan nach deinen Terminen (auch für Schichtdienst) und Fristen (Längsschnitt-Log in `00_reflexion/verlauf.md`).
- **Du entscheidest beim Einrichten:** großes oder einfaches Dashboard, Telegram-Bot für unterwegs, eigener Server (z. B. Raspberry Pi) mit täglicher Sicherung. Hast du schon einen Trainer, holt die Einrichtung ihn herüber und du machst **nahtlos weiter**.
- **Eine Regeldatei für jede KI:** Alle Regeln stehen in **`GEMINI.md`**. `CLAUDE.md` und `AGENTS.md` verweisen nur darauf.

---

## Loslegen
**Herunterladen:** auf der GitHub-Seite oben auf den grünen Knopf **Code** und dann **Download ZIP** klicken. Ein GitHub-Konto brauchst du dafür nicht.

**[`START_HIER.md`](START_HIER.md)** führt dich Schritt für Schritt von der Installation bis zum ersten Lernblock.

| | |
| :--- | :--- |
| **Betriebssysteme** | Windows 10/11, macOS, Linux |
| **KI** | Claude Code, ChatGPT/Codex, Google Antigravity, Cursor, GitHub Copilot; andere mit Datei- und Terminalzugriff per Starttext |
| **Teststand** | Einrichtung, Übernahme eines echten Trainers, Dashboard mit 1 bis 3 Modulen und ein simuliertes Semester sind unter Ubuntu getestet; Bot und Server-Skripte mit nachgestelltem Telegram und nachgestelltem Server. **Noch nicht getestet:** echte Windows- und Mac-Rechner, Bot und Server im echten Betrieb sowie der Ablauf im Chat mit den einzelnen KIs. |

---

## Alle Kommandos im Chat

| Kommando | Was passiert |
| :--- | :--- |
| **`Werkzeuge`** | Dashboard, Telegram-Bot, Server und Sicherung wählen oder einen alten Trainer übernehmen |
| **`Aufbauen`** | Analysiert `01_EINGANG_PDFs/`, sperrt Holdouts, erstellt Statistik, Themenliste, Reihenfolge, Glossar & Dashboard |
| **`Semesterstart`** | Geführter Schritt-für-Schritt-Aufbau laut [`00_semesterstart/START.md`](00_semesterstart/START.md) |
| **`Neues Thema [<Modul>] [Thema]`** | 60-Min.-Lernblock (`05_lernbloecke/`): von Grund auf erklärt + Stufe 0–3 als kombiniertes PDF inkl. Lösungs-Anhang |
| **`Wiederholung [<Modul>]`** | Kurzer blinder Test 2–3 Tage nach bestandenem Lernblock (≥ 60 % schaltet `Frei = ja` für Klausuren frei) |
| **`Neue Klausur [<Modul>]`** | Verifizierte 45-Min.-Übungsklausur (`aufgaben_tablet.pdf`, ohne Spoiler), nur aus freigegebenen Themen im Wochenlimit |
| **`Kontrolle`** / **`Korrigieren`** | Erkennt neue Abgaben (`abgabe.pdf` / Drive), transkribiert Handschrift, bewertet streng, aktualisiert Logs & Karteikarten |
| **`Sonntags-Loop`** | 10-Min.-Wochenbilanz nach [`00_reflexion/SONNTAGS_LOOP.md`](00_reflexion/SONNTAGS_LOOP.md) (Prognose, Ursachen, Wochenplan, Fristen) |
| **`Status`** | Zeigt Lernstatistik, Trends, Resttage & aktualisiert `00_tools/dashboard/index.html` |
| **`Gelesen` / `Erarbeitet`** | Protokolliert gelesene Kapitel (mit 3 Kontrollfragen) bzw. setzt Themen auf `im Aufbau` |

---

## Ziel festlegen: Zielprofil 1 · 2 · 3
Je Modul wählst du ein Zielprofil (`zielprofil` in `semester_config.json`): **1** = Note 1,x · **2** = Note 2,x · **3** = sicher bestehen. Das Profil steuert, welche Themen bis „sitzt“ geübt werden und welche nur bis „frei“ (Kern/Basis/Rand), wie tief und wie die Zeit verteilt wird – nicht die Schwellen für Freischaltung und „sitzt“. Details: [`kommandos/zielprofile.md`](kommandos/zielprofile.md). Prognose und Einteilung: `.venv/bin/python 00_tools/prognose.py --profil` (Windows: `.venv\Scripts\python.exe 00_tools\prognose.py --profil`).

## Werkzeuge (`00_tools/`)
- `stats.py` / `build_dashboard.py`: Statistik und Dashboard (`00_tools/dashboard/index.html`), im Heimnetz mit `--serve --host 0.0.0.0`
- `prognose.py`: erwartete Klausurpunkte je Modul (Klausurgewicht × Beherrschung), Abstand zum Ziel, Kern/Basis/Rand
- `reihenfolge.py`: Lernreihenfolge nach erwarteten Punkten, mit `--machbarkeit` auch: Reicht die Zeit?
- `werkzeuge.py`: fragt nach altem Trainer und gewünschten Werkzeugen
- `uebernahme.py`: findet alte Trainer und holt Module, Ergebnisse, Logs und Einstellungen herüber. Der alte Ordner bleibt unverändert, gesperrte Generalproben werden nie geöffnet
- `uni_bot.py` *(wahlweise)*: Telegram-Bot mit Quiz, Schwächen, Statistik und täglichen Erinnerungen
- `server.py` *(wahlweise)*: Dashboard und Bot auf einem eigenen Linux-Server, tägliche Sicherung mit 90 Ständen
- `check_logs.py`: Prüfung vor jedem Commit (Generalproben, Freischaltung, Punkte, Spoiler, Ursachen); läuft als Git-Hook
- `build_tablet_pdf.py`, `sql_check.py`, `init_semester.py`: PDFs bauen, SQL prüfen, Modulordner anlegen

## Neue Fassung oder neues Semester
Lade die Vorlage neu herunter, entpacke sie in einen **neuen** Ordner und starte die Einrichtung. Auf die Frage nach dem alten Trainer wählst du deinen bisherigen Ordner: „nahtlos weitermachen“ im laufenden Semester, „nur Einstellungen“ für ein neues.

## Weitergeben
- **Nur den Link zu dieser Vorlage oder das unbenutzte ZIP weitergeben, nie den eigenen Semesterordner.** Darin stehen deine Lernstände, Korrekturen und die Git-Historie.
- **Urheberrecht:** Skripte, Altklausuren, Musterlösungen und Einsendearbeiten nie mitgeben.

## Optionale Extras (Google Drive, RemNote)
Siehe [`PERSOENLICH.example.md`](PERSOENLICH.example.md) und [`00_tools/drive_config.example.json`](00_tools/drive_config.example.json). Beides ist komplett optional; `PERSOENLICH.md` und `00_tools/drive_config.json` stehen in `.gitignore`, damit persönliche IDs nie im Git landen.

---

**Lizenz:** [MIT](LICENSE). Du darfst den Trainer nutzen, ändern und weitergeben, solange der Lizenztext dabei bleibt.

*Privates Projekt, kein Angebot der FernUniversität in Hagen.*
