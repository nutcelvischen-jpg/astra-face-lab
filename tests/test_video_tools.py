"""Synthetic ZIP fixtures only. These tests never use the network or run downloaded code."""
from hashlib import sha256
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import video_tools as tools


class VideoToolsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache"
        self.items = {"ffmpeg.exe": b"ffmpeg sample", "ffprobe.exe": b"probe sample"}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, contents in self.items.items():
                z.writestr(f"{tools.BUILD}/bin/{name}", contents)
            z.writestr("../bad.exe", b"unrelated asset")
        self.payload = buf.getvalue()

    def install(self, payload):
        response = io.BytesIO(payload)
        response.geturl = lambda: tools.URL
        with patch.object(tools, "urlopen", return_value=response), \
             patch.object(tools, "SIZE", len(self.payload)), \
             patch.object(tools, "ZIP_SHA", sha256(self.payload).hexdigest()), \
             patch.object(tools, "HASHES", {k: sha256(v).hexdigest() for k, v in self.items.items()}):
            tools._install(self.cache, lambda _: None)
            self.assertEqual({p.name for p in self.cache.iterdir()}, set(self.items))
            path = self.cache / "ffmpeg.exe"
            self.assertTrue(tools._verified(path))
            path.write_bytes(b"changed")
            self.assertFalse(tools._verified(path))

    def test_extracts_only_required_files(self):
        self.install(self.payload)

    def test_corruption_rejected_without_publishing(self):
        with self.assertRaises(ValueError):
            self.install(self.payload[:-1])
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_uses_installed_executables_without_downloading(self):
        with patch.dict(os.environ, {}, clear=False), \
             patch.object(tools, "_installed", return_value=Path(sys.executable)), \
             patch.object(tools, "urlopen") as download:
            pair = tools.ensure_tools(lambda _: None)
            self.assertEqual(pair, (sys.executable, sys.executable))
            self.assertEqual(tuple(os.environ[key] for key in tools.VARIABLES), pair)
            download.assert_not_called()

    def test_relative_path_is_not_trusted(self):
        with patch.dict(os.environ, {"FFMPEG_EXE": "ffmpeg", "PATH": "."}), \
             patch.object(tools, "_works") as check:
            self.assertIsNone(tools._installed("ffmpeg", self.cache))
            check.assert_not_called()


if __name__ == "__main__":
    unittest.main()
