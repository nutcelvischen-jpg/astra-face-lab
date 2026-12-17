"""Resolve installed tools, or fetch a hash-pinned Windows build on first use."""
import hashlib
import http.client
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import time
from urllib.request import urlopen
import zipfile


# https://github.com/GyanD/codexffmpeg/releases/tag/9.1
BUILD = "ffmpeg-9.1-essentials_build"
URL = f"https://github.com/GyanD/codexffmpeg/releases/download/9.1/{BUILD}.zip"
SIZE = 119_467_219
ZIP_SHA = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
HASHES = {
    "ffmpeg.exe": "ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07",
    "ffprobe.exe": "df0199f606faa88e9ad192732a7c3987acfb647663534c297772e17730611a08",
}
VARIABLES = ("FFMPEG_EXE", "FFPROBE_EXE")


def _verified(path):
    try:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == HASHES[path.name]
    except OSError:
        return False


def _works(path, name):
    def output(option):
        return subprocess.check_output(
            [str(path), "-hide_banner", option], stdin=subprocess.DEVNULL,
            stderr=subprocess.STDOUT, timeout=12, cwd=path.parent,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    try:
        if name == "ffprobe":
            return b"ffprobe version" in output("-version")
        return b" ass " in output("-filters") and b" libx264 " in output("-encoders")
    except (OSError, subprocess.SubprocessError):
        return False


def _installed(name, cache):
    # Avoid Windows' implicit executable search in the launch / input folder.
    filename = name + (".exe" if os.name == "nt" else "")
    override = os.environ.get(name.upper() + "_EXE", "")
    candidates = [Path(override)] if override else []
    candidates.extend(Path(d.strip('"')) / filename for d in os.get_exec_path() if d)
    for candidate in candidates:
        if not candidate.is_absolute() or not candidate.is_file():
            continue
        path = candidate.resolve()
        if path.parent == Path.cwd() or path.is_relative_to(cache):
            continue
        if _works(path, name):
            return path
    return None


def _download(archive, progress):
    progress("第一次使用，正在下載 FFmpeg 影音工具（約 120 MB）…")
    sha = hashlib.sha256()
    count, deadline = 0, time.monotonic() + 600
    with urlopen(URL, timeout=45) as response, archive.open("wb") as out:
        if not response.geturl().startswith("https://"):
            raise ValueError("影音工具下載連線不安全，已停止。")
        while part := response.read(1024 * 1024):
            count += len(part)
            if count > SIZE or time.monotonic() > deadline:
                raise ValueError("影音工具下載大小異常或逾時，請檢查網路再試。")
            sha.update(part)
            out.write(part)
            progress(f"首次下載 FFmpeg 影音工具　{count * 100 // SIZE}%")
    if count != SIZE or sha.hexdigest() != ZIP_SHA:
        raise ValueError("FFmpeg 下載不完整或雜湊不符，已停止，未執行下載檔。")


def _install(cache, progress):
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as work:
        tmp = Path(work)
        archive = tmp / "build.zip"
        _download(archive, progress)
        progress("正在驗證並安裝 FFmpeg 影音工具…")
        with zipfile.ZipFile(archive) as z:
            for name in HASHES:
                # Use exact member and destination names. Never unpack the whole ZIP.
                with z.open(f"{BUILD}/bin/{name}") as src, (tmp / name).open("wb") as dest:
                    shutil.copyfileobj(src, dest, length=1024 * 1024)
                if not _verified(tmp / name):
                    raise ValueError("FFmpeg 影音工具雜湊不符，未執行下載檔。")
        for name in HASHES:
            (tmp / name).replace(cache / name)


def ensure_tools(progress):
    """Set FFmpeg and FFprobe absolute paths for this process only."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    cache = (base / "AstraFaceLab" / BUILD).resolve()
    tools = [_installed(name, cache) for name in ("ffmpeg", "ffprobe")]
    if not all(tools):
        if os.name != "nt" or platform.machine().lower() not in ("amd64", "x86_64"):
            raise ValueError("請安裝含 ass 濾鏡及 libx264 的 FFmpeg 與 FFprobe，並加入 PATH。")
        tools = [cache / name for name in HASHES]
        if not all(_verified(path) for path in tools):
            try:
                _install(cache, progress)
            except (OSError, http.client.HTTPException, zipfile.BadZipFile, KeyError) as exc:
                raise ValueError("影音工具安裝失敗，請檢查 GitHub 連線及磁碟空間，或自行安裝 FFmpeg 與 FFprobe。") from exc
        if not all(_works(path, path.stem) for path in tools):
            raise ValueError("無法執行已驗證的影音工具，請檢查 Windows 存取權限。")
    pair = tuple(map(str, tools))
    os.environ.update(zip(VARIABLES, pair))
    return pair
