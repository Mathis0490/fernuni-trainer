# Kommando `Neues Thema [<Modul>] [Themen-ID oder Teilthema]` (Lernblock, 45–60 Min.)

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `kommandos/fachregeln_<Modulnummer>.md` (falls vorhanden), `kommandos/dateiformate.md`, `kommandos/wochenplan.md`, `kommandos/zielprofile.md`

**Zweck:** Ein Teilthema von Grund auf verstehen, **bevor** es geprüft wird.
1. **Auswahl:** In den letzten 7 Tagen vor der Klausur eines Moduls gibt es dort **keine** neuen Themen. Sonst ohne Angabe **nur** das erste Thema aus der Zeile `Lernreihenfolge:` in `themen_status.md`, das in `lernblock_log.md` noch nicht `Frei = ja` ist, dort nicht auf eine Wiederholung wartet und nicht pausiert ist (`pausiert bis JJJJ-MM-TT` in `Nachweis`, siehe Schritt 6). Fehlt die Zeile, zuerst die Reihenfolge berechnen und mit mir abstimmen (siehe `Aufbauen`). Verteilung auf die Module: `kommandos/wochenplan.md`, „Vorrang“. Ist ein Thema zu groß für 60 Minuten, nimm genau **eine Teilfertigkeit**.
2. **Ordner:** `<Modulordner>/05_lernbloecke/YYYY-MM-DD_LXX_<ID>_<Kurzthema>/` mit `nacharbeit_blatt.md`, `nacharbeit_loesung.md` und `remnote_karten.md` (Begriffskarten, Schritt 5). `LXX` zählt pro Modul fortlaufend. **Nicht** unter `03_nacharbeit/` ablegen, sonst zählt `stats.py` den Block als offene Nacharbeit. Kopf: `typ: nacharbeit`, `klausur: LXX`, `thema: <ID>`, `dauer: 60`, `machen_am: YYYY-MM-DD`.
3. **Aufbau des Blatts (genau 1 Teilthema, höchstens ca. 25 Punkte):**
   - `[[BEISPIEL]]`: Erklärung ohne Vorwissen mit Alltagsbezug, danach ein vollständig gelöstes Beispiel und eine 3–5-Schritte-Checkliste. Bei `has_glossar: true` Definitionen nur aus den Quellen.
   - **Stufe 0:** leichter Schnellcheck, der ohne Formalismus lösbar ist.
   - **Stufe 1:** Lückenaufgabe mit Gerüst.
   - **Stufe 2:** blinde Aufgabe im Klausurformat + `[[SICHERHEIT]]` + `[[STOPP ...]]`.
   - **Stufe 3 (Pflicht):** zweite blinde Aufgabe zum selben Verfahren mit neuen Daten.
   - 1 `[[FEYNMAN]]`-Frage und ein kurzer Abschluss-Check.
   - Alle Lösungen vorab verifizieren.
4. **PDF:** `.venv/bin/python 00_tools/build_tablet_pdf.py <Ordner>/nacharbeit_blatt.md` (bettet die Lösung als Anhang ein). Optionaler Drive-Upload laut `PERSOENLICH.md` mit `--tag LXX --kind nacharbeit`.
5. **Begriffskarten vorher:** Beim Bauen des Blocks **höchstens 5** Karten anlegen, nur Pflichtbegriffe dieses Teilthemas, die in Altklausuren abgefragt wurden. Sie haben **Frage und Antwort** (`Frage >> Antwort`) im Wortlaut mit Fundstelle, weil es bei einem neuen Thema noch keine eigene Antwort gibt. **Keine Aufgabenlösungen** in den Karten. Ablage: `remnote_karten.md` im Blockordner **und** angehängt an `<Modulordner>/03_nacharbeit/remnote_export.md` (daraus fragt auch der Telegram-Bot ab). Abruf am Vortag und 5 Minuten direkt vor dem Blatt. Liegt die Abfragezeit über 15 Min./Tag, keine neuen Karten.
6. **Auswertung nach meiner Rückmeldung:** `auswertung.md` im selben Ordner schreiben und das Teilthema in `lernblock_log.md` eintragen.
   - **Stufe 3 ≥ 60 %:** Wiederholung frühestens **2–3 Tage später** einplanen.
   - **Stufe 3 < 60 % oder leer:** nächster Lernblock zum selben Teilthema mit kleineren Schritten, höchstens 2 am Stück (**Blockade-Regel / Chunking:** blockiert das freie Schreiben, nicht dasselbe Format wiederholen, sondern die Fertigkeit in 2–3 kleine Kästchen zerlegen — Stufe 0 nur übersetzen/zuordnen, Stufe 1 fertige Fehler reparieren + Kästchen-Tabelle, erst danach kurz frei schreiben). Keine Wiederholung und keine Klausur dazu.
   - **Blocklimit:** 2 Lernblöcke hintereinander zum selben Teilthema mit Stufe 3 < 60 % → 7 Tage Pause: `pausiert bis JJJJ-MM-TT` (Tag des letzten Blocks + 7) in `Nachweis` eintragen, Karten laufen weiter, inzwischen kommt das nächste Thema der `Lernreihenfolge:` dran. Danach ist es wieder zuerst dran. Die Reihenfolge bleibt, kein Thema wird gestrichen.
   - **Fallenkarten** aus meinen Fehlern anlegen, **egal wie Stufe 3 ausging** (nur Definitionen, Abgrenzungen, Syntax; Frage ohne Antwort, Soll-Kernpunkte im Chat unter „Erst nach deiner eigenen Antwort lesen“ = **Sofort-Check**). Zusammen mit den Begriffskarten höchstens so viele je Block wie im Zielprofil (`kommandos/zielprofile.md`).
   - `fehlerlog.md` und `Zuletzt geübt` bleiben unverändert. In Git committen.
