---
typ: nacharbeit
modul: DEMO
klausur: Nacharbeit DEMO
titel: SQL-Stil + Hash-Schubfachprinzip
datum: 2026-12-05
dauer: 45
fehler: F02, F05
---

## Block A · Fehler-Reparatur (Erst-Lernen mit Beispiel)

[[BEISPIEL F02 · Standard-SQL (Tabelle.Spalte & HAVING)]]
**Aufgabe:** Alle Orte mit mehr als 2 Bestellungen ausgeben, ohne Bremen, sortiert nach Bestellanzahl absteigend.

```sql
SELECT Kunde.Ort, COUNT(*) AS Anzahl
FROM Kunde JOIN Bestellung ON Kunde.KNr = Bestellung.KNr
WHERE Kunde.Ort <> 'Bremen'
GROUP BY Kunde.Ort
HAVING COUNT(*) > 2
ORDER BY COUNT(*) DESC;
```

**Kurz-Checkliste (4 Punkte):**

- Alle Spalten voll qualifiziert als `Tabelle.Spalte` (nie `Spalte.Tabelle`)
- Textliterale immer in einfachen Anführungszeichen (`'Bremen'`, nie `"Bremen"`)
- Ungleichheit als `<>` (Standard-SQL), `NULL`-Prüfung immer mit `IS NULL` / `IS NOT NULL`
- Im `HAVING` und `ORDER BY` das Aggregat `COUNT(*)` ausschreiben (keinen Spaltenalias `Anzahl` verwenden)
[[/BEISPIEL]]

[[SEITENUMBRUCH]]

### Aufgabe 1 · Zwillingsaufgabe SQL-Aggregation & Filter (4 P.)

Gegeben sind die Relationen `Kunde(KNr, Name, Ort)` und `Bestellung(BNr, KNr, Datum, Betrag)`.  
Geben Sie für alle Kunden, deren Ort nicht `'Bremen'` ist, die Spalten `KNr`, `Name` und die Bestellsumme (`Gesamt`) aus, sofern die Bestellsumme mindestens `9` beträgt – absteigend nach der Bestellsumme sortiert (strikt im Kurs-SQL-Stil).

[[CODE 7]]

[[SICHERHEIT]]

### Aufgabe 2 · Zwillingsaufgabe Hashfunktionen (Schubfachprinzip & Produktregel) (4 P.)

**a)** Eine kryptografische Hashfunktion habe den Wertebereich `W = {0, 1, ..., 255}` (`|W| = 256`). Wie viele verschiedene Nachrichten müssen Sie im ungünstigsten Fall (maximal) erzeugen, damit zwei Nachrichten denselben Hashwert besitzen? Begründen Sie kurz. *(2 P.)*

[[LINIEN 3]]

**b)** Gegeben sei eine Hashfunktion `h: {0,1}* -> {0,1,2,3,4}` mit gleichverteilten Hashwerten. Wie hoch ist die Wahrscheinlichkeit, dass bei zwei unabhängig gewählten Nachrichten `M1` und `M2` beide den Hashwert `0` besitzen? Rechenweg angeben. *(2 P.)*

[[LINIEN 3]]

[[SICHERHEIT]]

## Block B · Interleaving-Mini-Check (ohne Muster-Hinweis)

### Aufgabe 3 · Gemischter Abruf (4 P.)

Finden Sie alle Kunden (`KNr`, `Name`), zu denen in `Bestellung` keine Bestellung vorliegt – formuliert über einen `LEFT JOIN` im Kurs-SQL-Stil.

[[CODE 5]]

[[SICHERHEIT]]

## Block C · Abschluss-Check (Successive Relearning)

[[CHECKBOXEN]]
- Alle eigenen Lösungen ohne Hilfe geschrieben und erst danach `nacharbeit_loesung.pdf` geöffnet
- Jeden Kernpunkt auf dem Lösungsblatt einzeln abgehakt (fehlt ein Kernpunkt, zählt das Kriterium nicht)
- Fehler-Erklärung bei Abweichungen gelesen und verstanden, warum der falsche Weg scheitert
- Neue RemNote-Karten aus `nacharbeit_remnote.md` per Copy-Paste eingefügt und erste Abrufrunde absolviert
- Wenn-dann-Plan für fällige RemNote-Karten notiert (z. B. „Wenn ich ..., dann mache ich die fälligen Karten“)
[[/CHECKBOXEN]]
