"""Gemeinsame Vorbereitung für Windows, macOS und Linux. Wird von allen Skripten zuerst importiert."""

from __future__ import annotations

import os
import sys

# Windows gibt umgeleiteten Text sonst als cp1252 aus und bricht bei Zeichen wie → oder ≥ ab.
for _strom in (sys.stdout, sys.stderr):
    try:
        _strom.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# macOS: Homebrew-Bibliotheken (Pango) auch für ein Python finden, das nicht von Homebrew stammt.
if sys.platform == "darwin":
    _pfade = [p for p in os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "").split(":") if p]
    _pfade += [p for p in ("/opt/homebrew/lib", "/usr/local/lib") if os.path.isdir(p) and p not in _pfade]
    os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = ":".join(_pfade)

if sys.platform == "win32":
    PANGO_HILFE = (
        "Windows: MSYS2 von https://www.msys2.org installieren (Standardpfad C:\\msys64 lassen),\n"
        "  dann im Fenster 'MSYS2 UCRT64' eingeben:  pacman -S mingw-w64-ucrt-x86_64-pango"
    )
elif sys.platform == "darwin":
    PANGO_HILFE = "macOS: im Terminal eingeben:  brew install pango   (Homebrew: https://brew.sh)"
else:
    PANGO_HILFE = (
        "Ubuntu/Debian: sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0\n"
        "  Fedora: sudo dnf install pango"
    )
