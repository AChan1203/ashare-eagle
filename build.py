# -*- coding: utf-8 -*-
"""生成应用图标 + PyInstaller 打包。用法：python build.py"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(ROOT, "app")
NAME = "鹰眼A股看盘"


def make_icon(path):
    S = 512
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # 渐变圆角底
    bg = Image.new("RGBA", (S, S))
    px = bg.load()
    for y in range(S):
        for x in range(S):
            t = (x + y) / (2 * S)
            px[x, y] = (int(18 + 20 * t), int(28 + 22 * t), int(58 + 40 * t), 255)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([16, 16, S - 16, S - 16], radius=110, fill=255)
    img.paste(bg, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # K线柱
    bars = [(120, 300, 370, (22, 199, 132)), (190, 250, 340, (255, 77, 90)), (260, 270, 360, (22, 199, 132)),
            (330, 190, 300, (255, 77, 90))]
    for x, top, bot, c in bars:
        d.line([(x + 16, top - 30), (x + 16, bot + 30)], fill=c + (255,), width=6)
        d.rounded_rectangle([x, top, x + 32, bot], radius=5, fill=c + (255,))
    # 趋势线 + 箭头
    pts = [(80, 400), (170, 330), (250, 360), (420, 150)]
    d.line(pts, fill=(255, 176, 50, 255), width=26, joint="curve")
    d.polygon([(440, 120), (370, 140), (425, 200)], fill=(255, 176, 50, 255))
    # 鹰眼
    d.ellipse([300, 330, 440, 470], fill=(255, 176, 50, 255))
    d.ellipse([330, 360, 410, 440], fill=(14, 22, 44, 255))
    d.ellipse([352, 372, 376, 396], fill=(255, 255, 255, 255))
    img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    img.save(os.path.join(APP, "web", "icon.png"))


def main():
    os.chdir(ROOT)
    ico = os.path.join(ROOT, "icon.ico")
    make_icon(ico)
    for d in ("build", "dist"):
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
           "--name", NAME, "--icon", ico,
           "--add-data", f"{os.path.join(APP, 'web')};web",
           "--paths", APP,
           "--hidden-import", "webview", "--hidden-import", "clr",
           "--collect-submodules", "webview",
           "--exclude-module", "tkinter", "--exclude-module", "matplotlib", "--exclude-module", "IPython",
           "--exclude-module", "PyQt5", "--exclude-module", "PySide6", "--exclude-module", "scipy",
           os.path.join(APP, "main.py")]
    print(" ".join(cmd))
    subprocess.check_call(cmd)
    out = os.path.join(ROOT, "dist", NAME)
    print("OK ->", out)


if __name__ == "__main__":
    main()
