#!/usr/bin/env python3
"""Zentraler Loader für semester_config.json. Alle Werkzeuge kennen Module, Teile und Themen-IDs nur von hier."""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from md_tabellen import bereich, parse_md_table

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "semester_config.json"
ID_RE = re.compile(r"[A-Za-z]+\d+")

# Auswahl der Werkzeuge (Feld `werkzeuge` in semester_config.json). null = noch nicht gefragt.
WERKZEUGE_STANDARD: dict[str, Any] = {"dashboard": "gross", "telegram_bot": False, "server": False}


def lade_rohdaten(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or CONFIG_PATH
    if not cfg_path.is_file():
        raise FileNotFoundError(f"semester_config.json nicht gefunden: {cfg_path}")
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def schreibe_rohdaten(raw: dict[str, Any], path: Path | None = None) -> None:
    (path or CONFIG_PATH).write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def teil_kurz(part: dict[str, Any]) -> str:
    """Kurzname eines Klausurteils: Feld `kurz`, sonst der Text in Klammern („Teil A (DB)“ → „DB“), sonst `label`."""
    if part.get("kurz"):
        return str(part["kurz"])
    label = str(part.get("label") or part.get("column") or "").strip()
    m = re.search(r"\(([^()]+)\)\s*$", label)
    return m.group(1).strip() if m else label


def _teile(parts: list[dict[str, Any]], exam_points: int) -> list[dict[str, Any]]:
    out = []
    for p in parts:
        column = str(p.get("column") or p.get("label") or "").strip()
        out.append({
            **p,
            "column": column,
            "label": str(p.get("label") or column).strip(),
            "kurz": teil_kurz(p),
            "ids": [str(x).strip() for x in (p.get("ids") or []) if str(x).strip()],
            "punkte": float(p.get("punkte") or exam_points / len(parts)),
            "hurdle_pct": p.get("hurdle_pct"),
        })
    return out


def load_semester_config(path: Path | None = None) -> dict[str, Any]:
    """Liest semester_config.json und ergänzt aufgelöste Pfade & Datumsobjekte. Unbekannte Felder bleiben erhalten."""
    raw = lade_rohdaten(path)
    modules_list: list[dict[str, Any]] = []

    for i, m in enumerate(raw.get("modules", [])):
        code = str(m["code"]).strip()
        folder = str(m.get("folder") or f"{code}_{m.get('short', 'Modul')}").strip()
        exam_str = str(m.get("exam_date") or date.today().isoformat()).strip()
        points = int(m.get("exam_points") or 50)
        modules_list.append({
            **m,
            "index": i,
            "code": code,
            "short": str(m.get("short") or code).strip(),
            "folder": folder,
            "dir": ROOT / folder,
            "name": str(m.get("name") or code).strip(),
            "exam": date.fromisoformat(exam_str),
            "exam_date": exam_str,
            "exam_points": points,
            "exam_minutes": int(m.get("exam_minutes") or 60),
            "has_glossar": bool(m.get("has_glossar", False)),
            "parts": _teile(list(m.get("parts") or []), points),
            "holdout_exams": list(m.get("holdout_exams") or []),
            "voraussetzungen": list(m.get("voraussetzungen") or []),
        })

    return {
        **raw,
        "semester": str(raw.get("semester") or "Semester").strip(),
        "holdout_unlock_date": str(raw.get("holdout_unlock_date") or "").strip(),
        "tresor": str(raw.get("tresor") or "~/fernuni_tresor").strip(),
        "holdout_suchpfade": list(raw.get("holdout_suchpfade") or []),
        "max_bloecke_pro_tag": int(raw.get("max_bloecke_pro_tag") or 3),
        "sitzt_pct": int(raw.get("sitzt_pct") or 85),
        "milestones": list(raw.get("milestones") or []),
        "wochenplan": sorted(raw.get("wochenplan") or [], key=lambda p: str(p["bis"])),
        "werkzeuge": {**WERKZEUGE_STANDARD, **(raw.get("werkzeuge") or {})},
        "werkzeuge_gefragt": bool(raw.get("werkzeuge")),
        "modules_list": modules_list,
        "modules": {m["code"]: m for m in modules_list},
    }


# ------------------------------------------------------------------ Themen-IDs
def themen_zeilen(mod: dict[str, Any]) -> list[dict[str, str]]:
    """Zeilen aus <Modul>/01_status/themen_status.md, die eine Themen-ID haben."""
    return [r for r in parse_md_table(mod["dir"] / "01_status" / "themen_status.md")
            if ID_RE.fullmatch((r.get("ID") or "").strip())]


def themen_muster(mods: list[dict[str, Any]]) -> re.Pattern[str]:
    """Findet genau die Themen-IDs, die in themen_status.md stehen (nicht K01, W02, L03 oder Fehler-IDs)."""
    ids = {r["ID"].strip() for m in mods for r in themen_zeilen(m)}
    if not ids:
        return re.compile(r"(?!)")  # passt nie
    return re.compile(r"\b(" + "|".join(sorted(map(re.escape, ids), key=lambda s: (-len(s), s))) + r")\b")


def teil_von_id(mod: dict[str, Any], tid: str, row: dict[str, str] | None = None) -> str:
    """Kurzname des Klausurteils, zu dem ein Thema gehört, oder "" (keine Teile / nicht zuzuordnen).

    1. `ids` am Teil in semester_config.json: Buchstaben-Vorsilbe („DB“) oder einzelne ID („KE4“).
    2. sonst die Spalte Bereich/Teil in themen_status.md, wenn dort Kurzname, label oder Spaltenname steht."""
    if not mod["parts"]:
        return ""
    vorsilbe = re.match(r"[A-Za-z]*", tid).group(0)
    for p in mod["parts"]:
        if tid in p["ids"] or vorsilbe in p["ids"]:
            return p["kurz"]
    if row is None:
        row = next((r for r in themen_zeilen(mod) if r["ID"].strip() == tid), None)
    b = bereich(row or {}).lower()
    for p in mod["parts"]:
        if b and b in (p["kurz"].lower(), p["label"].lower(), p["column"].lower()):
            return p["kurz"]
    return ""
