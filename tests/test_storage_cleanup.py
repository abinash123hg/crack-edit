"""Tests for safe deletion of generated CRACK EDIT workspace data."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app


class StorageCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.work = Path(self.temp.name)
        self.patch_work = patch("backend.app.WORK", self.work)
        self.patch_work.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.patch_work.stop()
        self.temp.cleanup()

    def test_storage_summary_counts_job_files(self):
        job = self.work / "a1b2c3d4e5f6"
        job.mkdir()
        (job / "final.mp4").write_bytes(b"video-data")
        response = self.client.get("/api/storage")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["job_count"], 1)
        self.assertEqual(response.json()["bytes_used"], 10)

    def test_delete_job_removes_all_nested_files(self):
        job = self.work / "a1b2c3d4e5f6"
        (job / "shots").mkdir(parents=True)
        (job / "final.mp4").write_bytes(b"render")
        (job / "shots" / "shot_01.mp4").write_bytes(b"intermediate")
        response = self.client.delete("/api/jobs/a1b2c3d4e5f6")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(job.exists())
        self.assertEqual(response.json()["bytes_freed"], len(b"render") + len(b"intermediate"))

    def test_delete_rejects_non_job_paths(self):
        response = self.client.delete("/api/jobs/../../outside")
        self.assertEqual(response.status_code, 404)

    def test_cleanup_only_removes_managed_job_folders(self):
        job = self.work / "1234567890ab"
        job.mkdir()
        (job / "final.mp4").write_bytes(b"12345")
        keep = self.work / "user-notes"
        keep.mkdir()
        (keep / "notes.txt").write_text("keep", encoding="utf-8")
        response = self.client.post("/api/storage/cleanup")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(job.exists())
        self.assertTrue(keep.exists())
        self.assertEqual(response.json()["deleted_jobs"], 1)
        self.assertEqual(response.json()["bytes_freed"], 5)


if __name__ == "__main__":
    unittest.main()
