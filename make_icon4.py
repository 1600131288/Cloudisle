# -*- coding: utf-8 -*-
"""Cloudisle 图标 v4：深海渐变圆角方块 + 玻璃质感小鲸鱼。"""
import io
import os
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

OUT = r"D:\_fix\assets"
SS = 2          # 1024 设计稿按 2 倍绘制
BASE = 1024
W = BASE * SS


def s(v):
    return int(round(v * SS))


def cubic(p0, p1, p2, p3, n=48):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        out.append((s(x), s(y)))
    return out


def path(segments, close=True):
    """segments: [('M',(x,y)), ('C',p1,p2,p3), ...]"""
    pts = []
    cur = None
    for seg in segments:
        if seg[0] == 'M':
            cur = seg[1]
            pts.append((s(cur[0]), s(cur[1])))
        elif seg[0] == 'C':
            p1, p2, p3 = seg[1], seg[2], seg[3]
            pts.extend(cubic(cur, p1, p2, p3)[1:])
            cur = p3
        elif seg[0] == 'L':
            cur = seg[1]
            pts.append((s(cur[0]), s(cur[1])))
    if close:
        pts.append(pts[0])
    return pts


def draw_round_line(draw, pts, color, width, round_ends=True):
    draw.line(pts, fill=color, width=max(1, s(width)), joint="curve")
    if round_ends and pts:
        r = max(1, s(width)) / 2
        for x, y in (pts[0], pts[-1]):
            draw.ellipse([x - r, y - r, x + r, y + r], fill=color)


def build_master():
    # ---------- background ----------
    yy, xx = np.mgrid[0:W, 0:W].astype(np.float32) / (W - 1)
    # diagonal-ish dark navy -> deep ocean blue
    t = np.clip(0.86 * yy + 0.14 * xx, 0, 1)
    c0 = np.array([6, 16, 34], dtype=np.float32)
    c1 = np.array([11, 62, 111], dtype=np.float32)
    arr = c0 + (c1 - c0) * t[..., None]

    # cyan glow behind the whale
    glow = np.exp(-(((xx - 0.50) ** 2 + (yy - 0.44) ** 2) / (2 * 0.30 ** 2)))
    arr += glow[..., None] * np.array([15, 83, 148], dtype=np.float32) * 0.95

    # upper-left cool highlight
    hl = np.exp(-(((xx - 0.20) ** 2 + (yy - 0.08) ** 2) / (2 * 0.26 ** 2)))
    arr += hl[..., None] * np.array([55, 100, 140], dtype=np.float32) * 0.40

    # warm-ish subtle cyan lower-right lift
    glow2 = np.exp(-(((xx - 0.78) ** 2 + (yy - 0.82) ** 2) / (2 * 0.30 ** 2)))
    arr += glow2[..., None] * np.array([5, 53, 95], dtype=np.float32) * 0.55

    arr = np.clip(arr, 0, 255).astype(np.uint8)
    bg = Image.fromarray(arr, "RGB").convert("RGBA")

    # rounded square mask
    rmask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(rmask).rounded_rectangle(
        [0, 0, W - 1, W - 1], radius=s(232), fill=255)

    out = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    out.paste(bg, (0, 0), rmask)

    # subtle top-left glass reflection clipped to rounded square
    refl = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(refl)
    d.ellipse([s(-170), s(-210), s(530), s(300)], fill=(255, 255, 255, 22))
    refl = refl.filter(ImageFilter.GaussianBlur(s(70)))
    refl.putalpha(ImageChops.multiply(refl.split()[3], rmask))
    out = Image.alpha_composite(out, refl)

    # ---------- whale silhouette ----------
    body_segs = [
        ('M', (160, 550)),
        ('C', (156, 445), (242, 355), (365, 336)),
        ('C', (488, 316), (590, 340), (650, 420)),
        ('C', (680, 458), (686, 500), (660, 545)),
        ('C', (610, 630), (505, 682), (390, 680)),
        ('C', (280, 678), (186, 638), (160, 550)),
    ]
    tail_segs = [
        ('M', (620, 474)),
        ('C', (705, 438), (800, 382), (873, 330)),
        ('C', (898, 311), (923, 326), (910, 357)),
        ('C', (872, 428), (832, 482), (792, 515)),
        ('C', (838, 570), (886, 640), (913, 693)),
        ('C', (927, 724), (900, 741), (874, 721)),
        ('C', (790, 654), (696, 590), (610, 545)),
        ('C', (605, 520), (608, 495), (620, 474)),
    ]
    wmask = Image.new("L", (W, W), 0)
    wd = ImageDraw.Draw(wmask)
    wd.polygon(path(body_segs), fill=255)
    wd.polygon(path(tail_segs), fill=255)

    # soft shadow under whale (on background)
    sh = Image.new("L", (W, W), 0)
    sh.paste(wmask, (s(10), s(28)))
    sh = sh.filter(ImageFilter.GaussianBlur(s(26)))
    sh = ImageChops.multiply(sh, rmask.point(lambda v: int(v * 0.55)))
    shadow = Image.new("RGBA", (W, W), (1, 8, 20, 0))
    shadow.putalpha(sh.point(lambda v: int(v * 0.50)))
    out = Image.alpha_composite(out, shadow)

    # whale body gradient: white top -> ice blue belly
    tc = np.array([255, 255, 255], dtype=np.float32)
    mc = np.array([236, 249, 255], dtype=np.float32)
    bc = np.array([170, 218, 249], dtype=np.float32)
    col = np.empty((W, 3), dtype=np.float32)
    for r in range(W):
        p = float(np.clip((r / SS - 330) / 370.0, 0, 1))
        if p < 0.5:
            c = tc + (mc - tc) * (p / 0.5)
        else:
            c = mc + (bc - mc) * ((p - 0.5) / 0.5)
        col[r] = c
    wgrad = np.repeat(col[:, None, :], W, axis=1)
    # subtle top-left highlight
    hlw = np.exp(-(((xx - 0.34) ** 2 + (yy - 0.38) ** 2) / (2 * 0.22 ** 2)))
    wgrad = np.clip(wgrad + hlw[..., None] * np.array([20, 30, 38], dtype=np.float32) * 0.35, 0, 255).astype(np.uint8)
    whale = Image.fromarray(wgrad, "RGB").convert("RGBA")
    whale.putalpha(wmask)
    out = Image.alpha_composite(out, whale)

    # draw details on overlay
    det = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    dd = ImageDraw.Draw(det)

    # belly curve
    belly = path([
        ('M', (218, 590)),
        ('C', (292, 655), (396, 680), (502, 666)),
        ('C', (560, 658), (606, 630), (630, 592)),
    ], close=False)
    draw_round_line(dd, belly, (82, 202, 255, 235), 22)
    # thin highlight above belly line
    belly2 = path([
        ('M', (235, 586)),
        ('C', (304, 640), (400, 663), (496, 651)),
    ], close=False)
    draw_round_line(dd, belly2, (220, 248, 255, 170), 7)
    # clip belly details to whale mask
    det.putalpha(ImageChops.multiply(det.split()[3], wmask))
    out = Image.alpha_composite(out, det)

    # soft pink cheek (inside whale, clipped)
    cheek = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cheek)
    cd.ellipse([s(232), s(502), s(308), s(536)], fill=(255, 156, 188, 95))
    cheek = cheek.filter(ImageFilter.GaussianBlur(s(14)))
    cheek.putalpha(ImageChops.multiply(cheek.split()[3], wmask))
    out = Image.alpha_composite(out, cheek)

    # eye + mouth
    ed = ImageDraw.Draw(out)
    eye = [s(292), s(441), s(346), s(495)]
    ed.ellipse(eye, fill=(8, 23, 48, 255))
    ed.ellipse([s(298), s(449), s(315), s(466)], fill=(255, 255, 255, 245))
    ed.ellipse([s(323), s(472), s(335), s(484)], fill=(120, 200, 245, 180))

    # mouth (small smile)
    mouth = path([
        ('M', (174, 552)),
        ('C', (192, 574), (222, 574), (246, 556)),
    ], close=False)
    draw_round_line(ed, mouth, (24, 50, 86, 210), 9)

    # water spout (three curved streams + drops)
    spout = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    sd = ImageDraw.Draw(spout)
    streams = [
        [('M', (424, 330)), ('C', (404, 300), (376, 279), (346, 263))],
        [('M', (434, 326)), ('C', (430, 284), (436, 240), (446, 208))],
        [('M', (444, 330)), ('C', (470, 300), (500, 281), (532, 268))],
    ]
    for segs in streams:
        pts = path(segs, close=False)
        draw_round_line(sd, pts, (230, 250, 255, 235), 18)
    # droplets
    for cx, cy, rx, ry in ((332, 250, 16, 20), (447, 184, 18, 24), (548, 254, 16, 20)):
        sd.ellipse([s(cx - rx), s(cy - ry), s(cx + rx), s(cy + ry)], fill=(238, 251, 255, 240))
    # subtle glow around spout
    glow_sp = spout.filter(ImageFilter.GaussianBlur(s(8)))
    out = Image.alpha_composite(out, Image.blend(Image.new("RGBA", (W, W), (0, 0, 0, 0)), glow_sp, 0.25))
    out = Image.alpha_composite(out, spout)

    # little bubbles near lower-left
    bd = ImageDraw.Draw(out)
    for cx, cy, r, a in ((190, 462, 7, 120), (152, 500, 4, 90), (820, 470, 5, 100)):
        bd.ellipse([s(cx - r), s(cy - r), s(cx + r), s(cy + r)], fill=(190, 236, 255, a))

    # speed / wave lines at bottom (subtle)
    wav = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    wd2 = ImageDraw.Draw(wav)
    for segs, alpha, width in [
        ([('M', (260, 790)), ('C', (350, 742), (455, 838), (560, 790))], 150, 15),
        ([('M', (360, 850)), ('C', (455, 806), (555, 890), (660, 842))], 115, 13),
    ]:
        draw_round_line(wd2, path(segs, close=False), (112, 216, 255, alpha), width)
    out = Image.alpha_composite(out, wav)

    # inner rim highlight
    rim = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim)
    rd.rounded_rectangle([s(10), s(10), W - s(10), W - s(10)], radius=s(222),
                         outline=(180, 230, 255, 48), width=s(3))
    out = Image.alpha_composite(out, rim)

    # clip final to rounded square and crop to master 1024
    out.putalpha(rmask)
    return out.resize((BASE, BASE), Image.LANCZOS)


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
    os.makedirs(OUT, exist_ok=True)
    master = build_master()
    master.save(os.path.join(OUT, "icon.png"))

    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imgs = []
    for sz in sizes:
        im = master.resize((sz, sz), Image.LANCZOS)
        if sz <= 24:
            im = im.filter(ImageFilter.UnsharpMask(radius=0.5, percent=90, threshold=2))
        elif sz <= 64:
            im = im.filter(ImageFilter.UnsharpMask(radius=0.6, percent=90, threshold=2))
        imgs.append((sz, im))
    write_ico(os.path.join(OUT, "icon.ico"), imgs)

    # preview sheet on dark bg
    sheet = Image.new("RGBA", (7 * 150 + 20, 190), (16, 18, 24, 255))
    x = 12
    for sz, im in imgs:
        if sz in (16, 24, 32, 48, 64, 128, 256):
            tile = Image.new("RGBA", (sz, sz), (16, 18, 24, 255))
            tile.alpha_composite(im)
            prev = tile.resize((128, 128), Image.NEAREST if sz <= 64 else Image.LANCZOS)
            sheet.alpha_composite(prev, (x, (190 - 128) // 2))
            x += 150
    sheet.save(os.path.join(OUT, "icon_v4_preview.png"))
    print("saved icon v4", master.size, "ico", os.path.getsize(os.path.join(OUT, "icon.ico")))


if __name__ == "__main__":
    main()
# Cloudisle v1.9.13
