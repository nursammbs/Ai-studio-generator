"""Silence analysis with FFmpeg's silencedetect filter.

Silence is FLAGGED for review, never silently cut from the source
(REAME.md). Note from the 30 Nov 2026 test run: on sources with a constant
music bed, silencedetect finds nothing — real pauses must then be read from
gaps between transcript words, not from audio level.
"""
from __future__ import annotations

import re
import subprocess

_SIL_START = re.compile(r"silence_start: ([\d.]+)")
_SIL_END = re.compile(r"silence_end: ([\d.]+)")


def detect_silences(path, noise="-35dB", min_dur=1.0):
    """Return [{"start", "end", "dur"}] for silences >= min_dur seconds."""
    proc = subprocess.run(
        ["ffmpeg", "-i", str(path), "-vn", "-af",
         f"silencedetect=noise={noise}:d={min_dur}", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    starts = _SIL_START.findall(proc.stderr)
    ends = _SIL_END.findall(proc.stderr)
    out = []
    for a, b in zip(starts, ends):
        dur = round(float(b) - float(a), 2)
        if dur >= min_dur:
            out.append({"start": float(a), "end": float(b), "dur": dur})
    return out
