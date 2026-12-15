"""Unit tests: job persistence, clip reuse, export ZIP."""
import json
import tempfile
import unittest
from pathlib import Path

from local_clipper.jobs import (
    create_job,
    export_zip,
    find_validated_clip,
    job_report,
    list_jobs,
    load_job,
    save_job,
)
from tests.helpers import make_fixture_video


class TestJobs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "outputs"
        self.src = make_fixture_video(Path(self.tmp.name) / "src.mp4")

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_save_load_roundtrip(self):
        job = create_job(self.out, self.src, original_name="src.mp4")
        self.assertTrue((self.out / job["id"] / "source.mp4").exists())
        job["status"] = "analyzed"
        job["picks"] = [2, 5]
        save_job(job, self.out / job["id"])
        loaded = load_job(job["id"], self.out)
        self.assertEqual(loaded["status"], "analyzed")
        self.assertEqual(loaded["picks"], [2, 5])
        self.assertEqual(loaded["source_name"], "src.mp4")

    def test_list_jobs_newest_first(self):
        j1 = create_job(self.out, self.src)
        j2 = create_job(self.out, self.src)
        listed = list_jobs(self.out)
        self.assertEqual([j["id"] for j in listed], [j2["id"], j1["id"]])

    def test_load_missing_job_raises(self):
        with self.assertRaises(FileNotFoundError):
            load_job("job-19000101-000000", self.out)

    def test_find_validated_clip_reuse(self):
        job = create_job(self.out, self.src)
        rec = {
            "window_id": 2, "settings_key": "abc123",
            "path": str(self.src), "clip": "clip01",
        }
        job["rendered"] = [rec]
        window = {"id": 2, "start": 10.0, "end": 40.0}
        self.assertEqual(find_validated_clip(job, window, "abc123"), rec)
        self.assertIsNone(find_validated_clip(job, window, "different"))
        self.assertIsNone(
            find_validated_clip(job, {"id": 3, "start": 0, "end": 1}, "abc123")
        )

    def test_export_zip_contents(self):
        job = create_job(self.out, self.src)
        job_dir = self.out / job["id"]
        (job_dir / "transcript.txt").write_text("hello\n")
        (job_dir / "report.json").write_text("{}")
        clip = job_dir / "clip01.mp4"
        clip.write_bytes(self.src.read_bytes())
        (job_dir / "clip01.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n")
        job["rendered"] = [{
            "window_id": 1, "settings_key": "k", "clip": "clip01",
            "path": str(clip), "srt": str(job_dir / "clip01.srt"),
            "ass": str(job_dir / "clip01.ass"),
        }]
        save_job(job, job_dir)
        zpath = export_zip(job)
        import zipfile

        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
        self.assertIn("clip01.mp4", names)
        self.assertIn("clip01.srt", names)
        self.assertIn("transcript.txt", names)
        self.assertIn("report.json", names)

    def test_job_report_counts(self):
        job = create_job(self.out, self.src)
        job["probe"] = {"duration": 270.0}
        job["windows"] = [{"id": 1}, {"id": 2}]
        job["picks"] = [1]
        job["rendered"] = [{"clip": "clip01"}]
        job["timings"] = {"total_seconds": 90.0}
        rep = job_report(job)
        self.assertEqual(rep["windows_suggested"], 2)
        self.assertEqual(rep["windows_selected"], 1)
        self.assertEqual(rep["clips_rendered"], 1)
        self.assertEqual(rep["processing_seconds_per_source_hour"], 1200.0)


if __name__ == "__main__":
    unittest.main()
