# Kommando `Nacharbeit starten [<Modul>]` (V2 · 60 Min. · 1 kombiniertes PDF + RemNote)

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `kommandos/fachregeln_<Modulnummer>.md` (falls vorhanden), `kommandos/dateiformate.md`, `kommandos/zielprofile.md`

1. **1-Thema-Regel:** Wähle aus `korrektur.md` und `fehlerlog.md` **genau 1 Fokus-Thema**, die wichtigste offene Baustelle nach Klausurgewicht. Es wird vollständig bis Stufe 3 geübt. Ungeübte Themen gehören nicht in die Nacharbeit, sondern in `kommandos/neues_thema.md` (`Neues Thema`).
2. Lege `<Modulordner>/03_nacharbeit/YYYY-MM-DD_KXX_nacharbeit/` an mit:
   - `nacharbeit_blatt.md` (`typ: nacharbeit`, `dauer: 60`, `machen_am: YYYY-MM-DD`):
     - Hinweis auf **5-Min.-RemNote-Warmup vor dem Blatt**
     - **Block A (3-Stufen-Leiter):** Bei `0/3`: kompaktes `[[BEISPIEL]]` → Stufe 1 (geführt mit Gerüst/Lücken) → Stufe 2 (blinde Zwillingsaufgabe + `[[SICHERHEIT]]` + rotes `[[STOPP ...]]`) → Stufe 3 (kurze Bestätigungs-Aufgabe aus dem Kopf). Bei `1/3` oder `2/3`: direkt ab Stufe 2.
     - **Pflicht-Feynman-Block (`[[FEYNMAN ...]]`):** 1–2 Warum-/Abgrenzungsfragen (3–5 Min. in eigenen Worten).
     - **Block C (`[[CHECKBOXEN]]`):** Abschluss-Checkliste. Bei Flüchtigkeit ≥ 2 P. in 2 Klausuren in Folge zusätzlich fester Kontrollschritt: jede Teilaufgabe abgehakt, Aufgabenstellung erneut gelesen, jede Rechnung per Gegenrechnung geprüft (bis 2 Klausuren in Folge < 2 P.).
   - `nacharbeit_loesung.md` (`typ: loesung`, vorab per Python/`sql_check.py` verifiziert, mit Abhak-`[[CHECKBOXEN]]` und kurzer Fehler-Erklärung; erhöht `fehlerlog.md` noch nicht).
   - `remnote_karten.md` als **Entwurf** (Kopfzeile: „Entwurf – Antworten in eigenen Worten in RemNote formulieren“) + Anhängen an `<Modulordner>/03_nacharbeit/remnote_export.md`. Nur Begriffe, die in Altklausuren abgefragt wurden, plus Fallenkarten aus meinen Fehlern. In RemNote kommen **nur die Fragen ohne Antwort**; die Soll-Kernpunkte mit Fundstelle stehen in `remnote_karten.md` **und** am Ende von `nacharbeit_loesung.md` (Abschnitt `## Soll-Kernpunkte der Karten`, landet im Lösungs-Anhang des PDFs). **Sofort-Check:** Direkt nach dem Formulieren meiner Antwort vergleiche ich sie selbst damit, damit sich keine falsche Antwort festsetzt; zusätzlich prüfst du sie im wöchentlichen Check im `Sonntags-Loop`.
3. Baue das **kombinierte PDF** (bettet `nacharbeit_loesung.md` automatisch als Anhang ein):
   `.venv/bin/python 00_tools/build_tablet_pdf.py <Nacharbeitsordner>/nacharbeit_blatt.md`
4. Aktualisiere das Dashboard und die eingeschalteten Werkzeuge (`GEMINI.md`, Abschnitt „Werkzeuge“) und committe in Git.
5. **Nach meiner Rückmeldung:** `[x]` in `klausur_log.md` setzen und das Ergebnis von Stufe 3 in `lernblock_log.md` eintragen. Das schaltet das Thema noch nicht frei, sondern macht es fällig für die nächste `Wiederholung`.
