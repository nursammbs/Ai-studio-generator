"""Configurable glossary for consistent transcription mishearings.

faster-whisper's errors are consistent per recording ("Sistik" 13x for
"Si Stick"), so a small correction map fixes most caption errors at once.
Corrections apply at the word level, so word timestamps are preserved
(REAME.md: "Correct transcript text while preserving existing word times").

The map is configurable: pass a JSON file {wrong: right} to load_glossary()
and it is merged over the built-in defaults.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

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


def _split_punct(token):
    """Split leading/trailing punctuation off a token."""
    lead, core, trail = "", token, ""
    while core and core[0] in _PUNCT:
        lead += core[0]
        core = core[1:]
    while core and core[-1] in _PUNCT:
        trail = core[-1] + trail
        core = core[:-1]
    return lead, core, trail


def correct_word(token, glossary=None):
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


def correct_text(text, glossary=None):
    """Correct free text: multi-word phrase entries first, then per word."""
    g = glossary if glossary is not None else DEFAULT_GLOSSARY
    out = text
    phrases = sorted(
        ((k, v) for k, v in g.items() if " " in k), key=lambda kv: -len(kv[0])
    )
    for wrong, right in phrases:
        pattern = re.compile(r"\b" + re.escape(wrong) + r"\b", re.IGNORECASE)

        def _repl(m, right=right):
            val = m.group(0)
            return right[0].upper() + right[1:] if val[0].isupper() else right

        out = pattern.sub(_repl, out)
    out = " ".join(correct_word(tok, g) for tok in out.split(" "))
    return out


def apply_glossary_to_words(words, glossary=None):
    """Return a new word list with corrected word text, times untouched.

    Also strips each word (proven fix: faster-whisper words carry a leading
    space, which produced double spaces in captions when joined).
    """
    g = glossary if glossary is not None else DEFAULT_GLOSSARY
    corrected = []
    for w in words:
        new = dict(w)
        new["word"] = correct_word(str(w.get("word", "")).strip(), g)
        corrected.append(new)
    return corrected


def load_glossary(path):
    """Load a user glossary JSON file, merged over the built-in defaults.

    Returns the built-in defaults unchanged when path is None or missing.
    """
    merged = dict(DEFAULT_GLOSSARY)
    if not path:
        return merged
    p = Path(path)
    if not p.exists():
        return merged
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"glossary file must contain a JSON object: {path}")
    merged.update({str(k): str(v) for k, v in data.items()})
    return merged


def save_glossary(mapping, path):
    """Write a glossary mapping to a JSON file."""
    Path(path).write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8"
    )
