#!/usr/bin/env python3
"""
uni_bot.py – Telegram-Bot zum FernUni-Trainer (freiwillig, Auswahl `werkzeuge.telegram_bot`).

Liest Module, Fehlerlog, Karten, Glossar und Prognose aus diesem Ordner und fragt unterwegs ab: Schwächen,
2-Minuten-Quiz, 30-Sekunden-Fallen, Definitionen, Tages-Impulse. Keine Zusatzpakete.
Der Bot antwortet nur, solange er läuft (dieser Rechner an oder auf einem Server). Die Nachrichten laufen über Telegram.

Aufruf:
    .venv/bin/python 00_tools/uni_bot.py --einrichten   # einmalig: Token eingeben, Bot testen
    .venv/bin/python 00_tools/uni_bot.py                # Bot starten (beenden mit Strg+C)
    .venv/bin/python 00_tools/uni_bot.py --selftest     # Test ohne Telegram
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe)

import argparse
import getpass
import hashlib
import html
import json
import os
import random
import re
import secrets
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]

import stats
from config_loader import ROOT, load_semester_config
from md_tabellen import bereich, falle, parse_archive_table, parse_md_table, spalte

TOOLS_DIR = Path(__file__).resolve().parent

STATE_PATH = ROOT / "data" / "bot_state.json"
DRIVE_CONFIG_PATH = TOOLS_DIR / "drive_config.json"
ENV_PATH = ROOT / "data" / "bot.env"
SYMBOLE = ("📘", "📗", "📙", "📕", "📓", "📔")

DEFAULT_SLOTS = ["07:30", "12:30", "17:00"]
BOX_INTERVALS_SEC = [4 * 3600, 86400, 3 * 86400, 7 * 86400, 14 * 86400]
CLOZE_RE = re.compile(r"\{\{(?:c\d+::)?(.*?)(?:::(.*?))?\}\}")
INLINE_TOKEN_RE = re.compile(
    r"(`[^`\n]+`|\*\*[^*\n]+\*\*|<u>[^<\n]+</u>|\{\{[^}\n]+\}\})"
)


# ------------------------------------------------------------------ Module aus semester_config.json
def module() -> list[dict[str, Any]]:
    return load_semester_config()["modules_list"]


def codes(modul: str = "all") -> list[str]:
    alle = [m["code"] for m in module()]
    return [modul] if modul in alle else alle


def modul_wahl(eingabe: str) -> str:
    """Modulnummer oder Kurzname → Modulnummer, alles andere → „all“."""
    e = (eingabe or "").strip().lower()
    return next((m["code"] for m in module() if e and e in (m["code"].lower(), m["short"].lower())), "all")


def symbol(code: str) -> str:
    alle = [m["code"] for m in module()]
    return SYMBOLE[alle.index(code) % len(SYMBOLE)] if code in alle else "📘"


def modul_tasten(cb: str, text: str = "{s} {c}") -> list[list[dict[str, str]]]:
    """Je Modul eine Taste, höchstens 3 pro Reihe; bei nur einem Modul keine."""
    alle = codes()
    tasten = [_btn(text.format(s=symbol(c), c=c), f"{cb}:{c}") for c in alle] if len(alle) > 1 else []
    return [tasten[i : i + 3] for i in range(0, len(tasten), 3)]


def fehler_ids(mod: dict[str, Any]) -> set[str]:
    log = mod["dir"] / "01_status" / "fehlerlog.md"
    return {i for r in parse_md_table(log) + parse_archive_table(log) if (i := (r.get("ID") or "").strip())}


def get_berlin_tz() -> Any:
    if ZoneInfo is not None:
        try:
            return ZoneInfo("Europe/Berlin")
        except ZoneInfoNotFoundError:
            pass
    return datetime.now().astimezone().tzinfo or timezone(timedelta(hours=1))  # Windows ohne Zeitzonen-Daten: Uhr des Rechners


TZ = get_berlin_tz()


def now_berlin() -> datetime:
    return datetime.now(TZ)


def _strip_cloze_markup(text: str) -> str:
    return CLOZE_RE.sub(lambda m: m.group(1).strip(), text)


def md_to_tg_html(text: str) -> str:
    """Konvertiert Inline-Markdown sicher in valides Telegram-HTML."""
    if not text:
        return ""
    out: list[str] = []
    pos = 0
    for m in INLINE_TOKEN_RE.finditer(text):
        if m.start() > pos:
            out.append(html.escape(text[pos : m.start()]))
        tok = m.group(0)
        if tok.startswith("`") and tok.endswith("`"):
            inner = _strip_cloze_markup(tok[1:-1]).replace("<u>", "").replace("</u>", "")
            out.append(f"<code>{html.escape(inner)}</code>")
        elif tok.startswith("**") and tok.endswith("**"):
            inner = _strip_cloze_markup(tok[2:-2]).replace("<u>", "").replace("</u>", "")
            out.append(f"<b>{html.escape(inner)}</b>")
        elif tok.startswith("<u>") and tok.endswith("</u>"):
            inner = _strip_cloze_markup(tok[3:-4])
            out.append(f"<u>{html.escape(inner)}</u>")
        elif tok.startswith("{{") and tok.endswith("}}"):
            inner = _strip_cloze_markup(tok)
            out.append(f"<b>{html.escape(inner)}</b>")
        pos = m.end()
    if pos < len(text):
        out.append(html.escape(text[pos:]))
    return "".join(out)


def split_telegram_text(text: str, max_len: int = 3900) -> list[str]:
    """Teilt lange Nachrichten sauber an Zeilenumbrüchen."""
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for line in text.splitlines(keepends=True):
        if len(line) > max_len:
            if cur:
                chunks.append("".join(cur).rstrip())
                cur, cur_len = [], 0
            for i in range(0, len(line), max_len):
                chunks.append(line[i : i + max_len])
            continue
        if cur_len + len(line) > max_len and cur:
            chunks.append("".join(cur).rstrip())
            cur, cur_len = [], 0
        cur.append(line)
        cur_len += len(line)
    if cur:
        chunks.append("".join(cur).rstrip())
    return chunks


def _card_id(modul: str, question: str) -> str:
    return hashlib.sha1(f"{modul}|{question}".encode("utf-8")).hexdigest()[:8]


def _norm_question(q: str) -> str:
    s = re.sub(r"[`*_]", "", q)
    return re.sub(r"\s+", " ", s).strip().lower()


def parse_remnote_export(path: Path, modul: str) -> list[dict[str, Any]]:
    """Liest alle RemNote-Kartenformate (>>, >>>/===, >>1., Cloze) aus remnote_export.md."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    ids = next((fehler_ids(m) for m in module() if m["code"] == modul), set())
    cards: list[dict[str, Any]] = []
    started = False
    topic = ""
    error_ids: list[str] = []

    i = 0
    while i < len(lines):
        raw = lines[i]
        if not started:
            if raw.startswith("- Modul "):
                started = True
            else:
                i += 1
                continue

        if raw.startswith("- Modul "):
            topic = ""
            error_ids = []
            i += 1
            continue

        if raw.startswith("  - ") and not raw.startswith("    "):
            topic_line = raw[4:].strip()
            error_ids = [w for w in re.findall(r"\w+", topic_line) if w in ids]
            topic = topic_line.split("·")[0].strip()
            i += 1
            continue

        if raw.startswith("    - ") and not raw.startswith("      "):
            entry = raw[6:].strip()
            children: list[str] = []
            j = i + 1
            while j < len(lines) and (lines[j].startswith("      - ") or not lines[j].strip()):
                if lines[j].startswith("      - "):
                    children.append(lines[j][8:].strip())
                j += 1

            q, a = "", ""
            if entry.endswith(">>>") or entry.endswith("==="):
                q = entry[:-3].strip()
                a = "\n".join(f"• {c}" for c in children)
            elif entry.endswith(">>1."):
                q = entry[:-4].strip()
                a = "\n".join(f"{idx}. {c}" for idx, c in enumerate(children, 1))
            elif ">>" in entry:
                q_part, a_part = entry.split(">>", 1)
                q, a = q_part.strip(), a_part.strip()
                if children and not a:
                    a = "\n".join(f"• {c}" for c in children)
            elif "{{" in entry and "}}" in entry:
                q = CLOZE_RE.sub("[ _____ ]", entry).strip()
                a = entry.strip()

            if q and a:
                cards.append(
                    {
                        "id": _card_id(modul, q),
                        "modul": modul,
                        "topic": topic or modul,
                        "error_ids": list(dict.fromkeys(error_ids)),
                        "question": q,
                        "answer": a,
                        "source": "remnote",
                    }
                )
            i = j
            continue

        i += 1
    return cards


def load_glossar() -> list[dict[str, str]]:
    """Liest <Modul>/04_quellen/glossar.md aller Module mit exaktem Wortlaut und Fundstelle."""
    entries: list[dict[str, str]] = []
    for m in module():
        for r in parse_md_table(m["dir"] / "04_quellen" / "glossar.md"):
            begriff, definition = spalte(r, "Begriff"), spalte(r, "Definition*")
            if begriff and definition:
                entries.append({"modul": m["code"], "begriff": begriff, "definition": definition,
                                "fundstelle": spalte(r, "Fundstelle*"), "abgrenzung": spalte(r, "Abgrenzung*")})
    return entries


def glossar_to_cards(entries: list[dict[str, str]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for e in entries:
        q = f"Definiere **{e['begriff']}** im Wortlaut des Skripts" + (f" ({e['fundstelle']})." if e["fundstelle"] else ".")
        ans = e["definition"]
        if e["abgrenzung"]:
            ans += f"\nAbgrenzung: {e['abgrenzung']}"
        cards.append(
            {
                "id": _card_id(e["modul"], q),
                "modul": e["modul"],
                "topic": f"Glossar · {e['fundstelle']}",
                "error_ids": [],
                "question": q,
                "answer": ans,
                "source": "glossar",
            }
        )
    return cards


def load_all_cards() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Lädt und dedupliziert alle RemNote- und Glossar-Karten."""
    raw_cards: list[dict[str, Any]] = []
    for m in module():
        raw_cards.extend(parse_remnote_export(m["dir"] / "03_nacharbeit" / "remnote_export.md", m["code"]))
    raw_cards.extend(glossar_to_cards(load_glossar()))

    dedup: dict[tuple[str, str], dict[str, Any]] = {}
    for c in raw_cards:
        key = (c["modul"], _norm_question(c["question"]))
        if key in dedup:
            merged_errs = list(dict.fromkeys(dedup[key]["error_ids"] + c["error_ids"]))
            dedup[key] = {**c, "error_ids": merged_errs}
        else:
            dedup[key] = c

    cards = list(dedup.values())
    by_id = {c["id"]: c for c in cards}
    return cards, by_id


def load_drive_url() -> str:
    try:
        cfg = json.loads(DRIVE_CONFIG_PATH.read_text(encoding="utf-8"))
        url = str(cfg.get("jetzt_drucken_url") or "")
        return url if url.startswith("https://") and "HIER_" not in url else ""
    except (OSError, json.JSONDecodeError):
        return ""


def env_wert(name: str) -> str:
    """Wert aus der Umgebung, sonst aus data/bot.env (steht in .gitignore)."""
    if os.environ.get(name, "").strip():
        return os.environ[name].strip()
    if ENV_PATH.is_file():
        for zeile in ENV_PATH.read_text(encoding="utf-8").splitlines():
            k, _, v = zeile.partition("=")
            if k.strip() == name:
                return v.strip().strip("\"'")
    return ""


def default_state(env_chat_id: int | None = None) -> dict[str, Any]:
    return {
        "chat_id": env_chat_id,
        "kopplungscode": "",
        "last_update_id": None,
        "schedule": {
            "enabled": True,
            "times": list(DEFAULT_SLOTS),
            "weekdays_only": False,
            "last_sent": {},
        },
        "cards": {},
        "daily": {},
        "last_cid": None,
    }


def load_state(path: Path = STATE_PATH) -> dict[str, Any]:
    env_cid_raw = env_wert("TELEGRAM_CHAT_ID").strip()
    env_cid = int(env_cid_raw) if env_cid_raw.lstrip("-").isdigit() else None
    base = default_state(env_cid)
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                base.update({k: v for k, v in loaded.items() if k in base})
                if isinstance(loaded.get("schedule"), dict):
                    sched = default_state()["schedule"]
                    sched.update(loaded["schedule"])
                    base["schedule"] = sched
        except (OSError, json.JSONDecodeError):
            pass
    if env_cid is not None:
        base["chat_id"] = env_cid
    return base


def save_state(state: dict[str, Any], path: Path = STATE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _stand_rank(stand: str) -> int:
    m = re.match(r"^(\d+)/3", (stand or "").strip())
    return int(m.group(1)) if m else 9


def _error_sort_key(item: dict[str, Any]) -> tuple[int, str, str]:
    stand_r = _stand_rank(str(item.get("Stand") or ""))
    checked = str(item.get("Zuletzt geprüft") or "").strip()
    checked_key = "0000-00-00" if checked in ("", "-", "–") else checked
    return (stand_r, checked_key, str(item.get("ID") or ""))


def _collect_open_errors(data: dict[str, Any], modul: str = "all") -> list[dict[str, Any]]:
    mods = codes(modul)
    items: list[dict[str, Any]] = []
    for code in mods:
        for row in data["modules"][code]["fehler_open"]:
            items.append(
                {
                    "modul": code,
                    "id": (row.get("ID") or "").strip(),
                    "area": bereich(row),
                    "thema": (row.get("Thema") or "").strip(),
                    "text": falle(row),
                    "stand": (row.get("Stand") or "0/3").strip(),
                    "checked": (row.get("Zuletzt geprüft") or "-").strip(),
                    "_sort": _error_sort_key(row),
                }
            )
    items.sort(key=lambda x: x["_sort"])
    return items


def _untested_topics(data: dict[str, Any]) -> dict[str, list[str]]:
    res: dict[str, list[str]] = {code: [] for code in codes()}
    for code in res:
        for t in data["modules"][code]["themen"]:
            st = (t.get("Status") or "").strip().lower()
            practiced = (t.get("Zuletzt geübt") or "").strip()
            if st == "im aufbau" and practiced in ("", "-", "–"):
                res[code].append(str(t.get("ID") or ""))
    return res


def _short(text: str, limit: int = 165) -> str:
    s = re.sub(r"\s+", " ", text).strip()
    if len(s) <= limit:
        return s
    return s[: limit - 1].rstrip(" ,;:") + "…"


def _btn(text: str, cb: str) -> dict[str, str]:
    return {"text": text, "callback_data": cb[:64]}


def _url_btn(text: str, url: str) -> dict[str, str]:
    return {"text": text, "url": url}


def _countdown(data: dict[str, Any], einheit: str = "noch <b>{} Tage</b>") -> str:
    teile = [f"{html.escape(c)} " + einheit.format(m["days_left"]) for c, m in data["modules"].items() if m["days_left"] >= 0]
    return " · ".join(teile) or "alle Klausuren geschrieben"


def _reihum(data: dict[str, Any], anzahl: int) -> list[dict[str, Any]]:
    """Die wichtigsten offenen Fehler, reihum aus allen Modulen."""
    listen = [_collect_open_errors(data, c) for c in codes()]
    gemischt = [l[i] for i in range(anzahl) for l in listen if i < len(l)][:anzahl]
    return sorted(gemischt, key=lambda e: codes().index(e["modul"]))


def render_arbeit(modul: str = "all") -> tuple[str, dict[str, Any]]:
    data = stats.collect_stats()
    drive_url = load_drive_url()
    if modul in codes():
        lines = [f"🎯 <b>Deine Schwächen · {html.escape(modul)} ({html.escape(data['modules'][modul]['short'])})</b>"]
        picks, quiz_flt = _collect_open_errors(data, modul)[:5], modul
    else:
        lines = ["🎯 <b>Deine Schwächen für unterwegs (15 Min. / Pausen)</b>"]
        picks, quiz_flt = _reihum(data, 5), "weak"

    lines.append("")
    if not picks:
        lines.append("🎉 Aktuell keine offenen Fehlerlog-Einträge.")
    for e in picks:
        lines.append(
            f"• <b>{html.escape(e['modul'])} · {html.escape(e['id'])}</b> "
            f"({html.escape(e['thema'])}, <code>{html.escape(e['stand'])}</code>)\n"
            f"  ↳ {md_to_tg_html(_short(e['text'], 165))}"
        )

    lines.append("")
    offen = []
    for code, ids in _untested_topics(data).items():
        if ids and modul in ("all", code):
            mehr = f" (+{len(ids) - 6})" if len(ids) > 6 else ""
            offen.append(f"{html.escape(code)}: <code>{html.escape(', '.join(ids[:6]) + mehr)}</code>")
    if offen:
        lines.append("🔎 <b>Noch nie geübt oder geprüft:</b> " + " · ".join(offen))
    if len(codes()) > 1:
        lines.append(f"🔄 <b>Nächstes Modul im Klausur-Takt:</b> <b>{html.escape(data['next_module']['code'])}</b>")
    geplant = [f"{c} {e['nr']} ({e['machen_am'] or e['datum']})"
               for c, m in data["modules"].items() for e in m.get("planned_exams", [])]
    if geplant:
        lines.append("📝 <b>Bereit zum Schreiben:</b> " + html.escape(", ".join(geplant)))
    lines.append("⏳ <b>Bis zur Klausur:</b> " + _countdown(data))
    if drive_url:
        lines.append(f'🖨️ <a href="{html.escape(drive_url)}">Google Drive · 00_JETZT_DRUCKEN</a>')

    kb_rows = [
        [_btn("🧠 Quiz zu Schwächen", f"quiz:{quiz_flt}"), _btn("⚡ 30-Sek.-Falle", f"falle:{modul}")],
        *modul_tasten("cmd:arbeit"),
        [_btn("📓 Als KI-Prompt", f"cmd:notebook:{modul}"), _btn("⏰ Push-Plan", "cmd:plan")],
    ]
    return "\n".join(lines), {"inline_keyboard": kb_rows}


NOTEBOOK_MAX_PROMPT = 3500  # Platz für Kopfzeilen; Telegram-Limit 4096 Zeichen


def _plain(text: str) -> str:
    """Markdown/Cloze-Reste für einen Klartext-Prompt entfernen."""
    s = _strip_cloze_markup(text)
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"<u>(.+?)</u>", r"\1", s)
    return s.replace("`", "")


def build_notebook_prompt(data: dict[str, Any], modul: str) -> str:
    """Kopierfertiger Prompt für NotebookLM oder eine andere KI mit den offenen Schwachstellen eines Moduls."""
    m = data["modules"][modul]
    errors = _collect_open_errors(data, modul)
    results = " · ".join(
        f"{k.get('Nr')} {k.get('Prozent')}" for k in m["klausuren"] if k.get("Prozent")
    ) or "noch keine"

    def _compose(limit: int) -> str:
        head = [
            f"Du bist mein Tutor für das FernUni-Modul {modul} {m['name']}. "
            f"Meine Klausur ist am {m['exam_display']} (noch {m['days_left']} Tage).",
            "Nutze ausschließlich die Quellen dieses Notebooks und gib zu jeder Aussage die "
            "Fundstelle an (Kurseinheit/Kapitel/Seite). Steht etwas nicht in den Quellen, "
            "schreib „nicht in den Quellen gefunden“, statt zu raten.",
            "",
            f"Ergebnisse meiner Übungsklausuren: {results}.",
        ]
        teile = (m.get("prognose") or {}).get("teile") or {}
        if teile:
            head.append("Prognose je Klausurteil: " + " · ".join(
                f"{k}: {_komma(v['pct'])} %" + (f" (Hürde {v['huerde']} %)" if v.get("huerde") else "")
                for k, v in teile.items()) + ".")
        head += ["", "Diese Schwachstellen kosten mich aktuell Punkte:"]
        body = [
            f"{i}. [{e['area']} · {e['thema']}] {_short(_plain(e['text']), limit)}"
            for i, e in enumerate(errors, 1)
        ]
        tail = [
            "",
            "So lernst du mit mir (WICHTIG – kein langer Monolog!):",
            "1. Immer nur 1 Schwachstelle gleichzeitig – niemals alle auf einmal abarbeiten.",
            "2. Zeige zuerst eine ganz kurze Themen-Auswahl (nummeriert, wichtigstes Klausurgewicht zuerst) "
            "und frage, ob wir mit Nr. 1 starten oder ich eine andere Nummer wählen möchte.",
            "3. Gehe beim gewählten Thema in genau 4 kurzen Schritten vor:",
            "   a) Einfach erklärt (max. 3 Sätze Alltagsdeutsch / Bild, ohne Vorwissen).",
            "   b) Prüfungs-Wortlaut aus der Quelle (mit Fundstelle) + 3–4 Pflicht-Schlüsselwörter.",
            "   c) Anti-Fallen-Merksatz gegen genau meinen Fehler aus der Liste oben.",
            "   d) Sofort-Test: Stelle mir GENAU 1 kurze Frage (OHNE Lösung!) und warte auf meine Antwort.",
            "4. Wenn ich antworte: Bewerte streng nach Klausurmaßstab (was saß, welche Schlüsselwörter "
            "fehlten?), gib ggf. einen kurzen Tipp und lass mich nachbessern, bevor wir weitergehen.",
            "5. Bei Rechen-, SQL-, Pseudocode- oder Diagramm-Themen: erst 1 winziges Beispiel Schritt "
            "für Schritt vorrechnen, dann 1 Lückenaufgabe, dann erst 1 freie Mini-Aufgabe.",
            "6. Diagramme: Wo ein Bild hilft (Modell, Schichten, Ablauf, Vergleich), zeichne in Schritt a) ein kleines Textdiagramm "
            "in einem Codeblock (max. 40 Zeichen breit, fürs Handy) in der Notation meiner Quellen. "
            "Bei Schritt d) kein Lösungsdiagramm zeigen.",
            "Formuliere kurz, direkt und prüfungsnah.",
        ]
        return "\n".join(head + body + tail)

    if not errors:
        return ""
    for limit in (240, 180, 140, 100, 75, 55):
        prompt = _compose(limit)
        if len(prompt) <= NOTEBOOK_MAX_PROMPT:
            return prompt
    return prompt


def render_notebook(modul: str = "all") -> list[tuple[str, dict[str, Any]]]:
    """Je Modul eine Nachricht mit dem Prompt als kopierbarem Codeblock."""
    data = stats.collect_stats()
    mods = codes(modul)
    out: list[tuple[str, dict[str, Any]]] = []
    for code in mods:
        prompt = build_notebook_prompt(data, code)
        if not prompt:
            out.append((f"📓 <b>{code}</b>: 🎉 keine offenen Fehlerlog-Einträge – kein Schwächen-Prompt nötig.", {}))
            continue
        n = len(_collect_open_errors(data, code))
        txt = (
            f"📓 <b>KI-Prompt (NotebookLM o. Ä.) · {code}</b> ({n} Schwachstellen)\n"
            f"<i>Antippen zum Kopieren, dann im Notebook mit deinen {code}-Quellen einfügen.</i>\n\n"
            f"<pre>{html.escape(prompt)}</pre>"
        )
        kb = {"inline_keyboard": [[_btn("🎯 Schwächen", f"cmd:arbeit:{code}")]]}
        out.append((txt, kb))
    return out


def _komma(v: float | None, nk: int = 1) -> str:
    return "–" if v is None else f"{v:.{nk}f}".replace(".", ",")


def _stats_frisch() -> dict[str, Any]:
    """collect_stats() mit neu gerechneter Prognose (stats.py merkt sie sich sonst bis zum Neustart)."""
    stats._PROGNOSE_CACHE.clear()
    return stats.collect_stats()


THEMEN_KURZ = 5  # Themen je Modul in der Übersicht, mit Modulnummer kommen alle


def render_themen(modul: str = "all") -> tuple[str, dict[str, Any]]:
    """„Welche Themen zuerst?“ wie im Dashboard: Balkenlänge = Punkte in der Klausur, gefüllt = heutige Prognose."""
    data = _stats_frisch()
    lines = ["📋 <b>Welche Themen zuerst?</b>", "<i>▰ holst du heute etwa · ▱ noch zu holen</i>"]
    for code in codes(modul):
        m = data["modules"][code]
        items = m["lernreihenfolge"]
        hoch = max((i["punkte"] for i in items), default=0) or 1
        stand = {t["id"]: t for t in (m.get("prognose") or {}).get("themen", [])}
        zeigen = items[:THEMEN_KURZ] if modul == "all" else items
        zusatz = f" · die ersten {len(zeigen)} von {len(items)}" if len(zeigen) < len(items) else ""
        lines += ["", f"{symbol(code)} <b>{html.escape(code)}</b> · Klausur {m['exam_points']} Punkte{zusatz}"]
        if not items:
            lines.append("Noch keine Lernreihenfolge in <code>themen_status.md</code>.")
        for nr, it in enumerate(zeigen, 1):
            pkt = it["punkte"]
            if not pkt:
                lines.append(f"{nr}. <b>{html.escape(it['name'])}</b> (<code>{it['id']}</code>) · <i>{html.escape(it['text'])}</i>")
                continue
            t = stand.get(it["id"], {})
            hab = min(round(t.get("erwartet", 0.0), 1), pkt)
            lang = max(1, round(10 * pkt / hoch))
            voll = round(lang * hab / pkt) if pkt else 0
            text = (f"noch kein Klausurergebnis · <b>{_komma(pkt)}</b> P. zu holen" if t.get("ungeprueft", True)
                    else f"{_komma(hab)} von {_komma(pkt)} P. · <b>{_komma(pkt - hab)}</b> zu holen")
            lines.append(
                f"{nr}. <b>{html.escape(it['name'])}</b> (<code>{it['id']}</code>) · <i>{html.escape(it['text'])}</i>\n"
                f"{'▰' * voll}{'▱' * (lang - voll)} {text}"
            )
    kb = {
        "inline_keyboard": [
            *modul_tasten("cmd:themen", "{s} Alle {c}"),
            [_btn("📊 Statistik", "cmd:status"), _btn("🧠 2-Min.-Quiz", "quiz:weak")],
        ]
    }
    return "\n".join(lines), kb


BLOCK_ART = {"klausur": "Übungsklausuren", "nacharbeit": "Nacharbeiten", "lernblock": "Lernblöcke",
             "wiederholung": "Wiederholungen"}


def render_status(state: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Statistik (/statistik, /status): Geschafftes, Prognose, Schnitt, Freigaben, letzte Ergebnisse."""
    data = _stats_frisch()
    drive_url = load_drive_url()
    today_iso = now_berlin().date().isoformat()
    d_stat = state.get("daily", {}).get(today_iso, {})
    fertig = data["geschafft"]
    heute = sum(b["datum"] == today_iso for b in fertig)
    arten = " · ".join(f"{n} {name}" for art, name in BLOCK_ART.items()
                       if (n := sum(b["art"] == art for b in fertig)))

    lines = [
        f"📊 <b>Deine Statistik ({html.escape(data['date'])})</b>",
        "",
        f"🏆 <b>{len(fertig)} Blöcke geschafft</b> an {len({b['datum'] for b in fertig})} Tagen"
        + (f" · heute <b>+{heute}</b>" if heute else ""),
        arten,
    ]
    for code, m in data["modules"].items():
        su, pg = m["summary"], m.get("prognose")
        log = m["lernblock_log"]
        lines += ["", f"{symbol(code)} <b>{html.escape(code)} · {html.escape(m['short'])}</b> (noch <b>{m['days_left']} Tage</b>)"]
        if pg:
            ziel = f" · Ziel {pg['ziel_pct']:.0f} %" if pg["ziel_pct"] is not None else ""
            lines.append(f"• Prognose: <b>{_komma(pg['pct'])} %</b> "
                         f"({_komma(pg['punkte'])} von {pg['max']} P.){ziel}")
            if pg["teile"]:
                lines.append("• Teile: " + " | ".join(
                    f"{html.escape(k)} <b>{_komma(v['pct'])} %</b>"
                    + (f" (Hürde {v['huerde']} %{' ⚠️' if v['pct'] < v['huerde'] else ''})" if v.get("huerde") else "")
                    for k, v in pg["teile"].items()))
        lines += [
            f"• Klausurschnitt: {_komma(su['avg_all'])} % ({su['klausuren_count']} Klausuren · "
            f"letzte 3: {_komma(su['avg_last3'])} %)",
            f"• Teilthemen: <b>{sum(bool(r['frei']) for r in log)} von {len(log)} frei</b> · "
            f"{su['themen_sitzt']} von {su['themen_total']} Themen sitzen",
            f"• Offene Fehler: <b>{su['fehler_open_count']}</b>",
        ]
    if fertig:
        lines += ["", "🕑 <b>Letzte Ergebnisse</b>"]
        for b in fertig[-5:][::-1]:
            stufe3 = f" · Stufe 3: {_komma(b['stufe3'], 0)} %" if b["stufe3"] is not None else ""
            wort = {"klausur": "Klausur", "nacharbeit": "Nacharbeit"}.get(b["art"], "")
            was = " ".join(x for x in (wort, b["nr"], b["thema"]) if x)
            lines.append(f"• {b['datum'][8:10]}.{b['datum'][5:7]}. {html.escape(b['modul'])} {html.escape(was)}: "
                         f"<b>{_komma(b['pct'], 0)} %</b>{stufe3}")
    lines += [
        "",
        f"🔄 Nächste Klausur im Takt: <b>{html.escape(data['next_module']['code'])}</b>",
        f"🤖 Heute im Bot: {d_stat.get('reviewed', 0)} Karten "
        f"({d_stat.get('ok', 0)} sicher, {d_stat.get('wobbly', 0)} wackelig, {d_stat.get('fail', 0)} falsch)",
    ]
    if drive_url:
        lines.append(f'🖨️ <a href="{html.escape(drive_url)}">Drive · 00_JETZT_DRUCKEN</a>')

    kb = {
        "inline_keyboard": [
            [_btn("📋 Welche Themen zuerst?", "cmd:themen")],
            [_btn("🎯 Schwächen", "cmd:arbeit"), _btn("🧠 2-Min.-Quiz", "quiz:weak")],
            [_btn("⚡ Falle", "falle:all"), _btn("⏰ Push-Plan", "cmd:plan")],
        ]
    }
    return "\n".join(lines), kb


def render_falle(modul: str = "all", avoid_id: str = "") -> tuple[str, dict[str, Any]]:
    data = stats.collect_stats()
    errs = _collect_open_errors(data, modul)
    if not errs:
        return "🎉 Keine offenen Fehler gefunden.", {"inline_keyboard": [[_btn("🎯 Status", "cmd:status")]]}
    zero_errs = [e for e in errs if e["stand"] == "0/3"]
    pool = zero_errs or errs
    if avoid_id and len(pool) > 1:
        pool = [e for e in pool if f"{e['modul']}/{e['id']}" != avoid_id]
    pick = random.choice(pool)
    text = (
        f"⚡ <b>30-Sek.-Falle · {html.escape(pick['modul'])} · {html.escape(pick['id'])}</b> "
        f"({html.escape(pick['thema'])})\n\n"
        f"{md_to_tg_html(pick['text'])}\n\n"
        f"<i>Stand: {html.escape(pick['stand'])} · Zuletzt geprüft: {html.escape(pick['checked'])}</i>"
    )
    kb = {
        "inline_keyboard": [
            [
                _btn("🎲 Nächste Falle", f"falle:{modul}:{pick['modul']}/{pick['id']}"),
                _btn("🧠 Direkt abfragen", f"quiz:{pick['modul']}/{pick['id']}"),
            ],
            [_btn("🎯 Alle Schwächen", "cmd:arbeit")],
        ]
    }
    return text, kb


def render_glossar(query: str = "") -> tuple[str, dict[str, Any]]:
    entries = load_glossar()
    if not entries:
        return "Noch keine Begriffe in <code>04_quellen/glossar.md</code>.", {"inline_keyboard": [[_btn("🎯 Schwächen", "cmd:arbeit")]]}

    q = query.strip().lower()
    if not q:
        e = random.choice(entries)
        matches = [e]
        header = "📖 <b>Glossar · Zufallsbegriff</b>"
    else:
        matches = [
            e
            for e in entries
            if q in e["begriff"].lower()
            or q in e["definition"].lower()
            or q in e["abgrenzung"].lower()
        ][:3]
        header = f"📖 <b>Glossar-Suche:</b> <code>{html.escape(query.strip())}</code>"

    if not matches:
        return (
            f"{header}\n\nKein Treffer im Glossar.",
            {"inline_keyboard": [[_btn("📖 Zufallsbegriff", "glossar:rand"), _btn("🧠 Glossar-Quiz", "quiz:glossar")]]},
        )

    blocks = [header]
    for e in matches:
        b = (
            f"\n<b>{html.escape(e['begriff'])}</b> <i>({html.escape(e['modul'])} · {html.escape(e['fundstelle'])})</i>\n"
            f"{md_to_tg_html(e['definition'])}"
        )
        if e["abgrenzung"]:
            b += f"\n↳ <i>Abgrenzung:</i> {md_to_tg_html(e['abgrenzung'])}"
        blocks.append(b)

    kb = {
        "inline_keyboard": [
            [_btn("📖 Nächster Begriff", "glossar:rand"), _btn("🧠 Glossar-Quiz", "quiz:glossar")],
            [_btn("🎯 Schwächen", "cmd:arbeit")],
        ]
    }
    return "\n".join(blocks), kb


def _filter_cards(cards: list[dict[str, Any]], flt: str, data: dict[str, Any]) -> list[dict[str, Any]]:
    f = (flt or "weak").strip()
    fl = f.lower()
    if fl in ("", "all", "weak"):
        return list(cards)
    if (code := modul_wahl(f)) != "all":
        return [c for c in cards if c["modul"] == code]
    if fl == "glossar":
        return [c for c in cards if c["source"] == "glossar"]
    vor, _, eid = f.rpartition("/")  # „F01“ oder „<Modul>/F01“
    eid = eid.upper()
    if any(eid in fehler_ids(m) for m in module() if vor in ("", m["code"])):
        direct = [c for c in cards if eid in c["error_ids"] and vor in ("", c["modul"])]
        if direct:
            return direct
        # Fallback: Thema des Fehlers als Suchbegriff
        for e in _collect_open_errors(data):
            if e["id"] == eid and vor in ("", e["modul"]) and e["thema"]:
                kw = e["thema"].lower().split()[0]
                return [c for c in cards if c["modul"] == e["modul"] and (kw in c["question"].lower() or kw in c["topic"].lower())]
        return []
    return [
        c
        for c in cards
        if fl in c["question"].lower()
        or fl in c["answer"].lower()
        or fl in c["topic"].lower()
        or any(fl == eid.lower() for eid in c["error_ids"])
    ]


def pick_quiz_card(
    flt: str, state: dict[str, Any], avoid_cid: str | None = None
) -> dict[str, Any] | None:
    cards, _ = load_all_cards()
    data = stats.collect_stats()
    pool = _filter_cards(cards, flt, data)
    if not pool:
        return None
    if avoid_cid and len(pool) > 1:
        pool = [c for c in pool if c["id"] != avoid_cid]

    zero_ids = {(e["modul"], e["id"]) for e in _collect_open_errors(data) if e["stand"] == "0/3"}
    now_ts = time.time()
    cstate = state.get("cards", {})

    def score(card: dict[str, Any]) -> tuple[int, int, int, float, float]:
        st = cstate.get(card["id"], {})
        seen = int(st.get("seen", 0))
        due_ts = float(st.get("due_ts", 0.0))
        box = int(st.get("box", 0))
        has_zero = any((card["modul"], eid) in zero_ids for eid in card["error_ids"])
        # bucket: 0 = fällig (schon mal falsch/fällig), 1 = ungesehen, 2 = zukünftig
        if seen > 0 and due_ts <= now_ts:
            bucket = 0
        elif seen == 0:
            bucket = 1
        else:
            bucket = 2
        return (
            bucket,
            0 if has_zero else 1,
            box,
            due_ts if seen > 0 else 0.0,
            random.random(),
        )

    pool.sort(key=score)
    return pool[0]


def _short_flt(flt: str) -> str:
    s = re.sub(r"[:\s]+", " ", (flt or "weak").strip())
    return (s[:20] or "weak")


def render_quiz_question(
    flt: str, state: dict[str, Any], avoid_cid: str | None = None
) -> tuple[str, dict[str, Any], str | None]:
    card = pick_quiz_card(flt, state, avoid_cid=avoid_cid)
    if not card:
        return (
            f"Keine passende Quiz-Karte für <code>{html.escape(flt)}</code> gefunden.\n"
            "Karten entstehen mit <code>Neues Thema</code> und <code>Nacharbeit starten</code>, Begriffe mit dem Glossar.",
            {"inline_keyboard": [[_btn("🧠 Zufalls-Quiz", "quiz:weak"), _btn("🎯 Schwächen", "cmd:arbeit")]]},
            None,
        )
    err_tag = f" · {', '.join(card['error_ids'])}" if card["error_ids"] else ""
    text = (
        f"🧠 <b>Quiz · {html.escape(card['modul'])}</b> "
        f"<i>({html.escape(card['topic'])}{html.escape(err_tag)})</i>\n\n"
        f"{md_to_tg_html(card['question'])}"
    )
    sflt = _short_flt(flt)
    kb = {
        "inline_keyboard": [
            [_btn("👀 Antwort zeigen", f"show:{card['id']}:{sflt}")],
            [_btn("⏭️ Andere Frage", f"quiz:{sflt}"), _btn("🎯 Schwächen", "cmd:arbeit")],
        ]
    }
    return text, kb, card["id"]


def render_quiz_answer(cid: str, flt: str) -> tuple[str, dict[str, Any]]:
    _, by_id = load_all_cards()
    card = by_id.get(cid)
    if not card:
        return "Karte nicht mehr gefunden (evtl. Export aktualisiert). Bitte neue Frage ziehen.", {
            "inline_keyboard": [[_btn("➡️ Neue Frage", f"quiz:{_short_flt(flt)}")]]
        }
    err_tag = f" · {', '.join(card['error_ids'])}" if card["error_ids"] else ""
    sflt = _short_flt(flt)
    text = (
        f"🧠 <b>Quiz · {html.escape(card['modul'])}</b> "
        f"<i>({html.escape(card['topic'])}{html.escape(err_tag)})</i>\n\n"
        f"{md_to_tg_html(card['question'])}\n\n"
        f"💡 <b>Antwort:</b>\n{md_to_tg_html(card['answer'])}"
    )
    kb = {
        "inline_keyboard": [
            [
                _btn("✅ Saß sicher", f"rate:{cid}:2:{sflt}"),
                _btn("⚠️ Wackelig", f"rate:{cid}:1:{sflt}"),
                _btn("❌ Falsch", f"rate:{cid}:0:{sflt}"),
            ],
            [_btn("🎯 Schwächen", "cmd:arbeit")],
        ]
    }
    return text, kb


def apply_quiz_rating(state: dict[str, Any], cid: str, rating: int, flt: str) -> tuple[str, dict[str, Any]]:
    now_ts = time.time()
    cards_state = state.setdefault("cards", {})
    c = cards_state.get(cid, {"box": 0, "due_ts": 0.0, "seen": 0, "ok": 0, "fail": 0, "last_ts": 0.0})
    c["seen"] = int(c.get("seen", 0)) + 1
    c["last_ts"] = now_ts

    if rating == 2:
        c["box"] = min(int(c.get("box", 0)) + 1, len(BOX_INTERVALS_SEC) - 1)
        c["ok"] = int(c.get("ok", 0)) + 1
        c["due_ts"] = now_ts + BOX_INTERVALS_SEC[c["box"]]
        verdict = "✅ Saß sicher"
    elif rating == 1:
        c["box"] = max(0, int(c.get("box", 0)) - 1)
        c["due_ts"] = now_ts + 20 * 60
        verdict = "⚠️ Wackelig (kommt in 20 Min. wieder)"
    else:
        c["box"] = 0
        c["fail"] = int(c.get("fail", 0)) + 1
        c["due_ts"] = now_ts + 3 * 60
        verdict = "❌ Falsch (kommt gleich nochmal)"

    cards_state[cid] = c
    state["last_cid"] = cid

    today_iso = now_berlin().date().isoformat()
    daily = state.setdefault("daily", {})
    d = daily.get(today_iso, {"reviewed": 0, "ok": 0, "wobbly": 0, "fail": 0})
    d["reviewed"] += 1
    if rating == 2:
        d["ok"] += 1
    elif rating == 1:
        d["wobbly"] += 1
    else:
        d["fail"] += 1
    daily[today_iso] = d

    _, by_id = load_all_cards()
    card = by_id.get(cid)
    sflt = _short_flt(flt)
    if card:
        body = (
            f"🧠 <b>Quiz · {html.escape(card['modul'])}</b>\n\n"
            f"<b>Frage:</b> {md_to_tg_html(_short(card['question'], 220))}\n"
            f"💡 <b>Antwort:</b> {md_to_tg_html(_short(card['answer'], 420))}\n\n"
            f"<b>{verdict}</b> · Heute: <b>{d['reviewed']}</b> Karten (<b>{d['ok']}</b> sicher)"
        )
    else:
        body = f"<b>{verdict}</b> · Heute: <b>{d['reviewed']}</b> Karten (<b>{d['ok']}</b> sicher)"

    kb = {
        "inline_keyboard": [
            [_btn("➡️ Nächste Frage", f"quiz:{sflt}"), _btn("🎯 Schwächen", "cmd:arbeit")]
        ]
    }
    return body, kb


def render_plan(state: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    sched = state.get("schedule", {})
    enabled = bool(sched.get("enabled", True))
    times = set(sched.get("times") or [])
    weekdays_only = bool(sched.get("weekdays_only", False))
    linked = "verknüpft ✅" if state.get("chat_id") else "noch nicht mit /start verknüpft ⚠️"

    slots_label = {
        "07:30": "Morgen-Briefing (Top-3-Schwächen)",
        "12:30": "Mittagspausen-Impuls (30-Sek.-Falle)",
        "17:00": "Feierabend-Check (Tagesstand &amp; Countdown)",
    }
    lines = [
        "⏰ <b>Tages-Push-Plan (Europe/Berlin)</b>",
        "",
        f"• Status: <b>{'AKTIV 🔔' if enabled else 'PAUSIERT 🔕'}</b> · Chat: {linked}",
        f"• Tage: <b>{'Nur Mo–Fr (Arbeitstage)' if weekdays_only else 'Täglich (Mo–So)'}</b>",
        "",
        "<b>Aktive Zeitpunkte:</b>",
    ]
    for slot in DEFAULT_SLOTS:
        mark = "✅" if slot in times else "⬜"
        lines.append(f"{mark} <b>{slot}</b> — {slots_label[slot]}")

    kb = {
        "inline_keyboard": [
            [
                _btn("🔔 Push: " + ("AN" if enabled else "AUS"), "plan:toggle"),
                _btn("📅 " + ("Nur Mo–Fr" if weekdays_only else "Täglich"), "plan:weekdays"),
            ],
            [
                _btn(("☑ " if "07:30" in times else "☐ ") + "07:30", "plan:slot:07:30"),
                _btn(("☑ " if "12:30" in times else "☐ ") + "12:30", "plan:slot:12:30"),
                _btn(("☑ " if "17:00" in times else "☐ ") + "17:00", "plan:slot:17:00"),
            ],
            [_btn("📨 Test-Briefing jetzt senden", "plan:test"), _btn("🎯 Schwächen", "cmd:arbeit")],
        ]
    }
    return "\n".join(lines), kb


def render_help() -> tuple[str, dict[str, Any]]:
    alle = codes()
    wahl = html.escape("|".join(alle))
    text = (
        f"👋 <b>FernUni-Trainer-Bot ({html.escape(', '.join(alle))})</b>\n\n"
        "Ich zeige dir unterwegs die Baustellen, die in deinen Klausuren noch Punkte kosten, "
        "und frage dich in 2-Minuten-Häppchen ab.\n\n"
        "<b>Befehle:</b>\n"
        f"• /schwaechen [{wahl}] — offene Fehler, ungeprüfte Themen &amp; Countdown\n"
        f"• /quiz [{wahl}|glossar|Fehler-ID|Wort] — 2-Min.-Quiz mit Bewertung\n"
        f"• /falle [{wahl}] — ein 30-Sek.-Merksatz gegen typische Klausur-Fallen\n"
        "• /glossar [Suchwort] — Definition im Wortlaut des Skripts\n"
        f"• /notebook [{wahl}] — deine Schwachstellen als Prompt für NotebookLM oder eine andere KI\n"
        f"• /themen [{wahl}] — welche Themen zuerst? Mit Punkten, die noch zu holen sind\n"
        "• /statistik — geschaffte Blöcke, Prognose, Freigaben &amp; letzte Ergebnisse\n"
        "• /plan — tägliche Push-Zeiten (07:30 / 12:30 / 17:00) umschalten\n\n"
        "💡 <i>Tipp:</i> Schreib einfach ein Stichwort, ich suche in Glossar, Fehlerlog und Karten."
    )
    kb = {
        "inline_keyboard": [
            [_btn("🎯 Meine Schwächen", "cmd:arbeit"), _btn("🧠 2-Min.-Quiz", "quiz:weak")],
            [_btn("⚡ 30-Sek.-Falle", "falle:all"), _btn("📊 Statistik", "cmd:status")],
            [_btn("📋 Welche Themen zuerst?", "cmd:themen")],
            [_btn("⏰ Tages-Plan", "cmd:plan"), _btn("📓 KI-Prompt", "cmd:notebook")],
        ]
    }
    return text, kb


def render_search(query: str) -> tuple[str, dict[str, Any]]:
    q = query.strip()
    ql = q.lower()
    data = stats.collect_stats()
    glossar_hits = [
        e
        for e in load_glossar()
        if ql in e["begriff"].lower() or ql in e["definition"].lower() or ql in e["abgrenzung"].lower()
    ][:2]
    err_hits = [
        e
        for e in _collect_open_errors(data)
        if ql in e["id"].lower() or ql in e["thema"].lower() or ql in e["text"].lower()
    ][:2]
    cards, _ = load_all_cards()
    card_hits = [
        c
        for c in cards
        if c["source"] == "remnote"
        and (ql in c["question"].lower() or ql in c["answer"].lower() or ql in c["topic"].lower())
    ][:2]

    if not (glossar_hits or err_hits or card_hits):
        return (
            f"🔍 Kein Treffer für <code>{html.escape(q)}</code> in Glossar, Fehlerlog oder Karten.",
            {"inline_keyboard": [[_btn("🎯 Schwächen", "cmd:arbeit"), _btn("🧠 Zufalls-Quiz", "quiz:weak")]]},
        )

    lines = [f"🔍 <b>Treffer für</b> <code>{html.escape(q)}</code>"]
    for e in err_hits:
        lines.append(
            f"\n⚠️ <b>Fehlerlog {html.escape(e['modul'])} · {html.escape(e['id'])}</b> "
            f"({html.escape(e['thema'])})\n{md_to_tg_html(_short(e['text'], 200))}"
        )
    for g in glossar_hits:
        lines.append(
            f"\n📖 <b>{html.escape(g['begriff'])}</b> <i>({html.escape(g['fundstelle'])})</i>\n"
            f"{md_to_tg_html(_short(g['definition'], 240))}"
        )
    for c in card_hits:
        lines.append(
            f"\n🃏 <b>Karte ({html.escape(c['modul'])} · {html.escape(c['topic'])})</b>\n"
            f"<b>F:</b> {md_to_tg_html(_short(c['question'], 140))}\n"
            f"<b>A:</b> {md_to_tg_html(_short(c['answer'], 200))}"
        )

    kb = {
        "inline_keyboard": [
            [_btn("🧠 Quiz dazu", f"quiz:{_short_flt(q)}"), _btn("🎯 Schwächen", "cmd:arbeit")]
        ]
    }
    return "\n".join(lines), kb


def render_scheduled_slot(slot: str, state: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    data = stats.collect_stats()
    if slot == "07:30":
        picks = _reihum(data, 3)
        lines = ["🌅 <b>Morgen-Briefing · Fokus für heute</b>", ""]
        for e in picks:
            lines.append(
                f"• <b>{html.escape(e['modul'])} · {html.escape(e['id'])}</b> "
                f"({html.escape(e['thema'])})\n  ↳ {md_to_tg_html(_short(e['text'], 150))}"
            )
        lines.append(
            ("" if picks else "Keine offenen Fehler 🎉\n") + f"\n🔄 Klausur-Takt: <b>{html.escape(data['next_module']['code'])}</b> · "
            "2 Minuten Quiz in der Kaffeepause?"
        )
        return "\n".join(lines), {
            "inline_keyboard": [[_btn("🧠 2-Min.-Quiz starten", "quiz:weak"), _btn("🎯 Alle Schwächen", "cmd:arbeit")]]
        }

    if slot == "12:30":
        falle_txt, _ = render_falle("all")
        text = "☕ <b>Mittagspausen-Impuls</b>\n\n" + falle_txt
        return text, {
            "inline_keyboard": [[_btn("🧠 3 Karten in der Pause", "quiz:weak"), _btn("🎲 Nächste Falle", "falle:all")]]
        }

    today_iso = now_berlin().date().isoformat()
    d = state.get("daily", {}).get(today_iso, {})
    drive_url = load_drive_url()
    lines = [
        "🌇 <b>Feierabend-Check</b>",
        "",
        f"• Heute im Bot geübt: <b>{d.get('reviewed', 0)}</b> Karten (<b>{d.get('ok', 0)}</b> sicher)",
        f"• Nächste Klausur im Takt: <b>{html.escape(data['next_module']['code'])}</b>",
        "• Bis zur Klausur: " + _countdown(data),
    ]
    if drive_url:
        lines.append(f'🖨️ <a href="{html.escape(drive_url)}">Drive · 00_JETZT_DRUCKEN</a>')
    return "\n".join(lines), {
        "inline_keyboard": [[_btn("🎯 Schwächen", "cmd:arbeit"), _btn("🧠 Noch 1 Quiz", "quiz:weak")]]
    }


def _validate_tg_html(text: str) -> None:
    try:
        ET.fromstring(f"<root>{text}</root>")
    except ET.ParseError as exc:
        raise AssertionError(f"Ungültiges Telegram-HTML: {exc}\n---\n{text}") from exc


def _validate_kb(kb: dict[str, Any]) -> None:
    for row in kb.get("inline_keyboard", []):
        for btn in row:
            if "callback_data" in btn:
                raw = btn["callback_data"].encode("utf-8")
                assert 1 <= len(raw) <= 64, f"callback_data zu lang ({len(raw)} B): {btn['callback_data']}"


def run_selftest() -> int:
    cards, by_id = load_all_cards()
    gloss = load_glossar()
    tmp_state = default_state(123456)
    samples: list[tuple[str, tuple[str, dict[str, Any]]]] = [
        ("hilfe", render_help()),
        ("statistik", render_status(tmp_state)),
        ("glossar", render_glossar("")),
        ("plan", render_plan(tmp_state)),
        ("suche ohne Treffer", render_search("xyzxyz")),
        *[(f"push {slot}", render_scheduled_slot(slot, tmp_state)) for slot in DEFAULT_SLOTS],
    ]
    for wahl in ("all", *codes()):
        samples += [(f"schwaechen {wahl}", render_arbeit(wahl)), (f"themen {wahl}", render_themen(wahl)),
                    (f"falle {wahl}", render_falle(wahl))]
        samples += [(f"notebook {wahl} {i}", r) for i, r in enumerate(render_notebook(wahl))]
        samples.append((f"quiz {wahl}", render_quiz_question(wahl, tmp_state)[:2]))
    if gloss:
        samples += [("glossar Treffer", render_glossar(gloss[0]["begriff"])), ("suche Treffer", render_search(gloss[0]["begriff"]))]
    for e in _collect_open_errors(stats.collect_stats()):
        samples.append((f"quiz {e['modul']}/{e['id']}", render_quiz_question(f"{e['modul']}/{e['id']}", tmp_state)[:2]))

    q_txt, q_kb, cid = render_quiz_question("weak", tmp_state)
    assert (cid in by_id) if cards else (cid is None), "Quiz-Karte passt nicht zum Kartenbestand"
    samples.append(("quiz frage", (q_txt, q_kb)))
    if cid:
        samples.append(("quiz antwort", render_quiz_answer(cid, "weak")))
        samples.append(("quiz bewertung", apply_quiz_rating(tmp_state, cid, 2, "weak")))

    for name, (txt, kb) in samples:
        if name.startswith("notebook"):
            assert len(txt) <= 4096, f"{name}: Nachricht zu lang ({len(txt)} Zeichen)"
        for part in split_telegram_text(txt):
            _validate_tg_html(part)
        _validate_kb(kb)
        assert txt.strip(), f"Leere Ausgabe bei {name}"

    for c in cards:
        _validate_tg_html(md_to_tg_html(c["question"]))
        _validate_tg_html(md_to_tg_html(c["answer"]))

    je_modul = ", ".join(f"{c}: {sum(k['modul'] == c and k['source'] == 'remnote' for k in cards)} Karten" for c in codes())
    print(f"SELFTEST OK: {je_modul}, Glossar: {len(gloss)} Begriffe, {len(samples)} Nachrichten geprüft.")
    if not cards:
        print("Noch keine Karten: Das Quiz wird nutzbar, sobald es Karten mit Antwort oder Glossar-Begriffe gibt.")
    return 0


class TelegramBot:
    """Minimaler Telegram-Bot auf urllib.request + Long-Polling."""

    def __init__(self, token: str) -> None:
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.lock = threading.Lock()
        self.state = load_state()
        self.stop_event = threading.Event()

    def api(self, method: str, payload: dict[str, Any] | None = None, timeout: int = 35) -> dict[str, Any]:
        url = f"{self.base_url}/{method}"
        body = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not data.get("ok"):
            raise RuntimeError(f"Telegram API {method} failed: {data}")
        return data

    def send_html(
        self, chat_id: int, text: str, reply_markup: dict[str, Any] | None = None
    ) -> None:
        parts = split_telegram_text(text)
        for idx, part in enumerate(parts):
            payload: dict[str, Any] = {
                "chat_id": chat_id,
                "text": part,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            if reply_markup and idx == len(parts) - 1:
                payload["reply_markup"] = reply_markup
            self.api("sendMessage", payload)

    def edit_html(
        self, chat_id: int, msg_id: int, text: str, reply_markup: dict[str, Any] | None = None
    ) -> None:
        parts = split_telegram_text(text)
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": msg_id,
            "text": parts[0],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        try:
            self.api("editMessageText", payload)
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if "message is not modified" not in err_body:
                raise

    def register_commands(self) -> None:
        cmds = [
            {"command": "schwaechen", "description": "Offene Fehler & Fokus für heute"},
            {"command": "quiz", "description": "2-Min.-Active-Recall-Quiz starten"},
            {"command": "falle", "description": "30-Sek.-Merksatz gegen Klausur-Fallen"},
            {"command": "glossar", "description": "Definition im Wortlaut nachschlagen"},
            {"command": "notebook", "description": "Schwachstellen als KI-Prompt"},
            {"command": "themen", "description": "Welche Themen zuerst? Mit offenen Punkten"},
            {"command": "statistik", "description": "Geschafft, Prognose & letzte Ergebnisse"},
            {"command": "plan", "description": "Tägliche Push-Zeiten konfigurieren"},
            {"command": "hilfe", "description": "Alle Befehle & Kurzanleitung"},
        ]
        self.api("setMyCommands", {"commands": cmds})
        print("Telegram setMyCommands OK", flush=True)

    def kopplungscode(self) -> str:
        """Einmal-Code für die Verknüpfung: Nur wer ihn aus dem Terminal kennt, kann den Bot übernehmen."""
        with self.lock:
            if self.state.get("chat_id"):
                return ""
            if not self.state.get("kopplungscode"):
                self.state["kopplungscode"] = secrets.token_hex(4)
                save_state(self.state)
            return str(self.state["kopplungscode"])

    def _is_authorized(self, chat_id: int, start_code: str | None = None, privat: bool = True) -> bool:
        with self.lock:
            cur = self.state.get("chat_id")
            code = str(self.state.get("kopplungscode") or "")
            if cur is None and privat and code and secrets.compare_digest((start_code or "").lower().encode(), code.encode()):
                self.state.update(chat_id=chat_id, kopplungscode="")
                save_state(self.state)
                print("Chat verknüpft. Der Code gilt jetzt nicht mehr.", flush=True)
                return True
            return cur is not None and cur == chat_id

    def handle_message(self, msg: dict[str, Any]) -> None:
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is None:
            return
        raw_text = (msg.get("text") or "").strip()
        if not raw_text:
            return

        parts = raw_text.split(None, 1)
        head = parts[0].split("@")[0].lower() if parts[0].startswith("/") else ""
        arg = parts[1].strip() if len(parts) > 1 else ""
        # Die beiden Abfragen gehen auch ohne Schrägstrich
        wort = raw_text.lower().strip(" ?!.")
        if wort in ("themen", "statistik", "status"):
            head = f"/{wort}"
        elif wort == "welche themen zuerst":
            head, arg = "/themen", ""

        if not self._is_authorized(chat_id, arg if head == "/start" else None, chat.get("type") == "private"):
            cur = self.state.get("chat_id")
            if cur is None:
                self.send_html(chat_id, "👋 Schreib <code>/start CODE</code>. Den Code zeigt das Programm auf deinem Rechner beim Start.")
            else:
                self.send_html(chat_id, "⛔ Dieser Bot ist bereits privat verknüpft.")
            return

        if head in ("/start", "/hilfe", "/help"):
            txt, kb = render_help()
            if head == "/start":
                txt = "✅ <b>Chat verknüpft &amp; geschützt!</b>\n\n" + txt
            self.send_html(chat_id, txt, kb)
        elif head in ("/arbeit", "/schwaechen"):
            mod = modul_wahl(arg)
            txt, kb = render_arbeit(mod)
            self.send_html(chat_id, txt, kb)
        elif head == "/quiz":
            with self.lock:
                txt, kb, cid = render_quiz_question(arg or "weak", self.state, self.state.get("last_cid"))
                if cid:
                    self.state["last_cid"] = cid
                    save_state(self.state)
            self.send_html(chat_id, txt, kb)
        elif head == "/falle":
            mod = modul_wahl(arg)
            txt, kb = render_falle(mod)
            self.send_html(chat_id, txt, kb)
        elif head == "/glossar":
            txt, kb = render_glossar(arg)
            self.send_html(chat_id, txt, kb)
        elif head in ("/notebook", "/gemini", "/prompt"):
            mod = modul_wahl(arg)
            for txt, kb in render_notebook(mod):
                self.send_html(chat_id, txt, kb or None)
        elif head == "/themen":
            mod = modul_wahl(arg)
            txt, kb = render_themen(mod)
            self.send_html(chat_id, txt, kb)
        elif head in ("/statistik", "/status"):
            with self.lock:
                txt, kb = render_status(self.state)
            self.send_html(chat_id, txt, kb)
        elif head == "/plan":
            with self.lock:
                txt, kb = render_plan(self.state)
            self.send_html(chat_id, txt, kb)
        elif head:
            self.send_html(chat_id, f"Unbekannter Befehl <code>{html.escape(head)}</code>. Nutze /hilfe.")
        else:
            txt, kb = render_search(raw_text)
            self.send_html(chat_id, txt, kb)

    def handle_callback(self, cb: dict[str, Any]) -> None:
        cb_id = cb.get("id", "")
        msg = cb.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        msg_id = msg.get("message_id")
        data_s = str(cb.get("data") or "")

        try:
            self.api("answerCallbackQuery", {"callback_query_id": cb_id})
        except Exception:
            pass

        if chat_id is None or msg_id is None or not self._is_authorized(chat_id):
            return

        segs = data_s.split(":", 3)
        act = segs[0]

        if act == "cmd":
            sub = segs[1] if len(segs) > 1 else ""
            if sub == "arbeit":
                mod = modul_wahl(segs[2] if len(segs) > 2 else "")
                txt, kb = render_arbeit(mod)
                self.send_html(chat_id, txt, kb)
            elif sub == "themen":
                mod = modul_wahl(segs[2] if len(segs) > 2 else "")
                txt, kb = render_themen(mod)
                self.send_html(chat_id, txt, kb)
            elif sub == "status":
                with self.lock:
                    txt, kb = render_status(self.state)
                self.send_html(chat_id, txt, kb)
            elif sub == "plan":
                with self.lock:
                    txt, kb = render_plan(self.state)
                self.send_html(chat_id, txt, kb)
            elif sub == "notebook":
                mod = modul_wahl(segs[2] if len(segs) > 2 else "")
                for txt, kb in render_notebook(mod):
                    self.send_html(chat_id, txt, kb or None)
        elif act == "quiz":
            flt = segs[1] if len(segs) > 1 else "weak"
            with self.lock:
                txt, kb, cid = render_quiz_question(flt, self.state, self.state.get("last_cid"))
                if cid:
                    self.state["last_cid"] = cid
                    save_state(self.state)
            self.send_html(chat_id, txt, kb)
        elif act == "show" and len(segs) >= 2:
            cid = segs[1]
            flt = segs[2] if len(segs) > 2 else "weak"
            txt, kb = render_quiz_answer(cid, flt)
            self.edit_html(chat_id, msg_id, txt, kb)
        elif act == "rate" and len(segs) >= 3:
            cid = segs[1]
            rating = int(segs[2]) if segs[2].isdigit() else 1
            flt = segs[3] if len(segs) > 3 else "weak"
            with self.lock:
                txt, kb = apply_quiz_rating(self.state, cid, rating, flt)
                save_state(self.state)
            self.edit_html(chat_id, msg_id, txt, kb)
        elif act == "falle":
            mod = modul_wahl(segs[1] if len(segs) > 1 else "")
            avoid = segs[2] if len(segs) > 2 else ""
            txt, kb = render_falle(mod, avoid_id=avoid)
            self.send_html(chat_id, txt, kb)
        elif act == "glossar":
            txt, kb = render_glossar("")
            self.send_html(chat_id, txt, kb)
        elif act == "plan":
            sub = segs[1] if len(segs) > 1 else ""
            if sub == "test":
                with self.lock:
                    txt, kb = render_scheduled_slot("07:30", self.state)
                self.send_html(chat_id, txt, kb)
                return
            with self.lock:
                sched = self.state.setdefault("schedule", default_state()["schedule"])
                if sub == "toggle":
                    sched["enabled"] = not bool(sched.get("enabled", True))
                elif sub == "weekdays":
                    sched["weekdays_only"] = not bool(sched.get("weekdays_only", False))
                elif sub == "slot":
                    slot = ":".join(segs[2:])
                    times = list(sched.get("times") or [])
                    if slot in times:
                        times.remove(slot)
                    elif slot in DEFAULT_SLOTS:
                        times.append(slot)
                    sched["times"] = [s for s in DEFAULT_SLOTS if s in times]
                save_state(self.state)
                txt, kb = render_plan(self.state)
            self.edit_html(chat_id, msg_id, txt, kb)

    def scheduler_loop(self) -> None:
        while not self.stop_event.wait(30):
            try:
                now = now_berlin()
                today_iso = now.date().isoformat()
                with self.lock:
                    chat_id = self.state.get("chat_id")
                    sched = self.state.get("schedule", {})
                    enabled = bool(sched.get("enabled", True))
                    weekdays_only = bool(sched.get("weekdays_only", False))
                    times = list(sched.get("times") or [])
                    last_sent = dict(sched.get("last_sent") or {})

                if not chat_id or not enabled:
                    continue
                if weekdays_only and now.weekday() >= 5:
                    continue

                now_mins = now.hour * 60 + now.minute
                for slot in times:
                    if last_sent.get(slot) == today_iso:
                        continue
                    hh, mm = map(int, slot.split(":"))
                    slot_mins = hh * 60 + mm
                    if slot_mins <= now_mins < slot_mins + 5:
                        with self.lock:
                            self.state["schedule"].setdefault("last_sent", {})[slot] = today_iso
                            save_state(self.state)
                            txt, kb = render_scheduled_slot(slot, self.state)
                        self.send_html(int(chat_id), txt, kb)
                        print(f"Push {slot} gesendet.", flush=True)
            except Exception as exc:
                print(f"Scheduler-Fehler: {exc}", file=sys.stderr, flush=True)

    def run(self) -> None:
        self.register_commands()
        if code := self.kopplungscode():
            print(f"Noch kein Chat verknüpft. Schreib deinem Bot in Telegram:  /start {code}", flush=True)
        sched_thread = threading.Thread(target=self.scheduler_loop, daemon=True)
        sched_thread.start()
        print("Bot läuft. Beenden mit Strg+C.", flush=True)

        backoff = 2
        while not self.stop_event.is_set():
            try:
                offset = self.state.get("last_update_id")
                payload: dict[str, Any] = {"timeout": 25, "allowed_updates": ["message", "callback_query"]}
                if offset is not None:
                    payload["offset"] = int(offset) + 1
                res = self.api("getUpdates", payload, timeout=35)
                backoff = 2
                for upd in res.get("result", []):
                    # Erst abhaken, dann bearbeiten: Eine Nachricht, deren Antwort scheitert (z. B. weil der Absender
                    # den Bot blockiert hat), darf nicht endlos wiederkommen und alle anderen aufhalten.
                    if (uid := upd.get("update_id")) is not None:
                        with self.lock:
                            self.state["last_update_id"] = uid
                            save_state(self.state)
                    try:
                        if "message" in upd:
                            self.handle_message(upd["message"])
                        elif "callback_query" in upd:
                            self.handle_callback(upd["callback_query"])
                    except Exception as exc:  # noqa: BLE001
                        print(f"Nachricht konnte nicht beantwortet werden: {exc}", file=sys.stderr, flush=True)
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 404):  # falscher Token, siehe main()
                    self.stop_event.set()
                    raise
                text = ("Der Bot läuft schon an anderer Stelle (z. B. im alten Trainer oder auf dem Server). Dort zuerst beenden."
                        if exc.code == 409 else f"Telegram meldet Fehler {exc.code}")
                print(text, file=sys.stderr, flush=True)
                self.stop_event.wait(backoff)
                backoff = min(backoff * 2, 30)
            except urllib.error.URLError as exc:
                print(f"Netzwerkfehler beim Polling: {exc}", file=sys.stderr, flush=True)
                self.stop_event.wait(backoff)
                backoff = min(backoff * 2, 30)
            except Exception as exc:
                print(f"Polling-Fehler: {exc}", file=sys.stderr, flush=True)
                self.stop_event.wait(backoff)
                backoff = min(backoff * 2, 30)


def _ohne_token(exc: Exception, token: str) -> str:
    return str(exc).replace(token, "***")


def einrichten() -> int:
    """Fragt den Token verdeckt ab, prüft ihn bei Telegram und legt ihn in data/bot.env ab."""
    print("Telegram-Bot einrichten\n"
          "  1. In Telegram den Chat @BotFather öffnen und /newbot schreiben.\n"
          "  2. Namen und Benutzernamen wählen (der Benutzername endet auf „bot“).\n"
          "  3. Den Token kopieren, den BotFather schickt, und hier einfügen.\n"
          "Der Token ist wie ein Passwort: nicht in einen Chat schreiben und nicht weitergeben.")
    if not sys.stdin.isatty():
        print("Bitte selbst in einem Terminal starten, die Eingabe ist verdeckt.", file=sys.stderr)
        return 1
    token = getpass.getpass("Token (wird nicht angezeigt, leer = Abbruch): ").strip()
    if not token:
        return 1
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{30,}", token):
        print("Das sieht nicht wie ein Bot-Token aus (Zahl, Doppelpunkt, lange Zeichenkette).", file=sys.stderr)
        return 1
    try:
        name = TelegramBot(token).api("getMe", timeout=15)["result"]["username"]
    except Exception as exc:  # noqa: BLE001
        print(f"Telegram hat den Token nicht angenommen: {_ohne_token(exc, token)}", file=sys.stderr)
        return 1
    ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENV_PATH.touch(mode=0o600, exist_ok=True)
    os.chmod(ENV_PATH, 0o600)
    ENV_PATH.write_text(f"TELEGRAM_BOT_TOKEN={token}\n", encoding="utf-8")
    print(f"OK: @{name} ist eingetragen (data/bot.env, kommt nicht in Git).\n"
          "Jetzt starten:  00_tools/uni_bot.py ohne Zusatz. Das Programm zeigt dann den Code für /start.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Telegram-Bot zum FernUni-Trainer")
    ap.add_argument("--selftest", action="store_true", help="Test ohne Telegram")
    ap.add_argument("--einrichten", action="store_true", help="Token eingeben und prüfen (einmalig)")
    args = ap.parse_args()
    if args.selftest:
        return run_selftest()
    if args.einrichten:
        return einrichten()

    token = env_wert("TELEGRAM_BOT_TOKEN")
    if not token:
        print("Noch kein Token. Einmalig ausführen: 00_tools/uni_bot.py --einrichten", file=sys.stderr)
        return 1
    bot = TelegramBot(token)

    def _stop(_sig: int, _frame: Any) -> None:
        bot.stop_event.set()
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        bot.run()
    except KeyboardInterrupt:
        print("Bot beendet.")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 404):
            print("Telegram kennt diesen Token nicht (mehr). Bitte 00_tools/uni_bot.py --einrichten neu ausführen.", file=sys.stderr)
            return 3  # server.py: kein Neustart bei falschem Token
        print(f"Telegram meldet Fehler {exc.code}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"Keine Verbindung zu Telegram: {_ohne_token(exc, token)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
