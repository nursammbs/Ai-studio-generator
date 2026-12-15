"""Word Error Rate (WER) against a human-checked reference transcript.

Pure Python (no jiwer dependency): word-level Levenshtein distance over
normalized tokens (lowercased, punctuation stripped). Used by the optional
"upload a checked TXT transcript" step in REAME.md.
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_words(text):
    """Lowercase, strip punctuation, split into words."""
    return _WORD.sub("", str(text).lower()).split()


def _levenshtein(ref, hyp):
    """Word-level edit distance (insertions + deletions + substitutions)."""
    n, m = len(ref), len(hyp)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        for j in range(1, m + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[m]


def wer(reference_text, hypothesis_text):
    """Word error rate: edit distance / reference word count.

    Returns 0.0 when both are empty, 1.0 when the reference is empty but
    the hypothesis is not, and a float (usually 0..1, can exceed 1 when the
    hypothesis is much longer than the reference) otherwise.
    """
    ref = normalize_words(reference_text)
    hyp = normalize_words(hypothesis_text)
    if not ref:
        return 0.0 if not hyp else 1.0
    return _levenshtein(ref, hyp) / len(ref)


def wer_report(reference_text, hypothesis_text):
    """WER plus the counts behind it, for the job report."""
    ref = normalize_words(reference_text)
    hyp = normalize_words(hypothesis_text)
    edits = _levenshtein(ref, hyp)
    return {
        "wer": round(edits / len(ref), 4) if ref else (0.0 if not hyp else 1.0),
        "edits": edits,
        "reference_words": len(ref),
        "hypothesis_words": len(hyp),
    }
