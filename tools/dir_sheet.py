"""Лист направлений из пиксельных кадров: <папка>/dir_*.png (16 штук, по углу) → assets/sprites/<имя>.png + .json.

    .venv/bin/python tools/dir_sheet.py art/generated/blender/pixel_02 mage3d

Кадры dir0…dirN-1 по возрастанию угла (0 — вправо, по часовой); idle — копия dir0 (вправо).
"""
import glob
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv=None):
    src, name = (argv or sys.argv[1:])[:2]
    pygame.init()
    files = sorted(glob.glob(os.path.join(src, "dir_*.png")), key=lambda f: float(os.path.basename(f)[4:-4]))
    frames = [pygame.image.load(f) for f in files]
    n = frames[0].get_width()
    sheet = pygame.Surface((n * len(frames), n), pygame.SRCALPHA)
    for i, f in enumerate(frames):
        sheet.blit(f, (i * n, 0))
    out = os.path.join(ROOT, "assets", "sprites", name)
    pygame.image.save(sheet, out + ".png")
    meta = {"size": n, "frames": {f"dir{i}": [i, 0] for i in range(len(frames))}}
    meta["frames"]["idle"] = [0, 0]
    with open(out + ".json", "w", encoding="utf-8") as fh:
        fh.write(json.dumps(meta, indent=1) + "\n")
    print(f"{out}.png: {len(frames)} направлений, кадр {n}×{n}")


if __name__ == "__main__":
    sys.exit(main())
