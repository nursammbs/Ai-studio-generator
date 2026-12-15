"""Audio extraction + local transcription with faster-whisper (CPU/int8).

The faster-whisper import is lazy (inside transcribe_audio) so the rest of
the package — and the unit tests — work without the model installed.

Proven in the 30 Nov 2026 test run (Si Stick long video, VM CPU-only):
- model "base", int8: WER 16.9%, 46s for a 4.5 min source, fits in ~700 MB
  of free RAM. Model "tiny" is faster (19s) but WER 29.2% — not usable
  for raw captions — so base is the default (see config.py).
- faster-whisper 1.2.1 requires av<13: PyAV 19 breaks decode_audio
  ("av.open() got an unexpected keyword argument 'metadata_errors'").
  requirements-clipper.txt pins av==12.3.0 for exactly this reason.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path


def extract_wav(source, wav_path):
    """Extract mono 16 kHz PCM WAV from a source video (~115 MB/hour)."""
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(source),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_path)],
        check=True,
    )
    return Path(wav_path)


def transcribe_audio(wav_path, model="base", compute_type="int8",
                     cpu_threads=2, beam_size=1, language=None,
                     vad_filter=False):
    """Transcribe a WAV file; returns segments, words and language info.

    Words carry {"start", "end", "word"} with second precision (3 decimals).
    language=None means auto-detect.
    """
    from faster_whisper import WhisperModel

    whisper = WhisperModel(
        model, device="cpu", compute_type=compute_type,
        cpu_threads=cpu_threads, num_workers=1,
    )
    segments, info = whisper.transcribe(
        str(wav_path), language=language, beam_size=beam_size,
        word_timestamps=True, vad_filter=vad_filter,
    )
    words, seg_list = [], []
    for seg in segments:
        seg_list.append({
            "start": round(seg.start, 3),
            "end": round(seg.end, 3),
            "text": seg.text.strip(),
        })
        for w in (seg.words or []):
            words.append({
                "start": round(w.start, 3),
                "end": round(w.end, 3),
                "word": w.word,
            })
    return {
        "segments": seg_list,
        "words": words,
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
    }


def transcribe_source(source, workdir, config):
    """Full Stage A-C: probe is done by the caller; here WAV + transcribe.

    Returns (transcript_dict, timings_dict). The transcript keeps the raw
    words; glossary correction is applied by the pipeline, not here.
    """
    from .probe import probe_source

    t0 = time.time()
    timings = {}
    info = probe_source(
        source,
        max_upload_bytes=config.max_upload_bytes,
        max_source_seconds=config.max_source_seconds,
    )
    timings["probe_seconds"] = round(time.time() - t0, 2)

    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    wav = workdir / "audio.wav"
    s = time.time()
    extract_wav(source, wav)
    timings["wav_seconds"] = round(time.time() - s, 2)
    timings["wav_bytes"] = wav.stat().st_size

    s = time.time()
    transcript = transcribe_audio(
        wav, model=config.model, compute_type=config.compute_type,
        cpu_threads=config.cpu_threads, beam_size=config.beam_size,
        language=config.language,
    )
    timings["transcribe_seconds"] = round(time.time() - s, 2)
    timings["segments"] = len(transcript["segments"])
    timings["words"] = len(transcript["words"])
    timings["realtime_factor"] = round(
        info["duration"] / max(timings["transcribe_seconds"], 0.01), 2
    )
    timings["total_seconds"] = round(time.time() - t0, 2)
    return transcript, info, timings


def save_transcript(transcript, path):
    Path(path).write_text(
        json.dumps(transcript, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def load_transcript(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
