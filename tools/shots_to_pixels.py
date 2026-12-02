"""Снимки 3D-модели → пиксель-арт под игру: одинаковый масштаб и сдвиг для всех направлений, палитра, контур.

    .venv/bin/python tools/shots_to_pixels.py art/generated/blender/shots art/generated/blender/pixel --height 30 \
        --palette art/generated/model/palette.png

Рост фигуры (--height) — по кадру «вниз» (dir_090.0); холст 48×48, ноги на строке 38 (как у base.png).
"""
import argparse
import glob
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

OUTLINE = (24, 20, 32)


def kmeans(pixels, n, rounds=12):
    """Палитра из n цветов по пикселям (простое k-средних, детерминированно)."""
    from collections import Counter
    common = [c for c, _ in Counter(pixels).most_common()]
    cent = [common[i * len(common) // n] for i in range(n)]
    for _ in range(rounds):
        groups = [[] for _ in cent]
        for c, cnt in Counter(pixels).items():
            i = min(range(len(cent)), key=lambda j: sum((c[t] - cent[j][t]) ** 2 for t in range(3)))
            groups[i] += [c] * min(cnt, 50)
        cent = [tuple(sum(c[t] for c in g) // len(g) for t in range(3)) if g else cent[i] for i, g in enumerate(groups)]
    return cent


def majority_scale(img, k):
    """Уменьшение «по большинству»: каждый пиксель — самый частый цвет своего квадрата (цвета не смешиваются)."""
    from collections import Counter
    W, H = round(img.get_width() * k), round(img.get_height() * k)
    out = pygame.Surface((W, H), pygame.SRCALPHA)
    step = 1 / k
    for y in range(H):
        for x in range(W):
            x0, y0 = int(x * step), int(y * step)
            x1, y1 = max(x0 + 1, int((x + 1) * step)), max(y0 + 1, int((y + 1) * step))
            cnt = Counter()
            for yy in range(y0, min(y1, img.get_height())):
                for xx in range(x0, min(x1, img.get_width())):
                    r, g, b, a = img.get_at((xx, yy))
                    cnt[(r >> 3 << 3, g >> 3 << 3, b >> 3 << 3) if a >= 128 else None] += 1
            c, n = cnt.most_common(1)[0]
            if c is not None:
                out.set_at((x, y), (*c, 255))
    return out


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("src")
    a.add_argument("out")
    a.add_argument("--height", type=int, default=30)
    a.add_argument("--palette", default=None)
    a.add_argument("--size", type=int, default=48)
    a.add_argument("--foot", type=int, default=38)
    a.add_argument("--majority", action="store_true", help="уменьшать по большинству цветов (плоский 2D-вид)")
    a.add_argument("--colors", type=int, default=0, help="свести все кадры к общей палитре из N цветов (площе)")
    o = a.parse_args(argv)
    pygame.init()
    os.makedirs(o.out, exist_ok=True)
    pal = None
    if o.palette:
        p = pygame.image.load(o.palette)
        pal = sorted({tuple(p.get_at((x, y))[:3]) for y in range(p.get_height()) for x in range(p.get_width())})
    ref = pygame.image.load(os.path.join(o.src, "dir_090.0.png"))         # кадр «вниз» — по нему рост и сдвиг
    bb = ref.get_bounding_rect()
    k = o.height / bb.h
    canvases = {}
    for f in sorted(glob.glob(os.path.join(o.src, "*.png"))):
        name = os.path.basename(f)
        if name.startswith("_"):
            continue
        img = pygame.image.load(f)
        small = majority_scale(img, k) if o.majority else \
            pygame.transform.smoothscale(img, (round(img.get_width() * k), round(img.get_height() * k)))
        # одинаковый сдвиг: центр и низ рамки кадра «вниз» -> (size/2, foot)
        ox = o.size // 2 - round((bb.x + bb.w / 2) * k)
        oy = o.foot - round(bb.bottom * k)
        canvas = pygame.Surface((o.size, o.size), pygame.SRCALPHA)
        for y in range(small.get_height()):
            for x in range(small.get_width()):
                r, g, b, al = small.get_at((x, y))
                X, Y = x + ox, y + oy
                if al >= 128 and 0 <= X < o.size and 0 <= Y < o.size:
                    canvas.set_at((X, Y), (r, g, b, 255))
        canvases[name] = canvas
    if o.colors and not pal:                     # общая палитра по всем кадрам — площе и без скачков цвета
        pal = kmeans([tuple(c.get_at((x, y))[:3]) for c in canvases.values()
                      for y in range(o.size) for x in range(o.size) if c.get_at((x, y))[3]], o.colors)
    for name, canvas in canvases.items():
        if pal:
            for y in range(o.size):
                for x in range(o.size):
                    r, g, b, al = canvas.get_at((x, y))
                    if al:
                        canvas.set_at((x, y), (*min(pal, key=lambda q: (q[0] - r) ** 2 * 0.3 + (q[1] - g) ** 2 * 0.59
                                                    + (q[2] - b) ** 2 * 0.11), 255))
        edge = [(x, y) for y in range(o.size) for x in range(o.size) if canvas.get_at((x, y))[3] == 0 and any(
            0 <= x + dx < o.size and 0 <= y + dy < o.size and canvas.get_at((x + dx, y + dy))[3]
            and canvas.get_at((x + dx, y + dy))[:3] != OUTLINE for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        for x, y in edge:
            canvas.set_at((x, y), (*OUTLINE, 255))
        pygame.image.save(canvas, os.path.join(o.out, name))
    print("scale", round(k, 3), "->", o.out)


if __name__ == "__main__":
    sys.exit(main())
