# Dateiformate

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.

## Blätter: `aufgaben.md`, `nacharbeit_blatt.md`, `nacharbeit_loesung.md`
Vorlagen: `00_tools/beispiel/aufgaben.md` und `00_tools/beispiel/nacharbeit_blatt.md`.
```
---
typ: klausur           # klausur | nacharbeit | loesung (Standard: klausur)
modul: <CODE>          # Wiederholung über mehrere Module: module: <CODE1>, <CODE2>
klausur: K01           # K = Klausur, L = Lernblock, W = Wiederholung
titel: Kurzer Titel
datum: JJJJ-MM-TT
machen_am: JJJJ-MM-TT  # Tag, an dem ich das Blatt bearbeite
dauer: 45              # Klausur 45, Nacharbeit und Lernblock 60
punkte: 38             # bei nacharbeit / loesung freiwillig
fehler: F02, F05       # nur Nacharbeit: Fehler-IDs aus fehlerlog.md
thema: <ID>            # nur Lernblock: Themen-ID aus themen_status.md
---

## Aufgabe 1: Titel (12 P.)
### a) Teilaufgabe (4 P.)
[[CODE 6]]
```
Bei `typ: klausur` muss die Summe der `## Aufgabe … (x P.)` genau `punkte:` ergeben. Dateinamen und Ordner: siehe das jeweilige Kommando.

Antwortfelder stehen allein auf einer Zeile. Keine eigenen Formate erfinden.

| Marker | Zweck |
| :--- | :--- |
| `[[LINIEN n]]` | n Schreiblinien für Text |
| `[[CODE n]]` | n nummerierte Zeilen für SQL, Pseudocode, Befehle |
| `[[KARO h]]` | Karofläche, h mm hoch, für Skizzen und Rechnungen |
| `[[TABELLE Sp1,Sp2,… \| n]]` | leere Tabelle mit n Zeilen |
| `[[WF]]` … `[[/WF]]` | wahr/falsch, je Zeile eine Aussage mit `- ` |
| `[[ABLAUF n]]` | n leere Kästen mit Pfeilen |
| `[[FEISTEL r]]` | Feistel-Schema mit r Runden |
| `[[EPK]]` … `[[/EPK]]` | EPK zeichnen: `E1: Text`, `F1: Text`, `K1: XOR/OR/AND`, `O1: Text`; Kanten `E1 -> F1`, Zuordnung `O1 -- F1` |
| `[[BILD datei.svg 120]]` | Bild neben der .md-Datei, Breite in mm |
| `[[SEITENUMBRUCH]]` | neue Seite |
| `[[SICHERHEIT]]` | Zeile „geraten / unsicher / sicher“ vor der Lösungskontrolle |
| `[[BEISPIEL Titel]]` … `[[/BEISPIEL]]` | nur Nacharbeit/Lernblock: gelöstes Beispiel mit Checkliste |
| `[[FEYNMAN Titel]]` … `[[/FEYNMAN]]` | nur Nacharbeit/Lernblock: 1–2 Warum-Fragen |
| `[[STOPP Text]]` | nur Nacharbeit/Lernblock: roter Kontroll-Stopp nach Stufe 2 |
| `[[CHECKBOXEN]]` … `[[/CHECKBOXEN]]` | Abhakliste (`- Punkt`) |

**Keine `___`-Unterstriche in Lückentexten:** Python-Markdown macht daraus Fett/Kursiv. Nimm `[[TABELLE ...]]`, `[[CODE ...]]` oder `…………`.

## `loesung.md`
Je Aufgabe: Musterlösung → Tabelle `Kriterium | Punkte` (Summe = Aufgabenpunkte) → bei `has_glossar: true` die Pflicht-Fachbegriffe mit Fundstelle.

## Karten: `remnote_karten.md` und `03_nacharbeit/remnote_export.md`
2 Leerzeichen Einrückung je Ebene: `- Modul <CODE> · … (JJJJ-MM-TT)` → `  - <Thema> · <Gewicht> (<Fehler- oder Themen-ID>)` → `    - Frage >> Antwort`. Der Telegram-Bot fragt nur Karten mit Antwort ab.

## `semester_config.json`
| Feld | Bedeutung |
| :--- | :--- |
| `werkzeuge` | `null` = noch nicht gefragt (`kommandos/werkzeuge.md`). Sonst `{"dashboard": "gross" oder "einfach", "telegram_bot": true/false, "server": true/false}` |
| `max_bloecke_pro_tag`, `sitzt_pct` | Tageslimit (Standard 3), Schwelle für `sitzt` (Standard 85) |
| `wochenplan[]` | Phasen: `bis`, `neue_themen`, `wiederholungen`, `klausuren`, `nacharbeiten`; freiwillig `kurz`, `name`, `ziel` (Text im Dashboard) |
| `milestones[]` | `date`, `title`, `desc`, `kind` (`phase`, `deadline`, `exam`). Klausurtage und Lernstopp kommen automatisch dazu |
| `modules[].parts[]` | Klausurteile: `column` (Spalte in `klausur_log.md`), `label`, `kurz` (Kurzname), `hurdle_pct`, `punkte` und `ids` (Anfang der Themen-IDs, z. B. `["DB"]`, oder einzelne IDs) |
| `modules[].voraussetzungen[]` | `{"vor": "<ID>", "nach": "<ID>", "grund": "…"}`: `vor` wird in der Lernreihenfolge vorgezogen |
| `modules[].holdout_exams[]` | `titel`, `bereich`, `dateien` (alle Dateinamen), `datei` (Haupt-PDF relativ zum Tresor) |
| `holdout_suchpfade` | freiwillig: weitere Ordner, in denen keine Kopie der Generalproben liegen darf |
| `regeln_ab` | freiwillig: Datum, ab dem `check_logs.py` neue Regeln verlangt (nach einer Übernahme alter Daten) |

**Themen-IDs** bestehen aus Buchstaben und Zahl (`DB3`, `KE4`) und sind über alle Module eindeutig. Fehler-IDs: ein Großbuchstabe und zwei Ziffern (`F01`).

## Klausurstatistik
Normalfall: `<Modul>/00_start/altklausur_statistik.md` (Vorlage liegt dort). Daraus kommen Prognose, Reihenfolge und die Dashboard-Seite „Anforderungen & Statistik“.

Wer mehr Einzelheiten will (Abfragearten, Fakten, Aufgaben der Einsendearbeiten), legt `00_tools/anforderungen.json` an. Für Module, die darin stehen, ersetzt sie die Tabelle:
```
{"teile": [{
  "key": "<CODE>-<Kurzname>", "modul": "<CODE>", "teil": "<Kurzname oder leer>", "label": "<CODE> · Teil A",
  "klausur_punkte": 50, "einheit": "Klausuren",
  "exams": [{"key": "S1", "label": "SS 24", "punkte": 50, "info": "echte Klausur", "holdout": false}],
  "themen": [{"thema": "…", "bereich": "KE4", "ids": ["KE4"], "punkte": {"S1": 12}, "abfrage": "zeichnen", "fundstelle": "KE4 S. 21"}],
  "abfragearten": [{"label": "Zeichenaufgabe", "k": 3, "n": 4}], "fakten": ["…"],
  "aufgaben_titel": "Einsendearbeiten", "aufgaben": [{"ea": "1.1", "thema": "…", "punkte": 30, "bezug": "direkt"}]
}]}
```
Sind Punkte je Klausur nicht bekannt: statt `punkte` die Felder `gesamt` (Summe) und `in` (Liste der Klausuren). `bezug`: `direkt`, `konzept`, `indirekt`, `keiner`. Klausuren mit `"holdout": true` zählen nirgends mit. Die Datei enthält Inhalte aus Altklausuren: nie weitergeben.
