"""Герой в меню выбора из листа «лицо + модель» (128×64, лицо слева, модель справа):
art/generated/<герой>/<лист>.png → портрет, стойка 80×80 (под анимацию), лист кадров в assets.

    .venv/bin/python tools/hero_from_sheet.py tide                 # лист sheet_a.png
    .venv/bin/python tools/hero_from_sheet.py tide --sheet sheet_b --keep 2 --scale 0.9

Белый фон (если не убран на сайте) снимается заливкой от краёв; оторванные островки меньше --keep пикселей
убираются. Потом ходьба/удар — tools/hero_sheet.py с той же стойкой idle80.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def drop_white(img):
    """Белый фон, связанный с краями, — в прозрачность; светлая кайма у края — тоже."""
    w, h = img.get_size()
    seen, stack = set(), [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    while stack:
        x, y = stack.pop()
        if (x, y) in seen or not (0 <= x < w and 0 <= y < h):
            continue
        seen.add((x, y))
        c = img.get_at((x, y))
        if c[3] == 0 or min(c[:3]) >= 200:
            img.set_at((x, y), (0, 0, 0, 0))
            stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


def drop_islands(img, keep):
    m = pygame.mask.from_surface(img)
    for c in m.connected_components():
        if c.count() < keep:
            for y in range(img.get_height()):
                for x in range(img.get_width()):
                    if c.get_at((x, y)):
                        img.set_at((x, y), (0, 0, 0, 0))


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("hero")
    a.add_argument("--sheet", default="sheet_a")
    a.add_argument("--keep", type=int, default=6, help="островки меньше — убрать (искры ауры — ставь 2)")
    a.add_argument("--scale", type=float, default=1.0)
    o = a.parse_args(argv)
    pygame.init()
    src = ROOT / "art" / "generated" / o.hero
    im = pygame.image.load(src / f"{o.sheet}.png")
    if im.get_at((0, 0))[3] and min(im.get_at((0, 0))[:3]) >= 200:
        drop_white(im)
    face = im.subsurface((0, 0, 64, 64)).copy()
    body = im.subsurface((64, 0, 64, 64)).copy()
    drop_islands(body, o.keep)
    pygame.image.save(face, str(src / "portrait.png"))
    idle = pygame.Surface((80, 80), pygame.SRCALPHA)
    idle.blit(body, (8, 8))
    pygame.image.save(idle, str(src / "idle80.png"))
    shutil.copy(src / "portrait.png", ROOT / "assets" / "portraits" / f"{o.hero}.png")
    subprocess.run([sys.executable, str(ROOT / "tools" / "hero_sheet.py"), o.hero, "--idle", "idle80",
                    "--walk", "none", "--attack", "none", "--scale", str(o.scale)], check=True)


if __name__ == "__main__":
    sys.exit(main())
