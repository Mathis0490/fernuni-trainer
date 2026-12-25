---
typ: loesung
modul: DEMO
klausur: Nacharbeit DEMO
titel: SQL-Stil + Hash-Schubfachprinzip
datum: 2026-12-05
fehler: F02, F05
---

## Aufgabe 1 · Zwillingsaufgabe SQL-Aggregation & Filter (4 P.)

```sql
SELECT Kunde.KNr, Kunde.Name, SUM(Bestellung.Betrag) AS Gesamt
FROM Kunde JOIN Bestellung ON Kunde.KNr = Bestellung.KNr
WHERE Kunde.Ort <> 'Bremen'
GROUP BY Kunde.KNr, Kunde.Name
HAVING SUM(Bestellung.Betrag) >= 9
ORDER BY SUM(Bestellung.Betrag) DESC;
```

*(Ergebnis auf `testdb.sql`: `(1, 'Meyer', 62.0)`, `(3, 'Peters', 9.0)`)*

**Kernpunkte zum Abhaken:**
[[CHECKBOXEN]]
- Alle Spalten als `Tabelle.Spalte` qualifiziert (`Kunde.KNr`, `Kunde.Name`, `Bestellung.Betrag`, `Kunde.Ort`, `Bestellung.KNr`) [1 P.]
- `WHERE Kunde.Ort <> 'Bremen'` mit einfachen Anführungszeichen und Standard-SQL `<>` [1 P.]
- `GROUP BY Kunde.KNr, Kunde.Name` vollständig für beide nicht aggregierten SELECT-Spalten [1 P.]
- `HAVING SUM(Bestellung.Betrag) >= 9` und `ORDER BY SUM(Bestellung.Betrag) DESC` ohne Spaltenalias `Gesamt` [1 P.]
[[/CHECKBOXEN]]

**Warum die typische Falle scheitert:** Im Standard-SQL existiert der `SELECT`-Alias (`Gesamt`) während `HAVING` (und je nach Dialekt in `GROUP BY`/`WHERE`) logisch noch nicht, und doppelte Anführungszeichen (`"Bremen"`) kennzeichnen Bezeichner statt Textliterale.

---

## Aufgabe 2 · Zwillingsaufgabe Hashfunktionen (4 P.)

**a) Schubfachprinzip (2 P.):**  
Es sind maximal **`257` Nachrichten** (`|W| + 1 = 256 + 1`) nötig. Bei 256 Nachrichten können noch alle einen unterschiedlichen Hashwert haben; die 257. Nachricht muss nach dem Schubfachprinzip auf einen bereits vergebenen Wert treffen.

**b) Wahrscheinlichkeit bei zwei Nachrichten (2 P.):**  
Pro Nachricht beträgt die Wahrscheinlichkeit `P(h(M_i) = 0) = 1/5`. Da beide Nachrichten unabhängig sind, gilt nach der Produktregel:  
`P(h(M1) = 0 und h(M2) = 0) = 1/5 * 1/5 = 1/25 (= 0,04)`.

**Kernpunkte zum Abhaken:**
[[CHECKBOXEN]]
- Teil a): Ergebnis `257` (`|W| + 1`, nicht `|W|`) [1 P.]
- Teil a): Begründung über Schubfachprinzip (256 können verschieden sein, 257. kollidiert sicher) [1 P.]
- Teil b): Einzelwahrscheinlichkeit `1/5` korrekt bestimmt [1 P.]
- Teil b): Produktregel `1/5 * 1/5 = 1/25` (nicht Addition `1/5 + 1/5`) [1 P.]
[[/CHECKBOXEN]]

**Warum die typische Falle scheitert:** `|W|` deckt erst den Fall ab, dass jedes Fach höchstens einmal belegt ist – die sichere Kollision tritt erst beim `(|W| + 1)`-ten Element ein; bei unabhängigen Ereignissen wird multipliziert (UND), nicht addiert (ODER).

---

## Aufgabe 3 · Interleaving-Mini-Check: `LEFT JOIN` & `IS NULL` (4 P.)

```sql
SELECT Kunde.KNr, Kunde.Name
FROM Kunde LEFT JOIN Bestellung ON Kunde.KNr = Bestellung.KNr
WHERE Bestellung.BNr IS NULL;
```

*(Ergebnis auf `testdb.sql`: `(4, 'Otten')`)*

**Kernpunkte zum Abhaken:**
[[CHECKBOXEN]]
- `LEFT JOIN` von `Kunde` auf `Bestellung` über `Kunde.KNr = Bestellung.KNr` [2 P.]
- `WHERE Bestellung.BNr IS NULL` (oder `Bestellung.KNr IS NULL`) mit `IS NULL` statt `= NULL` [1 P.]
- Vollständige Präfixe `Tabelle.Spalte` bei `SELECT`, `ON` und `WHERE` [1 P.]
[[/CHECKBOXEN]]

**Warum die typische Falle scheitert:** `= NULL` liefert im dreiwertigen SQL-Logikmodell stets `UNKNOWN` statt `TRUE`, sodass der Datensatz ohne Bestellung herausfällt – deshalb ist immer `IS NULL` nötig.
