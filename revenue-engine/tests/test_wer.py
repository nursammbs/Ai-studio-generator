"""Unit tests: WER (word error rate) against a reference transcript."""
import unittest

from local_clipper.wer import normalize_words, wer, wer_report


class TestWER(unittest.TestCase):
    def test_identical_is_zero(self):
        self.assertEqual(wer("Si Stick disiplin", "Si Stick disiplin"), 0.0)

    def test_one_substitution_in_four_words(self):
        # Case is ignored by normalization, so use a real word change.
        self.assertEqual(wer("satu dua tiga empat", "satu dua lima empat"), 0.25)

    def test_case_and_punctuation_ignored(self):
        self.assertEqual(wer("Halo, Dunia!", "halo dunia"), 0.0)

    def test_empty_both_is_zero(self):
        self.assertEqual(wer("", ""), 0.0)

    def test_empty_reference_with_hypothesis_is_one(self):
        self.assertEqual(wer("", "ada kata"), 1.0)

    def test_report_counts(self):
        rep = wer_report("satu dua tiga", "satu dua")
        self.assertEqual(rep["wer"], round(1 / 3, 4))
        self.assertEqual(rep["edits"], 1)
        self.assertEqual(rep["reference_words"], 3)
        self.assertEqual(rep["hypothesis_words"], 2)

    def test_normalize(self):
        self.assertEqual(normalize_words("Halo, DUNIA!  "), ["halo", "dunia"])


if __name__ == "__main__":
    unittest.main()
