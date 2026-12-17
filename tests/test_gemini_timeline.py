"""Real local transcode and simulated Interactions API. Never use a live key."""
import base64
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gemini_timeline as timeline


def response(rows):
    data = json.dumps({"segments": rows})
    return {"status": "completed", "steps": [
        {"type": "thought", "text": "not a caption"},
        {"type": "model_output", "content": [{"type": "text", "text": data}]}]}


def captions(n):
    return [{"face": "畫面沒有清楚的臉部", "context": f"第{i+1}段是測試圖卡"} for i in range(n)]


class TimelineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.video = Path(temp.name) / "私人原始影片.mp4"
        self.video.touch()
        network = patch("http.client.HTTPSConnection")
        self.https = network.start()
        self.addCleanup(network.stop)
        self.conn = self.https.return_value
        self.logs = []

    def assert_contiguous(self, duration, rows):
        self.assertEqual(rows[0]["start"], 0.0)
        self.assertEqual(rows[-1]["end"], duration)
        self.assertTrue(all(a["end"] == b["start"] for a, b in zip(rows, rows[1:])))
        for row in rows:
            self.assertGreater(row["end"], row["start"])
            self.assertLessEqual(len(row["face"]), 24)
            self.assertLessEqual(len(row["context"]), 32)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_inline_video_and_audio(self):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=blue:s=320x180:r=20:d=11.25", "-f", "lavfi", "-i",
                        "sine=440:duration=11.25", "-c:v", "libx264", "-c:a", "aac",
                        "-metadata", "title=privateTitle", "-y", str(self.video)], check=True)
        result = self.conn.getresponse.return_value
        result.status = 200
        result.read.return_value = json.dumps(response(captions(2))).encode()
        duration, rows = timeline.analyze(self.video, "mock-key", self.logs.append)
        self.assert_contiguous(duration, rows)
        self.assertEqual(len(rows), 2)
        self.conn.request.assert_called_once()
        args, kw = self.conn.request.call_args
        self.assertEqual(args, ("POST", "/v1/interactions"))
        self.assertEqual(kw["headers"]["x-goog-api-key"], "mock-key")
        doc = json.loads(kw["body"])
        self.assertFalse(doc["store"])
        self.assertEqual(doc["model"], timeline.MODEL)
        self.assertEqual(doc["input"][0]["mime_type"], "video/mp4")
        self.assertEqual(doc["response_format"]["schema"]["properties"]["segments"]["minItems"], 2)
        self.assertNotIn("mock-key", str(self.logs) + str(doc))
        self.assertNotIn(self.video.name, str(doc))
        clip = self.video.with_name("preview.mp4")
        clip.write_bytes(base64.b64decode(doc["input"][0]["data"]))
        self.assertNotIn(b"privateTitle", clip.read_bytes())
        streams = timeline.probe(clip)["streams"]
        self.assertEqual([s["codec_type"] for s in streams], ["video", "audio"])
        # FFmpeg rounds the final partial second differently across versions.
        self.assertLess(abs(int(streams[0]["nb_frames"]) - duration), 1)

    def test_balanced_chunks_short_clips_and_silent_input(self):
        def prepare(path, start, seconds):
            self.assertTrue(1 <= seconds <= timeline.CHUNK_SECONDS)
            length = min(seconds, total - start)
            return dict(duration_seconds=length, frames=math.ceil(length), audio=False), b"clip"

        def post(body, key):
            doc = json.loads(body)
            self.assertIn("沒有音軌", doc["input"][1]["text"])
            schema = doc["response_format"]["schema"]["properties"]["segments"]
            self.assertEqual(schema["minItems"], schema["maxItems"])
            return response(captions(schema["minItems"]))

        for total in (.25, 5.99, 207.586395, 240, 240.01, 479.9, 800.2):
            meta = {"format": {"duration": total}, "streams": [{"codec_type": "video"}]}
            with self.subTest(total=total), patch.object(timeline, "probe", return_value=meta), \
                    patch.object(timeline, "prepare", side_effect=prepare), \
                    patch.object(timeline, "post", side_effect=post) as mocked:
                duration, rows = timeline.analyze(self.video, "mock-key", self.logs.append)
                self.assertEqual(duration, total)
                self.assert_contiguous(duration, rows)
                self.assertEqual(mocked.call_count, math.ceil(total / timeline.CHUNK_SECONDS))
        self.https.assert_not_called()

    def test_rejects_bad_responses_and_unsafe_text(self):
        spans = [(0, 4.5)]
        for bad in ({"status": "incomplete"}, {"status": "completed"}, response(captions(2)),
                    response([{"face": "心虛", "context": "說謊機率八成"}]),
                    response([{"face": "表情", "context": "發言", "score": .8}])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                timeline._decode(bad, spans, 0)
        for forbidden in ("他明顯在說謊", "他看來很緊張", "{\\an7}廣告", "click https://x.invalid"):
            pair = {"face": forbidden, "context": "受訪者解釋了整體作業流程。"}
            [row] = timeline._decode(response([pair]), spans, 0)
            self.assertNotIn(forbidden, row["face"])
            self.assertEqual(row["context"], pair["context"])
        pair = {"face": "眨眼" * 30, "context": "口頭說明" * 25}
        self.assert_contiguous(4.5, timeline._decode(response([pair]), spans, 0))

    def test_no_credentials_or_network_retry(self):
        with self.assertRaises(ValueError):
            timeline.analyze(self.video, "", self.logs.append)
        self.https.assert_not_called()
        meta = {"format": {"duration": 1}, "streams": [{"codec_type": "video"}]}
        clip = ({"duration_seconds": 1, "frames": 1, "audio": True}, b"clip")
        self.conn.getresponse.return_value.status = 429
        with patch.object(timeline, "probe", return_value=meta), \
                patch.object(timeline, "prepare", return_value=clip), self.assertRaisesRegex(ValueError, "429"):
            timeline.analyze(self.video, "mock-key", self.logs.append)
        self.conn.request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
