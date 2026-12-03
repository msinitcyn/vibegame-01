"""Карты перекраски общей модели мага (assets/sprites/mage3d.png) под героев → assets/sprites/mage3d_palettes.json.

    .venv/bin/python tools/mage_palettes.py

Каждый цвет модели относится к детали по оттенку: мантия и шляпа (сине-серые) — в цвет героя со своей светлотой,
бирюзовая отделка и навершие посоха ("staff_head" в mage3d.json) — в акцент героя; борода, посох, кожа и контур не меняются. Цвета героев — HERO_LOOK ниже.
"""
import colorsys
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# герой: (оттенок мантии 0..1, насыщенность мантии, множитель светлоты, оттенок отделки, насыщенность отделки)
HERO_LOOK = {
    # Огонь
    "fire":        (0.00, 0.62, 0.95, 0.07, 0.95),
    "phoenix":     (0.97, 0.70, 1.00, 0.12, 0.95),
    "bomber":      (0.06, 0.25, 0.65, 0.01, 0.90),
    "sun":         (0.09, 0.75, 1.15, 0.14, 0.90),
    # Свет
    "light":       (0.12, 0.30, 1.45, 0.13, 0.85),
    "priest":      (0.58, 0.10, 1.50, 0.55, 0.60),
    "warden":      (0.33, 0.18, 1.20, 0.14, 0.80),
    "paladin":     (0.11, 0.12, 1.55, 0.12, 0.95),
    # Воздух
    "wind":        (0.55, 0.38, 1.30, 0.55, 0.10),
    "storm":       (0.62, 0.45, 0.80, 0.50, 0.90),
    "tornado":     (0.55, 0.08, 1.10, 0.50, 0.30),
    "mist":        (0.47, 0.25, 1.25, 0.47, 0.30),
    # Вода
    "frost":       (0.61, 0.55, 0.95, 0.52, 0.55),
    "water":       (0.53, 0.55, 1.00, 0.50, 0.70),
    "tide":        (0.45, 0.50, 0.90, 0.48, 0.80),
    "abyss":       (0.64, 0.60, 0.55, 0.14, 0.90),
    # Тьма
    "dark":        (0.76, 0.50, 0.75, 0.80, 0.75),
    "shadow":      (0.75, 0.20, 0.40, 0.14, 0.90),
    "necro":       (0.30, 0.25, 0.60, 0.30, 0.80),
    "witch":       (0.80, 0.45, 0.60, 0.88, 0.80),
    # Земля
    "earth":       (0.08, 0.50, 0.95, 0.11, 0.85),
    "nature":      (0.30, 0.50, 0.85, 0.25, 0.80),
    "crystal":     (0.72, 0.30, 1.15, 0.78, 0.60),
    "beastmaster": (0.04, 0.55, 0.80, 0.09, 0.70),
}


def part(rgb):
    """Деталь по цвету: robe (мантия, шляпа), trim (отделка), keep (борода, посох, кожа, контур)."""
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    if v < 0.14:
        return "keep"                                   # контур
    if 0.40 < h < 0.56 and s > 0.30 and v > 0.70:
        return "trim"                                   # бирюза
    if 0.50 < h < 0.70 and 0.12 < s:
        return "robe"                                   # сине-серое
    return "keep"


def main(argv=None):
    pygame.init()
    sheet = pygame.image.load(os.path.join(ROOT, "assets", "sprites", "mage3d.png"))
    with open(os.path.join(ROOT, "assets", "sprites", "mage3d.json"), encoding="utf-8") as f:
        heads = set(json.load(f).get("staff_head", []))      # навершие посоха — свои цвета (в листе помечены)
    colors = {tuple(sheet.get_at((x, y))[:3]) for y in range(sheet.get_height()) for x in range(sheet.get_width())
              if sheet.get_at((x, y))[3]}
    out = {}
    for hero, (rh, rs, kv, th, ts) in HERO_LOOK.items():
        pal = {}
        for c in colors:
            kind = "trim" if "#%02x%02x%02x" % c in heads else part(c)
            if kind == "keep":
                continue
            _, _, v = colorsys.rgb_to_hsv(*(x / 255 for x in c))
            if kind == "robe":
                n = colorsys.hsv_to_rgb(rh, rs, min(1.0, v * kv))
            else:                                       # акцент: отделка и навершие (светлые — чуть насыщеннее)
                n = colorsys.hsv_to_rgb(th, max(ts, 0.45) if "#%02x%02x%02x" % c in heads else ts, min(1.0, v))
            pal["#%02x%02x%02x" % c] = "#%02x%02x%02x" % tuple(round(x * 255) for x in n)
        out[hero] = pal
    path = os.path.join(ROOT, "assets", "sprites", "mage3d_palettes.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(path, {h: len(p) for h, p in out.items()})


if __name__ == "__main__":
    sys.exit(main())
