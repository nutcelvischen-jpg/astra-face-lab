"""Launcher for people who prefer selecting a file to using the command line."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv
import webbrowser

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, nargs="?")
    parser.add_argument("--no-open", action="store_true", help="Do not launch a browser.")
    args = parser.parse_args()
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        raise SystemExit("Please install FFmpeg and FFprobe on PATH, then reopen your terminal.")
    path = args.video
    if not path:
        import tkinter as tk
        from tkinter import filedialog
        ui = tk.Tk()
        ui.withdraw()
        chosen = filedialog.askopenfilename(title="選擇本機影片 · ASTRA Face Lab",
                                            filetypes=[("Video", "*.mp4 *.mov *.mkv *.webm *.avi"), ("All", "*")])
        ui.destroy()
        if not chosen:
            return
        path = Path(chosen)
    path = path.resolve(strict=True)
    if not path.is_file():
        raise SystemExit("Please select one local video file.")
    env = ROOT / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        print("Setting up the local Python environment...", flush=True)
        venv.create(env, with_pip=True)
    if subprocess.run([str(python), "-c", "import cv2, numpy"], stderr=subprocess.DEVNULL).returncode:
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(ROOT/"requirements.txt")], check=True)
    out = path.parent / ("ASTRA-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    out.mkdir()
    print(f"Local analysis of the whole video. Output: {out}", flush=True)
    subprocess.run([str(python), str(ROOT/"scripts"/"face_lab.py"), str(path), "--out", str(out)], check=True)
    if not args.no_open:
        webbrowser.open((out/"dashboard.html").as_uri())


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Setup or analysis failed: {exc}")
