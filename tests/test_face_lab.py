"""Offline checks using synthetic samples or generated video; never download a model."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import face_lab as lab
from expressions import Expressions, get_models, MODELS, classify


class LocalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.windows = self.root / "windows.json"

    def test_reviewed_windows(self):
        for values in [[], [(2, 1)], [(0, 2), (1, 4)], [(1, 4.5)], [(.05, .1)]]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.windows.write_text(json.dumps([dict(start=a, end=b) for a,b in values]))
                lab.parse_windows(self.windows, 4, 4)
        self.windows.write_text('[{"start":0,"end":1},{"start":1,"end":3}]')
        self.assertEqual(len(lab.parse_windows(self.windows, 4, 4)), 2)

    def test_labels_and_ties(self):
        self.assertIsNone(classify([0]*7))
        self.assertEqual(classify([0,0,0,0,1000,0,0]), "neutral")
        self.assertIsNone(classify([1,1,1,100,100,1,1]))
        with self.assertRaises(ValueError):
            classify([float("nan")]*7)

    def test_ambiguous_and_small_faces(self):
        model = Expressions.__new__(Expressions)
        model.detector = Mock()
        img = np.zeros((120, 160, 3), dtype=np.uint8)
        for faces, status in [(None,"missing"), ([[5,5,66,77],[83,10,61,73]],"ambiguous"),
                              ([[30,60,19,24]],"small")]:
            model.detector.detect.return_value = (None, faces)
            result = model.inspect(img)
            self.assertEqual(result["status"], status)
            self.assertIsNone(result["label"])

    def test_hash_and_offline(self):
        with patch("expressions.urlopen") as mocked:
            with self.assertRaisesRegex(ValueError, "missing"):
                get_models(self.root, True)
            (self.root/Path(MODELS[0][0]).name).write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                get_models(self.root, True)
            mocked.assert_not_called()

    def test_denominators(self):
        def row(n, state, label=None):
            return dict(faces=n,status=state,label=label)
        s = lab.summary([row(None,"outside"), row(0,"missing"), row(2,"ambiguous"),
                         row(1,"uncertain"), row(1,"ok","neutral")])
        self.assertEqual((s["total"],s["detected"],s["scored"],s["classes"]), (4,3,1,{"neutral":1}))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg missing")
    def test_no_face_clip_and_escaped_report(self):
        path = self.root/"無人.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=black:s=240x120:r=20:d=2",
                        "-c:v","libx264",str(path)], check=True)
        self.windows.write_text('[{"start":0.5,"end":1.5}]')
        args = type("Args", (), dict(video=path, out=self.root, windows=self.windows, models=self.root, offline=True,
                                     fps=4, title="</script><script>oops()</script>", annotate=False))
        with patch("face_lab.get_models"), patch("face_lab.Expressions") as model:
            model.return_value.inspect.return_value = dict(faces=0,status="missing",label=None,box=None)
            lab.analyze(args)
        report = json.loads((self.root/"analysis.json").read_text(encoding="utf8"))
        self.assertEqual([s["t"] for s in report["samples"] if s["window"]], [.5,.75,1,1.25])
        self.assertEqual(report["summary"]["scored"], 0)
        self.assertNotIn(args.title,(self.root/"dashboard.html").read_text(encoding="utf8"))
        self.assertNotIn("0.0%",(self.root/"report.md").read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
