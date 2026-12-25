# Kommando `Wiederholung` (Successive Relearning W1/W2/W3, alle Module in 1 Blatt, 1 Block)

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `kommandos/fachregeln_<Modulnummer>.md` (falls vorhanden), `kommandos/dateiformate.md`, `kommandos/zielprofile.md`

**Zweck:** Prüfen, ob ein Teilthema nach 2–3 Tagen noch abrufbar ist. Erst danach darf es in eine Klausur.
1. **Auswahl (Abstände):** **W1** 2–3 Tage nach dem Lernblock (Stufe 3 ≥ 60 %), **W2** 5–7 Tage nach W1, **W3** 10–14 Tage nach W2, danach alle 10–14 Tage. **Jede Stufe entfällt**, wenn ihr frühester Termin am oder nach dem Klausurtag des Moduls liegt (`stats.py` berücksichtigt das). Fällige Teilthemen zeigt das Dashboard (`stats.py`, Feld `faellig`). Fällige Teilthemen **aller Module in einem Blatt** bündeln, höchstens **38 Punkte / 45 Minuten**, überfällige zuerst. Ist nichts fällig, sag das und schlage `Neues Thema` vor.
2. **Ordner:** `00_wiederholung/YYYY-MM-DD_WXX_<IDs>/` mit `aufgaben.md` (`typ: klausur`, `klausur: WXX`, `module: <Codes>`, `machen_am:`, `dauer:`, `punkte:`) und `loesung.md` mit Punkteschema je Teilthema. `WXX` zählt fortlaufend über alle Module.
3. **Regeln:** Klausurformat, ohne Beispiel, Gerüst oder Hinweise, mit neuen Daten. Je Teilthema eine eigene Aufgabe, damit es einzeln bewertet werden kann. Lösungen verifizieren, Spoiler-Regel gilt.
4. **PDF:** `.venv/bin/python 00_tools/build_tablet_pdf.py <Ordner>`. Optionaler Drive-Upload laut `PERSOENLICH.md` mit `--tag WXX --kind klausur`.
5. **Auswertung nach meiner Abgabe:** transkribieren und nach Punkteschema bewerten (wie `kommandos/korrigieren.md`, Schritte 1–2), `auswertung.md` statt `korrektur.md` schreiben und `lernblock_log.md` aktualisieren.
   - Ergebnis je Teilthema in die Spalte `W1`/`W2`/`W3` des jeweiligen `lernblock_log.md` (`WXX (YYYY-MM-DD): a / b P. (p %)`).
   - **≥ 60 %:** `Frei = ja` (bei W1) bzw. bleibt frei; nächste Stufe wird fällig.
   - **60–84 %:** bleibt im Relearning-Zyklus, nächste Stufe wird fällig.
   - **< 60 %:** `Frei = nein`, danach kurzer Lernblock ab Stufe 1 und neuer Zyklus ab W1.
   - Ursachen-Regel und Transkriptions-Prüffrage wie in `kommandos/korrigieren.md`.
   - **2× hintereinander ≥ 85 %** (W2/W3 oder Klausur): Thema in `themen_status.md` auf `sitzt`.
   - **Kein** Eintrag in `klausur_log.md`, **kein** `+1` im `fehlerlog.md`, **keine** automatische Nacharbeit: Eine Wiederholung zählt nicht als Klausur und nicht für das Wochenlimit. In Git committen.
