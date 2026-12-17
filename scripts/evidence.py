"""A video model may propose a claim. Reviewers supply sources and their relation to it."""
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "evidence.html"
LIMIT = 16 * 1024 * 1024
HELP = {
    "question": "這是提問，請先聽完整回答。",
    "opinion": "這段表達立場或評價。",
    "none": "本段沒有可核對的發言。",
    "unclear": "請回看原音，確認說話者與原意。",
}
KINDS = {"fact", "allegation", *HELP}


def video_hash(video):
    with Path(video).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _text(value, maximum, required=False):
    if (not isinstance(value, str) or len(value) > maximum or
            re.search(r"[\x00-\x1f\x7f\ud800-\udfff\u2028\u2029\u202a-\u202e\u2066-\u2069]", value)
            or (required and not value.strip())):
        raise ValueError(f"文字欄位空白、超過 {maximum} 字或含換行及控制字元。")
    return value.strip()


def _seconds(value):
    if type(value) not in (int, float) or not 0 <= value <= 1e8 or not math.isfinite(value):
        raise ValueError("時間碼必須是有限的非負秒數。")
    return float(value)


def _source(item):
    if not isinstance(item, dict):
        raise ValueError("請檢查來源格式。")
    url = _text(item.get("url"), 2048, True)
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or re.search(r'[\s\\<>"\x60]', url) or parts.port == 0):
            raise ValueError
        when = _text(item.get("date"), 10, True)
        if date.fromisoformat(when).isoformat() != when:
            raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("來源需要 HTTPS 網址及有效的查閱日期 YYYY-MM-DD。") from None
    relation = item.get("relation")
    if relation not in ("supports", "contradicts", "context"):
        raise ValueError("請選擇每筆來源與主張的關係。")
    return dict(title=_text(item.get("title"), 100, True), url=url, date=when,
                detail=_text(item.get("detail"), 240, True), relation=relation)


def classify(kind, claim, sources):
    """No source-count voting. Context and unresolved conflicts are inconclusive."""
    if kind in ("question", "opinion", "none"):
        return "不適用", HELP[kind]
    if kind == "unclear" or not claim:
        return "待確認", HELP["unclear"]
    if not sources:
        return "尚未查證", "請在查證表加入可核對的來源。"
    relations = {s["relation"] for s in sources}
    if {"supports", "contradicts"} <= relations:
        return "證據不足", "來源相互衝突，請核對時間與範圍。"
    if "supports" in relations:
        return "有證據支持", "來源支持這項主張，詳見查證表。"
    if "contradicts" in relations:
        return "與證據矛盾", "來源記載不同，請比對原文。"
    return "證據不足", "目前的資料只提供背景。"


def prepare_rows(rows, duration):
    """Check the entire timeline and recompute derived fields from local annotations."""
    duration = _seconds(duration)
    if not isinstance(rows, list) or not rows or not duration:
        raise ValueError("查證表缺少影片片段。")
    previous = 0
    ids = {}
    checked = []
    for i, raw in enumerate(rows, 1):
        try:
            if not isinstance(raw, dict):
                raise ValueError("片段格式錯誤。")
            start, end = _seconds(raw.get("start")), _seconds(raw.get("end"))
            if abs(previous - start) > 1e-6 or end <= start:
                raise ValueError("時間軸重疊、缺漏或順序有誤。")
            previous = end
            kind = raw.get("kind", "unclear")
            if not isinstance(kind, str) or kind not in KINDS:
                raise ValueError("發言類別有誤。")
            claim = _text(raw.get("claim", ""), 48)
            note = _text(raw.get("note", ""), 26)
            items = raw.get("sources", [])
            if not isinstance(items, list) or len(items) > 12:
                raise ValueError("每段最多可附 12 筆來源。")
            sources = [_source(s) for s in items]
            verdict, default = classify(kind, claim, sources)
            labels = [ids.setdefault(s["url"], f"S{len(ids)+1}") for s in sources]
            refs = " · ".join(dict.fromkeys(labels))
            conflict = {"supports", "contradicts"} <= {s["relation"] for s in sources}
            row = dict(start=start, end=end, face=_text(raw.get("face"), 80, True),
                       context=_text(raw.get("context"), 100, True), kind=kind, claim=claim,
                       note=note, sources=sources, refs=refs, verdict=verdict,
                       check=default if conflict else note or default, qid=f"Q{i:02d}")
            for key in ("speaker", "tag"):
                if raw.get(key):
                    row[key] = _text(raw[key], 85)
            checked.append(row)
        except ValueError as exc:
            raise ValueError(f"第 {i} 段　{exc}") from None
    if abs(previous - duration) > 1e-6:
        raise ValueError("查證表末段時間與影片範圍不符。")
    return checked


def document(video, duration, rows, title=None):
    return dict(version=1, title=_text(title or Path(video).stem[:120], 120, True),
                video_sha256=video_hash(video), duration=duration, rows=prepare_rows(rows, duration))


def read_review(path, video):
    """Use only a user-selected source video. Never follow paths or import verdicts."""
    with Path(path).open("rb") as f:
        data = f.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("查證修訂檔超過 16 MB。")
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise ValueError("無法讀取修訂檔，請從查證表重新下載 JSON。") from None
    if not isinstance(doc, dict) or doc.get("version") != 1:
        raise ValueError("無法辨識查證修訂檔版本。")
    if doc.get("video_sha256") != video_hash(video):
        raise ValueError("影片指紋不符。請選擇產生這份查證表的原始影片。")
    duration = _seconds(doc.get("duration"))
    return dict(version=1, title=_text(doc.get("title"), 120, True), duration=duration,
                video_sha256=doc["video_sha256"], rows=prepare_rows(doc.get("rows"), duration))


def report_path(output):
    return Path(output).with_suffix(".查證表.html")


def write_report(output, doc):
    data = json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    # Never let a closing script tag supplied by a user or a model become markup.
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__ASTRA_DOCUMENT__") != 1:
        raise ValueError("缺少查證表範本。")
    dest = report_path(output)
    with dest.open("x", encoding="utf-8") as f:
        f.write(template.replace("__ASTRA_DOCUMENT__", data))
    return dest
