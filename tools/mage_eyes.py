"""Глаза магов: разница между листом модели и его копией с дорисованными глазами → assets/sprites/mage3d_eyes.json.

    .venv/bin/python tools/mage_eyes.py ПУТЬ/mage3d_с_глазами.png

Лист модели (assets/sprites/mage3d.png) не меняется: игра накладывает эти пиксели на кадр мага ДО перекраски под
героя (duel/sprites.py). Поэтому рисуй цветами модели: чёрный (контур, глаза) палитры не трогают, кожа модели
(#f2b294, тень #d39c8a) у каждого героя станет его кожей. Перерисовал глаза или
пересобрал лист из Blender — запусти снова. Учитываются только непрозрачные пиксели, которые отличаются.
"""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, "assets", "sprites", "mage3d.png")
OUT = os.path.join(ROOT, "assets", "sprites", "mage3d_eyes.json")


def diff(base, edited):
    """[[x, y, "#rrggbb"], …] — пиксели листа, которые в edited другие (и непрозрачные)."""
    if base.get_size() != edited.get_size():
        raise SystemExit(f"размеры не совпадают: {base.get_size()} и {edited.get_size()}")
    out = []
    for y in range(base.get_height()):
        for x in range(base.get_width()):
            a, b = base.get_at((x, y)), edited.get_at((x, y))
            if b.a and (a.a == 0 or tuple(a) != tuple(b)):
                out.append([x, y, "#%02x%02x%02x" % (b.r, b.g, b.b)])
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__)
        return 2
    pixels = diff(pygame.image.load(SHEET), pygame.image.load(argv[0]))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"pixels": pixels}, f)
    print(OUT, len(pixels), "пикселей")
    return 0


if __name__ == "__main__":
    sys.exit(main())
