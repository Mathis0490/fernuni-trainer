# Dateiformate & Marker-Syntax

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.

6. **Feste Marker-Syntax** (Vorlage: `00_tools/beispiel/aufgaben.md` und `00_tools/beispiel/nacharbeit_blatt.md`):
   - `[[LINIEN n]]`, `[[CODE n]]`, `[[KARO h]]`, `[[TABELLE Sp1,Sp2,... | n]]`, `[[WF]] ... [[/WF]]`, `[[ABLAUF n]]`, `[[FEISTEL r]]`, `[[EPK]] ... [[/EPK]]`, `[[BILD datei.svg 120]]`, `[[SEITENUMBRUCH]]`
   - Zusätzlich in `typ: nacharbeit` / `typ: loesung`: `[[BEISPIEL Titel]] ... [[/BEISPIEL]]`, `[[FEYNMAN Titel]] ... [[/FEYNMAN]]`, `[[SICHERHEIT]]`, `[[STOPP Text]]`, `[[CHECKBOXEN]] ... [[/CHECKBOXEN]]`.
   - **Keine `___`-Unterstriche in Fließtext-Lücken!** Python-Markdown interpretiert `__` als Fett/Kursiv und verschluckt Lücken — nutze stattdessen `[[TABELLE ...]]`, `[[CODE ...]]` oder `…………`.
