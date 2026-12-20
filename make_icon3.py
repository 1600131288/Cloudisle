# -*- coding: utf-8 -*-
"""图标 v3：所有尺寸都画同一只鲸鱼，按尺寸增减小细节。

之前小尺寸画成「V 形鲸尾」，和桌面/托盘的大鲸鱼不是同一个形象，
任务栏看着既糊又不统一。这次改成同一构图，16→256 各画各的，不互相缩放。
"""
import io
import os
import struct

from PIL import Image, ImageChops, ImageDraw, ImageFilter

OUT = r"D:\Cloudisle\assets"
SS = 8  # 超采样倍数

DEEP_TOP = (10, 22, 48)
DEEP_BOT = (26, 84, 158)
WHITE = (238, 247, 255, 255)
BEL = (110, 198, 245, 255)   # 腹部亮边
EYE = (16, 26, 48, 255)
LINE = (130, 214, 255, 255)   # 速度线


def gradient_bg(W, radius_ratio=0.22):
    bg = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(bg)
    for y in range(W):
        t = y / max(1, W - 1)
        c = tuple(int(DEEP_TOP[i] + (DEEP_BOT[i] - DEEP_TOP[i]) * (t ** 0.82))
                  for i in range(3))
        d.line([(0, y), (W, y)], fill=c + (255,))
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, W - 1, W - 1], int(W * radius_ratio), fill=255)
    out = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    out.paste(bg, (0, 0), mask)
    return out, mask


def draw_whale(size):
    """同一只鲸鱼，尺寸越小细节越少。size 是最终像素边长。"""
    W = size * SS
    img, mask = gradient_bg(W, 0.22)

    # 顶部高光，裁到圆角内
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        [-W * 0.12, -W * 0.36, W * 1.12, W * 0.52], fill=(96, 194, 255, 92))
    glow = glow.filter(ImageFilter.GaussianBlur(W * 0.09))
    glow.putalpha(ImageChops.multiply(glow.split()[3], mask))
    img = Image.alpha_composite(img, glow)

    d = ImageDraw.Draw(img)

    # ---- 尾巴（先画，压在身体下面）
    tail = [(W * 0.615, W * 0.515),
            (W * 0.905, W * 0.285),
            (W * 0.862, W * 0.515),
            (W * 0.905, W * 0.742)]
    d.polygon(tail, fill=WHITE)

    # ---- 身体：横向扁椭圆
    d.ellipse([W * 0.145, W * 0.350, W * 0.648, W * 0.682], fill=WHITE)

    # ---- 腹部亮边（≥32 才画，小了看不见只会脏）
    if size >= 32:
        d.arc([W * 0.180, W * 0.430, W * 0.610, W * 0.706],
              start=20, end=160, fill=BEL, width=max(2, int(W * 0.032)))

    # ---- 眼睛（≥20 画）
    if size >= 20:
        ex, ey = W * 0.305, W * 0.462
        r = W * (0.050 if size >= 32 else 0.060)
        d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=EYE)

    # ---- 喷水线（≥32 画，三根扇形）
    if size >= 32:
        lw = max(2, int(W * 0.034))
        for dx, dy in ((-0.070, -0.080), (0.0, -0.108), (0.068, -0.078)):
            x0, y0 = W * 0.395, W * 0.352
            d.line([(x0, y0), (x0 + W * dx, y0 + W * dy)],
                   fill=WHITE, width=lw)

    # ---- 速度线（≥40 画两道）
    if size >= 40:
        for x1, x2, y in ((0.245, 0.470, 0.775), (0.350, 0.535, 0.868)):
            d.line([(W * x1, W * y), (W * x2, W * y)],
                   fill=LINE, width=max(2, int(W * 0.042)))

    return img.resize((size, size), Image.LANCZOS)


def write_ico(path, images):
    """手写 ICO，允许每个尺寸来自不同绘制"""
    images = sorted(images, key=lambda kv: kv[0])
    header = struct.pack("<HHH", 0, 1, len(images))
    entries, blob = b"", b""
    offset = 6 + 16 * len(images)
    for size, im in images:
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        png = buf.getvalue()
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32,
                               len(png), offset)
        offset += len(png)
        blob += png
    with open(path, "wb") as f:
        f.write(header + entries + blob)


def main():
    # 16/20/24 是任务栏、通知区域的常用尺寸，必须自己有
    # 统一用完整鲸鱼图缩到各尺寸，小尺寸补一层锐化 —— 实测比按比例重画更清晰，
    # 而且和桌面、托盘里的大图标是同一个形象。
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    src = os.path.join(OUT, "icon.png")
    if not os.path.exists(src):
        imgs = [(s, draw_whale(s)) for s in sizes]
    else:
        base = Image.open(src).convert("RGBA")
        imgs = []
        for s in sizes:
            im = base.resize((s, s), Image.LANCZOS)
            if s <= 20:
                im = im.filter(ImageFilter.UnsharpMask(radius=0.5, percent=105, threshold=2))
            elif s <= 64:
                im = im.filter(ImageFilter.UnsharpMask(radius=0.7, percent=140, threshold=2))
            imgs.append((s, im))

    ico = os.path.join(OUT, "icon.ico")
    write_ico(ico, imgs)

    # 预览：小尺寸用 NEAREST 放大看真实像素，大尺寸缩到 128
    sheet = Image.new("RGBA", (len(imgs) * 140, 160), (18, 20, 26, 255))
    for i, (s, im) in enumerate(imgs):
        if s <= 48:
            prev = im.resize((s * 6, s * 6), Image.NEAREST)
        else:
            prev = im.resize((120, 120), Image.LANCZOS)
        sheet.alpha_composite(prev, (i * 140 + (128 - prev.width) // 2,
                                     14 + (128 - prev.height) // 2))
    sheet.save(os.path.join(OUT, "icon_sheet3.png"))
    print("ico:", ico, os.path.getsize(ico), "bytes,", len(imgs), "sizes")


if __name__ == "__main__":
    main()
# Cloudisle v1.9.13
