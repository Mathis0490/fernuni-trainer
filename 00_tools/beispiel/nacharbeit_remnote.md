# RemNote-Export DEMO (Wissenschaftlicher Karten-Block)

Zum direkten Einfügen per Copy-Paste in RemNote (2 Leerzeichen Einrückung).

```markdown
- Modul DEMO · Nacharbeit DEMO (2026-12-05)
  - SQL · 3/3 (14–16 P.) (F02)
    - Welche drei Stilregeln gelten für SQL bei Textliteralen, Spalten und Ungleichheit? >>>
      - Textliterale immer in einfachen Anführungszeichen `'Text'` (nicht `"Text"`)
      - Spalten bei Joins mit Präfix `Tabelle.Spalte` qualifizieren (nie `Spalte.Tabelle`)
      - Ungleichheit mit `<>` und NULL-Prüfung mit `IS NULL` / `IS NOT NULL` (nie `= NULL`)
    - Warum darf ein Spaltenalias aus `SELECT` im `HAVING` nicht verwendet werden, und wie umgeht man das? >> Im Standard-SQL wird `HAVING` logisch vor `SELECT` ausgewertet · Statt Alias den Aggregatausdruck (z. B. `COUNT(*) > 3`) direkt im `HAVING` ausschreiben
    - Praxisfall SQL: Eine Abfrage liefert trotz `WHERE Bestellung.KNr = NULL` 0 Zeilen, obwohl Kunden ohne Bestellung existieren. Welcher Fehler liegt vor? >> Vergleich mit `= NULL` ergibt im Standard-SQL `UNKNOWN` · Richtig ist `IS NULL`
  - Hashfunktionen · 6/7 (F05)
    - Warum gilt beim Schubfachprinzip für eine sichere Hash-Kollision `|W| + 1` statt `|W|`? >> Bei `|W|` verschiedenen Nachrichten kann jeder mögliche Hashwert genau einmal vorkommen · Erst die `(|W| + 1)`-te Nachricht erzwingt eine Kollision
    - Wie unterscheidet sich die Berechnung der Wahrscheinlichkeit „`h(M1)=0` UND `h(M2)=0`“ von „mindestens ein Treffer“? >> Unabhängiges UND: Einzelwahrscheinlichkeiten multiplizieren (`(1/|W|)^2`) · Keine Addition von `1/|W| + 1/|W|`
  - Paketfilter & iptables · 6/7 (F07)
    - Wie lautet die Standard-Devise bei Paketfiltern im Kurs 01866? >> Was nicht explizit erlaubt ist, ist verboten (`DROP` als Default-Policy)
    - Wie sieht die Grundsyntax einer `iptables`-Filterregel zum Verwerfen aus? >> `iptables -t {{filter}} -A {{INPUT}} ... -j {{DROP}}`
```
