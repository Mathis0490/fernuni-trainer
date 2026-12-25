#!/usr/bin/env python3
"""
sql_check.py – SQL-Musterlösungen prüfen: Stil (Standard-SQL nach Kurs) + Ausführung.

Warum: SQLite ist nachsichtig. Es liest "Hannover" als String, wenn es keine Spalte
dieses Namens gibt, und erlaubt Spaltenaliase im HAVING. Genau diese Fehler (Fehlerlog F02)
würden einen reinen SQLite-Test bestehen. Dieses Skript fängt sie ab.

Aufruf:
    python 00_tools/sql_check.py --db schema_und_daten.sql --query abfrage.sql
    python 00_tools/sql_check.py --db schema_und_daten.sql --md loesung.md
        (prüft alle ```sql-Blöcke in loesung.md, die mit SELECT/WITH beginnen)
    python 00_tools/sql_check.py --db schema.sql --query a.sql --expect erwartet.csv

Exit-Code 1, sobald ein FEHLER gefunden wurde oder eine Abfrage nicht läuft.
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import csv
import re
import sqlite3
import sys
from pathlib import Path

KEYWORDS = {
    "select", "from", "where", "join", "inner", "left", "right", "outer", "on", "group", "by",
    "having", "order", "as", "and", "or", "not", "in", "exists", "is", "null", "distinct",
    "union", "intersect", "except", "count", "sum", "avg", "min", "max", "asc", "desc",
    "between", "like", "all", "any", "case", "when", "then", "else", "end", "natural", "cross",
    "with", "limit",
}


def strip_literals(sql: str) -> str:
    """Kommentare entfernen und '...'-Literale leeren, damit die Regeln nicht darin anschlagen."""
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def connect(db_sql: str) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    if hasattr(sqlite3, "SQLITE_DBCONFIG_DQS_DML"):  # Python >= 3.12: "Text" nicht als String zulassen
        con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, False)
        con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DDL, False)
    # Nur im Arbeitsspeicher: ATTACH und VACUUM INTO könnten sonst Dateien auf dem Rechner anlegen oder ändern.
    con.set_authorizer(lambda aktion, *_: sqlite3.SQLITE_DENY if aktion == sqlite3.SQLITE_ATTACH else sqlite3.SQLITE_OK)
    try:
        con.executescript(db_sql)
    except sqlite3.Error as e:
        sys.exit(f"Testdatenbank nicht ladbar: {e} (ATTACH und VACUUM INTO sind gesperrt)")
    return con


def schema_info(con: sqlite3.Connection) -> tuple[set[str], set[str]]:
    tables = {r[0].lower() for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    cols: set[str] = set()
    for t in tables:
        cols |= {r[1].lower() for r in con.execute(f"PRAGMA table_info('{t}')")}
    return tables, cols


def lint(sql: str, tables: set[str], cols: set[str]) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    s = strip_literals(sql)
    low = s.lower()

    # 1) Doppelte Anführungszeichen
    for m in re.finditer(r'"([^"]*)"', s):
        findings.append(("FEHLER", f'"{m.group(1)}" – Literale in einfache Anführungszeichen: \'{m.group(1)}\''))

    # 2) Spaltenalias im HAVING
    aliases = {a.lower() for a in re.findall(r"\bas\s+([A-Za-z_]\w*)", s, flags=re.I)}
    from_aliases: set[str] = set()
    for m in re.finditer(r"\b(?:from|join)\s+([A-Za-z_]\w*)(?:\s+(?:as\s+)?([A-Za-z_]\w*))?", s, flags=re.I):
        if m.group(2) and m.group(2).lower() not in KEYWORDS:
            from_aliases.add(m.group(2).lower())
    for m in re.finditer(r"\bhaving\b(.*?)(?=\border\s+by\b|\bunion\b|\bintersect\b|\bexcept\b|\)|;|$)",
                         low, flags=re.S):
        used = set(re.findall(r"\b[a-z_]\w*\b", m.group(1)))
        for a in sorted((aliases - from_aliases) & used):
            findings.append(("FEHLER", f"Spaltenalias '{a}' im HAVING – Aggregat ausschreiben, z. B. COUNT(*) > 3"))

    # 3) Präfixe Tabelle.Spalte
    valid_prefix = tables | from_aliases
    for m in re.finditer(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b", s):
        a, b = m.group(1).lower(), m.group(2).lower()
        if a not in valid_prefix:
            if b in tables:
                findings.append(("FEHLER", f"{m.group(0)} – Präfix verdreht? Richtig: {m.group(2)}.{m.group(1)}"))
            else:
                findings.append(("FEHLER", f"{m.group(0)} – unbekannter Tabellenname/Alias '{m.group(1)}'"))

    # 4) Unqualifizierte Spalten bei mehreren Tabellen
    n_tables = len(re.findall(r"\b(?:from|join)\s+[A-Za-z_]", low))
    from_lists = re.findall(r"\bfrom\s+([^;]*?)(?=\bwhere\b|\bgroup\b|\border\b|\bhaving\b|\)|;|$)", low, flags=re.S)
    if any("," in fl or " join " in f" {fl} " for fl in from_lists) or n_tables > 1:
        bare = set()
        for m in re.finditer(r"(?<![.\w])([a-z_]\w*)\b(?!\s*\.)(?!\s*\()", low):
            w = m.group(1)
            if w in cols and w not in KEYWORDS and w not in aliases:
                bare.add(w)
        if bare:
            findings.append(("HINWEIS", "Mehrere Tabellen, aber Spalten ohne Präfix: "
                             + ", ".join(sorted(bare)) + " – Kursstil: Tabelle.Spalte"))

    # 5) Nicht-Standard-Konstrukte
    if "!=" in s:
        findings.append(("HINWEIS", "'!=' ist kein Standard-SQL – '<>' verwenden"))
    if re.search(r"\blimit\b", low):
        findings.append(("HINWEIS", "LIMIT ist kein Standard-SQL (im Kurs vermeiden)"))
    if re.search(r"=\s*null\b|<>\s*null\b", low):
        findings.append(("FEHLER", "Vergleich mit NULL – IS NULL / IS NOT NULL verwenden"))
    return findings


def extract_md_queries(md: str) -> list[str]:
    blocks = re.findall(r"```sql\s*\n(.*?)```", md, flags=re.S | re.I)
    return [b.strip() for b in blocks if re.match(r"\s*(select|with)\b", b, flags=re.I)]


def check(con, sql: str, label: str, expect: Path | None) -> bool:
    tables, cols = schema_info(con)
    ok = True
    print(f"\n=== {label} ===\n{sql.strip()}\n")
    for level, msg in lint(sql, tables, cols):
        print(f"  [{level}] {msg}")
        ok &= level != "FEHLER"
    try:
        cur = con.execute(sql)
        head = [d[0] for d in cur.description]
        rows = cur.fetchall()
        print(f"  Ergebnis ({len(rows)} Zeilen): {head}")
        for r in rows[:15]:
            print("   ", r)
        if expect:
            with expect.open(encoding="utf-8") as f:
                exp = [tuple(r) for r in csv.reader(f)][1:]
            got = [tuple(str(v) for v in r) for r in rows]
            ordered = re.search(r"\border\s+by\b", sql, flags=re.I)
            same = got == exp if ordered else sorted(got) == sorted(exp)
            print("  Erwartung:", "OK" if same else f"ABWEICHUNG – erwartet {exp}")
            ok &= same
    except sqlite3.Error as e:
        print(f"  [FEHLER] Ausführung: {e}")
        ok = False
    print("  =>", "BESTANDEN" if ok else "NICHT BESTANDEN")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(description="SQL-Stil + Ausführung prüfen")
    ap.add_argument("--db", required=True, help="SQL-Datei mit CREATE TABLE + INSERT")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--query", help="SQL-Datei mit einer Abfrage")
    g.add_argument("--md", help="Markdown-Datei (z. B. loesung.md) mit ```sql-Blöcken")
    ap.add_argument("--expect", help="CSV mit Kopfzeile = erwartetes Ergebnis (nur mit --query)")
    a = ap.parse_args()

    con = connect(Path(a.db).read_text(encoding="utf-8"))
    if a.query:
        queries = [(Path(a.query).read_text(encoding="utf-8").strip().rstrip(";"), a.query)]
    else:
        qs = extract_md_queries(Path(a.md).read_text(encoding="utf-8"))
        queries = [(q.rstrip(";"), f"{a.md} – Block {i}") for i, q in enumerate(qs, 1)]
    if not queries:
        sys.exit("Keine Abfragen gefunden.")
    results = [check(con, q, label, Path(a.expect) if a.expect else None) for q, label in queries]
    print(f"\n{sum(results)}/{len(results)} Abfragen bestanden.")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
