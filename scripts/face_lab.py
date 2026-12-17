"""Build a private, timestamped classroom report from a local video."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import math
import subprocess
import sys
import base64

import cv2 as cv
import numpy as np

from expressions import Expressions, get_models, REV
from reports import write_reports

DEFAULT_MODELS = Path.home() / ".cache" / "astra-face-lab"


def probe(video):
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
           "format=duration:stream=width,height,duration,sample_aspect_ratio:stream_tags=rotate:stream_side_data=rotation",
           "-of", "json", str(video)]
    info = json.loads(subprocess.check_output(cmd))
    if not info.get("streams"):
        raise ValueError("The file has no video track.")
    stream = info["streams"][0]
    duration = float(stream.get("duration") or info.get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("A video with a known, positive duration is required.")
    w, h = stream["width"], stream["height"]
    sar = stream.get("sample_aspect_ratio", "")
    if ":" in sar:
        a, b = map(int, sar.split(":"))
        if a and b:
            w *= a / b
    rotation = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d),
                    stream.get("tags", {}).get("rotate", 0))
    if int(rotation) % 180 == 90:
        w, h = h, w
    scale = min(1.0, 960 / max(w, h))
    return duration, (max(2, round(w*scale)), max(2, round(h*scale)))


def parse_windows(path, duration, fps):
    if not path:
        return [dict(start=0.0, end=duration, title="完整影片", note="", check="")]
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Windows must be a nonempty JSON list.")
    result = []
    for i, item in enumerate(raw, 1):
        if not isinstance(item, dict) or not {"start", "end"} <= item.keys():
            raise ValueError(f"Window {i} requires start and end in seconds.")
        a, b = float(item["start"]), float(item["end"])
        if not (0 <= a < b <= duration + .001 and (not result or result[-1]["end"] <= a)):
            raise ValueError(f"Window {i} must be ordered, disjoint and within {duration:.3f} s.")
        if math.ceil(a * fps) >= b * fps:
            raise ValueError(f"Window {i} has no sample at {fps} fps.")
        title, note, check = (item.get(k, "") for k in ("title", "note", "check"))
        if not all(isinstance(s, str) and len(s) <= 1000 for s in (title, note, check)):
            raise ValueError("Window notes must be short text.")
        result.append(dict(start=a, end=min(b, duration), title=title or f"片段 {i}", note=note, check=check))
    return result


def frames(video, size, fps):
    w, h = size
    # Timestamp grid with a held preceding source frame. Works on variable frame rate material.
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(video),
           "-map", "0:v:0", "-vf", f"setpts=PTS-STARTPTS,fps={fps}:round=up,scale={w}:{h}:flags=area,setsar=1",
           "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            while data := proc.stdout.read(w*h*3):
                if len(data) != w*h*3:
                    raise ValueError("Truncated frame during decode.")
                yield np.frombuffer(data, np.uint8).reshape(h, w, 3)
        finally:
            proc.stdout.close()
            if proc.poll() is None and sys.exc_info()[0] is not None:
                proc.terminate()
        if proc.wait():
            raise ValueError("FFmpeg failed while reading the video.")


def summary(samples):
    inside = [s for s in samples if s["status"] != "outside"]
    return dict(total=len(inside), detected=sum(s["faces"] > 0 for s in inside),
                scored=sum(s["status"] == "ok" for s in inside),
                status=dict(Counter(s["status"] for s in inside)),
                classes=dict(Counter(s["label"] for s in inside if s["label"])))


def snapshot(frame):
    h, w = frame.shape[:2]
    scale = min(1, 576/max(w, h))
    tiny = cv.resize(frame, (max(1, round(w*scale)), max(1, round(h*scale))), interpolation=cv.INTER_AREA)
    ok, jpg = cv.imencode(".jpg", tiny, [cv.IMWRITE_JPEG_QUALITY, 79])
    if not ok:
        raise ValueError("Could not encode preview.")
    return base64.b64encode(jpg).decode("ascii")


def analyze(args):
    video = args.video.resolve(strict=True)
    if not video.is_file():
        raise ValueError("Select a local video file.")
    folder = args.out.resolve()
    if folder == video.parent and video.name.lower() in {"annotated.mp4", "analysis.json", "samples.csv", "report.md", "dashboard.html"}:
        raise ValueError("Choose a separate output directory.")
    duration, size = probe(video)
    windows = parse_windows(args.windows, duration, args.fps)
    cv.setNumThreads(2)
    model = Expressions(get_models(args.models, args.offline), size)
    rows, stills = [], {}
    # Cap embedded thumbnails for longer clips, without dropping any numeric samples.
    stride = max(1, math.ceil(sum((w["end"]-w["start"])*args.fps for w in windows) / 420))
    p, selected = 0, 0
    for i, frame in enumerate(frames(video, size, args.fps)):
        t = i / args.fps
        if t >= duration:
            continue
        while p < len(windows) and t >= windows[p]["end"]:
            p += 1
        row = dict(t=round(t, 6), window=None, faces=None, box=None, label=None, status="outside")
        if p < len(windows) and windows[p]["start"] <= t:
            row.update(model.inspect(frame), window=p+1)
            if selected % stride == 0 or not rows or rows[-1]["window"] != p+1:
                stills[str(i)] = snapshot(frame)
            selected += 1
        rows.append(row)
    if not selected or duration - rows[-1]["t"] > max(1, 2/args.fps):
        raise ValueError("No valid samples, or the video ended earlier than the reported duration.")
    for n, win in enumerate(windows, 1):
        win["summary"] = summary([s for s in rows if s["window"] == n])
        if not win["summary"]["total"]:
            raise ValueError(f"No decoded frame in window {n}.")
    data = dict(schema=1, title=args.title or video.stem, duration=duration, start=0,
                end=duration, sample_fps=args.fps, analysis_size=size, windows=windows,
                model_revision=REV, summary=summary(rows), samples=rows)
    folder.mkdir(parents=True, exist_ok=True)
    (folder/"analysis.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    with (folder/"samples.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["seconds", "window", "faces", "status", "expression_class", "x", "y", "w", "h"])
        for row in rows:
            writer.writerow([row[k] for k in ("t", "window", "faces", "status", "label")] + (row["box"] or [None]*4))
    write_reports(folder, data, stills)
    print(json.dumps(data["summary"], ensure_ascii=True), flush=True)
    if args.annotate:
        from annotate import render
        render(video, folder)
    print(f"Report ready: {folder / 'dashboard.html'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="Use a fresh folder per video.")
    parser.add_argument("--windows", type=Path, help="Optional JSON array of reviewed intervals.")
    parser.add_argument("--title", help="Short display title, defaults to input stem.")
    parser.add_argument("--fps", type=int, choices=range(1, 13), default=4)
    parser.add_argument("--models", type=Path, default=DEFAULT_MODELS)
    parser.add_argument("--offline", action="store_true", help="Use cached models only.")
    parser.add_argument("--annotate", action="store_true", help="Also encode annotated.mp4 with sound.")
    try:
        analyze(parser.parse_args())
    except (OSError, ValueError, TypeError, RuntimeError, cv.error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Analysis failed: {exc}\n")


if __name__ == "__main__":
    main()
