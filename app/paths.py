# -*- coding: utf-8 -*-
"""数据目录：优先 %LOCALAPPDATA%\\AShareEagle，不可写时依次回退到程序目录 data\\、系统临时目录"""
import os
import sys
import tempfile


def _writable(d):
    try:
        os.makedirs(os.path.join(d, "cache"), exist_ok=True)
        p = os.path.join(d, "cache", f".w{os.getpid()}")
        with open(p, "w") as f:
            f.write("1")
        os.remove(p)
        return True
    except Exception:
        return False


def _pick():
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    cands = [os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "AShareEagle"),
             os.path.join(base, "data"),
             os.path.join(tempfile.gettempdir(), "AShareEagle")]
    for d in cands:
        if _writable(d):
            return d, True
    return cands[0], False


APP_DIR, WRITABLE = _pick()
CACHE_DIR = os.path.join(APP_DIR, "cache")
