# Kommando `Neues Thema [<Modul>] [Themen-ID oder Teilthema]` (Lernblock, 45–60 Min.)

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `kommandos/dateiformate.md`, `kommandos/wochenplan.md`, `kommandos/zielprofile.md`

**Zweck:** Ein Teilthema von Grund auf verstehen, **bevor** es geprüft wird.
1. **Auswahl:** Ohne Angabe **nur** das erste Thema aus der Zeile `Lernreihenfolge:` in `themen_status.md`, das in `lernblock_log.md` noch nicht `Frei = ja` ist und dort nicht auf eine Wiederholung wartet. Fehlt die Zeile, zuerst die Reihenfolge berechnen und mit mir abstimmen (siehe `Aufbauen`). Lernblöcke gleichmäßig auf alle Module verteilen. Ist ein Thema zu groß für 60 Minuten, nimm genau **eine Teilfertigkeit**.
2. **Ordner:** `<Modulordner>/05_lernbloecke/YYYY-MM-DD_LXX_<ID>_<Kurzthema>/` mit `nacharbeit_blatt.md` und `nacharbeit_loesung.md`. `LXX` zählt pro Modul fortlaufend. **Nicht** unter `03_nacharbeit/` ablegen, sonst zählt `stats.py` den Block als offene Nacharbeit. Kopf: `typ: nacharbeit`, `klausur: LXX`, `thema: <ID>`, `dauer: 60`, `machen_am: YYYY-MM-DD`.
3. **Aufbau des Blatts (genau 1 Teilthema, höchstens ca. 25 Punkte):**
   - `[[BEISPIEL]]`: Erklärung ohne Vorwissen mit Alltagsbezug, danach ein vollständig gelöstes Beispiel und eine 3–5-Schritte-Checkliste. Bei `has_glossar: true` Definitionen nur aus den Quellen.
   - **Stufe 0:** leichter Schnellcheck, der ohne Formalismus lösbar ist.
   - **Stufe 1:** Lückenaufgabe mit Gerüst.
   - **Stufe 2:** blinde Aufgabe im Klausurformat + `[[SICHERHEIT]]` + `[[STOPP ...]]`.
   - **Stufe 3 (Pflicht):** zweite blinde Aufgabe zum selben Verfahren mit neuen Daten.
   - 1 `[[FEYNMAN]]`-Frage und ein kurzer Abschluss-Check.
   - Alle Lösungen vorab verifizieren.
4. **PDF:** `.venv/bin/python 00_tools/build_tablet_pdf.py <Ordner>/nacharbeit_blatt.md` (bettet die Lösung als Anhang ein). Optionaler Drive-Upload laut `PERSOENLICH.md` mit `--tag LXX --kind nacharbeit`.
5. **Auswertung nach meiner Rückmeldung:** `auswertung.md` im selben Ordner schreiben und das Teilthema in `lernblock_log.md` eintragen.
   - **Stufe 3 ≥ 60 %:** Wiederholung frühestens **2–3 Tage später** einplanen. Jetzt neue Kartenfragen höchstens laut Zielprofil anlegen (`kommandos/zielprofile.md`; Profil 1: 5–8, Profil 2 und 3: 5) und die Soll-Kernpunkte im Chat unter „Erst nach deiner eigenen Antwort lesen“ nennen (**Sofort-Check**) (`remnote_karten.md` als Entwurf, nur Altklausur-Begriffe und Fallenkarten, keine Duplikate; in RemNote ohne Antwort).
   - **Stufe 3 < 60 % oder leer:** nächster Lernblock zum selben Teilthema mit kleineren Schritten (**Blockade-Regel / Chunking:** blockiert das freie Schreiben, nicht dasselbe Format wiederholen, sondern die Fertigkeit in 2–3 kleine Kästchen zerlegen — Stufe 0 nur übersetzen/zuordnen, Stufe 1 fertige Fehler reparieren + Kästchen-Tabelle, erst danach kurz frei schreiben). Keine Wiederholung und keine Klausur dazu.
   - `fehlerlog.md` und `Zuletzt geübt` bleiben unverändert. In Git committen.
