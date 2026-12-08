"""Unit tests: glossary corrections (word level, times preserved)."""
import json
import tempfile
import unittest
from pathlib import Path

from core import Word
from glossary import (
    DEFAULT_GLOSSARY,
    apply_glossary,
    correct_text,
    correct_word,
    load_glossary,
    save_glossary,
)


class TestCorrectWord(unittest.TestCase):
    def test_exact_match(self):
        self.assertEqual(correct_word("Sistik"), "Si Stick")
        self.assertEqual(correct_word("sistik"), "Si Stick")

    def test_punctuation_is_preserved(self):
        self.assertEqual(correct_word("Sistik,"), "Si Stick,")
        self.assertEqual(correct_word("menolis."), "menulis.")

    def test_case_insensitive_fallback(self):
        self.assertEqual(correct_word("SISTIK"), "Si Stick")

    def test_unknown_word_unchanged(self):
        self.assertEqual(correct_word("disiplin"), "disiplin")
        self.assertEqual(correct_word(""), "")


class TestCorrectText(unittest.TestCase):
    def test_phrase_entry(self):
        self.assertEqual(correct_text("di syplin setiap hari"), "disiplin setiap hari")

    def test_mixed_sentence(self):
        self.assertEqual(
            correct_text("Sistik menolis bacav buku."),
            "Si Stick menulis baca buku.",
        )


class TestApplyGlossary(unittest.TestCase):
    def test_times_and_speaker_preserved_and_words_stripped(self):
        words = [
            Word(" Sistik", 1.0, 1.5, "Speaker 1"),
            Word(" menolis.", 1.6, 2.0, "Speaker 1"),
        ]
        out = apply_glossary(words)
        self.assertEqual(out[0].text, "Si Stick")
        self.assertEqual(out[0].start, 1.0)
        self.assertEqual(out[0].end, 1.5)
        self.assertEqual(out[0].speaker, "Speaker 1")
        self.assertEqual(out[1].text, "menulis.")
        # original list untouched
        self.assertEqual(words[0].text, " Sistik")

    def test_phrase_entry_merges_consecutive_words(self):
        # RoAutomation clip #1: Whisper hears the brand as "row automation";
        # apply_glossary used to skip phrase entries, so the driver merged
        # the pair by hand. The merged word keeps the first word's start,
        # the last word's end and speaker.
        words = [
            Word("row", 0.0, 0.5, "Speaker 1"),
            Word("automation", 0.5, 1.0, "Speaker 1"),
            Word("builds", 1.0, 1.5, "Speaker 1"),
        ]
        out = apply_glossary(words, {"row automation": "RoAutomation"})
        self.assertEqual([w.text for w in out], ["RoAutomation", "builds"])
        self.assertEqual((out[0].start, out[0].end), (0.0, 1.0))
        self.assertEqual(out[0].speaker, "Speaker 1")
        # original list untouched
        self.assertEqual(words[0].text, "row")

    def test_phrase_entry_preserves_trailing_punctuation(self):
        words = [
            Word("So", 0.0, 0.3),
            Word("what", 0.3, 0.5),
            Word("is", 0.5, 0.7),
            Word("row", 0.7, 1.0),
            Word("automation?", 1.0, 1.4),
        ]
        out = apply_glossary(words, {"row automation": "RoAutomation"})
        self.assertEqual(
            [w.text for w in out], ["So", "what", "is", "RoAutomation?"]
        )

    def test_phrase_entry_matches_case_insensitively(self):
        words = [Word("Row", 0.0, 0.5), Word("Automation", 0.5, 1.0)]
        out = apply_glossary(words, {"row automation": "RoAutomation"})
        self.assertEqual([w.text for w in out], ["RoAutomation"])

    def test_builtin_phrase_entry_applies_at_word_level(self):
        # DEFAULT_GLOSSARY already had "di syplin" -> "disiplin", but only
        # correct_text (free text) honoured it; apply_glossary skipped it.
        words = [
            Word("di", 0.0, 0.5),
            Word("syplin", 0.5, 1.0),
            Word("setiap", 1.0, 1.5),
        ]
        out = apply_glossary(words)
        self.assertEqual([w.text for w in out], ["disiplin", "setiap"])

    def test_longest_phrase_entry_wins(self):
        words = [
            Word("a", 0.0, 0.5),
            Word("b", 0.5, 1.0),
            Word("c", 1.0, 1.5),
        ]
        out = apply_glossary(words, {"a b": "AB", "a b c": "ABC"})
        self.assertEqual([w.text for w in out], ["ABC"])

    def test_no_match_leaves_words_untouched(self):
        words = [Word("disiplin", 0.0, 0.5), Word("setiap", 0.5, 1.0)]
        out = apply_glossary(words)
        self.assertEqual([w.text for w in out], ["disiplin", "setiap"])


class TestLoadSaveGlossary(unittest.TestCase):
    def test_defaults_when_no_file(self):
        self.assertEqual(load_glossary(None)["Sistik"], "Si Stick")
        self.assertEqual(load_glossary("/nonexistent/glossary.json")["Sistik"], "Si Stick")

    def test_file_overrides_and_extends(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "glossary.json"
            save_glossary({"Sistik": "Si Stick!", "baru": "benar"}, path)
            loaded = load_glossary(path)
            self.assertEqual(loaded["Sistik"], "Si Stick!")
            self.assertEqual(loaded["baru"], "benar")
            self.assertEqual(loaded["menolis"], "menulis")  # default kept
            self.assertEqual(json.loads(path.read_text())["baru"], "benar")

    def test_defaults_include_proven_mishearings(self):
        for key in ("Sistik", "cystik", "menolis", "bacav"):
            self.assertIn(key, DEFAULT_GLOSSARY)


if __name__ == "__main__":
    unittest.main()
