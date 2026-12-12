"""Command-line interface."""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .report import generate
from .scanner import scan

def load_rules(config_path):
    if not config_path:
        return []
    data = json.loads(Path(config_path).read_text(encoding="utf-8"))
    return data.get("source_rules", [])

def main(argv=None):
    parser = argparse.ArgumentParser(prog="vap", description="Read-only video archive inventory and source profiler")
    parser.add_argument("--version", action="version", version=f"vap {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    p_scan = sub.add_parser("scan", help="scan a media directory without modifying media")
    p_scan.add_argument("root", type=Path)
    p_scan.add_argument("--db", type=Path, default=Path("vap-data/catalog.sqlite3"))
    p_scan.add_argument("--report-dir", type=Path, default=Path("vap-data/report"))
    p_scan.add_argument("--ffprobe", default=shutil.which("ffprobe") or "ffprobe")
    p_scan.add_argument("--workers", type=int, default=4)
    p_scan.add_argument("--timeout", type=int, default=60)
    p_scan.add_argument("--config")
    p_scan.add_argument("--no-report", action="store_true")

    p_report = sub.add_parser("report", help="regenerate reports from an existing database")
    p_report.add_argument("--db", type=Path, required=True)
    p_report.add_argument("--root", type=Path, required=True)
    p_report.add_argument("--report-dir", type=Path, required=True)

    p_groups = sub.add_parser("groups", help="print profile group summary")
    p_groups.add_argument("--db", type=Path, required=True)
    p_groups.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)

    try:
        if args.command == "scan":
            result = scan(args.root, args.db, args.ffprobe, args.workers, args.timeout, load_rules(args.config))
            if not args.no_report:
                result["report_summary"] = generate(args.db, args.root.resolve(), args.report_dir)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["errors"] == 0 else 2
        if args.command == "report":
            print(json.dumps(generate(args.db, args.root, args.report_dir), ensure_ascii=False, indent=2))
            return 0
        if args.command == "groups":
            conn = sqlite3.connect(args.db)
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""SELECT source_name,source_kind,codec,width,height,fps_bucket,bit_depth,
                dynamic_range,COUNT(*) AS files,SUM(size_bytes) AS bytes
                FROM videos WHERE root=? GROUP BY profile_key ORDER BY bytes DESC""",
                (str(args.root.resolve()),)).fetchall()
            print(json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=2))
            conn.close()
            return 0
    except (OSError, ValueError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(f"vap: error: {exc}", file=sys.stderr)
        return 1
    return 1
