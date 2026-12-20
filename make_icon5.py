# -*- coding: utf-8 -*-
"""Cloudisle 图标 v5：深海渐变上的纸飞机。
SVG 源文件 assets/icon_plane.svg，用无头 Edge 渲染；本脚本裁圆角、生成 icon.png 与多尺寸 icon.ico。
"""
import io
import os
import struct

from PIL import Image, ImageDraw, ImageFilter

OUT = r"D:\_fix\assets"
SRC = os.path.join(OUT, "icon_plane.png")
PNG = os.path.join(OUT, "icon.png")
ICO = os.path.join(OUT, "icon.ico")


def make_rounded_alpha(size, radius=232, scale=1024):
    ss = 4
    big = Image.new("L", (size * ss, size * ss), 0)
    r = radius * size / scale * ss
    ImageDraw.Draw(big).rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], radius=r, fill=255)
    return big.resize((size, size), Image.LANCZOS)


def write_ico(path, images):
    images = sorted(images, key=lambda kv: kv[0])
    header = struct.pack("<HHH", 0, 1, len(images))
    entries, blob = b"", b""
    offset = 6 + 16 * len(images)
    for size, im in images:
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        png = buf.getvalue()
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        blob += png
    with open(path, "wb") as f:
        f.write(header + entries + blob)


def main():
    im = Image.open(SRC).convert("RGB")
    if im.size != (1024, 1024):
        im = im.resize((1024, 1024), Image.LANCZOS)
    rgba = im.convert("RGBA")
    rgba.putalpha(make_rounded_alpha(1024, 232, 1024))
    rgba.save(PNG)

    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imgs = []
    for sz in sizes:
        out = rgba.resize((sz, sz), Image.LANCZOS)
        if sz <= 24:
            out = out.filter(ImageFilter.UnsharpMask(radius=0.35, percent=70, threshold=2))
        elif sz <= 64:
            out = out.filter(ImageFilter.UnsharpMask(radius=0.5, percent=60, threshold=2))
        imgs.append((sz, out))
    write_ico(ICO, imgs)

    # preview: real-size nearest-neighbor scaled tiles on dark bg
    sheet = Image.new("RGBA", (7 * 150 + 10, 190), (16, 18, 24, 255))
    shown = [16, 24, 32, 48, 64, 128, 256]
    x = 15
    for sz in shown:
        tile = Image.new("RGBA", (128, 128), (16, 18, 24, 255))
        icon = rgba.resize((sz, sz), Image.LANCZOS)
        prev = icon.resize((128, 128), Image.NEAREST if sz <= 64 else Image.LANCZOS)
        tile.alpha_composite(prev)
        sheet.alpha_composite(tile, (x, 31))
        x += 150
    sheet.save(os.path.join(OUT, "icon_v5_preview.png"))
    print("saved", PNG, ICO, "sizes", len(imgs))


if __name__ == "__main__":
    main()
# Cloudisle v1.9.13
