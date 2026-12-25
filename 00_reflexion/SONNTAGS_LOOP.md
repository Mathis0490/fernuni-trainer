# Sonntags-Loop — Wochenbilanz in 10 Minuten

**Kommando im Chat:** `Sonntags-Loop` *(oder `Sonntags-Review`)* · **Dauer:** ca. **10 Min.** jeden Sonntag · **Ziel:** Mit echten Zahlen prüfen, ob der Plan zum Zielprofil je Modul reicht (`kommandos/zielprofile.md`), und die nächste Woche nach Schichten planen. Keine Ampeln, keine Wochen-Experimente.

---

## Ablauf (für den Agenten)

### 1 · Bilanz + Prognose
1. `.venv/bin/python 00_tools/stats.py` und `.venv/bin/python 00_tools/prognose.py --profil` ausführen.
2. Kurze Tabelle: erledigte Blöcke der letzten 7 Tage (Neue Themen · Wiederholungen · Klausuren · Nacharbeiten) vs. Plan, neu `Frei = ja`, neu `sitzt`, überfällige W1/W2/W3.
3. **Prognose je Modul** (Σ Klausurgewicht des Themas × Mittel der letzten 2 Ergebnisse): Punkte und Prozent, Abstand zu `ziel_pct` (`semester_config.json`), bei Modulen mit Teilhürden je Teil getrennt, die 3 Themen mit dem größten möglichen Punktgewinn. Veränderung zur Vorwoche aus `00_reflexion/verlauf.md`.

### 2 · Punktverlust nach Ursache
Summiere die Tabellen `## Punktverlust nach Ursache` aus allen `korrektur.md` und `auswertung.md` der letzten 7 Tage:
`Konzeptlücke` · `Fachsprache fehlt` · `Prozedur/Arbeitsgedächtnis` · `Flüchtigkeit`. Flüchtigkeit je Klausur gegen das Ziel **< 2 P.** (`fehlerlog.md`, Tabelle `Flüchtigkeit je Klausur`).

**Regeländerung nur bei Wiederholung:** Eine Lernregel (in `GEMINI.md`, `kommandos/` / `semester_config.json`) wird nur geändert, wenn **dasselbe Fehlermuster 2 Wochen in Folge** auftritt (z. B. dieselbe Ursache ist 2 Wochen hintereinander die größte). Dann die exakte Änderung vorschlagen und erst nach meinem OK umsetzen.

### 3 · 3-Fragen-Check-in
Höchstens 3 kurze Fragen (1–2 Sätze Antwort reichen):
1. **Energie & Termine:** Wie war die Woche, welche Termine (bei Schichtdienst: Schichten) blocken nächste Woche?
2. **Klick vs. Frust:** Was hat gut funktioniert, wo hat es gehakt?
3. **RemNote-Abfragezeit:** Wie viele Minuten pro Tag hast du im Schnitt abgefragt (RemNote-Statistik)?

*(Sagt der Nutzer „mach den Plan gleich fertig“, darf der Wochenplan vorläufig aus Kalender und Logs vorgeschlagen werden.)*

### 4 · RemNote-Wochencheck
- **Richtigkeit** (ergänzt meinen Sofort-Check direkt nach dem Formulieren): Per RemNote-MCP (`read_docs`) die Karten der Woche im Lernhilfe-Ordner je Modul lesen und meine selbst formulierten Antworten mit den Soll-Kernpunkten in `remnote_karten.md` und dem Skript vergleichen. Falsche oder unvollständige Antworten mit Fundstelle melden; meine Formulierung nicht ohne Rückfrage überschreiben.
- **Lernfleiß:** Karten mit eigener Antwort vs. noch leere Fragen zählen, in der Woche bearbeitete Lernhilfe-Dokumente (`find_edited_docs`).
- **Abfragezeit:** Liegt sie **über 15 Min./Tag**, werden **keine neuen Karten** angelegt, bis sie wieder darunter liegt (gilt für `kommandos/nacharbeit_starten.md`, Kartenauswahl). Im Review vermerken.

### 5 · Wochenplan nach Terminen (Mo–So)
1. Termine und ggf. Schichten lesen (falls Kalender angebunden, z. B. `gcalendar` laut `PERSOENLICH.md`; sonst kurz nachfragen).
2. Höchstens `max_bloecke_pro_tag` Blöcke pro Tag (`semester_config.json`), Richtwert 2. **Bei Schichtdienst: nach einer Nachtschicht keine Klausur.**
3. Priorität:
   - **Prio 1:** fällige Wiederholungen W1/W2/W3 (gebündelt in einem Blatt, `00_wiederholung/`).
   - **Prio 2:** Neue Themen strikt nach der Zeile `Lernreihenfolge:` in `themen_status.md` (ab der letzten Woche vor einer Klausur keine neuen Themen).
   - **Prio 3:** Klausuren/Probeklausuren + Nacharbeit laut Phase in `kommandos/wochenplan.md`.
   - Sonntag: `Sonntags-Loop` (10 Min.).

### 6 · Fristen
Aus `semester_config.json` (`anmeldeschluss`, `abmeldefrist`, `exam_date`, Meilensteine): alles nennen, was in den nächsten 21 Tagen fällig ist; offene Fristen (`null`) als „offen – prüfen“ nennen.

**Prüfpunkt (ca. 4 Wochen vor der ersten Klausur, Meilenstein `Prüfpunkt Prognose` in `semester_config.json`):** Liegt die Prognose eines Moduls dann klar unter `ziel_pct` (mehr als 10 Prozentpunkte darunter), sag das offen und biete **eine Profilstufe tiefer** an (bis Profil 3 = sicher bestehen; unter Profil 3: Abmeldefrist nennen). Liegt sie 2 Wochen hintereinander über dem `ziel_pct` des nächsthöheren Profils, biete eine Stufe höher an. Entscheidung trifft der Nutzer (`kommandos/zielprofile.md`).

---

### Abschluss: Speichern & Sync
1. Review unter **`00_reflexion/reviews/YYYY-MM-DD_KWXX_sonntags_review.md`** speichern.
2. Genau **1 Zeile** in **`00_reflexion/verlauf.md`** anhängen.
3. Dashboard bauen, eingeschaltete Werkzeuge aktualisieren (`kommandos/werkzeuge.md`, Abschnitt D; bei `server: true` auch das Alter der letzten Sicherung nennen), in Git committen.
