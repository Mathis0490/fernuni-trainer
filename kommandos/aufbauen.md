# Kommando `Aufbauen` / `Semester einrichten` (Drop-in-Aufbau aus `01_EINGANG_PDFs/`)

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.

**Schritt 0 (immer zuerst):** Ist `werkzeuge` in `semester_config.json` noch `null`, die Pflichtfragen aus `kommandos/werkzeuge.md` stellen. Wurde ein alter Trainer **nahtlos** übernommen, ist der Aufbau schon erledigt: nur `Status` zeigen und den nächsten Block vorschlagen.

## A) Ein-Befehl-Aufbau (`Aufbauen` — empfohlen für neue Semester)
Sobald der Nutzer PDFs (Kurseinheiten/Skripte, Altklausuren, Einsendearbeiten) in **`01_EINGANG_PDFs/`** abgelegt hat und **`Aufbauen`** schreibt:
1. **Sicheres Inventar (ohne Spoiler!):** Scanne `01_EINGANG_PDFs/` rekursiv (nur Dateinamen und ggf. Seite 1/Deckblatt). Lies dabei **noch keine** Altklausur-Aufgabeninhalte vor oder in den Chat!
2. **Eckdaten in 1 kompakten Rückfrage klären:** Falls aus den Deckblättern oder dem Chat nicht eindeutig bekannt, frage gesammelt nach: Modulnummern, Namen, Klausurterminen, Punkten/Dauer (inkl. eventueller Teilhürden), Bestehensgrenzen (mit Quelle), **Zielprofil je Modul** (1 = Note 1,x · 2 = Note 2,x · 3 = sicher bestehen, `kommandos/zielprofile.md`; schlage eines vor anhand Zeitbudget und Vorwissen, entscheiden tut der Nutzer) und realistischen Lernblöcken pro Woche (Standard: 7 pro Woche, höchstens `max_bloecke_pro_tag` = 3 pro Tag).
3. **Ordnerstruktur & Config anlegen:** Prüfe ob `.venv` existiert (sonst `einrichten.py` ausführen: Windows `py einrichten.py`, macOS/Linux `python3 einrichten.py`), schreibe `semester_config.json` (inkl. passender Phasen im `wochenplan`, `holdout_unlock_date`, `milestones` und je Modul `zielprofil`, `ziel_pct`, `ziel_note`, `ziel_quelle` laut `kommandos/zielprofile.md`) und führe `.venv/bin/python 00_tools/init_semester.py` aus.
4. **PDFs einsortieren:** Verschiebe alle Dateien aus `01_EINGANG_PDFs/` sauber nach `<Modul>/04_quellen/` (Unterordner `skripte/`, `altklausuren/`, `einsendearbeiten/`) und trage jede Datei in `<Modul>/00_start/quellen.md` ein.
5. **Generalproben ZUERST sperren (vor jeder Analyse!):** Wähle je Modul nach `00_semesterstart/START.md` Schritt 4 die neuesten geeigneten Klausuren mit Musterlösung (ab 5 Altklausuren: 2 sperren; bei 3–4: 1 sperren), setze sie in `quellen.md` auf `gesperrt`, trage sie in `semester_config.json` unter `holdout_exams` ein (inkl. `dateien` = alle Dateinamen und `datei` = Haupt-PDF relativ zum Tresor) und verschiebe sie samt Musterlösungen und Kopien **ungeöffnet** nach `~/fernuni_tresor/<Semester>/<Modul>/` (trage `"tresor": "~/fernuni_tresor/<Semester>"` in `semester_config.json` ein; `MANIFEST.tsv` liegt direkt in diesem Ordner, Tab-getrennt mit Kopfzeile `tresor` und `ursprung`, je Datei der volle Pfad). Im Chat nur Dateinamen nennen!
6. **Altklausur- & Einsendearbeiten-Analyse per Python:**
   - Werte alle Altklausuren nach Themen, Häufigkeit, Punkten und Skript-Fundstelle aus (`<Modul>/00_start/altklausur_statistik.md`; Spalten `ID` und `Anteil` in Abschnitt 2 sind Pflicht, `00_tools/prognose.py` liest sie; Summen per Python verifizieren! Gesperrte Klausuren liegen im Tresor und gehen **nicht** in die Statistik ein.).
   - Analysiere Einsendearbeiten in `<Modul>/00_start/einsendearbeiten.md` (`direkt` / `indirekt` / `keiner` Bezug zu Altklausuren; benotete EAs vor Abgabe niemals lösen!).
7. **Lernsystem & Startpaket fertigstellen:**
   - Fülle `<Modul>/01_status/themen_status.md` (alle Themen auf `offen`, `Zuletzt geübt = -`) + `Lernreihenfolge:` (eine Zeile mit IDs, `→`-getrennt). Ordnung: erwartete Punkte je Thema = Häufigkeit × mittlere Punkte (bei Spannen Mittelwert; fehlen Punkte, nur Häufigkeit und „unsicher“ markieren), berechnet mit `.venv/bin/python 00_tools/reihenfolge.py --machbarkeit`; fachliche Voraussetzungen trägst du als `voraussetzungen` in `semester_config.json` ein (je 1 Satz Begründung), dann zieht das Programm sie vor. Bei Klausurteilen auch `parts[].kurz` und `parts[].ids` ausfüllen (`kommandos/dateiformate.md`). Zeig mir die Rangliste vor dem Eintragen. Kein Thema wird gestrichen.
   - Bei `has_glossar: true`: trage die wichtigsten Schlüssel-Definitionen mit exakter Fundstelle (KE, Seite) in `<Modul>/04_quellen/glossar.md` ein.
   - Hake erledigte Schritte in `<Modul>/00_start/checkliste.md` ab, baue das Dashboard (`.venv/bin/python 00_tools/build_dashboard.py`), committe in Git und schlage direkt den ersten Lernblock (`Neues Thema`) vor!

## B) Manuelles Einrichten ohne Eingangs-PDFs (`Semester einrichten`)
Wenn noch keine PDFs in `01_EINGANG_PDFs/` liegen und in `semester_config.json` noch `MOD1` / `MOD2` stehen:
1. Frage nach den **Modulnummern, Namen, Klausurterminen, Punkten/Dauer**.
2. Trage die Module in **`semester_config.json`** ein und führe `.venv/bin/python 00_tools/init_semester.py` aus.
3. Führe danach mit `Semesterstart` (`kommandos/semesterstart.md`) durch `00_semesterstart/START.md`.
