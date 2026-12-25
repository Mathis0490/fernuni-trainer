#!/usr/bin/env python3
"""Zentraler Loader für semester_config.json im FernUni-Trainer-Template."""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import json
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "semester_config.json"


def load_semester_config(path: Path | None = None) -> dict[str, Any]:
    """Liest semester_config.json und ergänzt aufgelöste Pfade & Datumsobjekte."""
    cfg_path = path or CONFIG_PATH
    if not cfg_path.is_file():
        raise FileNotFoundError(f"semester_config.json nicht gefunden: {cfg_path}")
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    modules_list: list[dict[str, Any]] = []
    modules_by_code: dict[str, dict[str, Any]] = {}

    for m in raw.get("modules", []):
        code = str(m["code"]).strip()
        folder = str(m.get("folder") or f"{code}_{m.get('short', 'Modul')}").strip()
        exam_str = str(m.get("exam_date") or date.today().isoformat()).strip()
        entry = {
            **m,
            "code": code,
            "short": str(m.get("short") or code).strip(),
            "folder": folder,
            "dir": ROOT / folder,
            "name": str(m.get("name") or code).strip(),
            "exam": date.fromisoformat(exam_str),
            "exam_date": exam_str,
            "exam_points": int(m.get("exam_points", 50)),
            "exam_minutes": int(m.get("exam_minutes", 60)),
            "has_glossar": bool(m.get("has_glossar", False)),
            "parts": list(m.get("parts") or []),
            "holdout_exams": list(m.get("holdout_exams") or []),
        }
        modules_list.append(entry)
        modules_by_code[code] = entry

    return {
        "semester": str(raw.get("semester") or "Semester").strip(),
        "holdout_unlock_date": str(raw.get("holdout_unlock_date") or "").strip(),
        "tresor": str(raw.get("tresor") or "~/fernuni_tresor").strip(),
        "max_bloecke_pro_tag": int(raw.get("max_bloecke_pro_tag") or 3),
        "milestones": list(raw.get("milestones") or []),
        "wochenplan": sorted(raw.get("wochenplan") or [], key=lambda p: str(p["bis"])),
        "modules_list": modules_list,
        "modules": modules_by_code,
    }
