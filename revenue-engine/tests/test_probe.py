"""Unit tests: ffprobe source validation."""
import tempfile
import unittest
from pathlib import Path

from local_clipper.probe import SourceError, probe_source
from tests.helpers import ffmpeg_available, make_fixture_video


@unittest.skipUnless(ffmpeg_available(), "ffmpeg/ffprobe not on PATH")
class TestProbe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_source(self):
        src = make_fixture_video(self.dir / "ok.mp4")
        info = probe_source(src)
        self.assertAlmostEqual(info["duration"], 4.0, places=1)
        self.assertEqual((info["width"], info["height"]), (720, 1280))
        self.assertIn(("video", "h264"), info["streams"])
        self.assertIn(("audio", "aac"), info["streams"])

    def test_missing_file_raises(self):
        with self.assertRaises(SourceError):
            probe_source(self.dir / "nope.mp4")

    def test_video_without_audio_raises(self):
        src = make_fixture_video(self.dir / "silent.mp4", with_audio=False)
        with self.assertRaises(SourceError):
            probe_source(src)

    def test_duration_limit_enforced(self):
        src = make_fixture_video(self.dir / "long.mp4")
        with self.assertRaises(SourceError):
            probe_source(src, max_source_seconds=2)


if __name__ == "__main__":
    unittest.main()
