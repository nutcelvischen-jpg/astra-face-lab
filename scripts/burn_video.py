"""Encode one H.264 MP4 with a synchronized face mesh, sound and Chinese notes."""
import os
from pathlib import Path
import subprocess as sp
import tempfile
import shutil
import math
import contextlib

import cv2 as cv
import numpy as np

from face_motion import Tracker, model_bytes
from visuals import Dashboard, W, H, font
from gemini_review import probe


def check_tools():
    for name in ("ffmpeg", "ffprobe"):
        if not shutil.which(os.environ.get(name.upper()+"_EXE") or name):
            raise ValueError("找不到 FFmpeg 或 FFprobe。")
    font(24)
    font(24,"num")
    # Check the model, native dependencies and local cache before API billing.
    engine = Tracker(model_bytes())
    engine.close()


def render(video: Path, output: Path, duration, rows, progress, local=False):
    video = Path(video).resolve(strict=True)
    output = Path(output).resolve()
    if output.exists() or video == output:
        raise ValueError("輸出檔已存在，請選擇其他檔名。")
    output.parent.mkdir(parents=True,exist_ok=True)
    if not rows or not math.isfinite(duration) or duration <= 0:
        raise ValueError("無法取得分析時間軸。")
    meta = probe(video)
    actual = float(meta["format"]["duration"])
    if duration > actual + .05:
        raise ValueError("查證時間超出原片範圍。")
    has_audio = any(s["codec_type"]=="audio" for s in meta["streams"])
    ff = [os.environ.get("FFMPEG_EXE") or "ffmpeg","-v","error","-nostdin"]
    source = ["-protocol_whitelist","file","-t",str(duration),"-i",str(video)]
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        work=Path(work)
        signal=[]
        if has_audio:
            wav=work/"level.pcm"
            sp.run(ff+source+["-map","0:a:0","-ac","1","-ar","16000","-af","aresample=async=1:first_pts=0",
                            "-f","s16le",str(wav)],check=True)
            signal=np.fromfile(wav,dtype="<i2")
        title = "本機查證修訂" if local and rows[0].get("verdict") else "本機影片分析"
        ui=Dashboard(signal,duration,title if local else "Gemini  /  影片分析",local)
        temp=work/"render.mp4"
        fps=24
        # Fixed canvas, no cropping of portrait footage. FFmpeg handles display rotation.
        w,h=1280,720
        vf=(f"fps={fps}:start_time=0:round=up,scale={w}:{h}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x061320,setsar=1")
        decode=ff+source+["-map","0:v:0","-vf",vf,"-pix_fmt","bgr24","-f","rawvideo","pipe:1"]
        encode=ff+["-f","rawvideo","-pix_fmt","bgr24","-video_size",f"{W}x{H}",
                   "-framerate",str(fps),"-i","pipe:0"]+source+[
                   "-map","0:v:0","-map","1:a:0?","-map_metadata","-1","-map_chapters","-1",
                   "-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p",
                   "-c:a","aac","-b:a","160k","-movflags","+faststart",str(temp)]
        progress("正在追蹤臉部、繪製波形及合成繁體中文分析…")
        cv.setNumThreads(2)
        with contextlib.closing(Tracker()) as tracker, sp.Popen(decode,stdout=sp.PIPE) as reader, \
                sp.Popen(encode,stdin=sp.PIPE) as writer:
            index=pos=0
            try:
                while data:=reader.stdout.read(w*h*3):
                    t=index/fps
                    frame=np.frombuffer(data,dtype=np.uint8).reshape(h,w,3)
                    while pos+1<len(rows) and t>=rows[pos]["end"]:
                        pos+=1
                    row=dict(rows[pos])
                    if local:
                        row.setdefault("tag","臉部動作與聲音分析")
                    row.setdefault("speaker","發言與畫面摘要" if row.get("verdict") else "畫面觀察")
                    pts=tracker.measure(frame,t)
                    out=ui.draw(frame,t,row,pts)
                    writer.stdin.write(memoryview(out))
                    if index%24==0:
                        progress(f"正在輸出含中文分析的 MP4　{min(99,int(100*t/duration))}%")
                    index+=1
            finally:
                reader.stdout.close()
                writer.stdin.close()
            if reader.wait() or writer.wait() or not index:
                raise RuntimeError("影片編碼失敗，請確認影片格式與磁碟空間。")
        result=probe(temp)
        if (abs(float(result["format"]["duration"])-duration)>0.6 or
                not any(s["codec_type"]=="video" for s in result["streams"]) or
                (has_audio and not any(s["codec_type"]=="audio" for s in result["streams"]))):
            raise RuntimeError("成片長度或音軌未通過檢查。")
        # The file is complete before it becomes visible at its final name.
        if os.name=="nt":
            temp.rename(output)  # Windows refuses an existing destination.
        else:
            os.link(temp,output)
    return output
