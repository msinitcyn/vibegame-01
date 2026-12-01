"""Экспорт значков артефактов в редактируемые PNG 32×32.

    .venv/bin/python tools/export_icons.py            # только отсутствующие
    .venv/bin/python tools/export_icons.py --force    # перезаписать все

После экспорта правьте assets/icons/<артефакт>.png в Aseprite/Piskel/GIMP:
холст 32×32, прозрачный фон, без изменения размера. Игра подхватит файл
при следующем запуске; отсутствующий PNG рисуется старым кодом.
"""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame

from duel import icons
from duel.config import ICON_ART_DIR
from duel.items import ITEMS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="перезаписать существующие PNG")
    args = ap.parse_args()
    pygame.init()
    ICON_ART_DIR.mkdir(parents=True, exist_ok=True)
    icons.USE_ASSETS = False
    made = skipped = 0
    for kind in ITEMS:
        path = ICON_ART_DIR / f"{kind}.png"
        if path.exists() and not args.force:
            skipped += 1
            continue
        surf = pygame.Surface((32, 32), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 0))
        icons._draw_icon(surf, kind, (16, 16), 15.5)
        pygame.image.save(surf, str(path))
        made += 1
    print(f"экспортировано: {made}, пропущено: {skipped}, всего: {len(ITEMS)}")
    print(f"каталог: {ICON_ART_DIR}")


if __name__ == "__main__":
    main()
