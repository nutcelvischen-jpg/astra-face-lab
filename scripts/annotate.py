"""Render a local, time-aligned preview from analysis.json. No cloud calls."""

import argparse
from bisect import bisect_right
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import cv2
import numpy as np


FPS = 24  # fixed output time base, including for variable-frame-rate sources
NAVY, MINT, TEXT, MUTED = (39, 26, 15), (191, 232, 100), (250, 248, 236), (195, 178, 153)
CLASSES = {"angry", "disgust", "fearful", "happy", "neutral", "sad", "surprised"}
REASONS = {
    "outside": "Outside selection", "missing": "No face", "ambiguous": "Ambiguous",
    "small": "Too small", "profile": "Side view", "uncertain": "Uncertain",
    "gap": "No sample",
}


def geometry(video):
    """Respect pixel aspect ratio and FFmpeg's default rotation before scaling."""
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
           "stream=width,height,sample_aspect_ratio:stream_tags=rotate:stream_side_data=rotation",
           "-of", "json", str(video)]
    streams = json.loads(subprocess.check_output(cmd))["streams"]
    if not streams:
        raise ValueError("No video stream found")
    s = streams[0]
    ratio = s["width"] / s["height"]
    sar = s.get("sample_aspect_ratio", "1:1")
    if ":" in sar:
        a, b = map(int, sar.split(":"))
        if a and b:
            ratio *= a / b
    rotation = next((d["rotation"] for d in s.get("side_data_list", []) if "rotation" in d),
                    s.get("tags", {}).get("rotate", 0))
    if int(rotation) % 180 == 90:
        ratio = 1 / ratio
    strip = 72 if ratio * 648 >= 860 else 112
    height = min(720 - strip, int(1280 / ratio))
    return max(2, int(height * ratio) // 2 * 2), max(2, height // 2 * 2), strip


def corners(frame, box, color):
    h, w = frame.shape[:2]
    x, y, bw, bh = box
    left, right = max(1, round(w * x)), min(w - 2, round(w * (x + bw)))
    top, bottom = max(1, round(h * y)), min(h - 2, round(h * (y + bh)))
    if right <= left or bottom <= top:
        return
    arm = max(3, min(24, round(min(right - left, bottom - top) * .18)))
    for i, dx in ((left, arm), (right, -arm)):
        for j, dy in ((top, arm), (bottom, -arm)):
            points = np.array([[i + dx, j], [i, j], [i, j + dy]], dtype=np.int32)
            for ink, thickness in ((NAVY, 4), (color, 2)):
                cv2.polylines(frame, [points], False, ink, thickness, cv2.LINE_AA)


def header(band, time, duration, row):
    h, w = band.shape[:2]
    band[:] = NAVY
    status = row.get("status", "gap")
    score = status == "ok" and row.get("label") in CLASSES
    name = row["label"].capitalize() if score else REASONS.get(status, "Unscored")
    count = "--" if row.get("faces") is None else str(row["faces"])
    minutes, cs = divmod(round(time * 100), 6000)
    stamp = f"{minutes:02d}:{cs // 100:02d}.{cs % 100:02d}"

    def write(s, x, y, size, ink=TEXT, thick=1, limit=None):
        font = cv2.FONT_HERSHEY_SIMPLEX
        if limit:
            width = cv2.getTextSize(s, font, size, thick)[0][0]
            size *= min(1, limit / max(1, width))
        cv2.putText(band, s, (x, y), font, size, ink, thick, cv2.LINE_AA)

    if h == 72:
        corners(band, (22 / w, 19 / h, 32 / w, 32 / h), MINT)
        cv2.circle(band, (38, 35), 4, MINT, -1, cv2.LINE_AA)
        write("ASTRA", 68, 32, .62, TEXT, 2)
        write("FACE LAB", 68, 51, .43, MINT)
        columns = [int(w * f) for f in (.207, .392, .513)]
        base, value_size, weight = 52, .72, 2
        for x in columns:
            cv2.line(band, (x - 17, 16), (x - 17, 54), (70, 54, 39))
        write("Visual pattern only", w - 184, 41, .5, MUTED)
        end = w - 200
    else:
        write("ASTRA   /   FACE LAB", 14, 26, .45, MINT)
        write("Visual pattern only", w - 168, 26, .44, MUTED)
        cv2.line(band, (14, 40), (w - 14, 40), (70, 54, 39))
        columns = [14, 124, 186]
        base, value_size, weight = 93, .55, 1
        end = w - 12
    for x, text in zip(columns, ("SOURCE TIME", "FACES", "EXPRESSION CLASS")):
        write(text, x, base - 28, .37, MUTED)
    write(stamp, columns[0], base, value_size, TEXT, weight, columns[1] - columns[0] - 24)
    write(count, columns[1], base, value_size, TEXT, weight)
    write(name, columns[2], base, value_size, MINT if score else MUTED, weight, end - columns[2])
    band[-2:, :round(w * time / duration)] = MINT


def render(video, folder, start=None, end=None):
    video = video.resolve(strict=True)
    target = folder / "annotated.mp4"
    if target.exists() and video.samefile(target):
        raise ValueError("Choose a different output folder to preserve the input video")
    data = json.loads((folder / "analysis.json").read_text(encoding="utf-8-sig"))
    rows = data["samples"]
    times = [float(row["t"]) for row in rows]
    duration, rate = float(data["duration"]), float(data["sample_fps"])
    lo, hi = float(data.get("start", 0)), float(data.get("end", duration))
    start = lo if start is None else start
    end = hi if end is None else end
    if not (0 <= lo <= start < end <= hi and rate > 0 and duration > 0
            and all(map(math.isfinite, (rate, start, end, duration))) and times == sorted(times)):
        raise ValueError("Check analysis, sample order and interval within the selected range")
    width, height, strip = geometry(video)
    out_w = max(360, width)
    left = (out_w - width) // 2
    canvas = np.full((height + strip, out_w, 3), NAVY, np.uint8)
    picture = canvas[strip:, left:left + width]
    span = f"{end - start:.8f}"
    ff = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    source = ["-ss", f"{start:.8f}", "-i", str(video)]
    decode = ff + source + ["-map", "0:v:0", "-t", span, "-vf",
                            f"fps={FPS}:start_time=0,scale={width}:{height}:flags=bilinear,setsar=1",
                            "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    encode = ff + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-video_size", f"{out_w}x{height + strip}",
                   "-framerate", str(FPS), "-i", "pipe:0"] + source + [
        "-map", "0:v:0", "-map", "1:a:0?", "-map_metadata", "-1", "-t", span,
        "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-y"]
    fd, tmp = tempfile.mkstemp(suffix=".mp4", dir=folder)
    os.close(fd)
    try:
        with subprocess.Popen(decode, stdout=subprocess.PIPE) as reader, \
                subprocess.Popen(encode + [tmp], stdin=subprocess.PIPE) as writer:
            index, previous, last_cut = 0, None, -1.0
            try:
                while chunk := reader.stdout.read(width * height * 3):
                    picture[:] = np.frombuffer(chunk, np.uint8).reshape(picture.shape)
                    t = start + index / FPS
                    thumb = cv2.resize(picture, (48, 27), interpolation=cv2.INTER_AREA)
                    # Invalidate held samples at abrupt changes rather than drawing
                    # the previous candidate on a different shot.
                    if previous is not None and cv2.absdiff(thumb, previous).mean() > 27:
                        last_cut = t - .5 / FPS
                    previous = thumb
                    pos = bisect_right(times, t + .00001) - 1
                    row = {}
                    if pos >= 0 and times[pos] >= last_cut and t - times[pos] < min(.55, 1.1 / rate):
                        row = rows[pos]
                    if row.get("box") and row.get("status") not in ("ambiguous", "outside", "missing"):
                        corners(picture, row["box"], MINT if row["status"] == "ok" else MUTED)
                    header(canvas[:strip], t, duration, row)
                    writer.stdin.write(memoryview(canvas))
                    index += 1
            finally:
                reader.stdout.close()
                writer.stdin.close()
            if reader.wait() or writer.wait() or not index:
                raise RuntimeError("FFmpeg did not complete the preview")
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="Directory containing analysis.json")
    parser.add_argument("--start", type=float, help="Absolute start in seconds")
    parser.add_argument("--end", type=float, help="Absolute end in seconds (exclusive)")
    args = parser.parse_args()
    try:
        print(render(args.video, args.out, args.start, args.end))
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Preview failed: {exc}\n")
