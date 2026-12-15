"""Source validation with ffprobe (REAME.md: check format, streams, duration).

A source is rejected when it is missing, too large, too long, or lacks a
video or audio stream. Nothing here modifies the source file.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .config import DEFAULT_MAX_SOURCE_SECONDS, DEFAULT_MAX_UPLOAD_BYTES


class SourceError(ValueError):
    """Raised when a source file fails validation."""


def ffprobe_json(path):
    """Run ffprobe and return its parsed JSON output."""
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format",
             "-of", "json", str(path)],
            stderr=subprocess.STDOUT,
            timeout=120,
        )
    except subprocess.CalledProcessError as exc:
        raise SourceError(
            f"ffprobe failed on {path}: {exc.output.decode('utf-8', 'ignore')[:500]}"
        ) from exc
    except FileNotFoundError as exc:
        raise SourceError("ffprobe not found on PATH") from exc
    return json.loads(out)


def probe_source(path, max_upload_bytes=DEFAULT_MAX_UPLOAD_BYTES,
                 max_source_seconds=DEFAULT_MAX_SOURCE_SECONDS):
    """Validate a source file and return its media facts.

    Returns {"duration", "width", "height", "streams", "format", "size"}.
    """
    p = Path(path)
    if not p.exists():
        raise SourceError(f"source file not found: {path}")
    size = p.stat().st_size
    if size > max_upload_bytes:
        raise SourceError(
            f"source is {size} bytes, over the {max_upload_bytes} byte limit "
            "(override with CLIPPER_MAX_UPLOAD_BYTES)"
        )
    probe = ffprobe_json(p)
    fmt = probe.get("format", {})
    duration = float(fmt.get("duration", 0) or 0)
    if duration <= 0:
        raise SourceError(f"could not read duration from {path}")
    if duration > max_source_seconds:
        raise SourceError(
            f"source is {duration:.1f}s, over the {max_source_seconds}s limit "
            "(override with CLIPPER_MAX_SOURCE_SECONDS)"
        )
    streams = [
        (s.get("codec_type"), s.get("codec_name"))
        for s in probe.get("streams", [])
    ]
    video = next(
        (s for s in probe.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    audio = next(
        (s for s in probe.get("streams", []) if s.get("codec_type") == "audio"),
        None,
    )
    if video is None:
        raise SourceError(f"no video stream in {path}")
    if audio is None:
        raise SourceError(f"no audio stream in {path} (transcription needs audio)")
    return {
        "duration": duration,
        "width": int(video.get("width", 0) or 0),
        "height": int(video.get("height", 0) or 0),
        "streams": streams,
        "format": fmt.get("format_name"),
        "size": size,
    }
