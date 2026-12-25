# Semesterstart: Schritt für Schritt

Diese Anleitung führt dich vom leeren Ordner bis zur ersten Übung. Deine Häkchen setzt du je Modul in `<Modul>/00_start/checkliste.md`.

**Wenn du nicht weißt, was dran ist, schreib dem Agenten:** `Semesterstart`
Er liest deine Checklisten und nennt dir genau einen nächsten Schritt.

| Schritt | Worum es geht | Ergebnis |
| :---: | :--- | :--- |
| 0 | Ordner kopieren | neuer Semesterordner |
| 1 | Module und Prüfungsdaten | `semester_config.json` |
| 2 | Fristen und Zulassung | `checkliste.md` |
| 3 | Material sammeln | `quellen.md` |
| 4 | Generalproben wegsperren | `quellen.md`, `semester_config.json` |
| 5 | Statistik Altklausuren | `altklausur_statistik.md` |
| 6 | Statistik Einsendearbeiten | `einsendearbeiten.md` |
| 7 | Themenliste und Reihenfolge | `01_status/themen_status.md` |
| 8 | Regeln und Wochenplan | `semester_config.json`, `GEMINI.md`, `kommandos/` |
| 9 | Lesen und üben | `gelesen.md` |

Schritt 4 kommt absichtlich **vor** der Statistik. Sonst kennst du deine Generalproben schon, bevor du sie schreibst.

---

## Schritt 0: Ordner kopieren
**Was du tust:** Arbeite nie in der Vorlage selbst. Entpacke das ZIP für jedes Semester neu und gib dem Ordner den Namen des Semesters, z. B. `fernuni_trainer_SS27`. Richte ihn dann einmalig ein, wie in `START_HIER.md` (Schritt 1 und 2) beschrieben. Dabei wirst du gefragt, ob es einen alten Trainer gibt und welche Werkzeuge du möchtest.

- **Neues Semester:** alten Ordner auswählen und „nur Einstellungen“ nehmen.
- **Mitten im Semester auf diese Fassung wechseln:** alten Ordner auswählen und „nahtlos weitermachen“. Dann sind die Schritte 1 bis 8 schon erledigt.

**Fertig, wenn:** am Ende der Einrichtung „FERTIG!“ steht.

## Schritt 1: Module und Prüfungsdaten
**Was du tust:** Suche für jedes Modul Nummer, Name, Klausurtermin, Punkte, Minuten und die Bestehensgrenze heraus. Prüfe auch, ob einzelne Teile eine eigene Mindestpunktzahl haben.

**Satz für den Agenten:**
> Semester einrichten: Modul `<NUMMER>` `<NAME>`, Klausur am `<DATUM>`, `<PUNKTE>` Punkte, `<MINUTEN>` Minuten. Bestehensgrenze laut `<QUELLE>`: `<...>`.

**Fertig, wenn:** Wochenplan und Freigabedatum der Generalproben zu deinen Klausurterminen passen, es für jedes Modul einen Ordner mit `00_start/` gibt und die Bestehensgrenze eine offizielle Quelle hat.

## Schritt 2: Fristen und Zulassung
**Was du tust:** Trage Prüfungsanmeldung und Abgabetermine ein. Kläre, ob du Einsendearbeiten bestehen musst, um zur Klausur zugelassen zu werden.

**Satz für den Agenten:**
> Trage diese Fristen für `<MODUL>` in `00_start/checkliste.md` ein: `<...>`.

**Fertig, wenn:** jede Frist ein Datum hat und in deinem Kalender steht.

## Schritt 3: Material sammeln
**Was du tust:** Lege alles in `<Modul>/04_quellen/`: Kurseinheiten, Folien, Altklausuren, Musterlösungen, Einsendearbeiten, Übungsaufgaben. **Altklausuren nur ablegen, noch nicht durchlesen.**

**Satz für den Agenten:**
> Quellen erfassen `<MODUL>`

**Fertig, wenn:** jede Datei in `quellen.md` steht und klar ist, zu welcher Klausur eine Lösung fehlt.

## Schritt 4: Generalproben wegsperren
**Was du tust:** Nichts öffnen. Der Agent wählt die Klausuren aus und sperrt sie.

- ab 5 Altklausuren: 2 sperren
- bei 3 oder 4: 1 sperren
- bei weniger: keine sperren, sondern später eine Generalprobe neu bauen lassen

Gesperrt werden möglichst neue Klausuren mit Musterlösung, die keine Variante einer anderen Klausur sind.

Der Agent verschiebt die gesperrten Klausuren samt Musterlösungen und Kopien **ungeöffnet** nach `~/fernuni_tresor/<Semester>/<Modul>/` und schreibt die Ursprungspfade in `MANIFEST.tsv` (Format und `tresor`-Eintrag: `kommandos/aufbauen.md`, Schritt 5). Sie gehen **nicht** in die Altklausur-Statistik ein. Erst ab `holdout_unlock_date` (letzte 10–14 Tage vor der Klausur) holt er sie zurück.

**Satz für den Agenten:**
> Generalproben sperren `<MODUL>`. Nenne mir nur die Dateinamen, keine Inhalte.

**Fertig, wenn:** sie in `quellen.md` auf „gesperrt“ und in `semester_config.json` unter `holdout_exams` stehen und im Tresor liegen (nicht mehr im Projektordner).

## Schritt 5: Statistik Altklausuren
**Was du tust:** Lass zählen, welches Thema wie oft und mit wie vielen Punkten vorkam.

**Satz für den Agenten:**
> Statistik Altklausuren `<MODUL>`

**Fertig, wenn:** die Punkte jeder Klausur genau aufgehen und jedes Thema eine Fundstelle im Skript hat. Gesperrte Klausuren zählen nicht mit.

## Schritt 6: Statistik Einsendearbeiten
**Was du tust:** Lass prüfen, welche Einsendeaufgaben zu Klausurthemen passen. Löse benotete Einsendearbeiten zuerst selbst. Der Agent erklärt sie erst nach deiner Abgabe.

**Satz für den Agenten:**
> Statistik Einsendearbeiten `<MODUL>`

**Fertig, wenn:** jede Aufgabe den Bezug „direkt“, „indirekt“ oder „keiner“ hat.

## Schritt 7: Themenliste und Reihenfolge
**Was du tust:** Prüfe die Reihenfolge kurz. Wichtige Themen mit vielen Punkten kommen zuerst, außer ein anderes Thema ist dafür Voraussetzung.

**Satz für den Agenten:**
> Themenliste bauen `<MODUL>`

**Fertig, wenn:** `themen_status.md` alle Themen mit Gewicht enthält, auch solche, die noch nie drankamen.

## Schritt 8: Regeln und Wochenplan
**Was du tust:** Lege fest, wie viele Lernblöcke du pro Woche wirklich schaffst. Die Vorlage geht von 7 aus. Hast du im letzten Semester Regeln verbessert, übernimm sie, aber keine alten Modulnummern, Themenkürzel oder Termine. Nach einer Übernahme liegen deine alten Regeln in `_archiv/uebernahme_<Datum>/alte_regeln/`.

**Satz für den Agenten:**
> Ich habe `<ZAHL>` Lernblöcke pro Woche. Vergleiche `GEMINI.md` und `kommandos/` mit dem Regelwerk in `<ORDNER LETZTES SEMESTER>`, zeig mir die Unterschiede und schlag mir einen Wochenplan vor. Ändere noch nichts.

**Fertig, wenn:** der Wochenplan in `semester_config.json` und die Regeln für deine Fächer in `GEMINI.md` bzw. `kommandos/` stehen.

## Schritt 9: Lesen und üben
**Was du tust:** Lies ein Kapitel und melde es. Du bekommst drei kurze Fragen, die du ohne Skript beantwortest.

**Satz für den Agenten:**
> Gelesen `<MODUL>` `<KAPITEL ODER SEITEN>`

Danach übst du das Thema in dieser Reihenfolge:
1. `Neues Thema`: Blatt mit Erklärung und Übungen bis Stufe 3
2. `Wiederholung`: 2–3 Tage später kurzer Test ohne Unterlagen
3. `Neue Klausur`: erst ab 60 % in der Wiederholung kommt das Thema hinein

**Wichtig:** Gelesen heißt noch nicht gekonnt. Lies nicht erst alles fertig, sondern übe ein Thema, sobald es gelesen ist.

**Fertig, wenn:** das erste wichtige Thema gelesen ist und du den ersten Lernblock dazu gemacht hast. Ab dann gilt der normale Ablauf aus `GEMINI.md` und `kommandos/`.
