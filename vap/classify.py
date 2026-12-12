"""Conservative source identification and technical profile grouping."""
from __future__ import annotations

import re
from pathlib import Path

VIDEO_EXTENSIONS = {
    ".mp4", ".m4v", ".mov", ".mkv", ".avi", ".webm", ".mts", ".m2ts",
    ".3gp", ".3g2", ".mpg", ".mpeg", ".wmv", ".flv", ".ts",
}

PLATFORM_HINTS = {
    "instagram": ("instagram", "insta"),
    "xiaohongshu": ("xiaohongshu", "rednote", "小红书", "xhs"),
    "tiktok": ("tiktok",),
    "douyin": ("douyin", "抖音"),
    "youtube": ("youtube", "yt-dlp"),
    "facebook": ("facebook", "fb_video"),
    "weibo": ("weibo", "微博"),
}

CAMERA_DIRS = {"camera", "dcim", "100media", "100and 1", "video"}

def _matches(patterns, value):
    if not value:
        return False
    for pattern in patterns or []:
        try:
            if re.search(pattern, value):
                return True
        except re.error:
            continue
    return False

def identify_source(path: Path, tags: dict, rules: list[dict] | None = None):
    """Return (source_name, source_kind, confidence, evidence)."""
    full = str(path).replace("\\", "/")
    filename = path.name
    tags_l = {str(k).lower(): str(v) for k, v in (tags or {}).items()}
    make = tags_l.get("make", "")
    model = tags_l.get("model", "")
    software = tags_l.get("software", "")
    evidence = []

    for rule in rules or []:
        checks = []
        checks.append(not rule.get("path_regex") or _matches(rule["path_regex"], full))
        checks.append(not rule.get("filename_regex") or _matches(rule["filename_regex"], filename))
        checks.append(not rule.get("model_regex") or _matches(rule["model_regex"], model))
        checks.append(not rule.get("make_regex") or _matches(rule["make_regex"], make))
        checks.append(not rule.get("software_regex") or _matches(rule["software_regex"], software))
        if all(checks):
            return (rule.get("name", "Custom source"),
                    rule.get("kind", "custom"),
                    rule.get("confidence", "high"),
                    ["matched custom rule"])

    lower = full.lower()
    for platform, hints in PLATFORM_HINTS.items():
        if any(h in lower for h in hints):
            return (platform, "social_media", "high", [f"path contains platform hint: {platform}"])

    # Camera folders plus device metadata provide a strong camera-origin signal.
    parts = {p.lower() for p in path.parts}
    has_camera_dir = bool(parts & CAMERA_DIRS) or "/dcim/" in lower or "/camera/" in lower
    device = " ".join(x for x in (make, model) if x).strip()
    if has_camera_dir and device:
        return (device, "phone_camera", "high", ["camera directory", "device metadata"])
    if device:
        return (device, "device_metadata", "medium", ["device metadata"])

    if re.match(r"^(VID|IMG|MOV|PXL|DSC)[_-]?\d{6,}", filename, re.I):
        return ("Unidentified camera", "possible_camera", "low", ["camera-like filename"])
    return ("Unknown", "unknown", "low", ["no reliable source evidence"])

def _fps_bucket(value):
    if value is None:
        return "unknown"
    try:
        fps = float(value)
    except (TypeError, ValueError):
        return "unknown"
    common = [(23.976, "23.976"), (24, "24"), (25, "25"), (29.97, "29.97"),
              (30, "30"), (50, "50"), (59.94, "59.94"), (60, "60"),
              (120, "120")]
    for target, label in common:
        if abs(fps - target) < 0.08:
            return label
    return f"{fps:.3f}".rstrip("0").rstrip(".")

def technical_profile(stream: dict, format_info: dict):
    width = stream.get("width")
    height = stream.get("height")
    pix = str(stream.get("pix_fmt") or "unknown")
    bits = stream.get("bits_per_raw_sample")
    if not bits:
        match = re.search(r"(?:p|le|be)(10|12|14|16)", pix)
        bits = match.group(1) if match else ("8" if pix != "unknown" else "unknown")
    color = stream.get("color_transfer") or "unknown"
    hdr = "HDR" if str(color).lower() in {"smpte2084", "arib-std-b67"} else "SDR/unknown"
    codec = stream.get("codec_name") or "unknown"
    profile = stream.get("profile") or "unknown"
    fps = _fps_bucket(stream.get("avg_frame_rate") or stream.get("r_frame_rate"))
    return {
        "codec": codec, "codec_profile": str(profile),
        "width": width, "height": height, "fps_bucket": fps,
        "pixel_format": pix, "bit_depth": str(bits),
        "color_transfer": str(color), "dynamic_range": hdr,
    }

def profile_key(source_name: str, technical: dict):
    # Source identity and technical encoding class are separate dimensions.
    fields = [source_name, technical.get("codec"), technical.get("codec_profile"),
              technical.get("width"), technical.get("height"), technical.get("fps_bucket"),
              technical.get("bit_depth"), technical.get("dynamic_range")]
    return "|".join(str(x if x not in (None, "") else "unknown") for x in fields)
