"""Job persistence: outputs/<job-id>/ holds source, transcript, state, clips.

A job is a plain JSON state file (job.json) plus artifacts:
  source.<ext>     copy of the uploaded source (original never overwritten)
  audio.wav        mono 16 kHz extraction
  transcript.json  raw faster-whisper transcript (segments + words)
  transcript_corrected.json  glossary-corrected words (captions use these)
  transcript.txt   human-readable transcript
  suggestions.json windows + picks + silences
  clipNN.mp4/.srt/.ass  rendered clips (validated)
  report.json      timings, WER (if a reference was given), cost estimate

Delete a job folder to remove its source, transcript and exports
(REAME.md). A failed render can be retried; already validated clips are
reused when the window + render settings match (settings_key).
"""
from __future__ import annotations

import json
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from .config import ClipperConfig


def new_job_id():
    # Millisecond precision: two jobs created in the same second must not
    # collide (unit tests create several back to back).
    return "job-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]


def create_job(outputs_dir, source_path, original_name=None):
    """Create a job folder and copy the source into it. Returns job dict."""
    outputs_dir = Path(outputs_dir)
    job_id = new_job_id()
    job_dir = outputs_dir / job_id
    job_dir.mkdir(parents=True, exist_ok=False)
    src = Path(source_path)
    stored = job_dir / ("source" + src.suffix.lower())
    shutil.copy2(src, stored)
    job = {
        "id": job_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "source_name": original_name or src.name,
        "source_path": str(stored),
        "status": "created",
        "config": ClipperConfig().to_dict(),
        "probe": None,
        "transcript_path": None,
        "language": None,
        "windows": [],
        "picks": [],
        "silences": [],
        "rendered": [],
        "timings": {},
        "wer": None,
        "cost_estimate_usd": None,
    }
    save_job(job, job_dir)
    return job


def job_dir_for(outputs_dir, job_id):
    return Path(outputs_dir) / job_id


def save_job(job, job_dir=None):
    job_dir = Path(job_dir) if job_dir is not None else Path(job["job_dir"])
    job_dir.mkdir(parents=True, exist_ok=True)
    job["job_dir"] = str(job_dir)
    (job_dir / "job.json").write_text(
        json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return job


def load_job(job_id, outputs_dir):
    """Load a saved job; raises FileNotFoundError when it does not exist."""
    job_dir = job_dir_for(outputs_dir, job_id)
    data = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    data["job_dir"] = str(job_dir)
    return data


def list_jobs(outputs_dir):
    """List saved jobs (newest first), skipping folders without job.json."""
    outputs_dir = Path(outputs_dir)
    if not outputs_dir.exists():
        return []
    jobs = []
    for d in sorted(outputs_dir.iterdir(), reverse=True):
        if d.is_dir() and (d / "job.json").exists():
            try:
                jobs.append(load_job(d.name, outputs_dir))
            except (json.JSONDecodeError, KeyError):
                continue
    return jobs


def find_validated_clip(job, window, settings_key):
    """Return the existing rendered clip record with the same settings key,
    or None (then the clip must be rendered again)."""
    for rec in job.get("rendered", []):
        if (
            rec.get("window_id") == window.get("id")
            and rec.get("settings_key") == settings_key
            and Path(rec.get("path", "")).exists()
        ):
            return rec
    return None


def job_report(job):
    """Processing report for export: timings, counts, WER, cost estimate."""
    timings = dict(job.get("timings", {}))
    duration = (job.get("probe") or {}).get("duration") or 0
    total = timings.get("total_seconds")
    report = {
        "job_id": job["id"],
        "created_at": job.get("created_at"),
        "source": job.get("source_name"),
        "duration_seconds": duration,
        "language": job.get("language"),
        "model": (job.get("config") or {}).get("model"),
        "windows_suggested": len(job.get("windows", [])),
        "windows_selected": len(job.get("picks", [])),
        "clips_rendered": len(job.get("rendered", [])),
        "silences_flagged": len(job.get("silences", [])),
        "wer": job.get("wer"),
        "timings": timings,
        "cost_estimate_usd": job.get("cost_estimate_usd"),
    }
    if total and duration:
        report["processing_seconds_per_source_hour"] = round(
            total / (duration / 3600), 1
        )
    return report


def export_zip(job, out_path=None):
    """Zip clips + SRT + transcript + report (REAME.md export).

    Returns the path of the created ZIP.
    """
    job_dir = Path(job["job_dir"])
    out_path = Path(out_path) if out_path else job_dir / f"{job['id']}-export.zip"
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rec in job.get("rendered", []):
            for key in ("path", "srt", "ass"):
                p = Path(rec.get(key, ""))
                if p.exists():
                    zf.write(p, p.name)
        for name in ("transcript.txt", "transcript.json",
                     "transcript_corrected.json", "suggestions.json"):
            p = job_dir / name
            if p.exists():
                zf.write(p, name)
        zf.writestr(
            "report.json",
            json.dumps(job_report(job), ensure_ascii=False, indent=1),
        )
    return out_path
