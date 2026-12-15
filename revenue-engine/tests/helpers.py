"""Shared fixture helpers for the Local Clipper tests.

A tiny synthetic video (ffmpeg lavfi testsrc + sine tone, 720x1280, 4s)
stands in for a real recording so probe/silence/render tests run in
seconds without network or model downloads.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FIXTURE_DURATION = 4.0


def ffmpeg_available():
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def make_fixture_video(path, duration=FIXTURE_DURATION, with_audio=True):
    """Generate a small 720x1280 test video (optionally without audio)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i",
        f"testsrc2=size=720x1280:rate=24:duration={duration}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if with_audio:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True)
    return path


def make_words():
    """A small deterministic word stream (times in seconds)."""
    raw = [
        (0.0, 0.4, "Disiplin"),
        (0.5, 0.9, "bangun"),
        (1.0, 1.3, "jam"),
        (1.4, 1.8, "lima."),
        (2.0, 2.4, "Dia"),
        (2.5, 2.9, "baca"),
        (3.0, 3.4, "buku"),
        (3.5, 3.9, "setiap"),
        (4.0, 4.4, "hari!"),
        (6.0, 6.4, "Tidak"),
        (6.5, 6.9, "pernah"),
        (7.0, 7.5, "menunda."),
    ]
    return [{"start": s, "end": e, "word": w} for s, e, w in raw]
