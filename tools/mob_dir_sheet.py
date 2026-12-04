"""Лист моба по направлениям из анимаций шага Retro Diffusion → assets/sprites/<имя>.png + .json.

    python3 tools/mob_dir_sheet.py mob_weak_melee art/generated/mobs/melee1_anim/walk_{right,down,up}_0.png \
        --scale 0.6 --fps 10

Вход — три листа шага 4×2 кадров (вправо, вниз, вверх); влево — зеркало вправо. Кадры листа: dir0…dir3
(вправо, вниз, влево, вверх — как у мага: угол по часовой от «вправо») — стоит (первый кадр шага),
dirK_walk1…N — шаг; idle — dir0. В .json: "scale" (размер на поле) и "walk_fps" (скорость шага).
"""
import argparse
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def walk_frames(path, cols=4, rows=2):
    sheet = pygame.image.load(path)
    w, h = sheet.get_width() // cols, sheet.get_height() // rows
    return [sheet.subsurface((c * w, r * h, w, h)).copy() for r in range(rows) for c in range(cols)]


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("name")
    a.add_argument("right")
    a.add_argument("down")
    a.add_argument("up")
    a.add_argument("--scale", type=float, default=0.6)
    a.add_argument("--fps", type=float, default=10)
    o = a.parse_args(argv)
    pygame.init()
    right = walk_frames(o.right)
    dirs = [right, walk_frames(o.down), [pygame.transform.flip(f, True, False) for f in right], walk_frames(o.up)]
    n = right[0].get_width()
    steps = len(right)
    sheet = pygame.Surface((n * (steps + 1), n * 4), pygame.SRCALPHA)
    frames = {}
    for d, fr in enumerate(dirs):
        sheet.blit(fr[0], (0, d * n))
        frames[f"dir{d}"] = [0, d]
        for i, f in enumerate(fr):
            sheet.blit(f, ((i + 1) * n, d * n))
            frames[f"dir{d}_walk{i + 1}"] = [i + 1, d]
    frames["idle"] = [0, 0]
    out = os.path.join(ROOT, "assets", "sprites", o.name)
    pygame.image.save(sheet, out + ".png")
    meta = {"size": n, "scale": o.scale, "walk_fps": o.fps, "frames": frames}
    with open(out + ".json", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(meta, indent=1) + "\n")
    print(f"{out}.png: 4 направления × {steps} шагов, кадр {n}×{n}")


if __name__ == "__main__":
    sys.exit(main())
