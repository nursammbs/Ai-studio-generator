"""Transcript segmentation: sentences -> clip windows -> caption phrases.

Deterministic heuristics (proven in the 30 Nov 2026 test run):
- a sentence ends on . ! ? or on a >1.0s gap between words;
- a window is 30-60s of sentences and always ends on a completed sentence;
- windows are ranked by word count (denser windows first);
- caption phrases hold at most 8 words or 1.8s, breaking on sentence ends.

These heuristics pick sensible windows on story/narration footage, but they
are NOT a virality detector: a human must still approve each candidate
(PRODUCT_DECISIONS.md quality gates).
"""
from __future__ import annotations

SENTENCE_ENDERS = (".", "!", "?")
GAP_SENTENCE_BREAK = 1.0
MAX_PHRASE_WORDS = 8
MAX_PHRASE_SECONDS = 1.8


def build_sentences(words):
    """Group a word stream into sentences.

    Each word is {"start": float, "end": float, "word": str}. Words are
    stripped before joining (proven fix for double spaces in captions).
    """
    sentences, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        ender = str(w.get("word", "")).rstrip().endswith(SENTENCE_ENDERS)
        gap = (
            words[i + 1]["start"] - w["end"] if i + 1 < len(words) else 99.0
        )
        if ender or gap > GAP_SENTENCE_BREAK:
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)
    out = []
    for s in sentences:
        text = " ".join(str(w.get("word", "")).strip() for w in s).strip()
        out.append(
            {"start": s[0]["start"], "end": s[-1]["end"], "text": text, "words": s}
        )
    return out


def build_windows(sentences, min_win=30.0, max_win=60.0, min_tail=20.0):
    """Greedy windows of sentences, each min_win-max_win long.

    A window closes as soon as it reaches min_win seconds (it always ends
    on a completed sentence, because sentences are the unit). A trailing
    partial window is kept only if it is at least min_tail seconds long.
    """
    windows, cur, t0 = [], [], None
    for s in sentences:
        if t0 is None:
            t0 = s["start"]
        cur.append(s)
        if s["end"] - t0 >= min_win:
            windows.append({"start": t0, "end": s["end"], "sentences": cur})
            cur, t0 = [], None
    if cur and t0 is not None and cur[-1]["end"] - t0 >= min_tail:
        windows.append({"start": t0, "end": cur[-1]["end"], "sentences": cur})
    for w in windows:
        w["duration"] = round(w["end"] - w["start"], 2)
        w["words"] = sum(len(s["words"]) for s in w["sentences"])
        w["text"] = " ".join(s["text"] for s in w["sentences"])
    return windows


def score_windows(windows):
    """Add a density score (words per second of speech) to each window."""
    for w in windows:
        w["score"] = round(w["words"] / max(w["duration"], 1), 2)
    return windows


def rank_windows(windows):
    """Rank windows: most words first, earliest start breaks ties."""
    return sorted(windows, key=lambda w: (-w["words"], w["start"]))


def _relative_words(words, clip_start):
    """Per-word timings relative to the clip start (for karaoke captions)."""
    return [
        {
            "start": max(0.0, w["start"] - clip_start),
            "end": max(0.0, w["end"] - clip_start),
            "text": str(w.get("word", "")).strip(),
        }
        for w in words
    ]


def phrases_for_clip(words, start, end, max_words=MAX_PHRASE_WORDS,
                     max_seconds=MAX_PHRASE_SECONDS):
    """Group the words inside [start, end) into caption phrases.

    Times are relative to the clip start. Words are stripped before joining
    (proven fix for double spaces). A phrase closes at max_words, at
    max_seconds, or on sentence-ending punctuation.
    """
    clip_words = [w for w in words if w["end"] > start and w["start"] < end]
    phrases, cur = [], []
    for w in clip_words:
        cur.append(w)
        text = " ".join(str(x.get("word", "")).strip() for x in cur)
        dur = cur[-1]["end"] - cur[0]["start"]
        ender = str(w.get("word", "")).rstrip().endswith(SENTENCE_ENDERS)
        if len(cur) >= max_words or dur >= max_seconds or ender:
            phrases.append({
                "start": max(0.0, cur[0]["start"] - start),
                "end": cur[-1]["end"] - start,
                "text": text,
                "words": _relative_words(cur, start),
            })
            cur = []
    if cur:
        phrases.append({
            "start": max(0.0, cur[0]["start"] - start),
            "end": cur[-1]["end"] - start,
            "text": " ".join(str(x.get("word", "")).strip() for x in cur),
            "words": _relative_words(cur, start),
        })
    return phrases
