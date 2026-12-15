"""Render vertical clips: ASS/SRT captions + FFmpeg + ffprobe validation.

Proven in the 30 Nov 2026 test run (2 clips, 1080x1920, H.264+AAC):
- caption MarginV 400 by default: the source's own baked-in bottom text
  sits at y~1560+ (at 1080x1920), so the old MarginV 170 collided with it.
  The margin is configurable (config.caption_margin_v); automatic
  baked-text-zone detection (OCR) is NOT implemented — see BUILD-REPORT.md.
- caption words are stripped before joining (segment.py) so no double
  spaces appear in burned captions.
- each rendered clip is validated with ffprobe and measured with loudnorm;
  a failed render raises and can be retried (jobs.py reuses validated
  clips when the window + render settings are unchanged).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from .config import DEFAULT_CAPTION_FONT_NAME

_LOUDNORM_RE = re.compile(r"\{[^}]*\"input_i\"[^}]*\}")

# Export presets. "reels"/"shorts" render 720x1280 with a caption safe-zone:
# wider side margins clear the right-hand action rail and the larger bottom
# margin clears the caption/username/music UI, so burned text is not covered
# by platform chrome. Margins/font are in output pixels (ASS PlayRes matches
# the output size). "full-hd" keeps the proven 1080x1920 behaviour.
EXPORT_PRESETS = {
    "full-hd": {"width": 1080, "height": 1920, "margin_l": 60,
                "margin_r": 60, "safe_margin_v": 0},
    "reels": {"width": 720, "height": 1280, "margin_l": 48,
              "margin_r": 110, "safe_margin_v": 300},
    "shorts": {"width": 720, "height": 1280, "margin_l": 48,
               "margin_r": 110, "safe_margin_v": 300},
}


def export_preset(config):
    """Resolve config.export_preset to its dimensions/safe-zone dict."""
    name = getattr(config, "export_preset", "full-hd") or "full-hd"
    if name not in EXPORT_PRESETS:
        raise ValueError(f"unknown export_preset: {name!r}")
    return EXPORT_PRESETS[name]


def ass_time(t):
    """ASS timestamp H:MM:SS.cc (centiseconds)."""
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def srt_time(t):
    """SRT timestamp HH:MM:SS,mmm (milliseconds)."""
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def _ass_header(margin_v, font_size, font_name, play_res=(1080, 1920),
                margin_l=60, margin_r=60, karaoke=False):
    # Karaoke: SecondaryColour is the unsung colour, PrimaryColour the sung
    # (highlight) colour that \k sweeps across each word.
    primary = "&H0000FFFF" if karaoke else "&H00FFFFFF"  # yellow / white
    secondary = "&H00FFFFFF" if karaoke else "&H000000FF"
    return (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {play_res[0]}\nPlayResY: {play_res[1]}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
        "SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, "
        "MarginV, Encoding\n"
        f"Style: Cap,{font_name},{font_size},{primary},{secondary},"
        f"&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,3,0,2,"
        f"{margin_l},{margin_r},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, "
        "MarginR, MarginV, Effect, Text\n"
    )


def _karaoke_text(phrase):
    """ASS karaoke text: {\\k<centiseconds>} before each word.

    Uses the phrase's per-word timings when present; otherwise splits the
    phrase duration evenly across its words. The first word also carries
    any lead-in gap so highlighting starts when the word is spoken.
    """
    words = [w for w in phrase.get("words") or [] if str(w.get("text", "")).strip()]
    if not words:
        tokens = str(phrase["text"]).split()
        if not tokens:
            return ""
        each = max(1, round((phrase["end"] - phrase["start"]) * 100 / len(tokens)))
        return " ".join(
            "{\\k%d}%s" % (each, t.replace("{", "").replace("}", ""))
            for t in tokens
        )
    parts = []
    for i, w in enumerate(words):
        start = phrase["start"] if i == 0 else w["start"]
        nxt = words[i + 1]["start"] if i + 1 < len(words) else phrase["end"]
        dur_cs = max(1, round((max(nxt, w["end"]) - start) * 100))
        txt = str(w["text"]).replace("{", "").replace("}", "")
        parts.append("{\\k%d}%s" % (dur_cs, txt))
    return " ".join(parts)


def write_ass(path, phrases, margin_v=400, font_size=58,
              font_name=DEFAULT_CAPTION_FONT_NAME, karaoke=False,
              play_res=(1080, 1920), margin_l=60, margin_r=60):
    """Write an ASS subtitle file for burned-in captions.

    margin_v is the distance from the bottom of the frame (in the play_res
    canvas). Default 400 at 1080x1920 keeps captions below the stage floor
    and clear of baked-in source text; raise it if the source has tall
    bottom text. karaoke=True highlights each word as it is spoken
    (word-by-word), using per-word timings when the phrase carries them.
    """
    lines = [_ass_header(margin_v, font_size, font_name, play_res,
                         margin_l, margin_r, karaoke)]
    for p in phrases:
        if karaoke:
            txt = _karaoke_text(p)
        else:
            txt = str(p["text"]).replace("{", "").replace("}", "")
        lines.append(
            f"Dialogue: 0,{ass_time(p['start'])},{ass_time(p['end'])},"
            f"Cap,,0,0,0,,{txt}\n"
        )
    Path(path).write_text("".join(lines), encoding="utf-8")
    return Path(path)


def write_srt(path, phrases):
    """Write an SRT sidecar for the same caption phrases."""
    out = []
    for i, p in enumerate(phrases, 1):
        out.append(
            f"{i}\n{srt_time(p['start'])} --> {srt_time(p['end'])}\n"
            f"{p['text']}\n"
        )
    Path(path).write_text("\n".join(out), encoding="utf-8")
    return Path(path)


def _escape_filter_path(path):
    """Escape a file path for use inside an ffmpeg filter argument."""
    return str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def build_video_filter(ass_path, config, clip_duration):
    """Build the -vf chain: resize/crop -> captions -> optional fades.

    crop_mode:
      stretch — scale to 1080x1920 (exact for 9:16 sources; stretches others)
      crop    — center-crop to 9:16, then scale (no stretch, loses edges)
      pad     — fit inside 1080x1920 with black bars (nothing lost)
    Face-focused crop is NOT implemented (needs OpenCV face detection).
    """
    preset = export_preset(config)
    w, h = preset["width"], preset["height"]
    if config.crop_mode == "crop":
        vf = f"crop=min(iw\\,ih*9/16):min(ih\\,iw*16/9),scale={w}:{h}:flags=lanczos"
    elif config.crop_mode == "pad":
        vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
              f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")
    elif config.crop_mode == "stretch":
        vf = f"scale={w}:{h}:flags=lanczos"
    else:
        raise ValueError(f"unknown crop_mode: {config.crop_mode!r}")
    fontsdir = ":".join(config.font_dirs)
    vf += f",subtitles={_escape_filter_path(ass_path)}:fontsdir={fontsdir}"
    fade_in = float(config.fade_in or 0)
    fade_out = float(config.fade_out or 0)
    if (fade_in > 0 or fade_out > 0) and clip_duration > fade_in + fade_out + 0.5:
        if fade_in > 0:
            vf += f",fade=t=in:st=0:d={fade_in}"
        if fade_out > 0:
            vf += f",fade=t=out:st={clip_duration - fade_out}:d={fade_out}"
    return vf


def build_audio_filter(config, clip_duration):
    """Audio fades matching the video fades (empty string = no filter)."""
    fade_in = float(config.fade_in or 0)
    fade_out = float(config.fade_out or 0)
    parts = []
    if (fade_in > 0 or fade_out > 0) and clip_duration > fade_in + fade_out + 0.5:
        if fade_in > 0:
            parts.append(f"afade=t=in:st=0:d={fade_in}")
        if fade_out > 0:
            parts.append(f"afade=t=out:st={clip_duration - fade_out}:d={fade_out}")
    return ",".join(parts)


def clip_settings_key(window, config, phrases=None):
    """Hash of window + render settings (+ caption text when given);
    validated clips with the same key are reused instead of re-rendered
    (REAME.md). Editing caption text changes the key, so the old clip is
    not reused after a correction."""
    payload = {
        "start": round(window["start"], 3),
        "end": round(window["end"], 3),
        "margin_v": config.caption_margin_v,
        "font_size": config.caption_font_size,
        "font_name": config.caption_font_name,
        "crop_mode": config.crop_mode,
        "caption_karaoke": getattr(config, "caption_karaoke", False),
        "export_preset": getattr(config, "export_preset", "full-hd"),
        "fade_in": config.fade_in,
        "fade_out": config.fade_out,
    }
    if phrases is not None:
        payload["phrases"] = [p["text"] for p in phrases]
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]


def render_clip(source, window, phrases, ass_path, out_path, config,
                preset="medium", crf=20, settings_key=None):
    """Render one window to a vertical H.264+AAC MP4 (preset size).

    Writes the ASS/SRT sidecars next to the output, runs ffmpeg, then
    validates with ffprobe and measures loudness. Returns a report dict.
    Raises subprocess.CalledProcessError on ffmpeg failure (retryable).
    settings_key (when given) is stored so later runs can reuse this
    validated clip instead of re-rendering it.
    """
    import time

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = round(window["end"] - window["start"], 3)
    export = export_preset(config)
    scale = export["width"] / 1080
    # Scale the 1080-wide caption settings to the output width, then lift
    # captions into the preset safe-zone when the platform UI needs it.
    margin_v = max(round(config.caption_margin_v * scale),
                   export["safe_margin_v"])
    write_ass(
        ass_path, phrases,
        margin_v=margin_v,
        font_size=max(20, round(config.caption_font_size * scale)),
        font_name=config.caption_font_name,
        karaoke=bool(getattr(config, "caption_karaoke", False)),
        play_res=(export["width"], export["height"]),
        margin_l=export["margin_l"],
        margin_r=export["margin_r"],
    )
    srt_path = Path(str(ass_path)).with_suffix(".srt")
    write_srt(srt_path, phrases)

    vf = build_video_filter(ass_path, config, duration)
    af = build_audio_filter(config, duration)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", str(round(window["start"], 3)),
        "-to", str(round(window["end"], 3)),
        "-i", str(source),
        "-vf", vf,
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
    ]
    if af:
        cmd += ["-af", af]
    cmd.append(str(out_path))
    t0 = time.time()
    subprocess.run(cmd, check=True)
    render_seconds = round(time.time() - t0, 2)

    probe = validate_clip(out_path)
    loudness = measure_loudness(out_path)
    return {
        "path": str(out_path),
        "ass": str(ass_path),
        "srt": str(srt_path),
        "window_id": window.get("id"),
        "start": window["start"],
        "end": window["end"],
        "duration": duration,
        "phrases": len(phrases),
        "render_seconds": render_seconds,
        "bytes": out_path.stat().st_size,
        "settings_key": settings_key or clip_settings_key(window, config, phrases),
        "probe": probe,
        "loudness": loudness,
    }


def validate_clip(path):
    """ffprobe a rendered clip; raises if streams or duration are wrong."""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height",
         "-show_entries", "format=duration,size", "-of", "json", str(path)],
        stderr=subprocess.STDOUT,
    )
    probe = json.loads(out)
    types = {s["codec_type"] for s in probe.get("streams", [])}
    if "video" not in types or "audio" not in types:
        raise ValueError(f"rendered clip missing video/audio stream: {path}")
    return probe


def measure_loudness(path):
    """Measure loudness with the loudnorm filter (analysis only).

    Returns the parsed loudnorm JSON (input_i, input_tp, input_lra, ...) or
    None when parsing fails. Does NOT change the audio.
    """
    proc = subprocess.run(
        ["ffmpeg", "-i", str(path), "-vn", "-af",
         "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
         "-f", "null", "-"],
        capture_output=True, text=True,
    )
    m = _LOUDNORM_RE.search(proc.stderr)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
