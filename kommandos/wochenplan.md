# Wochenplan, Phasen & Machbarkeit

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `kommandos/zielprofile.md` (Abdeckung, Tiefe und Zeitverteilung je Modul)

Standard-Takt für 45-Minuten-Übungsklausuren: **37–38 Punkte** (echtes Klausurtempo von `1,2 Min./Punkt`).

Wir arbeiten nach dem Prinzip **„Erst erklären → dann üben → dann prüfen“** mit einem festen Wochenplan (45–60 Min. pro Block). Er steht in `semester_config.json` unter `wochenplan`. Standard bei 7 Blöcken pro Woche:

| Phase | Neue Themen | Wiederholung | Klausuren | Nacharbeiten |
| :--- | :---: | :---: | :---: | :---: |
| bis ca. 5 Wochen vor der ersten Klausur | 4 | 1 | 1 | 1 |
| bis ca. 3 Wochen vor der ersten Klausur | 2 | 1 | 2 | 2 |
| danach | Generalproben aus der Reserve, übrige Blöcke schließen Lücken | | | |

- **Vorrang:** Solange ein Modul unter der Bestehensgrenze prognostiziert wird (`prognose.py`) und ein anderes darüber, gehen **etwa 2 von 3 Lernblöcken** (neue Themen) an das schwächere und mindestens 1 von 3 an das andere. Liegen alle darunter oder ein Klausurteil unter seiner Hürde (`hurdle_pct`), wird gleichmäßig verteilt. Fällige W1/W2/W3 und der Klausur-Takt gelten für alle Module.
- **Machbarkeit:** `.venv/bin/python 00_tools/reihenfolge.py --machbarkeit` vergleicht verfügbare und nötige Blöcke je Modul. Reicht es nicht, sag es mir offen und schlag weniger Tiefe oder ein anderes Zielprofil vor (`kommandos/zielprofile.md`).
- **Lernreihenfolge (fest):** steht nur in der Zeile `Lernreihenfolge:` in `<Modulordner>/01_status/themen_status.md`. Berechnet mit `00_tools/reihenfolge.py` (erwartete Punkte = Häufigkeit × mittlere Punkte, fachliche Voraussetzungen vorgezogen); geändert wird sie nur nach meinem OK.
- **Standort-Test (einmalig, ca. 5 Wochen vor der ersten Klausur):** je Modul 1 nicht gesperrte Altklausur über **alle** Themen, ersetzt die Klausuren dieser Woche (`kommandos/neue_klausur.md`).
- **Höchstens `max_bloecke_pro_tag` Blöcke pro Tag** (`semester_config.json`, Standard 3; Richtwert 2). Bei Schichtdienst: nach einer Nachtschicht keine Klausur, höchstens Wiederholung oder Karteikarten.
- **Probeklausuren in voller Länge (ab 4 Wochen vor jeder Klausur):** Je Modul 1× pro Woche in echter Länge und Punktzahl (inkl. Teilhürden), im Stil der nicht gesperrten Altklausuren, nur Themen mit `Frei = ja`, nie nach einer Nachtschicht. Die Generalproben zählen als Probeklausur ihrer Woche.
- **Letzte Woche vor jeder Klausur:** keine neuen Themen, nur Wiederholungen, Fehlerlog und RemNote.
- **Fällt ein Block aus**, wird er nicht nachgeholt. Zuerst entfällt die Klausur, nicht die Wiederholung.
- **Andere Blockzahl:** Plan im gleichen Verhältnis anpassen und mit mir abstimmen. Die Wiederholung bleibt immer drin.
- **Bilanz am Ende der zweiten Phase:** Liegt ein Modul dann noch klar unter der Bestehensgrenze, sag es mir offen und schlag neue Prioritäten vor. Abmeldefrist vorher klären.

Bearbeitete Blätter lege ich als `abgabe.pdf` oder `abgabe_1.jpg, ...` in den jeweiligen Ordner (bzw. in Google Drive, falls `PERSOENLICH.md` / `drive_config.json` aktiv ist).
