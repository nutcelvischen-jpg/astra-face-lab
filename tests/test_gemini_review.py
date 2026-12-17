"""Offline tests; the outbound HTTPS connection is always mocked."""

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gemini_review as review


def sample():
    return {"observations": [{"second": 0, "shot": "單人近景", "cue": "嘴角上揚"}],
            "questions": [{"second": 3, "question": "當年度的銷售量是多少？"}]}


def response(data):
    return {"status": "completed", "usage": {"total_tokens": 99, "not_a_metric": "ignore"},
            "steps": [{"type": "thought", "text": "never render this"},
                      {"type": "model_output", "content": [{"type": "text", "text": json.dumps(data)}]}]}


class GeminiReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        video = self.out / "sensitive name.mp4"
        video.write_bytes(b"original video")
        self.args = [str(video), "--out", str(self.out), "--start", "60"]
        self.info = {"frames": 5, "duration_seconds": 4.4, "start_seconds": 60,
                     "source_seconds": 64.4, "audio": True}
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.dict(os.environ, {"GEMINI_API_KEY": "mock-secret"}))
        stack.enter_context(patch.object(review, "prepare", return_value=(self.info, b"clip")))
        self.https = stack.enter_context(patch.object(review.http.client, "HTTPSConnection"))
        self.conn = self.https.return_value
        self.http = self.conn.getresponse.return_value
        self.http.status = 200
        self.http.read.return_value = json.dumps(response(sample())).encode()

    def test_offline_even_with_key(self):
        review.main(self.args)
        self.https.assert_not_called()
        preview = json.loads((self.out / "gemini_preview.json").read_text(encoding="utf-8"))
        self.assertFalse(preview["clip"]["sent"])
        self.assertFalse((self.out / "gemini_review.md").exists())

    def test_requires_key(self):
        del os.environ["GEMINI_API_KEY"]
        with self.assertRaises(SystemExit):
            review.main(self.args + ["--send"])
        self.https.assert_not_called()

    def test_send_and_translate_offsets(self):
        review.main(self.args + ["--send"])
        self.conn.request.assert_called_once()
        args, kw = self.conn.request.call_args
        self.assertEqual(args, ("POST", "/v1/interactions"))
        self.assertEqual(kw["headers"]["x-goog-api-key"], "mock-secret")
        body = json.loads(kw["body"])
        self.assertFalse(body["store"])
        self.assertEqual(body["input"][0]["data"], "Y2xpcA==")
        self.assertNotIn("sensitive name", str(body))
        self.assertNotIn("mock-secret", str(body))
        saved = (self.out / "gemini_review.json").read_text(encoding="utf-8")
        result = json.loads(saved)
        self.assertEqual(result["observations"][0]["second"], 60)
        self.assertEqual(result["tokens"], {"total_tokens": 99})
        rendered = (self.out / "gemini_review.md").read_text(encoding="utf-8")
        self.assertIn("01:03", rendered)
        self.assertIn("嘴角上揚", rendered)
        for private in ("mock-secret", "never render this", "sensitive name", "Y2xpcA=="):
            self.assertNotIn(private, saved + rendered)
        with self.assertRaises(SystemExit):
            review.main(self.args + ["--send"])
        self.conn.request.assert_called_once()

    def test_redirect_not_followed(self):
        self.http.status = 302
        with self.assertRaisesRegex(ValueError, "302"):
            review.main(self.args + ["--send"])
        self.conn.request.assert_called_once()
        self.assertFalse((self.out / "gemini_review.json").exists())

    def test_bad_output(self):
        for key, bad in [("second", 5), ("second", True), ("second", -1),
                         ("cue", "害怕"), ("score", 0.5), ("shot", "字幕或圖卡")]:
            d = sample()
            d["observations"][0][key] = bad
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                review.validate(response(d), self.info)
        for bad in ("他說謊嗎？", "結果有 80%？", "<img src=x>？", "內容是真的。"):
            d = sample()
            d["questions"][0]["question"] = bad
            with self.subTest(question=bad), self.assertRaises(ValueError):
                review.validate(response(d), self.info)
        with self.assertRaises(ValueError):
            review.validate(response(sample()), dict(self.info, audio=False))
        with self.assertRaises(ValueError):
            review.validate({"status": "incomplete"}, self.info)


if __name__ == "__main__":
    unittest.main()
