# Eigene Dienste und Gewohnheiten: Google Drive, RemNote, Schichten (`PERSOENLICH.md`-Vorlage)

Kopiere diese Datei bei Bedarf nach `PERSOENLICH.md` (wird von `.gitignore` ignoriert, damit keine persönlichen IDs im Git landen) und trage deine eigenen Ordner-IDs ein.
Ohne `PERSOENLICH.md` arbeitet der Trainer rein lokal (PDFs liegen direkt in den jeweiligen Klausur-/Nacharbeitsordnern, RemNote-Karten in `remnote_karten.md` + `remnote_export.md`, Dashboard unter `00_tools/dashboard/index.html`).

## 1. Google Drive-Sync (optional)
**Ungetestet auf anderen Rechnern.** Braucht ein Kommandozeilenprogramm `gdrive`, das den Befehl `gdrive readonly ls` kennt (nicht jedes gleichnamige Programm), angemeldet mit deinem eigenen Google-Konto. Ohne das Programm diesen Abschnitt löschen.
1. Kopiere `00_tools/drive_config.example.json` nach `00_tools/drive_config.json` und trage deine Google-Drive-Ordner-IDs ein (`00_JETZT_DRUCKEN` + je ein Archivordner pro Modul).
2. **Upload + Druckkopie:** `.venv/bin/python 00_tools/sync_drive.py upload --modul <MODUL> --tag <KXX> --kind <klausur|nacharbeit> --due YYYY-MM-DD <dateien...>`
   - Lernblöcke: `--tag LXX --kind nacharbeit` · Wiederholungen: `--tag WXX --kind klausur`
3. **Erledigte Druckkopie entfernen:** `.venv/bin/python 00_tools/sync_drive.py done --modul <MODUL> --tag <KXX> --kind <klausur|nacharbeit|all>`

## 2. RemNote Desktop MCP (optional)
Wenn die RemNote Desktop App lokal mit aktivem MCP-Server (`Settings → Desktop App → MCP Server → Read and write`) läuft:
- **Zielordner für Karteikarten:**
  - `<MODUL 1> → Lernhilfe`: Rem-ID `<HIER_EINTRAGEN>`
  - `<MODUL 2> → Lernhilfe`: Rem-ID `<HIER_EINTRAGEN>`
- **Lernplan-Dokument:** Rem-ID `<HIER_EINTRAGEN>`

## 3. Arbeitszeiten und Kalender (optional)
- **Schichtdienst:** ja / nein. Wo stehen die Schichten? `<z. B. Google Kalender „Arbeit“, per Kalender-Anbindung der KI lesbar>`
- **Regel:** Am Tag, an dem eine Nachtschicht endet, keine Klausur, höchstens Wiederholung oder Karten.
- **Feste Zeiten ohne Lernen:** `<z. B. dienstags Training>`

Telegram-Bot, Dashboard und Server stehen nicht hier, sondern in der Auswahl `Werkzeuge` (`kommandos/werkzeuge.md`). Zugangsdaten gehören nie in diese Datei.
