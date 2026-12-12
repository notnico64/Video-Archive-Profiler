"""SQLite persistence."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS scan_runs (
 id INTEGER PRIMARY KEY, root TEXT NOT NULL, started_at TEXT NOT NULL,
 finished_at TEXT, files_seen INTEGER DEFAULT 0, files_probed INTEGER DEFAULT 0,
 errors INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS videos (
 id INTEGER PRIMARY KEY, root TEXT NOT NULL, relative_path TEXT NOT NULL,
 absolute_path TEXT NOT NULL, filename TEXT NOT NULL, extension TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, duration REAL,
 format_name TEXT, format_bitrate INTEGER, container_tags_json TEXT,
 stream_index INTEGER, codec TEXT, codec_profile TEXT, width INTEGER, height INTEGER,
 fps REAL, fps_bucket TEXT, pixel_format TEXT, bit_depth TEXT,
 color_primaries TEXT, color_transfer TEXT, color_space TEXT, dynamic_range TEXT,
 audio_codec TEXT, audio_channels INTEGER, audio_sample_rate INTEGER,
 make TEXT, model TEXT, software TEXT, creation_time TEXT, location_present INTEGER DEFAULT 0,
 source_name TEXT, source_kind TEXT, source_confidence TEXT, source_evidence_json TEXT,
 profile_key TEXT, probe_status TEXT NOT NULL, probe_error TEXT,
 scanned_at TEXT NOT NULL,
 UNIQUE(root, relative_path)
);
CREATE INDEX IF NOT EXISTS idx_videos_profile ON videos(profile_key);
CREATE INDEX IF NOT EXISTS idx_videos_source ON videos(source_name, source_kind);
"""

def connect(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn

def upsert_video(conn, row: dict):
    columns = list(row.keys())
    placeholders = ",".join("?" for _ in columns)
    updates = ",".join(f"{c}=excluded.{c}" for c in columns if c not in {"root", "relative_path"})
    sql = f"INSERT INTO videos ({','.join(columns)}) VALUES ({placeholders}) ON CONFLICT(root,relative_path) DO UPDATE SET {updates}"
    conn.execute(sql, [json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in row.values()])
