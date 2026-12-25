# Kommando `Neue Klausur [<Modul>] [Thema oder Mix]`

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `kommandos/fachregeln_<Modulnummer>.md` (falls vorhanden), `kommandos/dateiformate.md`, `kommandos/wochenplan.md`, `kommandos/zielprofile.md`

1. Lies `fehlerlog.md` und `themen_status.md` im Modulordner.
2. **Freischalt-Regel:** In eine Klausur kommen nur **freigegebene** Teilthemen. Maßgeblich ist `<Modulordner>/01_status/lernblock_log.md`, Spalte `Frei = ja`. Frei wird ein Teilthema auf genau zwei Wegen:
   - **Wiederholung bestanden:** mindestens **60 %** der Punkte zu diesem Teilthema in `kommandos/wiederholung.md` (`Wiederholung`), oder
   - **Klausurnachweis:** mindestens **60 %** der Punkte zu diesem Teilthema in der jüngsten Klausur, in der es vorkam.
   - Fällt ein freies Teilthema in einer Klausur unter **60 %**, setze `Frei` wieder auf `nein`. Es braucht dann einen Lernblock bzw. eine Nacharbeit bis Stufe 3 und eine bestandene Wiederholung.
   - Gelesen, `Erarbeitet`, Status `im Aufbau` oder eine erledigte Nacharbeit schalten **nichts** frei. Ausnahme nur, wenn ich ein Thema ausdrücklich anfordere.
   - **Zu wenig freie Themen:** Fülle nie stillschweigend mit nicht freigegebenen Themen auf. Baue eine kürzere Klausur (mindestens **20 Punkte**, gleiches Tempo, `dauer:` und `punkte:` anpassen). Reicht es auch dafür nicht, entfällt die Klausur: Schlage mir den nächsten Lernblock (`Neues Thema`) vor.
   - **Wochenlimit:** Meldet `stats.py` „Wochenlimit erreicht“, baue für diese Woche keine Klausur mehr, außer ich fordere sie ausdrücklich an. Es zählt die Woche, in der ich schreibe (`machen_am`).
   - **Holdout-Sperre:** Die in `semester_config.json` hinterlegten `holdout_exams` liegen bis `holdout_unlock_date` im Tresor `~/fernuni_tresor/<Semester>/<Modul>/` und sind tabu (keine Analyse, keine Statistik, keine Aufgabenvorlage). Ab `holdout_unlock_date` holst du sie laut `MANIFEST.tsv` zurück. Für die Generalproben selbst gilt die Freischalt-Regel nicht: Sie laufen vollständig und in echter Länge.
3. Stelle eine **45-Minuten-Klausur mit 37–38 Punkten** zusammen (kürzer nur nach der Freischalt-Regel; alle Anteile gelten nur für **freigegebene** Teilthemen). Weicht das echte Klausurtempo in `semester_config.json` von 1,2 Min. pro Punkt ab, passe die Punktzahl an:
   - 60–70 % aus Schwerpunkt + **2–3 der am längsten offenen Fehlerlog-Einträge (`Stand < 3/3`)**.
   - 30–40 % Wiederholung bereits geübter Themen (Interleaving).
   - Solange der Modulschnitt `< 40 %` liegt: Fokus auf **2–3 Schwerpunkte + 1 kurzes Wiederholungsthema** statt zu vieler Baustellen gleichzeitig.
4. Lege `<Modulordner>/02_klausuren/YYYY-MM-DD_KXX_<Kurzthema>/` an, verifiziere alle Lösungen per Python/`sql_check.py`, schreibe `aufgaben.md` (mit `machen_am: YYYY-MM-DD`) und `loesung.md`.
5. Baue das PDF: `.venv/bin/python 00_tools/build_tablet_pdf.py <Klausurordner>`.
6. Aktualisiere das Dashboard (`.venv/bin/python 00_tools/build_dashboard.py`) und die eingeschalteten Werkzeuge (`GEMINI.md`, Abschnitt „Werkzeuge“) und committe in Git.
7. Nenne nur Ordner, Punktzahl, Durchführungsdatum und Themenmix (**keine Lösungsinhalte im Chat**).

## Standort-Test (einmalig, ca. 5 Wochen vor der ersten Klausur)

**Zweck:** ehrlicher Stand vor dem Prüfpunkt. Je Modul 1 **nicht gesperrte** Altklausur, inhaltlich unverändert, über **alle** Themen. Das ist die einzige planmäßige Ausnahme von der Freischalt-Regel. Sie ersetzt die normalen Klausuren dieser Woche.
1. Vorlage mit mir abstimmen: am besten eine, die ich noch nicht kenne. Bis zum Test nichts daraus in Blättern verwenden oder im Chat nennen.
2. Bauen wie eine normale Klausur (laufende `KXX`, echte Dauer und Punkte, Titel mit „Standort-Test“). Aufgaben, Punkte und Themenmix nicht anpassen.
3. Auswerten wie immer (`klausur_log.md`, Prognose, Klausurteile getrennt). Themen, die ich noch nie geübt habe, kommen **nicht** ins `fehlerlog.md` und bekommen keine Nacharbeit.
4. Die gesperrten Generalproben bleiben gesperrt.

## Modul-Reihenfolge (ohne Modulangabe)

Gebe ich bei `Neue Klausur` kein Modul an:
1. Führe `.venv/bin/python 00_tools/stats.py` aus.
2. **Strikt 1:1 über alle Module in `semester_config.json` abwechseln** (immer das Modul, dessen letzte erstellte/geschriebene Klausur am längsten zurückliegt). Bei Modulen mit mehreren Teilen kommen alle Teile gleichmäßig dran.
3. Nenne das gewählte Modul in einem Satz, bevor du baust.
