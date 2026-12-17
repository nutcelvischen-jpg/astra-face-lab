"""Offline contract tests for Gemini's proposed claims, independent of verdicts."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gemini_timeline as timeline


def decode(fields, *, audio=True):
    segment = {"face": "鏡頭切到聆聽者", "context": "發言者談及一月份的出貨情形", **fields}
    data = json.dumps({"segments": [segment]})
    response = {"status": "completed", "steps": [
        {"type": "model_output", "content": [{"type": "text", "text": data}]}]}
    [result] = timeline._decode(response, [(0, 4.75)], 240, audio)
    return result


class ClaimExtractionTest(unittest.TestCase):
    def test_schema_allows_only_a_candidate_and_no_verdict(self):
        body = json.loads(timeline._request(timeline.MODEL, b"mock", [(0, 4.75)], True))
        segment = body["response_format"]["schema"]["properties"]["segments"]["items"]
        self.assertFalse(segment["additionalProperties"])
        self.assertEqual(set(segment["required"]), {"face", "context", "kind", "claim"})
        self.assertEqual(set(segment["properties"]["kind"]["enum"]),
                         {"fact", "allegation", "question", "opinion", "none", "unclear"})

    def test_preserves_narrow_claim_with_negation_and_time(self):
        for kind, claim in (("fact", "一月份沒有出貨到該地區"),
                            ("allegation", "提問者指稱一月份有十件貨物未申報")):
            with self.subTest(kind=kind):
                result = decode({"kind": kind, "claim": claim})
                self.assertEqual((result["kind"], result["claim"]), (kind, claim))
                self.assertEqual((result["start"], result["end"]), (240, 244.75))

    def test_removes_presuppositions_and_silent_video_claims(self):
        for kind in ("question", "opinion", "none", "unclear"):
            with self.subTest(kind=kind):
                result = decode({"kind": kind, "claim": "一月份有出貨"})
                self.assertEqual((result["kind"], result["claim"]), (kind, ""))
        result = decode({"kind": "fact", "claim": "一月份有出貨"}, audio=False)
        self.assertEqual((result["kind"], result["claim"]), ("none", ""))

    def test_missing_or_incomplete_claim_becomes_unclear_without_truncation(self):
        for fields in ({}, {"kind": "fact"}, {"claim": "單獨一句話"}):
            with self.subTest(fields=fields):
                result = decode(fields)
                self.assertEqual((result["kind"], result["claim"]), ("unclear", ""))
        for text in ("", "一月份有出貨嗎？", "一月份有出貨…", "說明" * 17 + "並未出貨",
                     "有證據支持一月份有出貨", "來源：example.org", "此人說謊", "{字幕}"):
            with self.subTest(text=text):
                result = decode({"kind": "fact", "claim": text})
                self.assertEqual((result["kind"], result["claim"]), ("unclear", ""))

    def test_invalid_kind_and_extra_fields_are_rejected(self):
        for fields in ({"kind": "verified", "claim": "一月份有出貨"},
                       {"kind": "fact", "claim": ["一月份有出貨"]},
                       {"kind": "fact", "claim": "一月份有出貨", "verdict": "有證據支持"},
                       {"sources": ["https://example.org"]}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                decode(fields)


if __name__ == "__main__":
    unittest.main()
