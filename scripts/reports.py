"""Offline report writers. Embedded data is inert JSON, with no external code."""
import json
import html
from pathlib import Path
import re

ZH = {"angry": "怒容樣", "disgust": "厭惡樣", "fearful": "害怕樣",
      "happy": "笑容樣", "neutral": "中性樣", "sad": "悲傷樣", "surprised": "驚訝樣"}
STATUS = {"uncertain": "類別不明", "profile": "側臉角度", "small": "過小或不完整",
          "ambiguous": "多人難選", "missing": "未偵測到臉", "ok": "已分類", "outside": "選段外"}


def stamp(t):
    m, cs = divmod(round(t * 100), 6000)
    return f"{m:02}:{cs // 100:02}.{cs % 100:02}"


def safe_text(s):
    return re.sub(r"([\\*_\[\]#|])", r"\\\1", html.escape(" ".join(s.split())))


def counts(s):
    return "、".join(f"{ZH[k]} {v}" for k, v in sorted(s["classes"].items(), key=lambda x: -x[1])) or "沒有可分類畫面"


def write_reports(folder, data, stills):
    s = data["summary"]
    lines = [f'# {safe_text(data["title"])}', "",
             f'影像長度 {stamp(data["duration"])}，每秒取 {data["sample_fps"]} 張。共分析 {len(data["windows"])} 個區間。',
             f'區間內抽樣 {s["total"]} 張，{s["detected"]} 張偵測到至少一張臉，{s["scored"]} 張取得主要臉部的表情類別。',
             "", "**能否由此推算說謊機率？無法估計。** 這些數字只計算抽樣畫面。真實感受、話語的真偽及是否蓄意誤導，均無法由此判定。",
             "", "## 模型標籤分布", "",
             "| 外觀類別 | 畫面數 | 占已分類畫面 |", "| --- | ---: | ---: |"]
    for key, n in sorted(s["classes"].items(), key=lambda x: -x[1]):
        lines.append(f'| {ZH[key]} ({key}) | {n} | {100*n/s["scored"]:.1f}% |')
    if not s["scored"]:
        lines.append("| 無可分類樣本 | 0 | — |")
    lines += ["", "未分類原因按張數計算。", "",
              "、".join(f"{STATUS[k]} {v}" for k, v in s["status"].items() if k != "ok") or "全部取得類別。",
              "", "## 選段與查證練習", ""]
    for w in data["windows"]:
        u = w["summary"]
        lines += [f'### {stamp(w["start"])} – {stamp(w["end"])}　{safe_text(w["title"])}', "",
                  f'抽樣 {u["total"]} 張，分類 {u["scored"]} 張。{counts(u)}。', ""]
        if w["note"]:
            lines += ["**人工觀察**　" + safe_text(w["note"]), ""]
        if w["check"]:
            lines += ["**查證題**　" + safe_text(w["check"]), ""]
    lines += ["## 如何複核", "",
              "以原片前後兩秒核對鏡頭與說話者。最大臉可能是聆聽者。嘴形、眼鏡、遮擋、角度與光線都會影響單幀分類。相鄰樣本彼此相關，不能視為獨立實驗。",
              "", "把可核實陳述與意見拆開。逐條保留原話、日期、外部來源及不確定處。指控與不信任本身無法證明欺騙。",
              "", "本機模型為 OpenCV Zoo YuNet 與 Progressive Teacher。人工筆記來自輸入的區間檔。若另執行 Gemini，結果將存於獨立檔案。"]
    (folder/"report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    template = (Path(__file__).resolve().parents[1] / "assets" / "review.html").read_text(encoding="utf-8")
    embedded = json.dumps({**data, "stills": stills, "zh": ZH, "reasons": STATUS},
                          ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    (folder/"dashboard.html").write_text(template.replace("__ASTRA_DATA__", embedded), encoding="utf-8")
