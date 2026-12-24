"""Карты перекраски общей модели мага (assets/sprites/mage3d.png) под героев → assets/sprites/mage3d_palettes.json.

    .venv/bin/python tools/mage_palettes.py

Детали по цвету модели: плащ (светлые сине-серые), рубашка (тёмные сине-серые — складки и низ), отделка и глаза
(бирюза) + навершие посоха ("staff_head" в mage3d.json), борода (белый и серые; серые — и древко), кожа; контур
не меняется. Цвета героев — LOOK ниже: пары различаются не только оттенком, но и светлотой, бородой и кожей.
Первый вариант (только плащ и отделка) — art/generated/model/mage_palettes_v1.py.
"""
import colorsys
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# кожа (свет, тень)
PALE, TAN, BROWN, DARK = ("#f2c4a8", "#d39c8a"), ("#d9a07a", "#b07a5c"), ("#a8714e", "#80523a"), ("#6e4a36", "#4e3326")
GREEN, BLUEG, ASH = ("#a8c49a", "#7e9a72"), ("#a6b8cc", "#7e90a6"), ("#9a9a9e", "#747478")
# борода (свет, тень)
WHITE, GREY, BLACK = ("#fbfbfa", "#b7bcc7"), ("#a8aab0", "#7c7e86"), ("#3a3638", "#24211f")
GINGER, BROWNB, GOLD = ("#e08a4a", "#a8602e"), ("#8a6040", "#604028"), ("#f2d06a", "#b8933a")
ICE, LILAC, TEAL = ("#e6f4ff", "#a8c4e0"), ("#d8c4f0", "#a890c8"), ("#4a7a80", "#2e5258")

# герой: плащ (оттенок, насыщ., светлота×), рубашка (оттенок, насыщ., светлота×), отделка (оттенок, насыщ.), борода, кожа
LOOK = {
    # Огонь
    "fire":        ((0.00, 0.65, 1.00), (0.05, 0.40, 0.55), (0.07, 0.95), GINGER, TAN),
    "phoenix":     ((0.97, 0.72, 1.05), (0.13, 0.85, 2.20), (0.11, 0.95), WHITE, PALE),
    "bomber":      ((0.07, 0.20, 0.70), (0.20, 0.35, 0.80), (0.01, 0.90), BLACK, TAN),
    "sun":         ((0.10, 0.80, 1.35), (0.12, 0.10, 2.40), (0.14, 0.90), GOLD, BROWN),
    # Свет
    "light":       ((0.12, 0.28, 1.55), (0.13, 0.75, 1.90), (0.13, 0.85), WHITE, PALE),
    "priest":      ((0.58, 0.10, 1.60), (0.57, 0.45, 1.60), (0.55, 0.60), GREY, PALE),
    "warden":      ((0.33, 0.20, 1.20), (0.36, 0.55, 0.80), (0.14, 0.80), BROWNB, TAN),
    "paladin":     ((0.12, 0.06, 1.75), (0.62, 0.60, 0.80), (0.12, 0.95), GOLD, PALE),
    # Воздух
    "wind":        ((0.55, 0.40, 1.40), (0.55, 0.08, 2.30), (0.55, 0.15), WHITE, PALE),
    "storm":       ((0.62, 0.50, 0.75), (0.62, 0.20, 0.40), (0.50, 0.90), GREY, BLUEG),
    "tornado":     ((0.55, 0.06, 1.15), (0.55, 0.06, 0.45), (0.50, 0.35), BLACK, BROWN),
    "mist":        ((0.47, 0.25, 1.35), (0.47, 0.06, 2.30), (0.47, 0.35), WHITE, GREEN),
    # Вода
    "frost":       ((0.61, 0.55, 0.95), (0.55, 0.15, 2.30), (0.52, 0.55), ICE, BLUEG),
    "water":       ((0.53, 0.60, 1.05), (0.48, 0.60, 1.20), (0.50, 0.70), GREY, TAN),
    "tide":        ((0.45, 0.55, 0.95), (0.13, 0.45, 2.00), (0.48, 0.80), GINGER, BROWN),
    "abyss":       ((0.64, 0.65, 0.55), (0.64, 0.30, 0.35), (0.14, 0.90), TEAL, BLUEG),
    # Тьма
    "dark":        ((0.76, 0.55, 0.80), (0.76, 0.30, 0.40), (0.80, 0.75), BLACK, ASH),
    "shadow":      ((0.75, 0.15, 0.40), (0.75, 0.10, 0.70), (0.14, 0.90), GREY, ASH),
    "necro":       ((0.30, 0.25, 0.65), (0.12, 0.15, 2.10), (0.30, 0.80), WHITE, GREEN),
    "witch":       ((0.80, 0.45, 0.65), (0.90, 0.65, 1.20), (0.88, 0.80), BLACK, GREEN),
    # Земля
    "earth":       ((0.08, 0.50, 0.95), (0.30, 0.40, 0.60), (0.11, 0.85), BROWNB, DARK),
    "nature":      ((0.30, 0.55, 0.95), (0.08, 0.45, 0.70), (0.25, 0.80), WHITE, TAN),
    "crystal":     ((0.72, 0.30, 1.25), (0.72, 0.06, 2.20), (0.78, 0.60), LILAC, PALE),
    "beastmaster": ((0.04, 0.60, 0.85), (0.11, 0.25, 1.90), (0.09, 0.70), GINGER, BROWN),
}


def part(rgb):
    """Деталь по цвету модели."""
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    if v < 0.14:
        return "keep"                                   # контур
    if 0.40 < h < 0.56 and s > 0.30 and v > 0.70:
        return "trim"                                   # бирюза (отделка, глаза)
    if h < 0.1 and 0.25 < s < 0.5 and v > 0.75:
        return "skin_hi" if v > 0.9 else "skin_lo"
    if s < 0.12 and v > 0.55:
        return "beard_hi" if v > 0.9 else "beard_lo"    # белое — борода, серое — её тень и древко
    if 0.50 < h < 0.70 and 0.12 < s:
        return "robe" if v >= 0.45 else "shirt"         # светлые — плащ, тёмные — рубашка под ним
    return "keep"


def rgb_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x * 255))) for x in rgb)


def main(argv=None):
    pygame.init()
    sheet = pygame.image.load(os.path.join(ROOT, "assets", "sprites", "mage3d.png"))
    with open(os.path.join(ROOT, "assets", "sprites", "mage3d.json"), encoding="utf-8") as f:
        meta = json.load(f)
    heads = set(meta.get("staff_head", []))
    bolt = meta.get("bolt", {})                         # молния каста: цвет -> core | mid | dark (в цвет отделки)
    colors = {tuple(sheet.get_at((x, y))[:3]) for y in range(sheet.get_height()) for x in range(sheet.get_width())
              if sheet.get_at((x, y))[3]}
    out = {}
    for hero, (robe, shirt, trim, beard, skin) in LOOK.items():
        pal = {}
        for c in colors:
            key = "#%02x%02x%02x" % c
            kind = "head" if key in heads else ("bolt_" + bolt[key] if key in bolt else part(c))
            v = colorsys.rgb_to_hsv(*(x / 255 for x in c))[2]
            if kind == "robe":
                pal[key] = rgb_hex(colorsys.hsv_to_rgb(robe[0], robe[1], min(1.0, v * robe[2])))
            elif kind == "shirt":
                pal[key] = rgb_hex(colorsys.hsv_to_rgb(shirt[0], shirt[1], min(1.0, v * shirt[2])))
            elif kind == "trim":
                pal[key] = rgb_hex(colorsys.hsv_to_rgb(trim[0], trim[1], min(1.0, v)))
            elif kind == "bolt_core":                  # сердцевина молнии — почти белая с оттенком отделки
                pal[key] = rgb_hex(colorsys.hsv_to_rgb(trim[0], trim[1] * 0.25, 1.0))
            elif kind == "bolt_mid":
                pal[key] = rgb_hex(colorsys.hsv_to_rgb(trim[0], min(1.0, trim[1] + 0.1), 0.92))
            elif kind == "bolt_dark":
                pal[key] = rgb_hex(colorsys.hsv_to_rgb(trim[0], min(1.0, trim[1] + 0.15), 0.72))
            elif kind == "head":                       # навершие — акцент, светлые чуть насыщеннее
                pal[key] = rgb_hex(colorsys.hsv_to_rgb(trim[0], max(trim[1], 0.45), min(1.0, v)))
            elif kind in ("beard_hi", "beard_lo"):
                pal[key] = beard[0 if kind == "beard_hi" else 1]
            elif kind in ("skin_hi", "skin_lo"):
                pal[key] = skin[0 if kind == "skin_hi" else 1]
        out[hero] = pal
    path = os.path.join(ROOT, "assets", "sprites", "mage3d_palettes.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(path, len(out), "героев")


if __name__ == "__main__":
    sys.exit(main())
