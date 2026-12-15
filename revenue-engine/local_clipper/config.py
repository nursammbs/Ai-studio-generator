"""Configuration for Local Clipper (revenue-engine).

Defaults follow REAME.md and the proven test run (30 Nov 2026):
- faster-whisper model "base" (WER 16.9% vs tiny 29.2%; still fits VM RAM)
- caption MarginV 400 (proven: keeps captions clear of the source's own
  baked-in bottom text; the old 170 collided with it)
- caption words are stripped before joining (proven: fixes double spaces)
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field

DEFAULT_MODEL = "base"
DEFAULT_COMPUTE_TYPE = "int8"
DEFAULT_CPU_THREADS = 2
DEFAULT_BEAM_SIZE = 1
DEFAULT_MIN_WINDOW = 30.0
DEFAULT_MAX_WINDOW = 60.0
DEFAULT_MIN_TAIL_WINDOW = 20.0
DEFAULT_N_CLIPS = 2
DEFAULT_CAPTION_FONT_SIZE = 58
DEFAULT_CAPTION_MARGIN_V = 400
DEFAULT_CAPTION_FONT_NAME = "DejaVu Sans"
DEFAULT_CROP_MODE = "stretch"  # stretch | crop | pad (face crop: not implemented)
DEFAULT_CAPTION_KARAOKE = False  # word-by-word highlight in burned captions
DEFAULT_EXPORT_PRESET = "full-hd"  # full-hd (1080x1920) | reels | shorts (720x1280 safe-zone)
DEFAULT_FADE_IN = 0.0
DEFAULT_FADE_OUT = 0.0
DEFAULT_SILENCE_NOISE = "-35dB"
DEFAULT_SILENCE_MIN_DUR = 1.0
DEFAULT_MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
DEFAULT_MAX_SOURCE_SECONDS = 4 * 3600
DEFAULT_FONT_DIRS = ["/usr/share/fonts/truetype/dejavu"]
DEFAULT_FONT_FILE = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SUPPORTED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def _env_int(name, default):
    try:
        return int(os.environ[name])
    except (KeyError, ValueError):
        return default


def _env_float(name, default):
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return default


@dataclass
class ClipperConfig:
    """All tunable settings for one pipeline run (also stored per job)."""

    model: str = DEFAULT_MODEL
    compute_type: str = DEFAULT_COMPUTE_TYPE
    cpu_threads: int = DEFAULT_CPU_THREADS
    beam_size: int = DEFAULT_BEAM_SIZE
    language: str | None = None  # None = auto-detect
    min_window: float = DEFAULT_MIN_WINDOW
    max_window: float = DEFAULT_MAX_WINDOW
    min_tail_window: float = DEFAULT_MIN_TAIL_WINDOW
    n_clips: int = DEFAULT_N_CLIPS
    caption_font_size: int = DEFAULT_CAPTION_FONT_SIZE
    caption_margin_v: int = DEFAULT_CAPTION_MARGIN_V
    caption_font_name: str = DEFAULT_CAPTION_FONT_NAME
    font_dirs: list = field(default_factory=lambda: list(DEFAULT_FONT_DIRS))
    font_file: str = DEFAULT_FONT_FILE
    crop_mode: str = DEFAULT_CROP_MODE
    caption_karaoke: bool = DEFAULT_CAPTION_KARAOKE
    export_preset: str = DEFAULT_EXPORT_PRESET
    fade_in: float = DEFAULT_FADE_IN
    fade_out: float = DEFAULT_FADE_OUT
    silence_noise: str = DEFAULT_SILENCE_NOISE
    silence_min_dur: float = DEFAULT_SILENCE_MIN_DUR
    max_upload_bytes: int = field(
        default_factory=lambda: _env_int(
            "CLIPPER_MAX_UPLOAD_BYTES", DEFAULT_MAX_UPLOAD_BYTES
        )
    )
    max_source_seconds: int = field(
        default_factory=lambda: _env_int(
            "CLIPPER_MAX_SOURCE_SECONDS", DEFAULT_MAX_SOURCE_SECONDS
        )
    )
    cost_per_source_hour_usd: float | None = field(
        default_factory=lambda: _env_float(
            "CLIPPER_COST_PER_SOURCE_HOUR_USD", 0.0
        )
        or None
    )
    outputs_dir: str = "outputs"
    glossary_path: str | None = None  # None = built-in defaults only

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in (data or {}).items() if k in known})
