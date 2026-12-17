"""Synthetic classroom claims and edited files, with no live API or downloads."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import evidence as ev


def source(relation, name="january"):
    return dict(url=f"https://example.org/{name}", title="教學用模擬月報",
                date="2026-01-31", detail="第一頁，當月出貨十件。", relation=relation)


def segment(*relations, **changes):
    row = dict(start=0, end=6, kind="fact", claim="一月出貨十件", context="發言者提到出貨量",
               face="低頭看資料", sources=[source(r, str(i)) for i, r in enumerate(relations)])
    return dict(row, **changes)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.video = Path(temp.name) / "原片.mp4"
        self.video.write_bytes(b"fixture")
        self.review = self.video.with_suffix(".json")

    def assess(self, *args, **kwargs):
        return ev.prepare_rows([segment(*args, **kwargs)], 6)[0]

    def test_only_source_relations_can_change_verdict(self):
        for expected, items in [
            ("有證據支持", ("supports", "context")), ("與證據矛盾", ("contradicts",)),
            ("證據不足", ("context",)), ("尚未查證", ()),
            ("證據不足", ("supports", "supports", "contradicts")),
        ]:
            with self.subTest(expected=expected, items=items):
                row = self.assess(*items, face="眨眼", verdict="有證據支持", refs="S99", check="偽造")
                self.assertEqual(row["verdict"], expected)
                self.assertNotEqual(row["check"], "偽造")
                self.assertNotIn("S99", row["refs"])
        mixed = self.assess("supports", "contradicts", note="請查原文")
        self.assertIn("衝突", mixed["check"])
        claim = self.assess("contradicts", claim="一月出貨十二件", kind="allegation")
        self.assertEqual(claim["verdict"], "與證據矛盾")

    def test_questions_unclear_and_missing_claims(self):
        for kind in ("question", "opinion", "none"):
            self.assertEqual(self.assess("contradicts", kind=kind)["verdict"], "不適用")
        self.assertEqual(self.assess("supports", kind="unclear")["verdict"], "待確認")
        self.assertEqual(self.assess("supports", claim=" ")["verdict"], "待確認")

    def test_ids_are_reused_and_input_is_unchanged(self):
        rows = [segment("supports"), segment("context", "contradicts", start=6, end=7.3)]
        checked = ev.prepare_rows(rows, 7.3)
        self.assertNotIn("refs", rows[0])
        self.assertEqual([r["refs"] for r in checked], ["S1", "S1 · S2"])
        self.assertEqual(checked[1]["qid"], "Q02")
        self.assertEqual(checked, ev.prepare_rows(checked, 7.3))

    def test_missing_overlapping_or_malformed_time(self):
        for patch in ({"start":1}, {"end":5}, {"end":0}, {"start":False},
                      {"end":float("inf")}, {"end":float("nan")}, {"end":"6"}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.assess(**patch)
        with self.assertRaises(ValueError):
            ev.prepare_rows([segment(), segment(start=5, end=8)], 8)

    def test_reject_incomplete_or_malformed_sources(self):
        for patch in ({"url":"file:///tmp/secret"}, {"url":"https://user:pass@example.org"},
                      {"url":"https://example.org\\bad"}, {"url":"javascript:alert(0)"},
                      {"date":"2026-02-29"}, {"detail":""}, {"title":" "}, {"relation":"guess"}):
            item = dict(source("context"), **patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.assess(sources=[item])

    def test_safe_export_and_local_reimport(self):
        attack = "</script><script>alert(1)</script>"
        doc = ev.document(self.video, 6, [segment("supports", context=attack)])
        page = ev.write_report(self.video, doc)
        html = page.read_text(encoding="utf8")
        self.assertNotIn(attack, html)
        self.assertNotIn("__ASTRA_DOCUMENT__", html)
        self.assertNotIn(str(self.video.parent), html)
        payload = html.split('id="data">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(payload), doc)
        with self.assertRaises(FileExistsError):
            ev.write_report(self.video, doc)
        doc["rows"][0].update(claim="一月出貨十二件", sources=[source("contradicts")])
        self.review.write_text(json.dumps(doc), encoding="utf-8-sig")
        edited = ev.read_review(self.review, self.video)
        self.assertEqual(edited["rows"][0]["verdict"], "與證據矛盾")
        self.video.write_bytes(b"other clip")
        with self.assertRaisesRegex(ValueError, "指紋"):
            ev.read_review(self.review, self.video)

    def test_bad_import(self):
        for data in (b"not json", b"[]", b'{"version":2}'):
            self.review.write_bytes(data)
            with self.assertRaises(ValueError):
                ev.read_review(self.review, self.video)


if __name__ == "__main__":
    unittest.main()
