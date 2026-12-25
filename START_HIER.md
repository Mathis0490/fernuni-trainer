# Start hier: in 5 Schritten zum ersten Lernblock

Der Trainer ist ein Ordner, in dem eine KI mit dir für deine Klausuren übt. Sie liest deine Skripte und Altklausuren, baut Übungsblätter als PDF, korrigiert deine Lösungen und plant deine Wochen.

**Wichtig:** Die KI muss Dateien in diesem Ordner lesen, schreiben und Programme starten dürfen. Ein normaler Chat im Browser reicht dafür nicht.

---

## Schritt 1: Programme installieren (einmalig)

Du brauchst **Python 3.10 oder neuer**, **Git** und **Pango** (für die PDFs).

### Windows 10/11
1. **Python:** „Python Install Manager“ aus dem Microsoft Store installieren. Alternativ von <https://www.python.org/downloads/>.
2. **Git:** von <https://git-scm.com/download/win>, alle Vorgaben übernehmen.
3. **Pango:** MSYS2 von <https://www.msys2.org> installieren und den Standardpfad `C:\msys64` lassen. Danach im Startmenü **„MSYS2 UCRT64“** öffnen und eingeben:
   ```
   pacman -S mingw-w64-ucrt-x86_64-pango
   ```

### macOS
Zuerst Homebrew von <https://brew.sh> installieren, dann im Terminal:
```bash
brew install python git pango
```

### Linux (Ubuntu/Debian)
```bash
sudo apt install python3-venv python3-pip git libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0
```

---

## Schritt 2: Ordner entpacken und einrichten

1. ZIP herunterladen (auf GitHub: grüner Knopf **Code** → **Download ZIP**), entpacken und den Ordner nach deinem Semester benennen, z. B. `fernuni_trainer_SS27`. Am besten **nicht** in OneDrive, iCloud oder Dropbox ablegen, denn die Synchronisierung kann Git und `.venv` stören.
2. Einrichtung starten:
   - **Windows:** `einrichten_windows.bat` doppelklicken. Warnt Windows vor einer unbekannten Datei, liegt das daran, dass sie aus dem Internet oder einer Mail kommt.
   - **macOS/Linux:** Terminal im Ordner öffnen und eingeben:
     ```bash
     python3 einrichten.py
     ```
3. **Die Einrichtung fragt dich:**
   - **Hast du schon einen Trainer?** Sie sucht auf deinem Rechner danach. Du kannst **nahtlos weitermachen** (Module, Ergebnisse und Termine kommen mit) oder für ein neues Semester nur deine Einstellungen mitnehmen. Der alte Ordner wird nur gelesen.
   - **Welche Werkzeuge möchtest du?** Großes oder einfaches Dashboard, Telegram-Bot, eigener Server mit Sicherung. Im Zweifel Enter drücken.

   Du kannst das später jederzeit ändern (`Werkzeuge` im Chat). Beantwortest du die Fragen nicht, stellt sie die KI beim ersten Start.
4. Am Ende steht **„FERTIG!“** oder eine Liste, was noch fehlt. Du kannst die Einrichtung beliebig oft wiederholen.

---

## Schritt 3: Unterlagen ablegen

*Hast du einen alten Trainer nahtlos übernommen? Dann weiter mit Schritt 4 und schreib danach `Status`.*

Lege Skripte, Altklausuren und Einsendearbeiten in **`01_EINGANG_PDFs/`**. **Altklausuren nicht vorher durchlesen:** Die KI legt ein bis zwei davon ungeöffnet als Generalprobe zurück.

Die KI schickt gelesene Inhalte an ihren Anbieter. Lege keine vertraulichen Firmendaten ab, prüfe, ob du die Unterlagen dort hochladen darfst, und schalte in den Einstellungen möglichst ab, dass deine Daten zum Training genutzt werden.

---

## Schritt 4: Ordner in deiner KI öffnen

Du brauchst nur **eine** davon, dazu ein Konto beim Anbieter. Je nach Anbieter ist ein Abo nötig oder die Nutzung begrenzt.

| KI | Herunterladen | Liest automatisch |
| :--- | :--- | :--- |
| **Claude Code** (in der Claude-Desktop-App) | <https://claude.com/download> | `CLAUDE.md` |
| **Codex** (ChatGPT) | <https://developers.openai.com/codex> | `AGENTS.md` |
| **Google Antigravity** (Nachfolger der Gemini CLI) | <https://antigravity.google/download> | `GEMINI.md` |
| **Cursor** | <https://cursor.com/download> | `AGENTS.md` |
| **GitHub Copilot** in VS Code | <https://code.visualstudio.com/download> | `AGENTS.md` |

Installieren, anmelden und dann **diesen Ordner** als Projekt öffnen, nicht einen darüber oder darunter. Bei Cursor und Copilot im Chat den Agent-Modus wählen.

Alle drei Dateien führen zu denselben Regeln in `GEMINI.md`. Du kannst die KI also später wechseln.

**Andere KI, oder sie kennt die Regeln nicht?** Schreib als erste Nachricht:
> Lies zuerst vollständig `GEMINI.md` in diesem Ordner und halte dich daran. Lies bei jedem Kommando die passende Datei in `kommandos/`.

Für die Korrektur handschriftlicher Lösungen muss die KI Bilder oder PDFs lesen können.

---

## Schritt 5: Loslegen

Schreib in den Chat:

> **`Aufbauen`**

Die KI fragt nach Klausurterminen, Punkten, deinem Ziel (1 = Note 1,x · 2 = Note 2,x · 3 = sicher bestehen) und deiner Zeit pro Woche. Danach baut sie Themenliste, Reihenfolge und Wochenplan. Erlaube ihr dabei, Dateien **in diesem Ordner** zu ändern und die Skripte aus `00_tools` zu starten.

**Zu deiner Sicherheit:** Schalte keinen Modus ein, in dem die KI alles ohne Rückfrage darf. Lehne ab, wenn sie ohne ersichtlichen Grund auf andere Ordner zugreifen, etwas installieren oder hochladen will. In PDFs aus dem Internet können versteckte Anweisungen stehen. Die Regeln verbieten der KI, sie zu befolgen, ganz ausschließen lässt es sich aber nicht.

So läuft es danach:

| Wann | Du schreibst | Was passiert |
| :--- | :--- | :--- |
| Kapitel gelesen | `Gelesen <Modul> <Kapitel>` | drei kurze Kontrollfragen |
| Thema üben | `Neues Thema` | Übungsblatt als PDF mit Erklärung |
| Blatt fertig | `Korrigieren` | vorher Scan oder Foto als `abgabe.pdf` bzw. `abgabe_1.jpg` in den Ordner des Blatts legen |
| 2–3 Tage später | `Wiederholung` | kurzer Test, ab 60 % ist das Thema frei für Klausuren |
| Themen sind frei | `Neue Klausur` | Übungsklausur mit 45 Minuten |
| sonntags | `Sonntags-Loop` | Bilanz und Plan für die nächste Woche |
| Bot, Server oder Dashboard ändern | `Werkzeuge` | zeigt und ändert deine Auswahl |
| du weißt nicht weiter | `Status` oder `Semesterstart` | Stand und nächster Schritt |

---

## Wahlweise: Telegram-Bot und eigener Server

**Telegram-Bot** (alle Betriebssysteme): fragt dich unterwegs ab, zeigt Schwächen und Statistik. Nachrichten laufen über Telegram.
1. Im Terminal im Trainer-Ordner starten und den Schritten folgen (Windows: `.venv\Scripts\python.exe 00_tools\uni_bot.py --einrichten`):
   ```bash
   .venv/bin/python 00_tools/uni_bot.py --einrichten
   ```
2. Bot starten. Er antwortet nur, solange das Fenster offen und der Rechner an ist:
   ```bash
   .venv/bin/python 00_tools/uni_bot.py
   ```
3. Den angezeigten Code in Telegram schicken: `/start CODE`. Danach hört der Bot nur noch auf dich.

**Eigener Server** (z. B. Raspberry Pi, von Linux oder macOS aus, unter Windows nur in WSL): Dashboard und Bot laufen dauerhaft, dazu tägliche Sicherungen. Du brauchst eine Anmeldung per SSH-Schlüssel. Danach:
```bash
.venv/bin/python 00_tools/server.py einrichten
```
Der Reihe nach folgen `hochladen`, `sichern` und unter Linux `zeitplan`. Das Dashboard ist im Heimnetz ohne Passwort sichtbar. Gib es am Router nie nach außen frei.

---

## Wenn etwas klemmt

| Problem | Lösung |
| :--- | :--- |
| „Python 3.10 oder neuer wird gebraucht“ | neueres Python installieren (Schritt 1), Einrichtung neu starten |
| PDFs lassen sich nicht bauen, „cannot load library“ | Pango fehlt (Schritt 1). Unter Windows prüfen, ob es den Ordner `C:\msys64\ucrt64\bin` gibt |
| `.venv` geht nach dem Verschieben oder Umbenennen des Ordners nicht mehr | Ordner `.venv` löschen, Einrichtung neu starten |
| Bot meldet „läuft schon an anderer Stelle“ | denselben Bot im alten Trainer oder auf dem Server beenden |
| `git push` ist gesperrt | gewollt: So landen deine Lerndaten nicht im Internet |
| Commit wird blockiert | gewollt: Die Prüfung hat einen Fehler gefunden. Schreib der KI: „Zeig mir die Meldung und behebe die Ursache.“ |

Sonst hilft dir auch die KI: Fehlermeldung kopieren und in den Chat einfügen.
