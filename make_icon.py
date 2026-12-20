# -*- coding: utf-8 -*-
"""生成 Cloudisle 图标：深蓝圆角底 + 鲸鱼尾巴 + 加速箭头"""
import math
import os
from PIL import Image, ImageDraw, ImageFilter

OUT = r"D:\Cloudisle\assets"
os.makedirs(OUT, exist_ok=True)
S = 512
SS = 4  # 超采样

img = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
W = S * SS
R = int(W * 0.22)

# 背景：圆角方块，深蓝渐变
bg = Image.new("RGBA", (W, W), (0, 0, 0, 0))
bd = ImageDraw.Draw(bg)
for y in range(W):
    t = y / W
    r = int(12 + 26 * t)
    g = int(20 + 44 * t)
    b = int(40 + 96 * t)
    bd.line([(0, y), (W, y)], fill=(r, g, b, 255))
mask = Image.new("L", (W, W), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], R, fill=255)
img.paste(bg, (0, 0), mask)
d = ImageDraw.Draw(img)

# 光晕
glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
gd.ellipse([W * 0.12, W * 0.10, W * 0.88, W * 0.86], fill=(56, 189, 248, 70))
glow = glow.filter(ImageFilter.GaussianBlur(W * 0.09))
img = Image.alpha_composite(img, glow)
d = ImageDraw.Draw(img)

CY = int(W * 0.50)
ACC = (125, 211, 252, 255)   # 亮青
ACC2 = (56, 189, 248, 255)

# 鲸鱼身体：一个圆润的椭圆
body = [W * 0.20, W * 0.30, W * 0.72, W * 0.66]
d.ellipse(body, fill=(233, 245, 255, 255))

# 尾鳍：右侧三角
tail = [(W * 0.70, W * 0.48), (W * 0.90, W * 0.30),
        (W * 0.86, W * 0.50), (W * 0.90, W * 0.70)]
d.polygon(tail, fill=(233, 245, 255, 255))

# 腹部弧线（深蓝描边）
d.arc([W * 0.24, W * 0.40, W * 0.68, W * 0.70], 20, 160, fill=ACC2, width=int(W * 0.025))

# 眼睛
d.ellipse([W * 0.30, W * 0.40, W * 0.365, W * 0.465], fill=(15, 30, 60, 255))

# 水柱
for i, (x, h) in enumerate([(0.36, 0.16), (0.42, 0.22), (0.48, 0.14)]):
    x0 = W * x
    y0 = W * 0.30
    d.line([(x0, y0), (x0 - W * 0.01 + W * 0.02 * i, y0 - W * h)],
           fill=ACC, width=int(W * 0.022))

# 右下角速度斜线
for i in range(3):
    y = W * (0.76 + i * 0.055)
    x1 = W * (0.34 + i * 0.03)
    x2 = W * (0.70 + i * 0.03)
    d.line([(x1, y), (x2, y - W * 0.02)], fill=(56, 189, 248, 150 + i * 30),
           width=int(W * 0.018))

img = img.resize((S, S), Image.LANCZOS)
img.save(os.path.join(OUT, "icon.png"))
img.save(os.path.join(OUT, "icon.ico"),
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                (128, 128), (256, 256)])
print("saved", os.path.join(OUT, "icon.ico"), img.size)
# Cloudisle v1.9.13
