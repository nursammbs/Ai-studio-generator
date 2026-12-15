"""Pipeline orchestration: analysis (probe -> transcribe -> suggest) and
rendering of the selected windows. Used by the Streamlit app and the CLI,
so both run exactly the same deterministic pipeline.
"""
from __future__ import annotations

import time
from pathlib import Path

from .config import ClipperConfig
from .glossary import apply_glossary_to_words, correct_text, load_glossary
from .jobs import find_validated_clip, save_job
from .probe import probe_source
from .render import clip_settings_key, render_clip
from .segment import (
    build_sentences,
    build_windows,
    phrases_for_clip,
    rank_windows,
    score_windows,
)
from .silence import detect_silences
from .transcribe import save_transcript, transcribe_source
from .wer import wer_report


def _progress(progress, stage, frac, message):
    if progress is not None:
        progress(stage, frac, message)


def run_analysis(job, config, progress=None):
    """Run probe + transcribe + glossary + suggest + silence for a job.

    The job dict is updated in place and saved. Transcript words are stored
    twice: raw (transcript.json) and glossary-corrected
    (transcript_corrected.json); captions and windows use the corrected
    words, with timestamps preserved.
    """
    job_dir = Path(job["job_dir"])
    glossary = load_glossary(config.glossary_path)
    job["config"] = config.to_dict()

    _progress(progress, "probe", 0.05, "Validating source with ffprobe…")
    info = probe_source(
        job["source_path"],
        max_upload_bytes=config.max_upload_bytes,
        max_source_seconds=config.max_source_seconds,
    )
    job["probe"] = info

    _progress(progress, "transcribe", 0.15, "Transcribing (faster-whisper CPU)…")
    transcript, _info, timings = transcribe_source(
        job["source_path"], job_dir, config
    )
    job["timings"].update(timings)
    job["language"] = transcript.get("language")
    save_transcript(transcript, job_dir / "transcript.json")
    (job_dir / "transcript.txt").write_text(
        "\n".join(
            f"[{s['start']:7.2f}-{s['end']:7.2f}] {s['text']}"
            for s in transcript["segments"]
        ),
        encoding="utf-8",
    )
    job["transcript_path"] = str(job_dir / "transcript.json")

    _progress(progress, "glossary", 0.6, "Applying glossary corrections…")
    corrected_words = apply_glossary_to_words(transcript["words"], glossary)
    corrected_segments = [
        {
            "start": s["start"],
            "end": s["end"],
            "text": correct_text(s["text"], glossary),
        }
        for s in transcript["segments"]
    ]
    save_transcript(
        {"segments": corrected_segments, "words": corrected_words,
         "language": transcript.get("language")},
        job_dir / "transcript_corrected.json",
    )

    _progress(progress, "suggest", 0.7, "Suggesting clip windows…")
    sentences = build_sentences(corrected_words)
    windows = build_windows(
        sentences,
        min_win=config.min_window,
        max_win=config.max_window,
        min_tail=config.min_tail_window,
    )
    score_windows(windows)
    for i, w in enumerate(windows):
        w["id"] = i + 1
    ranked = rank_windows(windows)
    top_ids = {w["id"] for w in ranked[: config.n_clips]}
    for w in windows:
        w["selected"] = w["id"] in top_ids
    job["windows"] = windows
    job["picks"] = [w["id"] for w in ranked[: config.n_clips]]

    _progress(progress, "silence", 0.85, "Flagging silences (review only)…")
    job["silences"] = detect_silences(
        job["source_path"],
        noise=config.silence_noise,
        min_dur=config.silence_min_dur,
    )

    # Cost estimate (processing time only; no electricity/cloud inference)
    if config.cost_per_source_hour_usd and info["duration"]:
        hours = info["duration"] / 3600
        job["cost_estimate_usd"] = round(
            hours * config.cost_per_source_hour_usd, 4
        )

    job["timings"]["total_seconds"] = round(
        sum(v for k, v in job["timings"].items() if k.endswith("_seconds")), 2
    )
    job["status"] = "analyzed"
    _progress(progress, "done", 1.0, "Analysis complete.")
    save_job(job, job_dir)
    return job


def load_corrected_words(job):
    """Load the glossary-corrected word list for a job."""
    import json

    job_dir = Path(job["job_dir"])
    data = json.loads((job_dir / "transcript_corrected.json").read_text())
    return data["words"]


def render_picks(job, config, progress=None, phrase_overrides=None):
    """Render the job's selected windows (skipping validated re-renders).

    phrase_overrides: optional {window_id: [edited phrase texts]} — edited
    text replaces caption text while phrase times are preserved (REAME.md:
    "Correct transcript text while preserving existing word times").
    The settings key includes caption text, so an edited clip re-renders.

    Returns the list of clip report dicts. A failed render raises; the job
    keeps whatever was already rendered so the failed clip can be retried.
    """
    job_dir = Path(job["job_dir"])
    words = load_corrected_words(job)
    windows = {w["id"]: w for w in job.get("windows", [])}
    picks = [windows[i] for i in job.get("picks", []) if i in windows]
    # Number clips chronologically (clip01 = earliest window), not by rank.
    picks = sorted(picks, key=lambda w: w["start"])
    rendered = list(job.get("rendered", []))
    t0 = time.time()
    for n, w in enumerate(picks, 1):
        tag = f"clip{n:02d}"
        _progress(progress, "render", n / max(len(picks), 1),
                  f"Rendering {tag} ({w['start']:.1f}-{w['end']:.1f}s)…")
        phrases = phrases_for_clip(words, w["start"], w["end"])
        overrides = (phrase_overrides or {}).get(w["id"])
        if overrides and len(overrides) == len(phrases):
            for p, txt in zip(phrases, overrides):
                p["text"] = str(txt)
        key = clip_settings_key(w, config, phrases=phrases)
        existing = find_validated_clip(job, w, key)
        if existing is not None:
            if existing not in rendered:
                rendered.append(existing)
            continue
        rec = render_clip(
            job["source_path"], w, phrases,
            job_dir / f"{tag}.ass", job_dir / f"{tag}.mp4", config,
            settings_key=key,
        )
        rec["clip"] = tag
        rendered = [r for r in rendered if r.get("window_id") != w["id"]]
        rendered.append(rec)
    job["rendered"] = rendered
    job["timings"]["render_seconds"] = round(time.time() - t0, 2)
    job["status"] = "rendered"
    save_job(job, job_dir)
    _progress(progress, "done", 1.0, f"Rendered {len(rendered)} clip(s).")
    return rendered


def compute_wer(job, reference_text):
    """Compute WER of the corrected transcript vs a human-checked TXT."""
    words = load_corrected_words(job)
    hypothesis = " ".join(w["word"] for w in words)
    report = wer_report(reference_text, hypothesis)
    job["wer"] = report
    save_job(job, Path(job["job_dir"]))
    return report
