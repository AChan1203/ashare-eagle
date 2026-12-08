# -*- coding: utf-8 -*-
"""鹰眼 A 股看盘选股 —— 程序入口"""
import os
import sys
import time
import ctypes
import subprocess
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import APP_DIR as _DIR, WRITABLE  # noqa: E402

APP_NAME = "鹰眼A股看盘"

# 窗口化 exe 下 stdout/stderr 为 None，重定向到日志
if sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False):
    try:
        _log = open(os.path.join(_DIR, "app.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = _log
    except Exception:
        class _Null:
            def write(self, *a): pass
            def flush(self): pass
        sys.stdout = sys.stderr = _Null()

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass


def single_instance():
    try:
        h = ctypes.windll.kernel32.CreateMutexW(None, False, "AShareEagleSingleInstance")
        return ctypes.windll.kernel32.GetLastError() != 183, h
    except Exception:
        return True, None


def find_edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p):
            return p
    return None


def window_geometry():
    """按系统缩放与工作区计算窗口物理尺寸；屏幕不够时最大化"""
    try:
        u = ctypes.windll.user32
        try:
            s = u.GetDpiForSystem() / 96.0
        except Exception:
            s = 1.0

        class RECT(ctypes.Structure):
            _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
        rc = RECT()
        u.SystemParametersInfoW(0x30, 0, ctypes.byref(rc), 0)  # SPI_GETWORKAREA
        ww, wh = (rc.r - rc.l) / s, (rc.b - rc.t) / s  # pywebview 自行乘 DPI 缩放，这里用逻辑像素
        w, h = 1500, 940
        maxed = w > ww * 0.96 or h > wh * 0.96
        w, h = int(min(w, ww * 0.94)), int(min(h, wh * 0.94))
        x, y = int(rc.l / s + (ww - w) / 2), int(rc.t / s + (wh - h) / 2)
        return w, h, (int(min(1180, ww)), int(min(720, wh))), maxed, x, y
    except Exception:
        return 1500, 940, (1180, 720), False, None, None


def main():
    ok, _h = single_instance()
    if not ok:
        ctypes.windll.user32.MessageBoxW(None, "程序已在运行中。", APP_NAME, 0x40)
        return
    import server
    port = server.serve(int(os.environ.get("ASHARE_PORT", "0")))
    server.HUB.run_background()
    url = f"http://127.0.0.1:{port}/"
    if os.environ.get("ASHARE_HEADLESS"):
        print("headless", url, flush=True)
        while True:
            time.sleep(3600)
    try:
        import webview
        w, h, mins, maxed, x, y = window_geometry()
        print("window", w, h, mins, maxed, x, y, flush=True)
        webview.create_window(APP_NAME, url, width=w, height=h, x=x, y=y, min_size=mins, maximized=maxed,
                              background_color="#0b1020", text_select=True)
        try:
            webview.start(private_mode=False, storage_path=os.path.join(_DIR, "webview"))
        except Exception as e:
            if "writable" not in str(e):
                raise
            print("webview storage not writable, private mode", flush=True)
            webview.start(private_mode=True)
        return
    except Exception as e:
        print("webview failed:", repr(e), flush=True)
    edge = find_edge()
    if edge:
        prof = os.path.join(_DIR, "edge-profile")
        p = subprocess.Popen([edge, f"--app={url}", f"--user-data-dir={prof}", "--window-size=1500,940",
                              "--no-first-run", "--disable-features=Translate"])
        p.wait()
        # Edge 可能把窗口交给已有进程；保持服务存活直到用户关闭
        time.sleep(2)
        if p.returncode == 0:
            return
    webbrowser.open(url)
    ctypes.windll.user32.MessageBoxW(None, f"已在浏览器中打开：{url}\n关闭此对话框将退出程序。", APP_NAME, 0x40)


if __name__ == "__main__":
    main()
