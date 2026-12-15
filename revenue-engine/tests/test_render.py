"""Unit + integration tests: ASS/SRT writing, settings keys, rendering.

The render integration test uses a small synthetic fixture video (ffmpeg
lavfi) so it runs in seconds; it is skipped when ffmpeg is unavailable.
"""
import json
import tempfile
import unittest
from pathlib import Path

from local_clipper.config import ClipperConfig
from local_clipper.render import (
    EXPORT_PRESETS,
    ass_time,
    build_video_filter,
    export_preset,
    clip_settings_key,
    render_clip,
    srt_time,
    validate_clip,
    write_ass,
    write_srt,
)
from tests.helpers import ffmpeg_available, make_fixture_video


class TestTimeFormat(unittest.TestCase):
    def test_ass_time(self):
        self.assertEqual(ass_time(0), "0:00:00.00")
        self.assertEqual(ass_time(65.5), "0:01:05.50")
        self.assertEqual(ass_time(3661.25), "1:01:01.25")

    def test_srt_time(self):
        self.assertEqual(srt_time(0), "00:00:00,000")
        self.assertEqual(srt_time(65.5), "00:01:05,500")
        self.assertEqual(srt_time(3661.25), "01:01:01,250")


class TestAssSrtWriting(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.phrases = [
            {"start": 0.0, "end": 1.5, "text": "Disiplin bangun jam lima."},
            {"start": 1.6, "end": 3.0, "text": "Dia baca buku."},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def test_ass_contains_margin_and_dialogues(self):
        path = write_ass(self.dir / "test.ass", self.phrases, margin_v=400, font_size=58)
        text = path.read_text(encoding="utf-8")
        self.assertIn("PlayResX: 1080", text)
        self.assertIn("PlayResY: 1920", text)
        self.assertIn(",60,60,400,1", text)  # style MarginV
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:01.50,Cap,,0,0,0,,Disiplin bangun jam lima.", text)
        self.assertIn("Dialogue: 0,0:00:01.60,0:00:03.00,Cap,,0,0,0,,Dia baca buku.", text)

    def test_ass_braces_stripped(self):
        path = write_ass(self.dir / "b.ass", [{"start": 0, "end": 1, "text": "a{b}c"}])
        self.assertNotIn("{", path.read_text(encoding="utf-8").split("Dialogue:")[-1])

    def test_srt_numbering_and_times(self):
        path = write_srt(self.dir / "test.srt", self.phrases)
        text = path.read_text(encoding="utf-8")
        self.assertIn("1\n00:00:00,000 --> 00:00:01,500\nDisiplin bangun jam lima.", text)
        self.assertIn("2\n00:00:01,600 --> 00:00:03,000\nDia baca buku.", text)


class TestSettingsKey(unittest.TestCase):
    def setUp(self):
        self.window = {"id": 1, "start": 33.3, "end": 66.8}
        self.config = ClipperConfig()

    def test_same_inputs_same_key(self):
        a = clip_settings_key(self.window, self.config)
        b = clip_settings_key(self.window, self.config)
        self.assertEqual(a, b)

    def test_margin_change_changes_key(self):
        cfg2 = ClipperConfig(caption_margin_v=170)
        self.assertNotEqual(
            clip_settings_key(self.window, self.config),
            clip_settings_key(self.window, cfg2),
        )

    def test_phrase_text_change_changes_key(self):
        phrases_a = [{"start": 0, "end": 1, "text": "Si Stick"}]
        phrases_b = [{"start": 0, "end": 1, "text": "Sistik"}]
        self.assertNotEqual(
            clip_settings_key(self.window, self.config, phrases_a),
            clip_settings_key(self.window, self.config, phrases_b),
        )


@unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not on PATH")
class TestRenderIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = make_fixture_video(self.dir / "fixture.mp4")

    def tearDown(self):
        self.tmp.cleanup()

    def test_render_small_clip_validates(self):
        window = {"id": 1, "start": 0.5, "end": 3.5}
        phrases = [{"start": 0.0, "end": 1.0, "text": "Tes caption."}]
        rec = render_clip(
            self.src, window, phrases,
            self.dir / "clip01.ass", self.dir / "clip01.mp4",
            ClipperConfig(), preset="veryfast",
        )
        self.assertEqual(rec["duration"], 3.0)
        self.assertEqual(rec["phrases"], 1)
        self.assertTrue(Path(rec["path"]).exists())
        probe = validate_clip(rec["path"])
        video = next(s for s in probe["streams"] if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (1080, 1920))
        self.assertEqual(video["codec_name"], "h264")

    def test_render_pad_mode(self):
        window = {"id": 1, "start": 0.0, "end": 2.0}
        phrases = [{"start": 0.0, "end": 1.0, "text": "Pad."}]
        rec = render_clip(
            self.src, window, phrases,
            self.dir / "clip02.ass", self.dir / "clip02.mp4",
            ClipperConfig(crop_mode="pad"), preset="veryfast",
        )
        probe = validate_clip(rec["path"])
        video = next(s for s in probe["streams"] if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (1080, 1920))

    def test_unknown_crop_mode_raises(self):
        window = {"id": 1, "start": 0.0, "end": 2.0}
        phrases = [{"start": 0.0, "end": 1.0, "text": "x"}]
        with self.assertRaises(ValueError):
            render_clip(
                self.src, window, phrases,
                self.dir / "clip03.ass", self.dir / "clip03.mp4",
                ClipperConfig(crop_mode="face"), preset="veryfast",
            )


class TestKaraokeAndPresets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.phrase = {
            "start": 0.0, "end": 1.5, "text": "Disiplin bangun jam lima.",
            "words": [
                {"start": 0.0, "end": 0.4, "text": "Disiplin"},
                {"start": 0.4, "end": 0.8, "text": "bangun"},
                {"start": 0.8, "end": 1.1, "text": "jam"},
                {"start": 1.1, "end": 1.5, "text": "lima."},
            ],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_karaoke_word_tags_from_timings(self):
        path = write_ass(self.dir / "k.ass", [self.phrase], karaoke=True)
        text = path.read_text(encoding="utf-8")
        self.assertIn(r"{\k40}Disiplin {\k40}bangun {\k30}jam {\k40}lima.", text)
        self.assertIn("&H0000FFFF,&H00FFFFFF", text)  # sung yellow, unsung white

    def test_karaoke_fallback_even_split_without_words(self):
        phrase = {"start": 0.0, "end": 2.0, "text": "satu dua"}
        path = write_ass(self.dir / "k2.ass", [phrase], karaoke=True)
        self.assertIn(r"{\k100}satu {\k100}dua",
                      path.read_text(encoding="utf-8"))

    def test_plain_ass_has_no_karaoke_tags(self):
        path = write_ass(self.dir / "p.ass", [self.phrase])
        self.assertNotIn(r"\k", path.read_text(encoding="utf-8"))

    def test_reels_shorts_preset_is_720x1280_safe_zone(self):
        for name in ("reels", "shorts"):
            preset = export_preset(ClipperConfig(export_preset=name))
            self.assertEqual((preset["width"], preset["height"]), (720, 1280))
            self.assertGreater(preset["margin_r"], preset["margin_l"])
            self.assertGreaterEqual(preset["safe_margin_v"], 250)

    def test_unknown_preset_raises(self):
        with self.assertRaises(ValueError):
            export_preset(ClipperConfig(export_preset="tiktok"))

    def test_video_filter_uses_preset_size(self):
        vf = build_video_filter(
            self.dir / "c.ass",
            ClipperConfig(export_preset="reels", crop_mode="crop"), 10.0)
        self.assertIn("scale=720:1280", vf)
        vf_hd = build_video_filter(self.dir / "c.ass", ClipperConfig(), 10.0)
        self.assertIn("scale=1080:1920", vf_hd)

    def test_karaoke_and_preset_change_settings_key(self):
        window = {"id": 1, "start": 0.0, "end": 30.0}
        base_key = clip_settings_key(window, ClipperConfig())
        self.assertNotEqual(base_key, clip_settings_key(
            window, ClipperConfig(caption_karaoke=True)))
        self.assertNotEqual(base_key, clip_settings_key(
            window, ClipperConfig(export_preset="reels")))


@unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not on PATH")
class TestReelsPresetRender(unittest.TestCase):
    def test_render_reels_karaoke_720x1280(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            src = make_fixture_video(d / "fixture.mp4")
            phrases = [{
                "start": 0.0, "end": 1.0, "text": "Tes karaoke.",
                "words": [{"start": 0.0, "end": 0.5, "text": "Tes"},
                          {"start": 0.5, "end": 1.0, "text": "karaoke."}],
            }]
            rec = render_clip(
                src, {"id": 1, "start": 0.0, "end": 2.0}, phrases,
                d / "clip.ass", d / "clip.mp4",
                ClipperConfig(export_preset="reels", caption_karaoke=True),
                preset="veryfast",
            )
            probe = validate_clip(rec["path"])
            video = next(s for s in probe["streams"]
                         if s["codec_type"] == "video")
            self.assertEqual((video["width"], video["height"]), (720, 1280))
            ass = Path(rec["ass"]).read_text(encoding="utf-8")
            self.assertIn("PlayResX: 720", ass)
            self.assertIn(",48,110,300,1", ass)  # safe-zone margins
            self.assertIn(r"{\k50}Tes", ass)


if __name__ == "__main__":
    unittest.main()
