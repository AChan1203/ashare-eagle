# -*- coding: utf-8 -*-
"""生成安卓自适应图标（前景/背景分层），与桌面版 build.make_icon 同款图形。用法：python tools/make_android_icons.py"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "android", "app", "src", "main", "res")
DENS = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}


def artwork(S=512):
    """透明底上的 K 线 + 趋势箭头 + 鹰眼（坐标沿用桌面版 512 画布）"""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bars = [(120, 300, 370, (22, 199, 132)), (190, 250, 340, (255, 77, 90)), (260, 270, 360, (22, 199, 132)),
            (330, 190, 300, (255, 77, 90))]
    for x, top, bot, c in bars:
        d.line([(x + 16, top - 30), (x + 16, bot + 30)], fill=c + (255,), width=6)
        d.rounded_rectangle([x, top, x + 32, bot], radius=5, fill=c + (255,))
    d.line([(80, 400), (170, 330), (250, 360), (420, 150)], fill=(255, 176, 50, 255), width=26, joint="curve")
    d.polygon([(440, 120), (370, 140), (425, 200)], fill=(255, 176, 50, 255))
    d.ellipse([300, 330, 440, 470], fill=(255, 176, 50, 255))
    d.ellipse([330, 360, 410, 440], fill=(14, 22, 44, 255))
    d.ellipse([352, 372, 376, 396], fill=(255, 255, 255, 255))
    return img


def background(S):
    bg = Image.new("RGBA", (S, S))
    px = bg.load()
    for y in range(S):
        for x in range(S):
            t = (x + y) / (2 * S)
            px[x, y] = (int(18 + 20 * t), int(28 + 22 * t), int(58 + 40 * t), 255)
    return bg


def main():
    art = artwork(512)
    # 图形内容范围约 x:80~440, y:90~470（512 画布），裁出后放进 108dp 画布中央 ~60% 的安全区
    art = art.crop((70, 80, 450, 480))
    for name, k in DENS.items():
        S = int(108 * k)
        fg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        box = int(S * 0.60)
        w, h = art.size
        sc = box / max(w, h)
        a = art.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.LANCZOS)
        fg.paste(a, ((S - a.width) // 2, (S - a.height) // 2), a)
        out = os.path.join(RES, f"mipmap-{name}")
        os.makedirs(out, exist_ok=True)
        fg.save(os.path.join(out, "ic_launcher_foreground.png"))
        background(S).save(os.path.join(out, "ic_launcher_background.png"))
    any_dir = os.path.join(RES, "mipmap-anydpi-v26")
    os.makedirs(any_dir, exist_ok=True)
    with open(os.path.join(any_dir, "ic_launcher.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
                '    <background android:drawable="@mipmap/ic_launcher_background" />\n'
                '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
                '</adaptive-icon>\n')
    # 预览图（圆形遮罩）供人工检查
    S = 432
    prev = background(S)
    fg = Image.open(os.path.join(RES, "mipmap-xxxhdpi", "ic_launcher_foreground.png"))
    prev.alpha_composite(fg)
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).ellipse([S * 0.08, S * 0.08, S * 0.92, S * 0.92], fill=255)
    out = Image.new("RGBA", (S, S), (255, 255, 255, 255))
    out.paste(prev, (0, 0), m)
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    out.save(os.path.join(ROOT, "build", "android_icon_preview.png"))
    print("icons ok")


if __name__ == "__main__":
    main()
