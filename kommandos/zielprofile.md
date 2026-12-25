# Zielprofile 1 · 2 · 3 (Vorlagen für jede Planung)

> Gilt zusätzlich zu `GEMINI.md`. Lesen vor `Wochenplan`, `Neue Klausur`, `Neues Thema`, `Nacharbeit starten`, `Wiederholung` und `Sonntags-Loop`.

Profil je Modul steht in `semester_config.json` (`zielprofil`: 1, 2 oder 3). **`Aufbauen` fragt es je Modul ab** (mit Vorschlag aus Machbarkeit und Ausgangslage) und setzt `zielprofil`, `ziel_pct`, `ziel_note`, `ziel_quelle`. Profil wechseln nur nach OK des Nutzers.

## Was ein Profil ändert – und was nie

**Gleich in allen Profilen (nie absenken):** alle Harten Regeln aus `GEMINI.md`, `Frei = ja` ab 60 %, `sitzt` erst 2× hintereinander ≥ 85 %, W1/W2/W3-Abstände, 1-Thema-Regel, Ursache je Punktverlust, Tageslimit, strenge FernUni-Bewertung.

**Das Profil steuert nur die Planung:**
1. **Zielwert** `ziel_pct` – mit Puffer über der Notengrenze, weil die Prognose ca. ±10–15 Prozentpunkte unsicher ist.
2. **Abdeckung:** welche Themen bis `sitzt`, welche nur bis `Frei = ja`, welche erst zuletzt (Kern · Basis · Rand).
3. **Tiefe:** häufige Standard-Aufgabentypen der Altklausuren oder auch seltene Varianten und Transfer.
4. **Klausurmix und Teilhürden.**
5. **Zeitverteilung** zwischen den Modulen.
6. **Kartenmenge** in RemNote.

## Themen einteilen: Kern · Basis · Rand

`.venv/bin/python 00_tools/prognose.py --profil` gibt die Einteilung je Modul aus. Grundlage: erwartete Punkte je Thema aus `<Modul>/00_start/altklausur_statistik.md` (Häufigkeit × mittlere Punkte, wie bei der `Lernreihenfolge:`). Themen nach erw. Punkten absteigend sortieren und den Anteil an der Summe kumulieren:

| Profil | Kern (kumuliert bis) | Basis (bis) | Rand (Rest) |
| :--- | :---: | :---: | :---: |
| 1 – Note 1,x | 100 % | – | – |
| 2 – Note 2,x | 80 % | 95 % | letzte 5 % |
| 3 – sicher bestehen | 65 % | 85 % | letzte 15 % |

- **Zählweise:** Themen der Reihe nach aufnehmen, bis die Grenze erreicht ist; das Thema, das die Grenze überschreitet, gehört noch dazu. Ein Thema, das in der `Lernreihenfolge:` als Voraussetzung **vorgezogen** wurde, zählt zur Stufe des Themas, das darauf aufbaut.
- **Kern:** Planungsziel `sitzt` (Profil 1 und 2) bzw. 2 Ergebnisse hintereinander ≥ 75 % (Profil 3).
- **Basis:** `Frei = ja` und eine bestandene W2.
- **Rand:** erst, wenn alle Kern-Themen `Frei = ja` haben. Ein Lernblock bis Stufe 2, Definitionen/Fachbegriffe als Karten (Teilpunkte sichern).
- Die feste `Lernreihenfolge:` ist schon nach erw. Punkten sortiert, Rand-Themen stehen hinten. Das Profil ändert **nicht die Reihenfolge**, sondern **wie tief** ein Thema geübt wird. Kein Thema streichen (Lernreihenfolge-Regel in `GEMINI.md`); ein Thema nach hinten schieben nur nach OK.
- **Begründung (Faustregel, kein Studienwert):** erwartete Prozent ≈ Σ Anteil × Beherrschung. Profil 2: 0,80 × 0,90 + 0,15 × 0,60 + 0,05 × 0,30 ≈ 82 %. Profil 3: 0,65 × 0,75 + 0,20 × 0,60 + 0,15 × 0,20 ≈ 64 %. Profil 1: 1,00 × 0,88 ≈ 88 % (Puffer über dem Ziel 85 %).

## Profil 1 – Note 1,x

- **`ziel_pct` 85** (1,7 ab 85 % laut `notenschluessel`). Bei Teilprüfungen zusätzlich **jeder Teil 10 Prozentpunkte über seiner Hürde**. Richtwert für die Wahl: `reihenfolge.py --machbarkeit` zeigt Reserve, und die Prognose liegt 4 Wochen vor der Klausur ≥ 80 %. Wer 1,3 anpeilt (90 %), hat keinen Puffer.
- **Abdeckung:** alle Themen bis `sitzt`.
- **Tiefe:** ab 6 Wochen vor der Klausur in jeder Klausur mindestens 1 seltene Variante oder Transferaufgabe (neuer Kontext, gleiches Konzept).
- **Klausuren:** Probeklausuren in voller Länge (echte Punkte/Minuten) ab 4 Wochen vorher, 1× pro Woche je Modul (`kommandos/wochenplan.md`). Flüchtigkeit < 1 P. je Klausur.
- **Karten:** 5–8 je Block.

## Profil 2 – Note 2,x

- **`ziel_pct` 75** (2,3; 5 Prozentpunkte über der 2,7-Grenze von 70 %). Bei Teilprüfungen zusätzlich **jeder Teil 10 Prozentpunkte über seiner Hürde** (`hurdle_pct`) als Sicherheitsziel.
- **Abdeckung:** Kern bis `sitzt`, Basis bis `Frei = ja` + W2, Rand zuletzt.
- **Tiefe:** häufige Standard-Aufgabentypen der Altklausuren vor seltenen Sonderfällen. Transfer erst, wenn ein Kern-Thema `sitzt`.
- **Teilhürde zuerst:** Liegt ein Teil unter diesem Sicherheitsziel, hat er bei Themen- und Klausurwahl Vorrang vor dem besseren Teil.
- **Klausuren:** Inhalt ca. 70 % Kern / 30 % Basis. Flüchtigkeit < 2 P. je Klausur.
- **Karten:** höchstens 5 je Block, nur Kern- und Basis-Themen.

## Profil 3 – sicher bestehen

- **`ziel_pct` 60** (Bestehensgrenze + 10 Prozentpunkte; bei 50 % also 60 = Note 3,3 laut `notenschluessel`).
- **Abdeckung:** Kern bis 2× ≥ 75 %. Danach geht die Zeit ins nächste Kern- oder Basis-Thema statt in die letzten Prozent. (`sitzt` bleibt als Status bei 2× ≥ 85 %.)
- **Tiefe:** nur die Standard-Aufgabentypen, die in den Altklausuren mehrfach vorkommen.
- **Klausurtechnik (in jeder Korrektur kurz rückmelden):** jede Aufgabe anfangen, Definitionen und Fachbegriffe hinschreiben (Teilpunkte), 1,2 Min. je Punkt einhalten, keine leere Aufgabe abgeben.
- **Klausuren:** ab 4 Wochen vor der Prüfung 1 Klausur pro Woche in voller Länge.
- **Karten:** höchstens 5 je Block, nur Kern-Begriffe.

## Zeitverteilung zwischen den Modulen

1. **Bestehen geht vor:** Liegt die Prognose eines Moduls unter der Bestehensgrenze (oder ein Teil unter `hurdle_pct`), bekommt es bei neuen Themen Vorrang, bis es darüber liegt. Aufteilung: `kommandos/wochenplan.md`, „Vorrang“.
2. Danach das Modul mit dem größeren Abstand zu seinem `ziel_pct`.
3. Der 1:1-Takt für Klausuren (`kommandos/neue_klausur.md`) bleibt.

## Profil wechseln (nur nach OK)

- **Ab dem Prüfpunkt (Meilenstein `Prüfpunkt Prognose`, ca. 4 Wochen vor der ersten Klausur) und in jedem Sonntags-Loop danach:** Prognose mehr als 10 Prozentpunkte unter `ziel_pct` → **eine Stufe tiefer** anbieten. Vorher nur Prognose und Abstand nennen. Prognose 2 Wochen hintereinander über dem `ziel_pct` des nächsthöheren Profils → **eine Stufe höher** anbieten.
- **Unter Profil 3** gibt es keine Stufe: Liegt die Prognose am Prüfpunkt unter der Bestehensgrenze, offen sagen und die Abmeldefrist nennen. Entscheiden tut der Nutzer.
- Beim Wechsel in `semester_config.json` ändern: `zielprofil`, `ziel_pct`, `ziel_note`, `ziel_quelle` (mit Datum).
