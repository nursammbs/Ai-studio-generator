"""Headless CLI for Local Clipper.

Usage:
    python -m local_clipper VIDEO.mp4 [--model base] [--language id]
        [--out outputs] [--picks 2,8] [--n-clips 2]
        [--margin-v 400] [--font-size 58] [--crop stretch|crop|pad]
        [--glossary glossary.json] [--reference checked.txt]

Runs analysis, renders the picked windows, prints a JSON report. The same
pipeline the Streamlit app runs — no separate code path.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import ClipperConfig
from .jobs import create_job, export_zip, job_report
from .pipeline import compute_wer, render_picks, run_analysis


def build_parser():
    p = argparse.ArgumentParser(description="Local Clipper — long video to vertical clips")
    p.add_argument("video", help="source video file (MP4/MOV/MKV/WebM/M4V)")
    p.add_argument("--out", default="outputs", help="outputs directory (default: outputs)")
    p.add_argument("--model", default="base", help="faster-whisper model (default: base)")
    p.add_argument("--language", default=None, help="transcription language, e.g. id/en (default: auto-detect)")
    p.add_argument("--picks", default=None, help="comma-separated window ids to render (default: top N by word count)")
    p.add_argument("--n-clips", type=int, default=2, help="how many top windows to pick by default")
    p.add_argument("--margin-v", type=int, default=400, help="caption distance from bottom, px at 1080x1920 (default: 400)")
    p.add_argument("--font-size", type=int, default=58, help="caption font size (default: 58)")
    p.add_argument("--crop", default="stretch", choices=["stretch", "crop", "pad"], help="framing mode (default: stretch)")
    p.add_argument("--karaoke", action="store_true", help="word-by-word karaoke highlight in burned captions")
    p.add_argument("--preset", default="full-hd", choices=["full-hd", "reels", "shorts"], help="export preset: full-hd 1080x1920, reels/shorts 720x1280 with caption safe-zone (default: full-hd)")
    p.add_argument("--fade-in", type=float, default=0.0, help="fade-in seconds (default: 0)")
    p.add_argument("--fade-out", type=float, default=0.0, help="fade-out seconds (default: 0)")
    p.add_argument("--glossary", default=None, help="JSON glossary file {wrong: right}")
    p.add_argument("--reference", default=None, help="human-checked TXT transcript for WER")
    p.add_argument("--export-zip", action="store_true", help="also write the export ZIP")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    config = ClipperConfig(
        model=args.model,
        language=args.language,
        n_clips=args.n_clips,
        caption_margin_v=args.margin_v,
        caption_font_size=args.font_size,
        crop_mode=args.crop,
        caption_karaoke=args.karaoke,
        export_preset=args.preset,
        fade_in=args.fade_in,
        fade_out=args.fade_out,
        outputs_dir=args.out,
        glossary_path=args.glossary,
    )
    job = create_job(args.out, args.video)
    print(f"job {job['id']}", flush=True)

    def _prog(stage, frac, msg):
        print(f"[{stage}] {msg}", flush=True)

    run_analysis(job, config, progress=_prog)
    if args.picks:
        job["picks"] = [int(x) for x in args.picks.split(",") if x.strip()]
    render_picks(job, config, progress=_prog)
    if args.reference:
        ref = Path(args.reference).read_text(encoding="utf-8")
        print("WER:", compute_wer(job, ref), flush=True)
    report = job_report(job)
    if args.export_zip:
        report["export_zip"] = str(export_zip(job))
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
