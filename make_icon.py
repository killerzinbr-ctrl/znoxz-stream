"""Gera o ícone do zNoXz Stream (balde de pipoca) em PNG e ICO."""
import os

from PIL import Image, ImageDraw

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_PNG = os.path.join(BASE, "static", "icon.png")
OUT_ICO = os.path.join(BASE, "static", "icon.ico")

RED = (229, 9, 20, 255)
RED_DARK = (168, 5, 12, 255)
CREAM = (255, 244, 214, 255)
WHITE = (255, 255, 255, 255)
SHADOW = (0, 0, 0, 60)


def rounded(draw, box, radius, fill):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def popcorn_kernel(draw, cx, cy, r):
    for dx, dy, s in ((-0.55, 0.1, 0.62), (0.55, 0.1, 0.62), (0, -0.55, 0.66), (0, 0.15, 0.8)):
        draw.ellipse([cx + dx * r - s * r, cy + dy * r - s * r,
                      cx + dx * r + s * r, cy + dy * r + s * r], fill=CREAM)


def make(size):
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = int(s * 0.04)
    rounded(d, [pad, pad, s - pad, s - pad], int(s * 0.22), RED)
    rounded(d, [pad, int(s * 0.62), s - pad, s - pad], int(s * 0.1), RED_DARK)

    bucket_top = int(s * 0.46)
    bucket_bot = int(s * 0.86)
    top_w = int(s * 0.52)
    bot_w = int(s * 0.36)
    cx = s / 2
    bucket = [cx - top_w / 2, bucket_top, cx + top_w / 2, bucket_bot]
    d.polygon([(bucket[0], bucket[1]), (bucket[2], bucket[1]),
               (cx + bot_w / 2, bucket_bot), (cx - bot_w / 2, bucket_bot)], fill=WHITE)
    stripes = 4
    for i in range(stripes):
        x0 = bucket[0] + (top_w / stripes) * i
        x1 = bucket[2] - (top_w / stripes) * i
        if i % 2 == 0:
            continue
        d.polygon([(x0, bucket[1]), (x0 + top_w / stripes, bucket[1]),
                   (cx - bot_w / 2 + (bot_w / stripes) * i + bot_w / stripes, bucket_bot),
                   (cx - bot_w / 2 + (bot_w / stripes) * i, bucket_bot)], fill=RED)

    kr = int(s * 0.085)
    popcorn_kernel(d, cx - int(s * 0.16), int(s * 0.38), kr)
    popcorn_kernel(d, cx + int(s * 0.16), int(s * 0.38), kr)
    popcorn_kernel(d, cx, int(s * 0.27), kr * 1.1)
    return img


def main():
    big = make(512)
    big.save(OUT_PNG)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    big.save(OUT_ICO, format="ICO", sizes=sizes)
    print("ok:", OUT_PNG, OUT_ICO)


if __name__ == "__main__":
    main()