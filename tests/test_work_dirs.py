"""Integration tests for the video-watch CLI. Requires ffmpeg and ffprobe."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prep_video_watch.py"


class WorkDirectoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "scratch"
        self.source = self.base / "课程一.mp4"
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=96x64:d=2",
            "-f", "lavfi", "-i", "anullsrc=d=2", "-c:v", "libx264", self.source,
        ], check=True)

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, SCRIPT, *args], capture_output=True, text=True,
            env=dict(os.environ, VIDEO_WATCH_TMP_ROOT=str(self.root)),
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        if expected == 0:
            return json.loads(result.stdout)

    def test_colliding_names(self):
        other = self.base / "课程二.mp4"
        shutil.copyfile(self.source, other)
        for mode in ("prep", "frames"):
            first = self.cli(mode, "--input", self.source)
            a = Path(first["work_dir"])
            contents = {p: p.read_bytes() for p in a.iterdir()}
            second = self.cli(mode, "--input", other)
            b = Path(second["work_dir"])
            self.assertEqual(first["id"], second["id"])
            self.assertNotEqual(a, b)
            self.assertEqual(a.parent, self.root)
            for path, data in contents.items():
                self.assertEqual(path.read_bytes(), data)
            self.cli("cleanup", a)
            self.assertFalse(a.exists())
            self.assertTrue(b.is_dir())
            self.cli("cleanup", b)
        self.assertEqual(self.source.read_bytes(), other.read_bytes())
        self.assertTrue(self.cli("audit", self.root)["ok"])

    def test_existing_and_outside_directories(self):
        old = self.root / "previous"
        keep = old / "_raw_frames" / "keep.jpg"
        keep.parent.mkdir(parents=True)
        keep.write_bytes(b"original")
        outside = self.base / "outside"
        for mode in ("prep", "frames"):
            for path in (old, self.root, outside, self.root / ".." / "outside"):
                self.cli(mode, "--input", self.source, "--work-dir", path, expected=3)
        self.cli("cleanup", self.root, expected=3)
        self.cli("cleanup", outside, expected=3)
        self.assertFalse(outside.exists())
        self.assertEqual(keep.read_bytes(), b"original")

    def test_custom_path_and_raw_frame_cleanup(self):
        dest = self.root / "new"
        info = self.cli("frames", "--input", self.source, "--work-dir", dest, "--export-audio")
        self.assertEqual(Path(info["work_dir"]), dest)
        self.assertTrue(info["audio_chunks"])
        self.assertTrue(info["sheets"])
        self.assertFalse(list(dest.glob("_raw_frames*")))
        self.cli("cleanup", dest)
        self.assertFalse(dest.exists())

    def test_symlink_escape(self):
        self.root.mkdir()
        link = self.root / "link"
        try:
            link.symlink_to(self.base, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.cli("prep", "--input", self.source, "--work-dir", link / "out", expected=3)
        self.assertFalse((self.base / "out").exists())
        self.cli("cleanup", link, expected=3)
        self.assertTrue(self.source.exists())
