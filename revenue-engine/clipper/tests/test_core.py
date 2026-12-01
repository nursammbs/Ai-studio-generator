import inspect
import tempfile
import unittest
from pathlib import Path

from core import (
    Candidate,
    Word,
    _srt_time,
    load_transcript,
    render_clip,
    save_transcript,
    suggest_candidates,
    write_srt,
)


class ClipperCoreTests(unittest.TestCase):
    def test_srt_time(self):
        self.assertEqual(_srt_time(61.234), "00:01:01,234")

    def test_candidates_stay_on_complete_sentence_boundaries(self):
        words = []
        cursor = 0.0
        for sentence in [
            "Why does this matter?",
            "Because the result changes everything.",
            "Here is the practical lesson.",
            "And this unfinished thought",
        ]:
            for token in sentence.split():
                words.append(Word(token, cursor, cursor + 0.5))
                cursor += 0.5
        result = suggest_candidates(words, min_duration=5, max_duration=20, max_candidates=5)
        self.assertTrue(result)
        for item in result:
            self.assertGreaterEqual(item.end - item.start, 5)
            self.assertLessEqual(item.end - item.start, 20)
            self.assertRegex(item.text, r'[.!?]["\')\]]?$')
            self.assertNotIn("unfinished", item.text)

    def test_incomplete_leading_continuation_is_not_suggested(self):
        words = []
        cursor = 0.0
        for sentence in ["And the next thing matters.", "This is the complete explanation.", "It has a clear ending."]:
            for token in sentence.split():
                words.append(Word(token, cursor, cursor + 0.75))
                cursor += 0.75
        result = suggest_candidates(words, min_duration=5, max_duration=20, max_candidates=10)
        self.assertTrue(result)
        self.assertTrue(all(not item.text.startswith("And ") for item in result))

    def test_candidate_limit_zero_returns_no_results(self):
        self.assertEqual(suggest_candidates([], min_duration=1, max_duration=2, max_candidates=0), [])

    def test_unsorted_transcript_is_rejected(self):
        words = [Word("first", 2, 3), Word("second.", 1, 2)]
        with self.assertRaisesRegex(ValueError, "ordered"):
            suggest_candidates(words, min_duration=1, max_duration=4)

    def test_srt_groups_words_into_readable_phrases(self):
        words = [
            Word("I", 0.0, 0.2),
            Word("really", 0.2, 0.4),
            Word("learned", 0.4, 0.7),
            Word("something", 0.7, 1.0),
            Word("important", 1.0, 1.3),
            Word("today.", 1.3, 1.6),
        ]
        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(words, 0, 2, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        self.assertIn("00:00:00,000 --> 00:00:01,600", content)
        self.assertIn("I really learned something\nimportant today.", content)
        self.assertEqual(content.count("-->"), 1)

    def test_srt_breaks_on_natural_phrases_not_function_words(self):
        sentence = (
            "Gold measures the upper atmosphere, which is directly affected "
            "by the sun, and what we call space weather."
        )
        words = []
        cursor = 0.0
        for token in sentence.split():
            words.append(Word(token, cursor, cursor + 0.28))
            cursor += 0.28

        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(words, 0, cursor, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        cue_blocks = [block for block in content.strip().split("\n\n") if block.strip()]
        captions = [" ".join(block.splitlines()[2:]) for block in cue_blocks]

        self.assertGreaterEqual(len(captions), 3)
        self.assertIn("Gold measures the upper atmosphere,", captions[0])
        self.assertIn("affected by the sun,", " ".join(captions))
        for caption in captions[:-1]:
            final_word = caption.split()[-1].strip(".,;:!?").lower()
            self.assertNotIn(
                final_word,
                {"a", "an", "and", "are", "as", "at", "be", "because", "by",
                 "for", "from", "in", "is", "of", "on", "or", "that", "the",
                 "to", "what", "which", "who", "with"},
                msg=f"Caption ends on an incomplete function word: {caption!r}",
            )
        self.assertTrue(captions[-1].endswith("weather."))

    def test_srt_keeps_common_continuations_together(self):
        sentence = (
            "Scientists are working to better be able to predict space weather "
            "because it directly affects the safety of our satellites, health of "
            "our astronauts, and the technologies that we use every day in our life "
            "like GPS navigation."
        )
        words = []
        cursor = 0.0
        for token in sentence.split():
            words.append(Word(token, cursor, cursor + 0.28))
            cursor += 0.28

        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(words, 0, cursor, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        cue_blocks = [block for block in content.strip().split("\n\n") if block.strip()]
        captions = [" ".join(block.splitlines()[2:]) for block in cue_blocks]

        self.assertIn(
            "Scientists are working to better be able to predict space weather",
            captions[0],
        )
        self.assertIn(
            "because it directly affects the safety of our satellites,",
            captions[1],
        )
        self.assertTrue(captions[-1].endswith("navigation."))
        for caption in captions[:-1]:
            final_word = caption.split()[-1].strip(".,;:!?").lower()
            self.assertNotIn(
                final_word,
                {"able", "directly", "every", "whole", "what"},
                msg=f"Caption breaks a common phrase at {caption!r}",
            )

    def test_caption_cues_keep_speaker_identity_across_phrase_splits(self):
        words = [
            Word("First", 0.0, 0.2, "Speaker 1"),
            Word("speaker.", 0.2, 0.5, "Speaker 1"),
            Word("Second", 1.0, 1.2, "Speaker 2"),
            Word("speaker.", 1.2, 1.5, "Speaker 2"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(
                words, 0, 2, Path(folder) / "clip.srt",
                include_speaker_labels=True,
            )
            content = target.read_text(encoding="utf-8")
        self.assertIn("Speaker 1: First speaker.", content)
        self.assertIn("Speaker 2: Second speaker.", content)

    def test_srt_normalizes_spaces_before_punctuation(self):
        words = [
            Word("Gold", 0.0, 0.3),
            Word("will", 0.3, 0.5),
            Word("be", 0.5, 0.7),
            Word("sitting", 0.7, 1.0),
            Word("22", 1.0, 1.2),
            Word(",000", 1.2, 1.4),
            Word("miles.", 1.4, 1.8),
        ]
        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(words, 0, 2, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        self.assertIn("Gold will be sitting 22,000 miles.", " ".join(content.split()))
        self.assertNotIn("22 ,000", content)

    def test_srt_clips_word_timing_at_clip_boundaries(self):
        words = [Word("Before", 0, 0.5), Word("inside", 0.5, 1.0), Word("After", 1.0, 1.5)]
        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(words, 0.25, 1.25, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        self.assertIn("00:00:00,000 --> 00:00:01,000", content)
        self.assertIn("Before inside After", content)

    def test_transcript_round_trip(self):
        words = [Word("Hello", 0.0, 0.4), Word("world.", 0.4, 0.8)]
        with tempfile.TemporaryDirectory() as folder:
            path = save_transcript(words, Path(folder) / "transcript.json")
            self.assertEqual(load_transcript(path), words)

    def test_caption_margin_default_clears_baked_in_bottom_text(self):
        # Default MarginV 60 in SRT->ASS style units is ~400 real px at
        # 1080x1920 (ffmpeg converts SRT with PlayResY=288, so one unit
        # scales by 1920/288 = 6.67). That clears the source's own
        # baked-in bottom text (verified visually on the Si Stick source);
        # a literal 400 here would push captions off the top of the frame.
        self.assertEqual(
            inspect.signature(render_clip).parameters["caption_margin_v"].default,
            60,
        )

    def test_caption_margin_outside_supported_range_is_rejected(self):
        candidate = Candidate(0.0, 5.0, "A test.", 50.0, [])
        for margin in (0, 101):
            with self.subTest(margin=margin), self.assertRaisesRegex(
                ValueError, "outside the supported range"
            ):
                render_clip(
                    "missing.mp4", candidate, "missing.srt", "out.mp4",
                    caption_margin_v=margin,
                )


if __name__ == "__main__":
    unittest.main()

