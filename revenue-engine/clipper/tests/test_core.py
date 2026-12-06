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
from glossary import apply_glossary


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

    def test_opening_hook_survives_when_later_window_scores_higher(self):
        # RoAutomation clip #1 regression: the full-range window starting
        # at 0.00 scored 58.3 vs 59.5 for the window starting at 9.18
        # (short hook sentences sit further from the 145 wpm pace target),
        # so the 40% overlap dedup dropped the opening hook ("There are
        # dozens of AI Roblox platforms..."). The opening must survive.
        sentences = [
            "There are dozens of AI Roblox platforms out there, but you spend most of your day babysitting prompts.",
            "They get you a basic game, and then they're done.",
            "Everything after that is still on you.",
            "So what is RoAutomation?",
            "Our agents build your whole game, then everything after it, and they keep working while you're away.",
            "On its own, a chat AI isn't trained on Roblox, but our agents are, on a 300,000-word playbook built with one of Roblox's top developers.",
            "Our 15 specialists are built for this.",
            "6,000 assets and growing models and effects built in Blender, thumbnails and TikTok promos, updates and live-ops, and you control it from your phone.",
            "A whole Roblox game studio run by AI agents.",
        ]
        words = []
        cursor = 0.0
        for index, sentence in enumerate(sentences):
            step = 0.328 if index < 2 else 0.405
            for token in sentence.split():
                words.append(Word(token, cursor, cursor + step))
                cursor += step
        result = suggest_candidates(words)
        self.assertTrue(any(item.start == 0.0 for item in result))
        opening = [item for item in result if item.start == 0.0][0]
        self.assertTrue(opening.text.startswith("There are dozens"))
        # Opting out restores the old behaviour: the hook is dropped.
        without = suggest_candidates(words, preserve_opening=False)
        self.assertFalse(any(item.start == 0.0 for item in without))

    def test_opening_hook_kept_when_candidate_list_is_full(self):
        # Same RoAutomation shape as above, but only one slot: the
        # higher-scoring later window fills it first, so the guarantee has
        # to swap it out for the opening candidate.
        words = []
        cursor = 0.0
        for index, sentence in enumerate([
            "There are dozens of AI Roblox platforms out there, but you spend most of your day babysitting prompts.",
            "They get you a basic game, and then they're done.",
            "Everything after that is still on you.",
            "So what is RoAutomation?",
            "Our agents build your whole game, then everything after it, and they keep working while you're away.",
            "On its own, a chat AI isn't trained on Roblox, but our agents are, on a 300,000-word playbook built with one of Roblox's top developers.",
            "Our 15 specialists are built for this.",
            "6,000 assets and growing models and effects built in Blender, thumbnails and TikTok promos, updates and live-ops, and you control it from your phone.",
            "A whole Roblox game studio run by AI agents.",
        ]):
            step = 0.328 if index < 2 else 0.405
            for token in sentence.split():
                words.append(Word(token, cursor, cursor + step))
                cursor += step
        result = suggest_candidates(words, max_candidates=1)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].start, 0.0)
        without = suggest_candidates(words, max_candidates=1, preserve_opening=False)
        self.assertEqual(len(without), 1)
        self.assertNotEqual(without[0].start, 0.0)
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

    def test_srt_joins_hyphenated_fragments_and_numbers(self):
        # RoAutomation clip #1 regression: faster-whisper splits numbers
        # and hyphenated compounds into word tokens ("300 ,000 -word",
        # "live -ops") and the SRT path only normalized spaces before
        # punctuation, leaving "300,000 -word" in captions. The driver had
        # to rejoin fragments by hand.
        words = [
            Word("Our", 0.0, 0.3),
            Word("agents", 0.3, 0.6),
            Word("are", 0.6, 0.8),
            Word("trained", 0.8, 1.1),
            Word("on", 1.1, 1.3),
            Word("a", 1.3, 1.5),
            Word("300", 1.5, 1.7),
            Word(",000", 1.7, 1.9),
            Word("-word", 1.9, 2.2),
            Word("playbook.", 2.2, 2.6),
            Word("Updates", 2.6, 2.9),
            Word("and", 2.9, 3.1),
            Word("live", 3.1, 3.4),
            Word("-ops,", 3.4, 3.8),
            Word("too.", 3.8, 4.1),
        ]
        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(words, 0, 4.5, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        flat = " ".join(content.split())
        self.assertIn("300,000-word", flat)
        self.assertIn("live-ops,", flat)
        self.assertNotIn(" -word", content)
        self.assertNotIn(" -ops", content)
        self.assertNotIn(" ,000", content)

    def test_srt_leaves_standalone_hyphen_alone(self):
        words = [
            Word("Take", 0.0, 0.3),
            Word("a", 0.3, 0.5),
            Word("break", 0.5, 0.8),
            Word("-", 0.8, 1.0),
            Word("then", 1.0, 1.3),
            Word("continue.", 1.3, 1.7),
        ]
        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(words, 0, 2, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        self.assertIn("break - then", " ".join(content.split()))

    def test_srt_uses_glossary_phrase_corrections(self):
        # RoAutomation clip #1 regression: Whisper hears the brand as
        # "row automation" and the driver had to merge the pair by hand
        # because apply_glossary was word-level only. The pipeline path
        # (apply_glossary -> write_srt) now spells the brand right.
        words = [
            Word("So", 0.0, 0.3),
            Word("what", 0.3, 0.5),
            Word("is", 0.5, 0.7),
            Word("row", 0.7, 1.0),
            Word("automation?", 1.0, 1.4),
        ]
        fixed = apply_glossary(words, {"row automation": "RoAutomation"})
        with tempfile.TemporaryDirectory() as folder:
            target = write_srt(fixed, 0, 2, Path(folder) / "clip.srt")
            content = target.read_text(encoding="utf-8")
        flat = " ".join(content.split())
        self.assertIn("RoAutomation?", flat)
        self.assertNotIn("row automation", content.lower())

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

