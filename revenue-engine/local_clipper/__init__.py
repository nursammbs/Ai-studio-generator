"""Local Clipper — long-form video to reviewed vertical clips (CPU-first).

Implements the REAME.md MVP core path: ffprobe -> mono 16kHz WAV ->
faster-whisper (CPU/int8, default model "base") -> sentence windows ->
silence flags -> human review -> captioned 1080x1920 renders -> ZIP export.
Jobs persist under outputs/<job-id>/ and can be reopened after a refresh.
"""
from .config import ClipperConfig

__all__ = ["ClipperConfig"]
__version__ = "0.1.0"
