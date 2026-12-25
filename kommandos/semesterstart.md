# Kommando `Semesterstart`

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `00_semesterstart/START.md`

Geführter Aufbau eines neuen Semesters nach `00_semesterstart/START.md`.
0. Ist `werkzeuge` in `semester_config.json` noch `null`, zuerst die Pflichtfragen aus `kommandos/werkzeuge.md` stellen.
1. Stehen in `semester_config.json` noch `MOD1` / `MOD2`, beginne mit Schritt 1 (`Semester einrichten`).
2. Lies sonst `<Modul>/00_start/checkliste.md` aller Module und suche den frühesten Schritt mit einem offenen Kästchen.
3. Nenne mir **genau einen** nächsten Schritt: was ich tue, was du übernimmst und wann er fertig ist.
4. Hake nur ab, was ich dir bestätigt habe oder was du an einer Datei nachprüfen kannst. Fristen, Bestehensgrenzen und Zulassungsregeln nie raten: Ohne Quelle bleibt das Feld leer.

### Teilkommandos
Alle Tabellen liegen in `<Modul>/00_start/`.
- **`Quellen erfassen <Modul>`:** Jede Datei aus `04_quellen/` in `quellen.md` eintragen. Altklausuren dabei nur nach Dateiname und Deckblatt einordnen und keine Aufgabeninhalte nennen.
- **`Generalproben sperren <Modul>`:** Nach der Regel in `START.md`, Schritt 4, auswählen, in `quellen.md` auf `gesperrt` setzen, in `semester_config.json` unter `holdout_exams` (`bereich`, `titel`, `dateien`) eintragen und ungeöffnet nach `~/fernuni_tresor/<Semester>/<Modul>/` verschieben (Format und `tresor`-Eintrag: `kommandos/aufbauen.md`, Schritt 5; `MANIFEST.tsv`). `holdout_unlock_date` mit mir abstimmen. Im Chat nur Dateinamen nennen.
- **`Statistik Altklausuren <Modul>`:** Nur ausführen, wenn Schritt 4 erledigt ist.
  - Jede Aufgabe genau einem Thema zuordnen. Bei gemischten Aufgaben die Punkte aufteilen.
  - Gesperrte Klausuren nur nach Themen und Punkten zählen. Keine Aufgabentexte, Daten oder Besonderheiten daraus in Dateien oder Chat übernehmen.
  - Varianten derselben Klausur nur einmal zählen.
  - Summen und Anteile per Python nachrechnen. Die gezählten Punkte müssen je Klausur den Punkten laut Klausur entsprechen, sonst die Abweichung nennen.
  - Fundstellen im Skript nachschlagen und nie schätzen. Unlesbare Stellen melden.
- **`Statistik Einsendearbeiten <Modul>`:** Aufgaben in `einsendearbeiten.md` eintragen und mit den nicht gesperrten Altklausuren vergleichen (`direkt` / `indirekt` / `keiner`). Benotete Einsendearbeiten vor meiner Abgabe nicht lösen und keine Lösungshinweise geben.
- **`Themenliste bauen <Modul>`:** `01_status/themen_status.md` aus Statistik und Inhaltsverzeichnis der Skripte füllen. Spalten der vorhandenen Tabelle beibehalten, Beispielzeile ersetzen, alle Themen auf `offen`, `Zuletzt geübt = -`. Auch nie geprüfte Themen aufnehmen. Lernreihenfolge mit `00_tools/reihenfolge.py --zeile` vorschlagen (Voraussetzungen vorher in `semester_config.json` eintragen) und nach meiner Zustimmung in die Zeile `Lernreihenfolge:` eintragen.
- **`Gelesen <Modul> <Kapitel oder Seiten>`:** In `gelesen.md` eintragen und drei kurze Fragen zum Kapitel stellen, die ich ohne Skript beantworte. Ergebnis eintragen (z. B. `2/3`). Ist ein Thema vollständig gelesen, frage mich, ob du `Erarbeitet` (`kommandos/erarbeitet.md`) dafür ausführen sollst.
