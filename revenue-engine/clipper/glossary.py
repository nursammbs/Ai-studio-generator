"""Configurable glossary for consistent transcription mishearings.

faster-whisper's errors are consistent per recording ("Sistik" 13x for
"Si Stick"), so a small correction map fixes most caption errors at once.
Corrections apply at the word level, so word timestamps and speakers are
preserved (README: "Correct transcript text while preserving existing
word times").

The map is configurable: place a ``glossary.json`` file (``{wrong: right}``)
next to this module and it is merged over the built-in defaults, or pass a
mapping explicitly. The analysis pipeline applies the glossary after
transcription and after the raw WER measurement, so WER keeps measuring
model quality rather than the fix-up.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core import Word

DEFAULT_GLOSSARY = {
    # Proven mishearings from the Si Stick long video (base model, 30 Nov 2026)
    "Sistik": "Si Stick",
    "sistik": "Si Stick",
    "cystik": "Si Stick",
    "Cystik": "Si Stick",
    "Indisistik": "Si Stick",
    "menolis": "menulis",
    "bacav": "baca",
    "di syplin": "disiplin",
    "syplin": "disiplin",
    "substribetinah": "subscribe Tina",
}

_PUNCT = ".,!?;:\"'()[]{}"


def _split_punct(token: str) -> tuple[str, str, str]:
    """Split leading/trailing punctuation off a token."""
    lead, core, trail = "", token, ""
    while core and core[0] in _PUNCT:
        lead += core[0]
        core = core[1:]
    while core and core[-1] in _PUNCT:
        trail = core[-1] + trail
        core = core[:-1]
    return lead, core, trail


def correct_word(token: str, glossary: dict[str, str] | None = None) -> str:
    """Correct one token (word with optional punctuation) via the glossary.

    Exact match first, then a case-insensitive match that preserves the
    token's initial capital. Tokens with no match are returned unchanged.
    """
    g = glossary if glossary is not None else DEFAULT_GLOSSARY
    lead, core, trail = _split_punct(token)
    if not core or " " in core:
        return token
    if core in g:
        return lead + g[core] + trail
    low = core.lower()
    for key, val in g.items():
        if " " in key:
            continue
        if key.lower() == low:
            rep = val[0].upper() + val[1:] if core[0].isupper() else val
            return lead + rep + trail
    return token


def correct_text(text: str, glossary: dict[str, str] | None = None) -> str:
    """Correct free text: multi-word phrase entries first, then per word."""
    g = glossary if glossary is not None else DEFAULT_GLOSSARY
    out = text
    phrases = sorted(
        ((k, v) for k, v in g.items() if " " in k), key=lambda kv: -len(kv[0])
    )
    for wrong, right in phrases:
        pattern = re.compile(r"\b" + re.escape(wrong) + r"\b", re.IGNORECASE)

        def _repl(m: re.Match, right: str = right) -> str:
            val = m.group(0)
            return right[0].upper() + right[1:] if val[0].isupper() else right

        out = pattern.sub(_repl, out)
    out = " ".join(correct_word(tok, g) for tok in out.split(" "))
    return out


def _phrase_entries(glossary: dict[str, str]) -> list[tuple[tuple[str, ...], str]]:
    """Multi-word glossary entries as (key words, replacement), longest first.

    Longest first so "a b c" wins over "a b" when both match at a position.
    """
    entries = [
        (tuple(key.lower().split()), value)
        for key, value in glossary.items()
        if " " in key.strip()
    ]
    entries.sort(key=lambda entry: -len(entry[0]))
    return entries


def apply_glossary(
    words: list[Word], glossary: dict[str, str] | None = None,
) -> list[Word]:
    """Return a new word list with corrected word text, times untouched.

    Also strips each word (proven fix: faster-whisper words can carry a
    leading space, which produced double spaces in captions when joined).
    Multi-word glossary entries ("row automation" -> "RoAutomation") merge
    consecutive words into one: the merged word keeps the first word's
    start, the last word's end and speaker, the first word's leading
    punctuation and the last word's trailing punctuation, so "automation?"
    still ends the sentence. Matching is case-insensitive and compares
    punctuation-stripped words, the same rule correct_text uses for free
    text. The input list is not modified.
    """
    g = glossary if glossary is not None else load_glossary()
    phrases = _phrase_entries(g)
    stripped = [word.text.strip() for word in words]
    cores = [_split_punct(token)[1].lower() for token in stripped]
    corrected: list[Word] = []
    index = 0
    while index < len(words):
        matched: tuple[int, str] | None = None
        for key_words, replacement in phrases:
            span = len(key_words)
            if cores[index:index + span] == list(key_words):
                matched = (span, replacement)
                break
        if matched is None:
            word = words[index]
            corrected.append(Word(
                correct_word(stripped[index], g),
                word.start,
                word.end,
                word.speaker,
            ))
            index += 1
            continue
        span, replacement = matched
        first, last = words[index], words[index + span - 1]
        lead = _split_punct(stripped[index])[0]
        trail = _split_punct(stripped[index + span - 1])[2]
        value = replacement
        if _split_punct(stripped[index])[1][:1].isupper():
            value = value[:1].upper() + value[1:]
        corrected.append(Word(
            lead + value + trail,
            first.start,
            last.end,
            first.speaker,
        ))
        index += span
    return corrected


def load_glossary(path: str | Path | None = None) -> dict[str, str]:
    """Load the glossary: built-in defaults merged with ``glossary.json``.

    With no path given, a ``glossary.json`` sitting next to this module is
    used when present. Returns the built-in defaults unchanged when the
    file is missing.
    """
    merged = dict(DEFAULT_GLOSSARY)
    candidate = Path(path) if path else Path(__file__).resolve().parent / "glossary.json"
    if not candidate.is_file():
        return merged
    data = json.loads(candidate.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"glossary file must contain a JSON object: {candidate}")
    merged.update({str(k): str(v) for k, v in data.items()})
    return merged


def save_glossary(mapping: dict[str, str], path: str | Path) -> Path:
    """Write a glossary mapping to a JSON file."""
    target = Path(path)
    target.write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return target
