"""Unit tests: sentence/window/phrase segmentation (pure functions)."""
import unittest

from local_clipper.segment import (
    build_sentences,
    build_windows,
    phrases_for_clip,
    rank_windows,
    score_windows,
)
from tests.helpers import make_words


class TestSentences(unittest.TestCase):
    def test_breaks_on_punctuation(self):
        sents = build_sentences(make_words())
        self.assertEqual(len(sents), 3)
        self.assertEqual(sents[0]["text"], "Disiplin bangun jam lima.")
        self.assertEqual(sents[1]["text"], "Dia baca buku setiap hari!")
        self.assertEqual(sents[2]["text"], "Tidak pernah menunda.")

    def test_breaks_on_long_gap(self):
        # 1.6s gap between "hari!" and "Tidak" also breaks the sentence,
        # but punctuation already did; craft a gap-only case:
        words = [
            {"start": 0.0, "end": 0.4, "word": "satu"},
            {"start": 0.5, "end": 0.9, "word": "dua"},
            {"start": 2.5, "end": 2.9, "word": "tiga"},
        ]
        sents = build_sentences(words)
        self.assertEqual(len(sents), 2)
        self.assertEqual(sents[0]["text"], "satu dua")
        self.assertEqual(sents[1]["text"], "tiga")

    def test_words_are_stripped(self):
        words = [
            {"start": 0.0, "end": 0.4, "word": " halo"},
            {"start": 0.5, "end": 0.9, "word": " dunia."},
        ]
        sents = build_sentences(words)
        self.assertEqual(sents[0]["text"], "halo dunia.")


class TestWindows(unittest.TestCase):
    def _sentences(self, n=10, each=4.0):
        out = []
        t = 0.0
        for i in range(n):
            out.append({
                "start": t, "end": t + each,
                "text": f"Kalimat {i}.",
                "words": [{"start": t, "end": t + each, "word": f"k{i}"}],
            })
            t += each
        return out

    def test_window_closes_at_min_length(self):
        wins = build_windows(self._sentences(), min_win=8.0, max_win=60.0)
        # 10 sentences x 4s = 40s -> windows of 8s each (2 sentences)
        self.assertEqual(len(wins), 5)
        for w in wins:
            self.assertEqual(w["duration"], 8.0)
            self.assertEqual(w["words"], 2)

    def test_short_tail_is_dropped(self):
        # 3 sentences x 4s = 12s; min_win 30 -> only a 12s tail (< 20s min)
        wins = build_windows(self._sentences(3), min_win=30.0, min_tail=20.0)
        self.assertEqual(wins, [])

    def test_long_tail_is_kept(self):
        wins = build_windows(self._sentences(8), min_win=30.0, min_tail=20.0)
        # 32s total: window 1 closes at 32s? greedy: closes when >= 30
        self.assertEqual(len(wins), 1)
        self.assertEqual(wins[0]["duration"], 32.0)

    def test_ranking_prefers_more_words(self):
        wins = [
            {"start": 0.0, "end": 30.0, "duration": 30.0, "words": 40, "text": "a"},
            {"start": 40.0, "end": 70.0, "duration": 30.0, "words": 90, "text": "b"},
            {"start": 80.0, "end": 110.0, "duration": 30.0, "words": 10, "text": "c"},
        ]
        score_windows(wins)
        ranked = rank_windows(wins)
        self.assertEqual([w["words"] for w in ranked], [90, 40, 10])
        self.assertEqual(ranked[0]["score"], 3.0)


class TestPhrases(unittest.TestCase):
    def test_phrase_caps_at_eight_words(self):
        # Words 0.2s apart: 8 words span 1.55s, under the 1.8s cap, so the
        # 8-word cap is what closes the phrase.
        words = [
            {"start": i * 0.2, "end": i * 0.2 + 0.15, "word": f"w{i}"}
            for i in range(20)
        ]
        phrases = phrases_for_clip(words, 0.0, 20.0)
        self.assertEqual(len(phrases), 3)  # 8 + 8 + 4
        self.assertEqual(len(phrases[0]["text"].split()), 8)
        self.assertEqual(len(phrases[2]["text"].split()), 4)

    def test_phrase_breaks_on_sentence_end(self):
        # The 1.8s cap fires before the sentence end in the second phrase:
        # "Dia baca buku setiap" spans 2.0-3.9s (1.9s), so "hari!" lands
        # in its own phrase and closes on the "!" ender.
        words = make_words()
        phrases = phrases_for_clip(words, 0.0, 8.0)
        self.assertEqual(phrases[0]["text"], "Disiplin bangun jam lima.")
        self.assertEqual(phrases[1]["text"], "Dia baca buku setiap")
        self.assertEqual(phrases[2]["text"], "hari!")
        self.assertEqual(phrases[3]["text"], "Tidak pernah menunda.")
        self.assertEqual(len(phrases), 4)

    def test_no_double_spaces_from_leading_space_words(self):
        words = [
            {"start": 0.0, "end": 0.4, "word": " hari"},
            {"start": 0.5, "end": 0.9, "word": " ini."},
        ]
        phrases = phrases_for_clip(words, 0.0, 2.0)
        self.assertEqual(phrases[0]["text"], "hari ini.")


if __name__ == "__main__":
    unittest.main()
