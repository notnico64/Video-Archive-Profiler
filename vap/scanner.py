"""Read-only filesystem scanner backed by FFprobe."""
from __future__ import annotations

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .classify import VIDEO_EXTENSIONS, identify_source, profile_key, technical_profile
from .db import connect, upsert_video

def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def discover(root: Path):
    for base, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(base) / d).is_symlink()]
        for name in names:
            path = Path(base) / name
            if path.suffix.lower() in VIDEO_EXTENSIONS and not path.is_symlink():
                yield path

def probe_file(path: Path, ffprobe: str, timeout: int):
    cmd = [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError((result.stderr or f"ffprobe exit {result.returncode}").strip()[:2000])
    return json.loads(result.stdout)

def _ratio(value):
    try:
        a, b = str(value).split("/", 1)
        return float(a) / float(b) if float(b) else None
    except (ValueError, ZeroDivisionError, AttributeError):
        return None

def inspect(path: Path, root: Path, ffprobe: str, timeout: int, rules: list[dict]):
    stat = path.stat()
    base = {
        "root": str(root.resolve()), "relative_path": path.relative_to(root).as_posix(),
        "absolute_path": str(path.resolve()), "filename": path.name,
        "extension": path.suffix.lower(), "size_bytes": stat.st_size,
        "mtime_ns": stat.st_mtime_ns, "scanned_at": _utc_now(),
        "probe_status": "ok", "probe_error": None,
    }
    try:
        data = probe_file(path, ffprobe, timeout)
        fmt = data.get("format") or {}
        streams = data.get("streams") or []
        video = next((s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), {})
        audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
        tags = {}
        tags.update(fmt.get("tags") or {})
        tags.update(video.get("tags") or {})
        tags_l = {str(k).lower(): str(v) for k, v in tags.items()}
        tech = technical_profile(video, fmt)
        source_name, source_kind, confidence, evidence = identify_source(path, tags, rules)
        base.update({
            "duration": _to_float(fmt.get("duration")),
            "format_name": fmt.get("format_name"),
            "format_bitrate": _to_int(fmt.get("bit_rate")),
            "container_tags_json": tags,
            "stream_index": video.get("index"),
            "codec": tech["codec"], "codec_profile": tech["codec_profile"],
            "width": tech["width"], "height": tech["height"],
            "fps": _ratio(video.get("avg_frame_rate") or video.get("r_frame_rate")),
            "fps_bucket": tech["fps_bucket"], "pixel_format": tech["pixel_format"],
            "bit_depth": tech["bit_depth"],
            "color_primaries": video.get("color_primaries"),
            "color_transfer": tech["color_transfer"], "color_space": video.get("color_space"),
            "dynamic_range": tech["dynamic_range"],
            "audio_codec": audio.get("codec_name"), "audio_channels": audio.get("channels"),
            "audio_sample_rate": _to_int(audio.get("sample_rate")),
            "make": tags_l.get("make"), "model": tags_l.get("model"),
            "software": tags_l.get("software"),
            "creation_time": tags_l.get("creation_time") or tags_l.get("date"),
            "location_present": int(any("location" in k.lower() or "gps" in k.lower() for k in tags_l)),
            "source_name": source_name, "source_kind": source_kind,
            "source_confidence": confidence, "source_evidence_json": evidence,
            "profile_key": profile_key(source_name, tech),
        })
    except Exception as exc:
        base.update({"probe_status": "error", "probe_error": str(exc)[:2000],
                     "source_name": "Unknown", "source_kind": "unknown",
                     "source_confidence": "low", "source_evidence_json": ["probe failed"],
                     "profile_key": "unknown"})
    return base

def _to_float(value):
    try: return float(value)
    except (TypeError, ValueError): return None

def _to_int(value):
    try: return int(value)
    except (TypeError, ValueError): return None

def scan(root: Path, db_path: Path, ffprobe: str, workers: int, timeout: int, rules: list[dict]):
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Scan root is not a directory: {root}")
    conn = connect(db_path.expanduser().resolve())
    started = _utc_now()
    cur = conn.execute("INSERT INTO scan_runs(root,started_at) VALUES (?,?)", (str(root), started))
    run_id = cur.lastrowid
    paths = list(discover(root))
    errors = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(inspect, p, root, ffprobe, timeout, rules): p for p in paths}
        for future in as_completed(futures):
            try:
                row = future.result()
                errors += row["probe_status"] != "ok"
                upsert_video(conn, row)
            except Exception:
                errors += 1
            if len(futures) and (len(futures) - len([f for f in futures if f.done()])) % 50 == 0:
                conn.commit()
    conn.execute("UPDATE scan_runs SET finished_at=?,files_seen=?,files_probed=?,errors=? WHERE id=?",
                 (_utc_now(), len(paths), len(paths)-errors, errors, run_id))
    conn.commit()
    conn.close()
    return {"run_id": run_id, "files_seen": len(paths), "files_probed": len(paths)-errors,
            "errors": errors, "root": str(root)}

