# -*- coding: utf-8 -*-
"""安卓入口：由 Java (Chaquopy) 调用 start(data_dir, web_dir)，返回本地端口"""
import os
import sys
import threading

_PORT = None
_LOCK = threading.Lock()


def start(data_dir, web_dir):
    global _PORT
    with _LOCK:
        if _PORT:
            return _PORT
        os.environ["ASHARE_DATA"] = data_dir
        os.environ["ASHARE_WEB"] = web_dir
        os.environ["ASHARE_PLATFORM"] = "android"
        try:
            log = open(os.path.join(data_dir, "app.log"), "a", encoding="utf-8", buffering=1)
            sys.stdout = sys.stderr = log
        except Exception:
            pass
        import server
        _PORT = server.serve(0)
        server.HUB.run_background()
        return _PORT
