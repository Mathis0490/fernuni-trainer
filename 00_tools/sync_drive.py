#!/usr/bin/env python3
"""Synchronize FernUni-Trainer PDFs and RemNote exports with Google Drive."""

from __future__ import annotations

import plattform  # noqa: F401  (UTF-8-Ausgabe, Bibliothekspfade)

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
CONFIG_PATH = TOOLS_DIR / "drive_config.json"
FOLDER_MIME = "application/vnd.google-apps.folder"
ID_RE = re.compile(r"\bID:\s*([A-Za-z0-9_-]+)")
DATE_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_(?:(?:Vormittag|Nachmittag|Abend)_)?")


class DriveCommandError(RuntimeError):
    """Raised when the gdrive CLI fails or returns an unparseable result."""


def load_config() -> dict[str, Any]:
    """Load Drive folder IDs and URLs from drive_config.json."""
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Drive config not found: {CONFIG_PATH}")
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def run_gdrive(args: list[str]) -> str:
    """Execute a gdrive CLI subcommand and return stripped stdout."""
    proc = subprocess.run(["gdrive", *args], capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        combined = f"{proc.stdout}\n{proc.stderr}".strip()
        if "rateLimitExceeded" in combined or "RATE_LIMIT_EXCEEDED" in combined:
            raise DriveCommandError(
                "Google Drive API rate limit reached; wait ~60s and re-run "
                "(command is idempotent)."
            )
        raise DriveCommandError(f"gdrive {' '.join(args)} failed: {combined}")
    return proc.stdout.strip()


def list_folder(folder_id: str) -> list[dict[str, Any]]:
    """Return all non-trashed entries inside a Drive folder."""
    raw = run_gdrive(["readonly", "ls", folder_id, "--max", "0", "--json"])
    if not raw:
        return []
    data = json.loads(raw)
    if not isinstance(data, list):
        raise DriveCommandError(f"Unexpected ls JSON response for {folder_id}: {raw}")
    return data


def extract_id(raw: str, fallback_parent: str | None = None, name: str | None = None) -> str:
    """Parse a Drive file/folder ID from gdrive output or verify via folder listing."""
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("id"):
                return str(parsed["id"])
        except json.JSONDecodeError:
            pass
        match = ID_RE.search(raw)
        if match:
            return match.group(1)

    if fallback_parent and name:
        matches = [item["id"] for item in list_folder(fallback_parent) if item.get("name") == name]
        if matches:
            return str(matches[-1])

    raise DriveCommandError(f"Could not extract Drive ID from output: {raw!r}")


def find_entry(
    entries: list[dict[str, Any]],
    name: str,
    mime_type: str | None = None,
) -> dict[str, Any] | None:
    """Find the most recent matching item by exact name and optional mimeType."""
    matches = [
        item
        for item in entries
        if item.get("name") == name and (mime_type is None or item.get("mimeType") == mime_type)
    ]
    return matches[-1] if matches else None


def ensure_subfolder(parent_id: str, folder_name: str) -> str:
    """Return the ID of folder_name under parent_id, creating it if absent."""
    existing = find_entry(list_folder(parent_id), folder_name, FOLDER_MIME)
    if existing:
        return str(existing["id"])
    raw = run_gdrive(["mutate", "mkdir", folder_name, "--parent", parent_id, "--json"])
    return extract_id(raw, fallback_parent=parent_id, name=folder_name)


def folder_url(folder_id: str) -> str:
    """Return the canonical Google Drive folder URL."""
    return f"https://drive.google.com/drive/folders/{folder_id}"


def sync_druck_pdf(
    file_path: Path,
    source_drive_id: str,
    druck_folder_id: str,
    druck_entries: list[dict[str, Any]],
    druck_name: str,
) -> str:
    """Copy a newly uploaded PDF to 00_JETZT_DRUCKEN or update it in place."""
    existing = find_entry(druck_entries, druck_name)
    if existing:
        run_gdrive(["mutate", "update", str(existing["id"]), str(file_path)])
        return "updated"
    run_gdrive(["mutate", "cp", source_drive_id, druck_name, "--parent", druck_folder_id, "--json"])
    return "copied"


def handle_upload(args: argparse.Namespace, config: dict[str, Any]) -> int:
    """Upload exam or Nacharbeit files into the module folder and 00_JETZT_DRUCKEN."""
    local_files = [Path(p).resolve() for p in args.files]
    missing = [str(p) for p in local_files if not p.is_file()]
    if missing:
        print(f"ERROR: Files not found: {', '.join(missing)}", file=sys.stderr)
        return 1

    due_str = ""
    if getattr(args, "due", None):
        due_str = args.due.strip()
        try:
            dt.date.fromisoformat(due_str)
        except ValueError:
            print(
                f"ERROR: Ungültiges Datum für --due (erwartet YYYY-MM-DD): {due_str!r}",
                file=sys.stderr,
            )
            return 1
    slot = (getattr(args, "slot", None) or "").strip()
    due_prefix = f"{due_str}_{slot}_" if (due_str and slot) else (f"{due_str}_" if due_str else "")

    tag = args.tag.strip()
    folder_name = args.folder_name or f"{dt.date.today().isoformat()}_{tag}_{args.kind}"
    module_folder_id = config["modules"][args.modul]["folder_id"]
    target_folder_id = ensure_subfolder(module_folder_id, folder_name)

    target_entries = list_folder(target_folder_id)
    druck_folder_id = config["jetzt_drucken_id"]
    druck_entries = [] if args.no_druck else list_folder(druck_folder_id)

    results: list[dict[str, str]] = []
    for path in local_files:
        existing = find_entry(target_entries, path.name)
        if existing:
            file_id = str(existing["id"])
            run_gdrive(["mutate", "update", file_id, str(path)])
            action = "updated"
        else:
            raw = run_gdrive(["mutate", "upload", str(path), "--parent", target_folder_id, "--json"])
            file_id = extract_id(raw, fallback_parent=target_folder_id, name=path.name)
            action = "uploaded"

        druck_status = "skipped"
        druck_name = ""
        if not args.no_druck and path.suffix.lower() == ".pdf":
            druck_name = f"{due_prefix}{args.modul}_{tag}_{path.name}"
            druck_status = sync_druck_pdf(
                path, file_id, druck_folder_id, druck_entries, druck_name
            )

        results.append(
            {
                "file": path.name,
                "action": action,
                "drive_id": file_id,
                "druck_name": druck_name,
                "druck_action": druck_status,
            }
        )

    payload = {
        "modul": args.modul,
        "tag": tag,
        "kind": args.kind,
        "due": due_str,
        "target_folder_id": target_folder_id,
        "target_folder_url": folder_url(target_folder_id),
        "jetzt_drucken_url": config["jetzt_drucken_url"],
        "files": results,
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Zielordner ({folder_name}): {payload['target_folder_url']}")
        print(f"Druckordner (00_JETZT_DRUCKEN): {payload['jetzt_drucken_url']}")
        for item in results:
            extra = f" -> Druck: {item['druck_name']} ({item['druck_action']})" if item["druck_name"] else ""
            print(f"  - {item['file']}: {item['action']} (ID: {item['drive_id']}){extra}")
    return 0


def matches_done_filter(name: str, modul: str, tag: str, kind: str) -> bool:
    """Return True for canonical print PDFs and tablet-annotated copies of the same item."""
    clean_name = DATE_PREFIX_RE.sub("", name)
    prefix = f"{modul}_{tag}_"
    if not clean_name.startswith(prefix):
        return False
    suffix = clean_name[len(prefix):]
    # Tablet-Apps hängen beim Export oft _YYYYMMDDHHMM_12345.pdf an
    base_suffix = re.sub(r"_\d{8,14}(?:_\d+)?\.pdf$", ".pdf", suffix)
    if kind == "klausur":
        return base_suffix == "aufgaben_tablet.pdf"
    if kind == "nacharbeit":
        return base_suffix in ("nacharbeit_blatt.pdf", "nacharbeit_loesung.pdf")
    return base_suffix in ("aufgaben_tablet.pdf", "nacharbeit_blatt.pdf", "nacharbeit_loesung.pdf")


def _item_size(item: dict[str, Any]) -> int:
    try:
        return int(item.get("size") or 0)
    except (TypeError, ValueError):
        return 0


def _erledigt_folder_for(config: dict[str, Any], modul: str) -> str:
    """Return (or lazily create) the 99_Erledigt/<modul> folder ID under 00_JETZT_DRUCKEN."""
    mod_cfg = config.get("modules", {}).get(modul, {})
    if mod_cfg.get("erledigt_folder_id"):
        return str(mod_cfg["erledigt_folder_id"])
    erledigt_root = config.get("erledigt_folder_id") or ensure_subfolder(
        config["jetzt_drucken_id"], "99_Erledigt"
    )
    return ensure_subfolder(str(erledigt_root), modul)


def handle_done(args: argparse.Namespace, config: dict[str, Any]) -> int:
    """Clean 00_JETZT_DRUCKEN: trash empty print copies and move annotated scans to 99_Erledigt/<modul>."""
    tag = args.tag.strip()
    druck_folder_id = config["jetzt_drucken_id"]
    entries = list_folder(druck_folder_id)
    targets = [
        item
        for item in entries
        if item.get("mimeType") != FOLDER_MIME
        and matches_done_filter(item.get("name", ""), args.modul, tag, args.kind)
    ]

    by_name: dict[str, list[dict[str, Any]]] = {}
    for item in targets:
        by_name.setdefault(str(item.get("name", "")), []).append(item)

    trashed: list[dict[str, str]] = []
    moved: list[dict[str, str]] = []
    force = bool(getattr(args, "force", False))
    erledigt_id: str | None = None

    def move_to_erledigt(item: dict[str, Any], name: str) -> None:
        nonlocal erledigt_id
        if erledigt_id is None:
            erledigt_id = _erledigt_folder_for(config, args.modul)
        run_gdrive(["mutate", "mv", str(item["id"]), erledigt_id])
        moved.append({"id": str(item["id"]), "name": name, "dest": f"99_Erledigt/{args.modul}"})

    for name, group in by_name.items():
        if len(group) > 1:
            ordered = sorted(group, key=_item_size)
            largest = ordered[-1]
            move_to_erledigt(largest, name)
            for item in ordered[:-1]:
                sz = _item_size(item)
                if sz < 100_000 or force:
                    run_gdrive(["mutate", "trash", str(item["id"])])
                    trashed.append({"id": str(item["id"]), "name": name})
                else:
                    move_to_erledigt(item, name)
        else:
            item = group[0]
            sz = _item_size(item)
            if sz >= 100_000 and not force:
                move_to_erledigt(item, name)
            else:
                run_gdrive(["mutate", "trash", str(item["id"])])
                trashed.append({"id": str(item["id"]), "name": name})

    payload = {
        "modul": args.modul,
        "tag": tag,
        "kind": args.kind,
        "trashed": trashed,
        "moved": moved,
        "jetzt_drucken_url": config["jetzt_drucken_url"],
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Druckordner (00_JETZT_DRUCKEN): {payload['jetzt_drucken_url']}")
        if not trashed and not moved:
            print(f"  Keine offenen Druckdateien für {args.modul}_{tag} ({args.kind}) gefunden.")
        for item in trashed:
            print(f"  - Leere Druckkopie entfernt: {item['name']} (ID: {item['id']})")
        for item in moved:
            print(f"  -> Bearbeitete PDF verschoben nach {item['dest']}: {item['name']} (ID: {item['id']})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI parser for upload and done subcommands."""
    parser = argparse.ArgumentParser(
        description="Synchronisiert Klausuren und Nacharbeiten mit Google Drive (Archiv + 00_JETZT_DRUCKEN)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    up = sub.add_parser("upload", help="Dateien in Modulordner laden und PDFs nach 00_JETZT_DRUCKEN kopieren.")
    up.add_argument("--modul", required=True, help="Modulnummer laut drive_config.json")
    up.add_argument("--tag", required=True, help="Klausur-Tag, z. B. K01 oder K02")
    up.add_argument("--kind", required=True, choices=["klausur", "nacharbeit"], help="Dateityp")
    up.add_argument("--folder-name", help="Optionaler Unterordnername (Standard: YYYY-MM-DD_<tag>_<kind>)")
    up.add_argument("--due", help="Optionales Durchführungsdatum YYYY-MM-DD als Präfix in 00_JETZT_DRUCKEN")
    up.add_argument("--slot", help="Optionale Tageszeit (z. B. Vormittag, Nachmittag, Abend) nach --due in 00_JETZT_DRUCKEN")
    up.add_argument("--no-druck", action="store_true", help="PDFs nicht nach 00_JETZT_DRUCKEN kopieren")
    up.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    up.add_argument("files", nargs="+", help="Lokale Dateien fuer den Upload")

    dn = sub.add_parser("done", help="Erledigte Kopien aus 00_JETZT_DRUCKEN entfernen (Archiv bleibt erhalten).")
    dn.add_argument("--modul", required=True, help="Modulnummer laut drive_config.json")
    dn.add_argument("--tag", required=True, help="Klausur-Tag, z. B. K01 oder K02")
    dn.add_argument(
        "--kind",
        default="all",
        choices=["klausur", "nacharbeit", "all"],
        help="Welche Druckkopien entfernt werden sollen (Standard: all)",
    )
    dn.add_argument("--force", action="store_true", help="Auch große Dateien (>= 400 KB) aus 00_JETZT_DRUCKEN entfernen")
    dn.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        config = load_config()
        if args.command == "upload":
            return handle_upload(args, config)
        return handle_done(args, config)
    except (DriveCommandError, FileNotFoundError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
