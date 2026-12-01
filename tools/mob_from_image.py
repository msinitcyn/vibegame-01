"""Моб из одной картинки (64×64, в профиль вправо): art/generated/mobs/<файл>.png → assets/sprites/mob_<уровень>_<тип>.

    .venv/bin/python tools/mob_from_image.py melee3 strong melee
    .venv/bin/python tools/mob_from_image.py range1 weak ranged --scale 0.5

Стойка кладётся на холст 80×80 с полями (под будущую анимацию шага и атаки — art/generated/mobs/<уровень>_<тип>_idle80.png).
Белый фон снимается, оторванные островки убираются. Размер в игре — "scale" (по умолчанию по уровню: MOB_SCALE).
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hero_from_sheet import drop_islands, drop_white  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MOB_SCALE = {"weak": 0.6, "medium": 0.75, "strong": 0.9}     # моб со своим листом (80×80) — во столько от 32-пиксельного


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("file")
    a.add_argument("tier", choices=("weak", "medium", "strong"))
    a.add_argument("kind", choices=("melee", "ranged"))
    a.add_argument("--scale", type=float, default=None)
    o = a.parse_args(argv)
    pygame.init()
    src = ROOT / "art" / "generated" / "mobs"
    img = pygame.image.load(src / f"{o.file}.png")
    if img.get_bounding_rect().w == 0:
        sys.exit(f"{o.file}.png пустая (все пиксели прозрачные) — перескачай или перегенерируй")
    if img.get_at((0, 0))[3] and min(img.get_at((0, 0))[:3]) >= 200:
        drop_white(img)
    drop_islands(img, 6)
    idle = pygame.Surface((80, 80), pygame.SRCALPHA)
    idle.blit(img, img.get_rect(center=(40, 40)))
    pygame.image.save(idle, str(src / f"{o.tier}_{o.kind}_idle80.png"))
    name = ROOT / "assets" / "sprites" / f"mob_{o.tier}_{o.kind}"
    pygame.image.save(idle, str(name.with_suffix(".png")))
    scale = o.scale if o.scale is not None else MOB_SCALE[o.tier]
    name.with_suffix(".json").write_text(json.dumps({"size": 80, "frames": {"idle": [0, 0]}, "scale": scale},
                                                    indent=1) + "\n", encoding="utf-8")
    print(f"{name.with_suffix('.png')}: scale {scale}")


if __name__ == "__main__":
    sys.exit(main())
