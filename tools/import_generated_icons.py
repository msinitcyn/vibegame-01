"""Собрать игровые PNG-иконки из art/generated/icons.

RetroDiffusion сохраняет только сам рисунок с прозрачным фоном. Игра ждёт
32×32 плитку с тёмным фоном и цветным кольцом, поэтому скрипт:
  * выбирает base или первый вариант (<kind>.png, <kind>_v0.png, ...);
  * обрезает прозрачные поля;
  * вписывает рисунок в 28×28 без сглаживания;
  * кладёт его на фон/кольцо и сохраняет assets/icons/<kind>.png.

    .venv/bin/python tools/import_generated_icons.py --force
"""
import argparse
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame

from duel import icons
from duel.config import ICON_ART_DIR, ICON_BG
from duel.items import ITEMS


def candidates():
    groups = {}
    for path in sorted((ROOT / "art" / "generated" / "icons").glob("*.png")):
        kind = re.sub(r"_(?:v|w)\d+$", "", path.stem)
        groups.setdefault(kind, []).append(path)
    for kind, paths in groups.items():
        if kind not in ITEMS:
            continue
        base = [p for p in paths if p.stem == kind]
        yield kind, (base or paths)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="перезаписать assets/icons")
    args = ap.parse_args()
    pygame.init()
    ICON_ART_DIR.mkdir(parents=True, exist_ok=True)
    icons.USE_ASSETS = False
    made = skipped = 0
    for kind, src in candidates():
        dst = ICON_ART_DIR / f"{kind}.png"
        if dst.exists() and not args.force:
            skipped += 1
            continue
        img = pygame.image.load(str(src))
        box = img.get_bounding_rect()
        img = img.subsurface(box).copy()
        side = max(img.get_width(), img.get_height())
        scale = 28 / side
        img = pygame.transform.scale(img, (max(1, round(img.get_width() * scale)),
                                           max(1, round(img.get_height() * scale))))
        canvas = pygame.Surface((32, 32), pygame.SRCALPHA)
        pygame.draw.circle(canvas, ICON_BG, (16, 16), 15)
        pygame.draw.circle(canvas, icons.ring_color(kind), (16, 16), 15, 2)
        canvas.blit(img, img.get_rect(center=(16, 16)))
        pygame.image.save(canvas, str(dst))
        made += 1
    print(f"собрано: {made}, пропущено: {skipped}")


if __name__ == "__main__":
    main()
