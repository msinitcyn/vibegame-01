"""Спрайты существ и предметов поля для клиента на Godot — готовыми листами, тем же кодом, что у pygame-клиента
(duel/sprites.py): перекраска героев, глаза, приглушённые деревья и камни, навес магазина в цвет героя.

    .venv/bin/python tools/unit_images.py          # пересоздать assets/units/ (после правок спрайтов)

Что в assets/units/:
    <имя>.png        — лист кадров: клетки cell×cell по строкам, кадр «как есть» в цветах героя
    <имя>_edge.png   — (у магов) тот же лист с тёмным контуром в пиксель спрайта (клетка на 2 пикселя шире)
    <имя>_white.png  — белый силуэт (вспышка от попадания)
    units.json       — {имя: {"cell": N, "cols": K, "frames": {кадр: номер}, "scale": множитель, "walk_fps": ...}}
        scale — во сколько раз спрайт крупнее «32-пиксельного» на экране (ширина/32 × scale листа), как в
        sprites.sprite: размер на экране = round(round(r·2·1.15) · scale) пикселей на клетку.
    Деревья, камни (tree_<земля>, tree2_<земля>, rock_<земля>): один кадр, "base" — строка основания (низ).
    Магазины (shop_<герой>, shop_neutral): один кадр, рисуется размером SHOP_SPRITE_SIZE.
    Медведи (bear_<герой>): листы кадров героев, у которых есть assets/sprites/bear_<герой>.json (bear_earth);
        выбор кадра — render.bear_frame (удар, бег, стоит).
    Орёл (eagle): один кадр для ястреба Ветра; размер на поле задаёт клиент (wind.EAGLE_SIZE).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

from duel import sprites  # noqa: E402
from duel.config import HERO_EDGE, HERO_SPRITE, SPRITE_GLOW  # noqa: E402
from duel.heroes import PLAYABLE_HEROES  # noqa: E402

OUT = ROOT / "assets" / "units"
GROUNDS = ("air", "ash", "grass", "ice", "lava", "light", "neutral")
MOBS = [f"mob_{t}_{k}" for t in ("weak", "medium", "strong") for k in ("melee", "ranged")]
# Медведи героев, у которых есть свой лист кадров (bear_earth): остальные — старый 32-пиксельный bear.
BEARS = [f"bear_{h}" for h in PLAYABLE_HEROES if (ROOT / "assets" / "sprites" / f"bear_{h}.json").exists()]


def sheet(frames, path, pad=0):
    """Кадры {имя: Surface} одного размера — в лист по строкам; вернёт (клетка, столбцов, {имя: номер})."""
    names = list(frames)
    n = frames[names[0]].get_width() + 2 * pad
    cols = min(len(names), 8)
    rows = (len(names) + cols - 1) // cols
    out = pygame.Surface((cols * n, rows * n), pygame.SRCALPHA)
    for i, name in enumerate(names):
        out.blit(frames[name], ((i % cols) * n + pad, (i // cols) * n + pad))
    pygame.image.save(out, str(path))
    return n, cols, {name: i for i, name in enumerate(names)}


def edged(img, color):
    """Кадр с контуром в пиксель вокруг (как sprites.outline, только в пикселях спрайта): клетка шире на 2."""
    mask = pygame.mask.from_surface(img).to_surface(setcolor=(*color, 200), unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((img.get_width() + 2, img.get_height() + 2), pygame.SRCALPHA)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        out.blit(mask, (1 + dx, 1 + dy))
    out.blit(img, (1, 1))
    return out


def white(img):
    return pygame.mask.from_surface(img).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))


def unit(name, info, edge=None):
    frames = {f: sprites._base(name, f) for f in sprites.frame_names(name)}
    cell, cols, index = sheet(frames, OUT / f"{name}.png")
    sheet({k: white(v) for k, v in frames.items()}, OUT / f"{name}_white.png")
    entry = {"cell": cell, "cols": cols, "frames": index,
             "scale": round(cell / 32 * sprites.sheet_scale(name), 4) if sprites.own_sheet(name) else 1.0,
             "walk_fps": float(sprites.sheet_value(name, "walk_fps", 10))}
    if edge:
        sheet({k: edged(v, edge) for k, v in frames.items()}, OUT / f"{name}_edge.png")
        entry["edge_cell"] = cell + 2
    info[name] = entry


def single(name, img, info, **extra):
    pygame.image.save(img, str(OUT / f"{name}.png"))
    info[name] = {"cell": img.get_width(), "h": img.get_height(), "cols": 1, "frames": {"idle": 0}, **extra}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    info = {}
    for hero in PLAYABLE_HEROES:
        name = HERO_SPRITE[hero]
        unit(name, info, SPRITE_GLOW.get(name, sprites.UNIT_EDGE))
    for name in MOBS:
        unit(name, info)
    for name in BEARS:
        unit(name, info)
    eagle = ROOT / "assets" / "sprites" / "eagle.png"
    if eagle.exists():                    # орёл-ястреб Ветра: один кадр, размер задаёт клиент
        single("eagle", pygame.image.load(str(eagle)).convert_alpha(), info)
    hole = ROOT / "assets" / "sprites" / "blackhole.png"
    if hole.exists():                     # вихрь «Чёрной дыры»: лист 4×4 по 96, кадры режет клиент
        single("blackhole", pygame.image.load(str(hole)).convert_alpha(), info)
    treant = ROOT / "assets" / "sprites" / "treant.png"
    if treant.exists():                   # трент-часовой Земли: обычный и белый силуэт от попадания
        img = pygame.image.load(str(treant)).convert_alpha()
        single("treant", img, info)
        white = pygame.mask.from_surface(img).to_surface(setcolor=(255, 255, 255, 255),
                                                          unsetcolor=(0, 0, 0, 0))
        single("treant_white", white, info)
    for ground in GROUNDS:
        for prefix in ("tree", "tree2", "rock"):
            img, base = sprites.tree_image(ground, 255, prefix)
            single(f"{prefix}_{ground}", img, info, base=base)
    for hero in [*PLAYABLE_HEROES, None]:
        accent = HERO_EDGE[hero][0] if hero else "#6a6a76"
        img = sprites.recolor(sprites._base("shop_building"), {"#983e34": accent})
        single(f"shop_{hero or 'neutral'}", img, info)
    (OUT / "units.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    total = sum(p.stat().st_size for p in OUT.glob("*.png"))
    print(f"{OUT.relative_to(ROOT)}: {len(info)} спрайтов, {total // 1024} КБ")



if __name__ == "__main__":
    main()
