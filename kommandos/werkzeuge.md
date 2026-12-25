# Kommando `Werkzeuge` (Auswahl und alter Trainer)

> Gilt zusätzlich zu `GEMINI.md`. Nur lesen, wenn das Kommando aufgerufen wird **oder** wenn `werkzeuge` in `semester_config.json` noch `null` ist.

## A) Pflichtfragen (solange `werkzeuge` noch `null` ist)
Stell sie **vor** `Aufbauen`, `Semesterstart` und jedem anderen Kommando, alle in **einer** kurzen Nachricht. Nichts still annehmen und nichts vorher einschalten.

1. **Alter Trainer?** Zuerst `.venv/bin/python 00_tools/uebernahme.py --suche` ausführen und die Treffer nennen (Ordner, Semester, Module, Stand). Dann fragen:
   - **nahtlos weitermachen** (gleiches Semester: Module, Ergebnisse, Logs, Termine, Einstellungen),
   - **neues Semester** (nur Einstellungen wie Dienste, Tageslimit, Notenschlüssel) oder
   - **neu anfangen**.
   Liegt der alte Ordner woanders, lass dir den Pfad nennen.
2. **Dashboard:** `gross` (Prognose, Verlauf, Diagramme, Punktgewinn, Klausuranforderungen) oder `einfach` (nur das Wichtigste)?
3. **Telegram-Bot?** Fragt unterwegs auf dem Handy ab und erinnert. Der Nutzer legt ihn selbst bei Telegram an (kostenlos). Er läuft nur, solange der Rechner oder ein Server an ist, und Karten, Fehler und Ergebnisse gehen über die Server von Telegram.
4. **Eigener Server, z. B. Raspberry Pi?** Dashboard und Bot laufen dort dauerhaft, dazu tägliche Sicherungen. Von Linux und macOS aus, unter Windows nur in WSL.
5. **Weitere Dienste** (freiwillig): Google Drive, RemNote, Kalender? Dann `PERSOENLICH.example.md` nach `PERSOENLICH.md` kopieren und gemeinsam ausfüllen.

## B) Antworten umsetzen
1. **Übernahme** (nur in einen frischen Ordner mit `MOD1`/`MOD2`, der alte wird nur gelesen):
   - `.venv/bin/python 00_tools/uebernahme.py --von "<PFAD>" --pruefen` ausführen, Ergebnis zeigen und mein OK holen.
   - Danach ohne `--pruefen`. Für ein neues Semester zusätzlich `--nur-einstellungen`.
   - `_archiv/uebernahme_<Datum>/BERICHT.md` mit mir durchgehen. **Alle** Dateien in `alte_regeln/` mit den neuen vergleichen (vor allem `AGENTS.md` und `GEMINI.md`) und persönliche Zusätze auflisten: Schichtdienst, Kalender, Google-Drive-Ablauf, RemNote-Ordner, eigene Dienste, abweichende Ziele. Nach meinem OK in `PERSOENLICH.md` eintragen, die alten Regeln gelten sonst nicht mehr. Erledigte Punkte im Bericht mit `[x]` abhaken; bis dahin meldet `stats.py` sie als `OFFEN`.
   - Vorher und nachher dieselbe Zahl Klausuren, Lernblöcke und offener Fehler? Kurz bestätigen (`00_tools/stats.py`).
2. **Auswahl speichern:** `.venv/bin/python 00_tools/werkzeuge.py --dashboard gross|einfach --bot ja|nein --server ja|nein`
3. **Bot einrichten:** Ich starte selbst im Terminal `.venv/bin/python 00_tools/uni_bot.py --einrichten` und gebe dort den Token ein. **Frag nie im Chat nach dem Token** und lies `data/bot.env` nicht. Danach `uni_bot.py` starten und den angezeigten Code in Telegram als `/start CODE` schicken. Ein Bot läuft immer nur an einer Stelle: einen alten zuerst beenden.
4. **Server einrichten:** `.venv/bin/python 00_tools/server.py einrichten` (Adresse, Benutzer, zwei **neue** Ordner, Port). Voraussetzung: Anmeldung per SSH-Schlüssel. Danach `hochladen`, `sichern` und unter Linux `zeitplan`. Einen alten Trainer auf demselben Server nie überschreiben: eigener Ordner, eigener Port.
5. Dashboard neu bauen, in Git committen, dann mit dem weitermachen, was ich eigentlich wollte.

## C) Später ändern
`Werkzeuge` zeigt den Stand (`werkzeuge.py --stand`) und ändert ihn mit denselben Schaltern. Nach dem Ausschalten des Bots einmal `server.py hochladen` ausführen, das beendet ihn auf dem Server. Tägliche Sicherung ausschalten: `server.py zeitplan --aus`.

## D) Laufender Betrieb
| Eingeschaltet | Wann | Was |
| :--- | :--- | :--- |
| Dashboard | nach jeder Änderung an Logs oder Blättern | `.venv/bin/python 00_tools/build_dashboard.py` |
| Telegram-Bot | nach neuen Karten | nichts, er liest `remnote_export.md` und `glossar.md` selbst (auf einem Server erst nach `hochladen`) |
| Server | nach `Korrigieren`, `Neue Klausur`, `Neues Thema`, `Wiederholung`, `Nacharbeit starten`, `Status` | `.venv/bin/python 00_tools/server.py hochladen` |
| Server | im `Sonntags-Loop` | Alter der letzten Sicherung nennen (`data/letzte_sicherung.txt`); älter als 3 Tage: `server.py sichern` |
| Drive, RemNote, Kalender | laut `PERSOENLICH.md` | |

Ist ein Dienst nicht erreichbar, die Arbeit und den Git-Commit trotzdem abschließen und es mir sagen.
