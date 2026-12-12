"""CSV, JSON and self-contained HTML reports."""
from __future__ import annotations

import csv
import html
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

VIDEO_COLUMNS = [
    "relative_path","filename","size_bytes","duration","source_name","source_kind",
    "source_confidence","codec","codec_profile","width","height","fps","fps_bucket",
    "pixel_format","bit_depth","dynamic_range","format_bitrate","make","model",
    "software","creation_time","probe_status","probe_error","profile_key"
]

def _rows(conn, root):
    return conn.execute("SELECT * FROM videos WHERE root=? ORDER BY source_name,profile_key,relative_path",
                        (str(root.resolve()),)).fetchall()

def _write_csv(path, rows, columns):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))

def generate(db_path: Path, root: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = _rows(conn, root)
    groups = defaultdict(list)
    for row in rows:
        groups[row["profile_key"]].append(dict(row))
    summaries = []
    for key, items in groups.items():
        first = items[0]
        summaries.append({
            "profile_key": key, "source_name": first["source_name"],
            "source_kind": first["source_kind"], "codec": first["codec"],
            "width": first["width"], "height": first["height"], "fps_bucket": first["fps_bucket"],
            "bit_depth": first["bit_depth"], "dynamic_range": first["dynamic_range"],
            "file_count": len(items), "total_bytes": sum(x["size_bytes"] or 0 for x in items),
            "probe_errors": sum(x["probe_status"] != "ok" for x in items),
        })
    summaries.sort(key=lambda x: x["total_bytes"], reverse=True)
    _write_csv(out_dir / "inventory.csv", rows, VIDEO_COLUMNS)
    _write_csv(out_dir / "groups.csv", summaries, list(summaries[0].keys()) if summaries else
               ["profile_key","source_name","source_kind","codec","width","height","fps_bucket","bit_depth","dynamic_range","file_count","total_bytes","probe_errors"])
    (out_dir / "groups.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    total_bytes = sum(r["size_bytes"] or 0 for r in rows)
    body = [
        "<!doctype html><html lang='zh-CN'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>",
        "<title>Video Archive Profiler</title><style>body{font:15px system-ui;margin:2rem;color:#222}table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{padding:.55rem;border-bottom:1px solid #ddd;text-align:left}th{background:#f4f4f4}code{overflow-wrap:anywhere}.cards{display:flex;gap:1rem;flex-wrap:wrap}.card{padding:1rem;background:#f4f6f8;border-radius:8px;min-width:150px}</style>",
        "<h1>Video Archive Profiler</h1><p>只读扫描报告</p><div class='cards'>",
        f"<div class='card'><b>{len(rows):,}</b><br>视频文件</div>",
        f"<div class='card'><b>{total_bytes/1e9:.2f} GB</b><br>总容量（十进制）</div>",
        f"<div class='card'><b>{len(summaries):,}</b><br>技术配置组</div>",
        f"<div class='card'><b>{sum(r['probe_status']!='ok' for r in rows):,}</b><br>探测失败</div></div>",
        "<h2>来源 × 技术规格分组</h2><table><thead><tr><th>来源</th><th>类型</th><th>编码</th><th>分辨率</th><th>帧率</th><th>位深</th><th>文件数</th><th>容量 GB</th></tr></thead><tbody>"
    ]
    for g in summaries:
        body.append("<tr>" + "".join(f"<td>{html.escape(str(v if v is not None else ''))}</td>" for v in [
            g["source_name"],g["source_kind"],g["codec"],f'{g["width"]}×{g["height"]}',
            g["fps_bucket"],g["bit_depth"],g["file_count"],f'{g["total_bytes"]/1e9:.3f}'
        ]) + "</tr>")
    body.append("</tbody></table><p>详细路径和文件信息见同目录 inventory.csv。报告可能包含隐私信息，请勿公开上传。</p></html>")
    (out_dir / "report.html").write_text("\n".join(body), encoding="utf-8")
    conn.close()
    return {"files": len(rows), "groups": len(summaries), "total_bytes": total_bytes,
            "report": str((out_dir / "report.html").resolve())}
