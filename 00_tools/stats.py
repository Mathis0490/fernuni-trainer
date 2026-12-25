#!/usr/bin/env python3
"""
stats.py – Modulunabhängige Lern- und Klausurstatistik (gesteuert über semester_config.json).

Aufruf:
    .venv/bin/python 00_tools/stats.py
    .venv/bin/python 00_tools/stats.py --json
"""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import json
import re
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from config_loader import ROOT, load_semester_config

GIT_CACHE_PATH = ROOT / "00_tools" / "dashboard" / "git_history.json"
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_")
FOLDER_NR_RE = re.compile(r"(?:^|_)(K\d+)(?:_|$)", re.IGNORECASE)


def parse_front_matter(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip()
    return meta


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def _parse_pct(raw: str | None) -> float | None:
    if not raw:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", raw)
    if m:
        return float(m.group(1).replace(",", "."))
    m_frac = re.search(r"(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)", raw)
    if m_frac:
        num = float(m_frac.group(1).replace(",", "."))
        den = float(m_frac.group(2).replace(",", "."))
        if den > 0:
            return round(100.0 * num / den, 1)
    return None


def split_md_row(line: str) -> list[str]:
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


# ------------------------------------------------------------ Successive Relearning (W1/W2/W3)
EINTRAG_RE = re.compile(r"\b([WK]\d+)\s*\((\d{4}-\d{2}-\d{2})\)[^·]*?\((\d+(?:[.,]\d+)?)\s*%\)")
RELEARN_ABSTAND = {"W1": (2, 3), "W2": (5, 7), "W3": (10, 14), "W3+": (10, 14)}


def letzter_eintrag(zelle: str) -> dict[str, Any] | None:
    treffer = EINTRAG_RE.findall(zelle or "")
    if not treffer:
        return None
    nr, iso, pct = treffer[-1]
    return {"nr": nr, "datum": date.fromisoformat(iso), "pct": float(pct.replace(",", "."))}


def faelligkeit(r: dict[str, str], today: date) -> dict[str, Any] | None:
    """Nächste Wiederholung (W1 +2–3, W2 +5–7, W3 +10–14 Tage) oder None (erst neuer Lernblock nötig)."""
    w = {k: letzter_eintrag(r.get(k, "")) for k in ("W1", "W2", "W3")}
    stufe = basis = None
    if w["W3"]:
        if w["W3"]["pct"] >= 60:
            stufe, basis = "W3+", w["W3"]["datum"]
    elif w["W2"]:
        if w["W2"]["pct"] >= 60:
            stufe, basis = "W3", w["W2"]["datum"]
    elif w["W1"]:
        if w["W1"]["pct"] >= 60:
            stufe, basis = "W2", w["W1"]["datum"]
    else:
        m_lb = re.search(r"(\d{4}-\d{2}-\d{2})", r.get("Lernblock / Nacharbeit", ""))
        m_s3 = re.search(r"(\d+(?:[.,]\d+)?)\s*%", r.get("Stufe 3", ""))
        if m_lb and m_s3 and float(m_s3.group(1).replace(",", ".")) >= 60:
            stufe, basis = "W1", date.fromisoformat(m_lb.group(1))
    if not stufe:
        return None
    lo, hi = RELEARN_ABSTAND[stufe]
    von, bis = basis + timedelta(days=lo), basis + timedelta(days=hi)
    status = "ueberfaellig" if today > bis else ("faellig" if today >= von else "spaeter")
    return {"stufe": "W3" if stufe == "W3+" else stufe, "von": von.isoformat(), "bis": bis.isoformat(), "status": status}


def parse_md_table(path: Path, include_archive: bool = False) -> list[dict[str, str]]:
    if not path.exists():
        return []
    rows: list[dict[str, str]] = []
    headers: list[str] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not include_archive and line.startswith("## Archiv"):
            break
        if not line.startswith("|"):
            headers = []
            continue
        cells = split_md_row(line)
        if not headers:
            headers = cells
            continue
        if all(re.match(r"^:?-+:?$", c) for c in cells):
            continue
        if len(cells) == len(headers):
            rows.append(dict(zip(headers, cells)))
    return rows


def parse_archive_table(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    rows: list[dict[str, str]] = []
    headers: list[str] = []
    in_archive = False
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("## Archiv"):
            in_archive = True
            headers = []
            continue
        if not in_archive:
            continue
        if not line.startswith("|"):
            headers = []
            continue
        cells = split_md_row(line)
        if not headers:
            headers = cells
            continue
        if all(re.match(r"^:?-+:?$", c) for c in cells):
            continue
        if len(cells) == len(headers):
            rows.append(dict(zip(headers, cells)))
    return rows


def scan_created_exams(mdir: Path) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    kdir = mdir / "02_klausuren"
    if not kdir.is_dir():
        return result
    for folder in sorted(kdir.iterdir()):
        if not folder.is_dir():
            continue
        aufgaben = folder / "aufgaben.md"
        if not aufgaben.is_file():
            continue
        meta = parse_front_matter(aufgaben.read_text(encoding="utf-8", errors="replace"))
        m_date = DATE_RE.match(folder.name)
        folder_date = m_date.group(1) if m_date else ""
        datum_d = _parse_iso_date(meta.get("datum")) or _parse_iso_date(folder_date)
        machen_d = _parse_iso_date(meta.get("machen_am"))
        eff_d = machen_d or datum_d
        nr = (meta.get("klausur") or "").strip().upper()
        if not nr:
            m_nr = FOLDER_NR_RE.search(folder.name)
            nr = m_nr.group(1).upper() if m_nr else ""
        result.append(
            {
                "nr": nr,
                "titel": (meta.get("titel") or folder.name).strip(),
                "datum": datum_d.isoformat() if datum_d else "",
                "machen_am": machen_d.isoformat() if machen_d else "",
                "punkte": (meta.get("punkte") or "").strip(),
                "folder": folder.name,
                "effective_date": eff_d.isoformat() if eff_d else None,
            }
        )
    return result


def scan_nacharbeiten(mdir: Path, klausuren: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    ndir = mdir / "03_nacharbeit"
    if not ndir.is_dir():
        return result
    done_nrs = {
        (r.get("Nr") or "").strip().upper()
        for r in klausuren
        if r.get("nacharbeit_done") and (r.get("Nr") or "").strip()
    }
    for folder in sorted(ndir.iterdir()):
        if not folder.is_dir():
            continue
        blatt = folder / "nacharbeit_blatt.md"
        if not blatt.is_file():
            continue
        meta = parse_front_matter(blatt.read_text(encoding="utf-8", errors="replace"))
        m_date = DATE_RE.match(folder.name)
        folder_date = m_date.group(1) if m_date else ""
        datum_d = _parse_iso_date(meta.get("datum")) or _parse_iso_date(folder_date)
        machen_d = _parse_iso_date(meta.get("machen_am"))
        eff_d = machen_d or datum_d
        nr = ""
        for cand in (meta.get("klausur") or "", folder.name):
            m_nr = FOLDER_NR_RE.search(cand)
            if m_nr:
                nr = m_nr.group(1).upper()
                break
        result.append(
            {
                "nr": nr,
                "titel": (meta.get("titel") or folder.name).strip(),
                "datum": datum_d.isoformat() if datum_d else "",
                "machen_am": machen_d.isoformat() if machen_d else "",
                "dauer": (meta.get("dauer") or "60").strip(),
                "fehler": (meta.get("fehler") or "").strip(),
                "done": bool(nr and nr in done_nrs),
                "folder": folder.name,
                "effective_date": eff_d.isoformat() if eff_d else None,
            }
        )
    return result


def trend_label(pcts: list[float]) -> str:
    if len(pcts) < 2:
        return "stabil"
    diff = round(pcts[-1] - pcts[-2], 1)
    if diff > 1.0:
        return f"steigend (+{diff:.1f} Pp.)"
    if diff < -1.0:
        return f"fallend ({diff:.1f} Pp.)"
    return f"stabil ({diff:+.1f} Pp.)"


def week_cap(wochenplan: list[dict[str, Any]], modules: dict[str, Any], today: date) -> dict[str, Any] | None:
    """Klausuren dieser Kalenderwoche (geschrieben + geplant) gegen das Limit der laufenden Phase."""
    phase = next((p for p in wochenplan if today <= date.fromisoformat(str(p["bis"]))), None)
    if phase is None:
        return None
    week = today.isocalendar()[:2]
    by_module: dict[str, int] = {}
    for code, m in modules.items():
        dates = [_parse_iso_date(k.get("Datum")) for k in m["klausuren"]]
        dates += [_parse_iso_date(e.get("effective_date")) for e in m["planned_exams"]]
        by_module[code] = sum(1 for d in dates if d and d.isocalendar()[:2] == week)
    count, limit = sum(by_module.values()), int(phase["klausuren"])
    return {
        "iso_week": f"KW {week[1]:02d}/{week[0]}",
        "phase": phase,
        "count": count,
        "limit": limit,
        "reached": count >= limit,
        "by_module": by_module,
    }


def collect_git_history(limit: int = 30) -> list[dict[str, str]]:
    if not (ROOT / ".git").exists():
        if GIT_CACHE_PATH.is_file():
            try:
                return json.loads(GIT_CACHE_PATH.read_text(encoding="utf-8"))
            except Exception:
                return []
        return []
    try:
        out = subprocess.check_output(
            ["git", "-C", str(ROOT), "log", f"-n{limit}", "--pretty=format:%h|%ad|%s", "--date=short"],
            text=True,
            encoding="utf-8",
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return []
    commits: list[dict[str, str]] = []
    for line in out.strip().splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            commits.append({"hash": parts[0], "date": parts[1], "subject": parts[2]})
    return commits


def export_git_history_cache() -> Path:
    GIT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    history = collect_git_history(limit=40)
    GIT_CACHE_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    return GIT_CACHE_PATH


def collect_stats() -> dict[str, Any]:
    sem_cfg = load_semester_config()
    today = date.today()
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")

    modules_data: dict[str, Any] = {}
    last_dates: dict[str, date | None] = {}
    regular_counts: dict[str, int] = {}

    for mcfg in sem_cfg["modules_list"]:
        code = mcfg["code"]
        mdir: Path = mcfg["dir"]
        days_left = (mcfg["exam"] - today).days

        k_rows = parse_md_table(mdir / "01_status" / "klausur_log.md")
        # nur echte Fehlereinträge (F01 …), nicht die Tabelle „Flüchtigkeit je Klausur“
        f_rows = [r for r in parse_md_table(mdir / "01_status" / "fehlerlog.md")
                  if re.match(r"^[A-Z]\d{2,}$", (r.get("ID") or "").strip())]
        f_arch = parse_archive_table(mdir / "01_status" / "fehlerlog.md")
        t_rows = parse_md_table(mdir / "01_status" / "themen_status.md")
        lernblock_log = [
            {**r, "frei": (r.get("Frei") or "").strip().lower() == "ja", "faellig": faelligkeit(r, today)}
            for r in parse_md_table(mdir / "01_status" / "lernblock_log.md")
        ]

        pcts: list[float] = []
        part_pcts: dict[str, list[float]] = {p["label"]: [] for p in mcfg["parts"]}
        klausuren: list[dict[str, Any]] = []
        written_nrs: set[str] = set()
        mod_dates: list[date] = []
        reg_cnt = 0

        for r in k_rows:
            nr = (r.get("Nr") or "").strip().upper()
            if nr:
                written_nrs.add(nr)
            if nr and nr != "K00":
                reg_cnt += 1
            d_obj = _parse_iso_date(r.get("Datum"))
            if d_obj:
                mod_dates.append(d_obj)
            pct = _parse_pct(r.get("Prozent"))
            if pct is not None:
                pcts.append(pct)

            row_parts: dict[str, float | None] = {}
            for p in mcfg["parts"]:
                p_val = _parse_pct(r.get(p["column"]))
                row_parts[p["label"]] = p_val
                if p_val is not None:
                    part_pcts[p["label"]].append(p_val)

            na_done = "[x]" in (r.get("Nacharbeit erledigt") or "").lower()
            klausuren.append(
                {
                    **r,
                    "pct": pct,
                    "parts_pct": row_parts,
                    "nacharbeit_done": na_done,
                }
            )

        created = scan_created_exams(mdir)
        planned_exams = [e for e in created if e["nr"] and e["nr"] not in written_nrs]
        for e in created:
            ed = _parse_iso_date(e.get("effective_date"))
            if ed:
                mod_dates.append(ed)
            if e["nr"] and e["nr"] not in written_nrs and e["nr"] != "K00":
                reg_cnt += 1

        last_dates[code] = max(mod_dates) if mod_dates else None
        regular_counts[code] = reg_cnt

        nacharbeiten = scan_nacharbeiten(mdir, klausuren)
        open_f = [r for r in f_rows if (r.get("Stand") or "").strip() != "3/3" and (r.get("ID") or "").strip()]

        sitzt_t = [r for r in t_rows if (r.get("Status") or "").strip().lower() == "sitzt"]
        aufbau_t = [r for r in t_rows if (r.get("Status") or "").strip().lower() == "im aufbau"]
        open_t = [r for r in t_rows if (r.get("Status") or "").strip().lower() == "offen"]
        aufbau_ungeprueft = [
            r for r in aufbau_t if (r.get("Zuletzt geübt") or "").strip() in ("", "-", "–")
        ]
        aufbau_geuebt = [r for r in aufbau_t if r not in aufbau_ungeprueft]

        part_avgs = [
            {
                "label": p["label"],
                "hurdle_pct": p.get("hurdle_pct"),
                "avg": round(sum(part_pcts[p["label"]]) / len(part_pcts[p["label"]]), 1)
                if part_pcts[p["label"]]
                else None,
            }
            for p in mcfg["parts"]
        ]

        modules_data[code] = {
            "code": code,
            "short": mcfg["short"],
            "folder": mcfg["folder"],
            "name": mcfg["name"],
            "exam_iso": mcfg["exam"].isoformat(),
            "exam_display": mcfg["exam"].strftime("%d.%m.%Y"),
            "exam_points": mcfg["exam_points"],
            "exam_minutes": mcfg["exam_minutes"],
            "days_left": days_left,
            "klausuren": klausuren,
            "planned_exams": planned_exams,
            "nacharbeiten": nacharbeiten,
            "lernblock_log": lernblock_log,
            "fehler_open": open_f,
            "fehler_archived": f_arch,
            "themen": t_rows,
            "part_avgs": part_avgs,
            "summary": {
                "klausuren_count": len(k_rows),
                "planned_count": len(planned_exams),
                "avg_all": round(sum(pcts) / len(pcts), 1) if pcts else None,
                "avg_last3": round(sum(pcts[-3:]) / len(pcts[-3:]), 1) if pcts else None,
                "trend": trend_label(pcts),
                "last_exam": (
                    f"{k_rows[-1].get('Nr')} ({k_rows[-1].get('Datum')}) – {k_rows[-1].get('Prozent')}"
                    if k_rows
                    else None
                ),
                "themen_total": len(t_rows),
                "themen_sitzt": len(sitzt_t),
                "themen_aufbau": len(aufbau_t),
                "themen_aufbau_geuebt": len(aufbau_geuebt),
                "themen_aufbau_ungeprueft": len(aufbau_ungeprueft),
                "themen_offen": len(open_t),
                "fehler_open_count": len(open_f),
                "fehler_archived_count": len(f_arch),
            },
        }

    # Dynamischer 1:1-Takt über beliebig viele Module
    ordered_mods = sorted(
        sem_cfg["modules_list"],
        key=lambda m: (
            0 if last_dates[m["code"]] is None else 1,
            last_dates[m["code"]] or date.min,
            regular_counts[m["code"]],
            m["exam"],
        ),
    )
    if ordered_mods:
        nxt_mod = ordered_mods[0]
        nxt_code = nxt_mod["code"]
        if last_dates[nxt_code] is None:
            reason = f"noch keine {nxt_code}-Klausur erstellt (Prüfung am {nxt_mod['exam'].strftime('%d.%m.%Y')})"
        else:
            reason = f"letzte {nxt_code}-Klausur ({last_dates[nxt_code]}) liegt am längsten zurück"
    else:
        nxt_code, reason = "-", "keine Module in semester_config.json konfiguriert"

    return {
        "semester": sem_cfg["semester"],
        "date": today.isoformat(),
        "generated_at": now_iso,
        "module_order": [m["code"] for m in sem_cfg["modules_list"]],
        "modules": modules_data,
        "next_module": {"code": nxt_code, "reason": reason},
        "week_cap": week_cap(sem_cfg["wochenplan"], modules_data, today),
        "milestones": sem_cfg["milestones"],
        "git_history": collect_git_history(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="FernUni-Trainer Statistik")
    parser.add_argument("--json", action="store_true", help="Statistik als JSON ausgeben")
    parser.add_argument("--write-git-cache", action="store_true", help="Git-Cache aktualisieren")
    args = parser.parse_args()

    if args.write_git_cache:
        cache_path = export_git_history_cache()
        if not args.json:
            print(f"OK: {cache_path}")
            return

    data = collect_stats()
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    print(f"# FernUni-Trainer Statistik · {data['semester']} (Stand: {data['date']})\n")
    for code in data["module_order"]:
        m = data["modules"][code]
        s = m["summary"]
        print(f"## Modul {code} – {m['name']} (Klausur: {m['exam_display']} · noch {m['days_left']} Tage)")
        print(f"- Klausuren geschrieben: {s['klausuren_count']}")
        if m["planned_exams"]:
            p_str = ", ".join(f"{e['nr']} (Machen am {e['machen_am'] or e['datum']})" for e in m["planned_exams"])
            print(f"- Geplant / erstellt (noch nicht geschrieben): {p_str}")
        if s["avg_all"] is not None:
            print(f"- Schnitt gesamt: {s['avg_all']:.1f} % | Letzte 3: {s['avg_last3']:.1f} % | Trend: {s['trend']}")
            print(f"- Letzte Klausur: {s['last_exam']}")
        else:
            print("- Noch keine Klausur eingetragen.")

        if m["part_avgs"] and s["klausuren_count"] > 0:
            p_parts = []
            for pa in m["part_avgs"]:
                val = f"{pa['avg']:.1f} %" if pa["avg"] is not None else "–"
                hurdle = f" (Hürde {pa['hurdle_pct']} %)" if pa.get("hurdle_pct") else ""
                p_parts.append(f"{pa['label']} Ø {val}{hurdle}")
            print(f"- Teil-Split {code}: " + " | ".join(p_parts))

        print(
            f"- Themen: {s['themen_sitzt']}/{s['themen_total']} sitzen, "
            f"{s['themen_aufbau_geuebt']} geübt / {s['themen_aufbau_ungeprueft']} ungeprüft (im Aufbau), "
            f"{s['themen_offen']} offen"
        )
        frei = [f"{r.get('ID', '')} {r.get('Teilthema', '')}".strip() for r in m["lernblock_log"] if r["frei"]]
        print(f"- Frei für Klausuren: {len(frei)}/{len(m['lernblock_log'])} Teilthemen" + (f" ({'; '.join(frei)})" if frei else ""))
        print(f"- Offene Fehlerlog-Einträge (< 3/3): {s['fehler_open_count']}\n")

    nxt = data["next_module"]
    wc = data["week_cap"]
    if wc:
        p = wc["phase"]
        print(
            f"==> Wochenplan bis {p['bis']}: {p['neue_themen']} neue Themen · {p['wiederholungen']} Wiederholung(en) · "
            f"{p['klausuren']} Klausur(en) · {p['nacharbeiten']} Nacharbeit(en)"
        )
        if wc["reached"]:
            print(f"==> Wochenlimit erreicht ({wc['iso_week']}: {wc['count']}/{wc['limit']} Klausuren) — diese Woche keine weitere Klausur!")
    else:
        print("==> Kein aktueller Wochenplan in semester_config.json (Feld `wochenplan`).")
    print(f"==> Nächstes Modul laut 1:1-Takt: **{nxt['code']}** ({nxt['reason']})")


if __name__ == "__main__":
    main()
