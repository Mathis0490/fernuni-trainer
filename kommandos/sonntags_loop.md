# Kommando `Sonntags-Loop` (oder `Sonntags-Review` · 10 Min., jeden Sonntag)

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird.
> Vorher zusätzlich lesen: `kommandos/wochenplan.md`, `00_reflexion/SONNTAGS_LOOP.md`, `kommandos/zielprofile.md`

**Zweck:** Wochenbilanz mit echten Zahlen und Wochenplan. Vollständiger Ablauf: **`00_reflexion/SONNTAGS_LOOP.md`**.
1. **Bilanz + Prognose:** `stats.py`, `prognose.py --profil` und `reihenfolge.py --machbarkeit`: Blöcke vs. Plan, neu frei/sitzt, überfällige W1/W2/W3, Prognose je Modul (Σ Klausurgewicht × Beherrschung der letzten 2 Ergebnisse) mit Abstand zu `ziel_pct` und Top-3-Punktgewinn.
2. **Punktverlust nach Ursache** (Summe der Woche) und Flüchtigkeit gegen < 2 P./Klausur. Eine Regel wird nur geändert, wenn dasselbe Fehlermuster **2 Wochen in Folge** auftritt (Änderung vorschlagen, erst nach OK umsetzen).
3. **3-Fragen-Check-in:** Energie/Termine (ggf. Schichten), Klick vs. Frust, Abfragezeit der Karteikarten.
4. **Karteikarten-Wochencheck:** Richtigkeit meiner Antworten (ergänzt meinen Sofort-Check), Sofort-Check gemacht?, Lernfleiß; Abfragezeit > 15 Min./Tag → keine neuen Karten, bis sie darunter liegt.
5. **Wochenplan nach Terminen (Mo–So):** Termine/Schichten (falls Kalender angebunden) prüfen, höchstens `max_bloecke_pro_tag` Blöcke/Tag, bei Schichtdienst nie Klausur nach Nachtschicht; Prio 1 fällige Wiederholungen, Prio 2 Neue Themen nach `Lernreihenfolge:`, Prio 3 Klausuren + Nacharbeit.
6. **Fristen** der nächsten 21 Tage aus `semester_config.json`. **Prüfpunkt** (ca. 4 Wochen vor der ersten Klausur): Prognose > 10 Prozentpunkte unter `ziel_pct` → offen sagen und eine Profilstufe tiefer anbieten (vorher nur Prognose und Abstand nennen); 2 Wochen über dem nächsthöheren Profil → eine Stufe höher anbieten (`kommandos/zielprofile.md`).
Danach Review unter `00_reflexion/reviews/YYYY-MM-DD_KWXX_sonntags_review.md` speichern, 1 Zeile in `00_reflexion/verlauf.md`, Dashboard aktualisieren, committen.
