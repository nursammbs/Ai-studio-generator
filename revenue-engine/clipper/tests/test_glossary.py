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
