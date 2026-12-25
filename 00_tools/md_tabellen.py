#!/usr/bin/env python3
"""md_tabellen.py – liest Markdown-Tabellen aus den Status-Dateien (von allen Werkzeugen benutzt)."""

from __future__ import annotations

import re
from pathlib import Path

TRENNZEILE = re.compile(r"^:?-+:?$")


def split_md_row(line: str) -> list[str]:
    """Zerlegt eine Markdown-Tabellenzeile in Zellen und ignoriert `|` in Backticks."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]

    cells: list[str] = []
    buf: list[str] = []
    in_code = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and not in_code and i + 1 < len(s):
            buf.append(s[i + 1])
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            buf.append(ch)
            i += 1
            continue
        if ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf.clear()
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _tabellenzeilen(lines: list[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    headers: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line.startswith("|"):
            headers = []
            continue
        cells = split_md_row(line)
        if not headers:
            headers = cells
            continue
        if all(TRENNZEILE.match(c) for c in cells):
            continue
        if len(cells) == len(headers):
            rows.append(dict(zip(headers, cells)))
    return rows


def parse_md_table(path: Path, include_archive: bool = False) -> list[dict[str, str]]:
    """Zeilen aller Tabellen als {Spalte: Zelle}, ohne den Bereich unter `## Archiv`."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not include_archive:
        ende = next((i for i, l in enumerate(lines) if l.strip().startswith("## Archiv")), len(lines))
        lines = lines[:ende]
    return _tabellenzeilen(lines)


def parse_archive_table(path: Path) -> list[dict[str, str]]:
    """Liest ausschließlich den Bereich unterhalb von `## Archiv` (z. B. 3/3-Fehler)."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip().startswith("## Archiv")), None)
    return [] if start is None else _tabellenzeilen(lines[start + 1:])


def spalte(row: dict[str, str], *namen: str) -> str:
    """Erste vorhandene Spalte aus `namen`. Endet ein Name auf `*`, zählt der Anfang der Überschrift."""
    for name in namen:
        if name.endswith("*"):
            for k, v in row.items():
                if k.startswith(name[:-1]):
                    return (v or "").strip()
        elif name in row:
            return (row[name] or "").strip()
    return ""


def bereich(row: dict[str, str]) -> str:
    return spalte(row, "Bereich", "KE", "Teil", "Kurseinheit")


def gewicht(row: dict[str, str]) -> str:
    return spalte(row, "Klausur-Gewicht", "Gewicht*")


def falle(row: dict[str, str]) -> str:
    return spalte(row, "Falle → richtig ist", "Konkreter Fehler / Falle", "Falle*", "Fehler")
