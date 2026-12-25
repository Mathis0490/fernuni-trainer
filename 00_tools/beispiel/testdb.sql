CREATE TABLE Kunde (KNr INTEGER PRIMARY KEY, Name TEXT, Ort TEXT);
CREATE TABLE Bestellung (BNr INTEGER PRIMARY KEY, KNr INTEGER REFERENCES Kunde(KNr), Datum TEXT, Betrag REAL);
INSERT INTO Kunde VALUES (1,'Meyer','Hannover'),(2,'Schulz','Bremen'),(3,'Peters','Hannover'),(4,'Otten','Hannover');
INSERT INTO Bestellung VALUES (10,1,'2026-01-01',20),(11,1,'2026-01-02',30),(12,2,'2026-01-03',15),(13,1,'2026-02-01',5),(14,1,'2026-02-02',7),(15,3,'2026-03-01',9);
