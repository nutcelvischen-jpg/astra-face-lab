"""Select a video, send one authorized analysis job and deliver one playable MP4."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from burn_video import check_tools, render
from gemini_timeline import analyze, MODEL
from evidence import document, read_review, report_path, write_report
from video_tools import ensure_tools

INK, TEAL, MUTED, PAPER = "#11283A", "#006C61", "#536876", "#F4F7F6"
FONT = "Microsoft JhengHei UI" if os.name == "nt" else "TkDefaultFont"
KEY_URL = "https://aistudio.google.com/api-keys"


def next_output(video, reviewed=False):
    stem = video.stem[:100] + ("_查證修訂" if reviewed else "_中文分析")
    output = video.with_name(stem + ".mp4")
    number = 2
    while output.exists() or report_path(output).exists():
        output = video.with_name(f"{stem}_{number}.mp4")
        number += 1
    return output


def run_job(video, key, progress, review=None):
    if not video.is_file():
        raise ValueError("找不到原始影片，請重新選擇。")
    if review is None and (not key or not key.isascii() or not key.isprintable() or " " in key):
        raise ValueError("請輸入有效的 Gemini API 金鑰。")
    # Detect a read-only destination before any billable requests.
    try:
        with tempfile.TemporaryFile(dir=video.parent):
            pass
    except OSError:
        raise ValueError("影片所在資料夾無法寫入。請先把影片複製到可寫入的資料夾。") from None
    if review is not None:
        progress("正在核對原片指紋與修訂資料…")
        doc = read_review(review, video)
    progress("正在檢查影片處理工具…")
    ensure_tools(progress)
    check_tools()
    if review is None:
        duration, rows = analyze(video, key, progress)
        doc = document(video, duration, rows)
    output = next_output(video, review is not None)
    # Preserve the classroom work even if video encoding is interrupted.
    write_report(output, doc)
    progress("正在把中文分析印到影片上…")
    return render(video, output, doc["duration"], doc["rows"], progress, local=review is not None)


def enable_drop(root, receive):
    """Accept .exe and Explorer window drops without a Tcl extension on Windows."""
    if os.name != "nt":
        return None
    import ctypes as c
    from ctypes import wintypes as w
    control = c.WinDLL("comctl32")
    shell = c.WinDLL("shell32")
    user = c.WinDLL("user32")
    callback_type = c.WINFUNCTYPE(w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.WPARAM, w.WPARAM)
    user.GetParent.argtypes, user.GetParent.restype = [w.HWND], w.HWND
    shell.DragAcceptFiles.argtypes = [w.HWND, w.BOOL]
    shell.DragQueryFileW.argtypes = [w.HANDLE, w.UINT, w.LPWSTR, w.UINT]
    shell.DragQueryFileW.restype = w.UINT
    shell.DragFinish.argtypes = [w.HANDLE]
    control.SetWindowSubclass.argtypes = [w.HWND, callback_type, w.WPARAM, w.WPARAM]
    control.DefSubclassProc.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    control.DefSubclassProc.restype = w.LPARAM

    @callback_type
    def on_message(hwnd, msg, handle, param, subclass, ref):
        if msg != 0x0233:  # WM_DROPFILES
            return control.DefSubclassProc(hwnd, msg, handle, param)
        try:
            if shell.DragQueryFileW(handle, 0xFFFFFFFF, None, 0) == 1:
                size = shell.DragQueryFileW(handle, 0, None, 0) + 1
                buf = c.create_unicode_buffer(size)
                shell.DragQueryFileW(handle, 0, buf, size)
                root.after_idle(receive, buf.value)
            else:
                root.after_idle(receive, None)
        finally:
            shell.DragFinish(handle)
        return 0

    root.update_idletasks()
    hwnd = user.GetParent(root.winfo_id()) or root.winfo_id()
    if control.SetWindowSubclass(hwnd, on_message, 1, 0):
        shell.DragAcceptFiles(hwnd, True)
        return on_message  # Retain the ctypes callback for the lifetime of the window.
    return None


class App:
    def __init__(self, root, path=None):
        self.root = root
        self.video = self.output = self.review = None
        self.busy = False
        self.events = queue.Queue()
        self.env_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
        root.title("ASTRA 影片分析")
        root.configure(bg=PAPER)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.resizable(True, False)

        def text(parent, title, size=10, color=INK, bold=False, **kwargs):
            return tk.Label(parent, text=title, bg=parent["bg"], fg=color, justify="left", anchor="w",
                            font=(FONT, size, "bold" if bold else "normal"), **kwargs)

        def button(parent, title, func, bg="white", fg=TEAL, **kwargs):
            return tk.Button(parent, text=title, command=func, bg=bg, fg=fg, bd=0, padx=12, pady=7,
                             relief="flat", cursor="hand2", font=(FONT, 11, "bold"),
                             activebackground="#BCE9DF", activeforeground=INK, **kwargs)

        top = tk.Frame(root, bg=INK, padx=24, pady=16)
        top.pack(fill="x")
        text(top, "ASTRA   /   影片分析", 15, "white", True).pack(side="left")
        text(top, MODEL, 10, "#85EBD3").pack(side="right")
        body = tk.Frame(root, bg=PAPER, padx=24, pady=17)
        body.pack(fill="both", expand=True)
        text(body, "選一支影片，輸出含中文分析的 MP4", 15, bold=True).pack(fill="x")
        text(body, "保留原音，顯示表情動作、發言與查證狀態。另附可編輯的查證表。", color=MUTED).pack(fill="x", pady=(3, 13))
        panel = tk.Frame(body, bg="white", padx=12, pady=12, highlightthickness=1, highlightbackground="#B1C9C5")
        panel.pack(fill="x")
        self.pick = button(panel, "選擇影片", self.choose, "#DDF3ED")
        self.pick.pack(side="right", padx=(10, 0))
        self.filename = text(panel, "請選擇影片", 11, bold=True)
        self.filename.pack(fill="x")
        self.mode = text(panel, "成品存放在原片旁。查證關係由使用者核對來源後標記。", 9, MUTED)
        self.mode.pack(fill="x")

        keyrow = tk.Frame(body, bg=PAPER)
        keyrow.pack(fill="x", pady=(13, 3))
        text(keyrow, "Gemini API 金鑰", 11, bold=True).pack(side="left")
        link = text(keyrow, "前往 Google AI Studio 取得金鑰 ↗", 10, TEAL, cursor="hand2")
        link.pack(side="right")
        link.bind("<Button-1>", lambda event: webbrowser.open(KEY_URL))
        self.key = tk.Entry(body, show="●", font=(FONT, 11), relief="flat", fg=INK, bg="white",
                            highlightthickness=1, highlightbackground="#B1C9C5", highlightcolor=TEAL)
        self.key.pack(fill="x", ipady=6)
        hint = "已偵測到環境金鑰，留空即可使用。" if self.env_key else "金鑰僅供本次使用，關閉後不留存。"
        text(body, hint, 9, MUTED).pack(fill="x", pady=(4, 10))
        text(body, "限年滿 18 歲且有權上傳者。按下分析後，壓縮影音會送往 Google，可能計費。", 10).pack(fill="x")
        text(body, "免費 API 請勿傳送個資或機密。首次下載 MediaPipe 臉部模型約 3.6 MB。", 9, MUTED).pack(fill="x")
        text(body, "Windows x64 缺少 FFmpeg 時，程式會自動下載約 120 MB 的影音工具。", 9, MUTED).pack(fill="x")
        run = tk.Frame(body, bg=PAPER)
        run.pack(fill="x", pady=(14, 12))
        self.revise = button(run, "載入查證修訂檔", self.load_review, "#DDF3ED")
        self.revise.pack(side="right", padx=(8, 0), ipady=3)
        self.start = button(run, "用 Gemini 分析並輸出 MP4", self.submit, TEAL, "white")
        self.start.pack(fill="x", ipady=3)
        self.bar = ttk.Progressbar(body, mode="indeterminate", length=400)
        self.bar.pack(fill="x")
        self.status = text(body, "選好影片並輸入金鑰後即可開始。", 10, MUTED, wraplength=555)
        self.status.pack(fill="x", pady=(6, 0))
        self.actions = tk.Frame(body, bg=PAPER)
        button(self.actions, "播放 MP4", lambda: self.open_result(False), TEAL, "white").pack(side="left")
        button(self.actions, "開啟資料夾", lambda: self.open_result(True)).pack(side="left", padx=8)
        button(self.actions, "開啟查證表", lambda: self.open_result(False, True)).pack(side="left")
        self.drop_handler = None
        try:
            self.drop_handler = enable_drop(root, self.select)
        except (AttributeError, OSError, tk.TclError):
            pass  # File picker and dropping onto the launcher still work.
        if self.drop_handler:
            self.filename.configure(text="拖放一支影片到這裡")
        root.minsize(max(600, root.winfo_reqwidth()), 1)
        if path is not None:
            self.select(path)

    def choose(self):
        path = filedialog.askopenfilename(parent=self.root, title="選擇原始影片",
                                          filetypes=[("影片", "*.mp4 *.mov *.mkv *.webm *.avi *.m4v *.mts"), ("全部", "*")])
        if path:
            if Path(path).suffix.lower() == ".json":
                self.status.configure(text="請選擇原始影片，修訂檔請從「載入查證修訂檔」開啟。", fg="#A73821")
                return
            self.select(path)

    def select(self, path):
        if self.busy:
            return
        if not path or not Path(path).is_file():
            self.status.configure(text="請一次選擇一支本機影片。", fg="#A73821")
            return
        if Path(path).suffix.lower() == ".json":
            self.load_review(Path(path))
            return
        self.video = Path(path).resolve()
        self.set_mode(None)
        self.output = None
        self.actions.pack_forget()
        name = self.video.name
        self.filename.configure(text=name if len(name) <= 34 else name[:17] + "…" + name[-15:])
        self.status.configure(text="影片已選好。按下分析即可開始。", fg=TEAL)
        self.bar.configure(value=0)
        if not self.env_key:
            self.key.focus_set()

    def set_mode(self, review):
        self.review = review
        self.key.configure(state="disabled" if review else "normal")
        self.start.configure(text="在本機輸出查證版 MP4" if review else "用 Gemini 分析並輸出 MP4")
        self.revise.configure(text="取消修訂" if review else "載入查證修訂檔")
        self.mode.configure(text=("修訂檔　" + review.name[:30] + "　／　不傳送影片") if review else
                            "成品存放在原片旁。查證關係由使用者核對來源後標記。")

    def load_review(self, path=None):
        if self.busy:
            return
        if path is None and self.review:
            self.set_mode(None)
            self.status.configure(text="已取消修訂，按 Gemini 分析將傳送影片。", fg=MUTED)
            return
        if path is None:
            path = filedialog.askopenfilename(parent=self.root, title="選擇從查證表下載的修訂檔",
                                              filetypes=[("查證修訂檔", "*.json")])
        if not path:
            return
        if not self.video:
            self.choose()
        if self.video:
            self.set_mode(Path(path))
            self.status.configure(text="將使用已選原片和修訂檔在本機合成，免用金鑰。", fg=TEAL)

    def submit(self):
        if self.busy:
            return
        if not self.video:
            self.choose()
            return
        key = "" if self.review else self.key.get().strip() or self.env_key
        if not self.review and not key:
            self.status.configure(text="請貼上 Gemini API 金鑰。影片尚未傳送。", fg="#A73821")
            self.key.focus_set()
            return
        self.busy = True
        self.actions.pack_forget()
        for widget in (self.key, self.pick, self.start, self.revise):
            widget.configure(state="disabled")
        self.start.configure(text="正在處理影片，請稍候…")
        self.status.configure(text="正在準備影片…", fg=TEAL)
        self.bar.configure(mode="indeterminate", value=0)
        self.bar.start(14)
        threading.Thread(target=self.work, args=(self.video, key, self.review), daemon=True).start()
        self.root.after(100, self.update_progress)

    def work(self, video, key, review=None):
        def redact(msg):
            return str(msg).replace(key, "•••") if key else str(msg)

        def show(msg):
            self.events.put(("progress", redact(msg)))
        try:
            output = run_job(video, key, show, review)
        except (ValueError, RuntimeError) as exc:
            self.events.put(("error", redact(exc)[:260]))
        except (OSError, subprocess.SubprocessError):
            self.events.put(("error", "無法處理影片。請確認檔案可播放、資料夾可寫入，且有足夠磁碟空間。"))
        except Exception:
            self.events.put(("error", "分析未完成。請確認影片格式和網路連線，並先查閱 API 用量再重試。"))
        else:
            self.events.put(("done", output))

    def update_progress(self):
        while self.busy:
            try:
                tag, value = self.events.get_nowait()
            except queue.Empty:
                self.root.after(100, self.update_progress)
                return
            if tag == "progress":
                self.status.configure(text=value)
                continue
            self.busy = False
            self.bar.stop()
            for widget in (self.key, self.pick, self.start, self.revise):
                widget.configure(state="normal")
            self.set_mode(self.review)
            if tag == "error":
                self.status.configure(text=value, fg="#A73821")
                return
            self.output = value
            self.bar.configure(mode="determinate", value=100)
            self.status.configure(text=f"完成！已儲存至 {value}", fg=TEAL)
            self.actions.pack(fill="x", pady=(10, 0))

    def open_result(self, folder, report=False):
        destination = self.output.parent if folder else self.output
        if report:
            destination = report_path(self.output)
        try:
            if os.name == "nt":
                os.startfile(str(destination))
            else:
                webbrowser.open(destination.as_uri())
        except OSError:
            self.status.configure(text=f"請從檔案總管開啟 {destination}", fg="#A73821")

    def close(self):
        if self.busy:
            messagebox.showinfo("影片處理中", "請等到影片輸出完成再關閉，避免重複傳送與計費。", parent=self.root)
        else:
            self.root.destroy()


def main():
    if os.name == "nt":
        # Set only in the standalone GUI process. Avoid flashing a console for every FFmpeg call.
        class QuietProcess(subprocess.Popen):
            def __init__(self, *args, **kwargs):
                kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
                # FFmpeg and FFprobe have no use for the application's credentials.
                env = dict(kwargs.get("env") or os.environ)
                for variable in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
                    env.pop(variable, None)
                kwargs["env"] = env
                super().__init__(*args, **kwargs)
        subprocess.Popen = QuietProcess
    root = tk.Tk()
    app = App(root, sys.argv[1] if len(sys.argv) == 2 else None)
    if len(sys.argv) > 2:
        app.select(None)
    root.mainloop()


if __name__ == "__main__":
    main()
