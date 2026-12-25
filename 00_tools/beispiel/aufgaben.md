---
modul: DEMO
klausur: DEMO
titel: Marker-Test (alle Antwortfelder)
datum: 2026-12-05
dauer: 45
punkte: 38
---

Diese Datei zeigt jede Marker-Syntax einmal. Sie dient dem Agenten als Vorlage für `aufgaben.md`.

## Aufgabe 1: SQL (8 P.)

Gegeben sind die Relationen `Kunde(KNr, Name, Ort)` und `Bestellung(BNr, KNr, Datum, Betrag)`.

### a) Alle Kunden aus 'Hannover' ohne Bestellung (4 P.)

[[CODE 6]]

### b) Kunden mit mehr als 3 Bestellungen, absteigend nach Anzahl (4 P.)

[[CODE 7]]

## Aufgabe 2: ER-Modell (8 P.)

Modellieren Sie den Sachverhalt in Chen-Notation mit (min,max)-Kardinalitäten.

[[KARO 110]]

## Aufgabe 3: Paketfilter (6 P.)

Ergänzen Sie die Regeltabelle (Standard-Devise beachten).

[[TABELLE Nr,Richtung,Quell-IP,Ziel-IP,Protokoll,Ziel-Port,Aktion | 6]]

## Aufgabe 4: Wahr oder falsch? (4 P.)

[[WF]]
- Ein HMAC garantiert Vertraulichkeit.
- Bei RSA ist der öffentliche Schlüssel das Paar `(e, n)`.
- Eine digitale Signatur wird mit dem privaten Schlüssel des Senders erzeugt.
- Ein Cookie mit `secure` wird auch über HTTP übertragen.
[[/WF]]

## Aufgabe 5: Ablauf und Feistel (6 P.)

### a) Tragen Sie die Schritte in der richtigen Reihenfolge ein (3 P.)

[[ABLAUF 8]]

### b) Füllen Sie das Feistel-Schema für 2 Runden aus (3 P.)

[[FEISTEL 2]]

[[SEITENUMBRUCH]]

## Aufgabe 6: EPK korrigieren (6 P.)

Die folgende EPK enthält Modellierungsfehler. Markieren Sie die Fehler und zeichnen Sie das Sollkonzept.

[[EPK]]
E1: Kundenauftrag ist eingegangen
F1: Auftrag prüfen
O1: Vertrieb
O1 -- F1
K1: XOR
E2: Auftrag ist in Ordnung
E3: Auftrag ist fehlerhaft
F2: Auftrag bestätigen
F3: Rückfrage beim Kunden
K2: XOR
F4: Auftrag erfassen
E4: Auftrag ist erfasst
E1 -> F1
F1 -> K1
K1 -> E2
K1 -> E3
E2 -> F2
E3 -> F3
F2 -> K2
F3 -> K2
K2 -> F4
F4 -> E4
[[/EPK]]

[[KARO 90]]

Begründung:

[[LINIEN 4]]
