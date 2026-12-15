"""Unit tests: glossary corrections (word level, times preserved)."""
import json
import tempfile
import unittest
from pathlib import Path

from local_clipper.glossary import (
    DEFAULT_GLOSSARY,
    apply_glossary_to_words,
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


class TestApplyToWords(unittest.TestCase):
    def test_times_preserved_and_words_stripped(self):
        words = [
            {"start": 1.0, "end": 1.5, "word": " Sistik"},
            {"start": 1.6, "end": 2.0, "word": " menolis."},
        ]
        out = apply_glossary_to_words(words)
        self.assertEqual(out[0]["word"], "Si Stick")
        self.assertEqual(out[0]["start"], 1.0)
        self.assertEqual(out[0]["end"], 1.5)
        self.assertEqual(out[1]["word"], "menulis.")
        # original list untouched
        self.assertEqual(words[0]["word"], " Sistik")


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
