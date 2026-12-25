# DEMO – Lösung (Formatvorlage für loesung.md)

Nur Aufgabe 1 ausgeführt, um das Format zu zeigen.

## Aufgabe 1: SQL (8 P.)

### a) Alle Kunden aus 'Hannover' ohne Bestellung (4 P.)

```sql
SELECT Kunde.KNr, Kunde.Name
FROM Kunde
WHERE Kunde.Ort = 'Hannover'
  AND Kunde.KNr NOT IN (SELECT Bestellung.KNr FROM Bestellung);
```

| Kriterium | Punkte |
| :--- | :---: |
| SELECT/FROM korrekt, Präfixe `Tabelle.Spalte` | 1 |
| Filter `Ort = 'Hannover'` mit einfachen Anführungszeichen | 1 |
| `NOT IN` (oder `NOT EXISTS`) über den Schlüssel `KNr` | 2 |
| **Summe** | **4** |

### b) Kunden mit mehr als 3 Bestellungen, absteigend nach Anzahl (4 P.)

```sql
SELECT Kunde.KNr, Kunde.Name, COUNT(*) AS Anzahl
FROM Kunde JOIN Bestellung ON Kunde.KNr = Bestellung.KNr
GROUP BY Kunde.KNr, Kunde.Name
HAVING COUNT(*) > 3
ORDER BY COUNT(*) DESC;
```

| Kriterium | Punkte |
| :--- | :---: |
| Join über `KNr` | 1 |
| `GROUP BY` mit allen nicht aggregierten Spalten | 1 |
| `HAVING COUNT(*) > 3` (kein Alias) | 1 |
| `ORDER BY ... DESC` | 1 |
| **Summe** | **4** |

## Aufgabe 6 (Definitions-Format): Pflicht-Fachbegriffe
- Begriff A – Fundstelle KE?, S. ?
- Begriff B – Fundstelle KE?, S. ?
