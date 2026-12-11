"""Пиксельные спрайты из assets/sprites/: загрузка, кадры, перекраска команды, масштаб без размытия.

Источник — текстовый <имя>.sprite (палитра букв и кадры, см. duel/spritefile.py), а если его нет — <имя>.png
(один кадр idle). Маг нарисован один раз (mage.sprite, ледяные цвета — герой Холод); остальные герои
получаются заменой цветов (MAGE_RED/GREEN/BLACK/YELLOW/EARTH_PALETTE в duel/config/visual.py). В игре F5 перечитывает картинки с диска.
"""
import json
import math
from functools import lru_cache

import pygame

from . import spritefile

from .config import (HERO_COLOR, SPRITE_GLOW, MAGE_BLACK_PALETTE, MAGE_EARTH_PALETTE, MAGE_GREEN_PALETTE, MAGE_RED_PALETTE, MAGE_YELLOW_PALETTE, MAGE_WATER_PALETTE,
                     MOB_RANGED_ZOMBIE_PALETTE, MOB_VARIANTS, MOB_ZOMBIE_PALETTE, SPRITES_DIR)

# во сколько раз спрайт больше диаметра круга попадания (у спрайта есть прозрачные поля)
SPRITE_TO_HITBOX = 1.15

# имя спрайта в игре -> (файл, замена цветов)
VARIANTS = {
    "mage_blue": ("mage", {}),
    "mage_red": ("mage", MAGE_RED_PALETTE),
    "mage_green": ("mage", MAGE_GREEN_PALETTE),
    "mage_black": ("mage", MAGE_BLACK_PALETTE),
    "mage_yellow": ("mage", MAGE_YELLOW_PALETTE),
    "mage_earth": ("mage", MAGE_EARTH_PALETTE),
    "mage_water": ("mage", MAGE_WATER_PALETTE),
    "mob_zombie": ("mob", MOB_ZOMBIE_PALETTE),
    "mob_ranged_zombie": ("mob_ranged", MOB_RANGED_ZOMBIE_PALETTE),
}
# мобы-варианты: модель другого уровня с поворотом оттенка ("hue" в перекраске) и своим размером
VARIANT_SCALE = {}
for _name, (_model, _look) in MOB_VARIANTS.items():
    if not (SPRITES_DIR / f"{_name}.json").exists():
        VARIANTS[_name] = (_model, {"hue": _look.get("hue", 0)})
        VARIANT_SCALE[_name] = _look.get("scale", 1.0)
# медведь: ошейник (#d7eeff в bear.sprite) — цвета героя
BEAR_COLLAR = "#d7eeff"
for _hero, _c in HERO_COLOR.items():
    if not (SPRITES_DIR / f"bear_{_hero}.json").exists():       # свой медведь героя (лист) — как есть
        VARIANTS[f"bear_{_hero}"] = ("bear", {BEAR_COLLAR: "#%02x%02x%02x" % _c})


def _drop_own_sheets():
    """Свой лист (assets/sprites/<имя>.json) главнее перекраски: старые варианты с тем же именем (mage_earth…) — прочь."""
    for name in [n for n in VARIANTS if (SPRITES_DIR / f"{n}.json").exists()]:
        del VARIANTS[name]


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in rgb)


# Кожа, борода, автомат и глаза: у каждого героя свой характер, а не только цвет мантии.
# (кожа, тень кожи, борода, тень бороды, автомат, автомат-тень, автомат-блик, глаза)
_HERO_LOOK = {
    "fire":       ((238, 190, 145), (195, 135, 95), (245, 220, 190), (185, 155, 125), (38, 34, 38), (62, 55, 55), (105, 95, 90), (255, 178, 60)),
    "phoenix":    ((245, 198, 150), (200, 140, 95), (255, 176, 70), (190, 105, 35), (55, 38, 30), (85, 55, 40), (135, 95, 60), (255, 210, 80)),
    "bomber":     ((205, 170, 140), (155, 120, 95), (55, 45, 42), (30, 26, 28), (25, 25, 30), (48, 48, 56), (85, 85, 95), (255, 150, 50)),
    "sun":        ((250, 214, 150), (210, 165, 105), (255, 246, 210), (205, 190, 150), (225, 180, 60), (165, 120, 30), (255, 235, 140), (255, 235, 90)),
    "light":      ((246, 218, 180), (205, 165, 125), (255, 252, 235), (210, 205, 185), (220, 190, 110), (160, 130, 60), (255, 240, 170), (255, 225, 90)),
    "priest":     ((235, 205, 175), (190, 155, 125), (230, 235, 240), (175, 180, 190), (90, 95, 120), (60, 65, 85), (145, 150, 175), (190, 225, 255)),
    "warden":     ((225, 190, 150), (175, 140, 105), (215, 205, 190), (160, 150, 140), (100, 110, 95), (70, 80, 65), (150, 160, 130), (170, 230, 160)),
    "paladin":    ((245, 210, 170), (200, 160, 120), (245, 240, 225), (190, 185, 170), (190, 170, 95), (135, 115, 50), (245, 225, 150), (255, 235, 130)),
    "wind":       ((205, 225, 235), (155, 180, 195), (245, 250, 255), (185, 200, 215), (85, 105, 125), (55, 75, 95), (145, 170, 190), (160, 225, 255)),
    "storm":      ((185, 200, 210), (130, 150, 165), (225, 235, 245), (160, 175, 190), (45, 55, 80), (30, 38, 60), (90, 110, 155), (120, 210, 255)),
    "tornado":    ((215, 220, 220), (165, 170, 175), (235, 235, 230), (175, 175, 175), (105, 110, 115), (75, 80, 85), (160, 165, 170), (190, 240, 255)),
    "mist":       ((210, 225, 230), (160, 180, 190), (245, 250, 250), (190, 205, 210), (120, 135, 145), (85, 100, 110), (175, 190, 200), (200, 245, 255)),
    "frost":      ((205, 225, 245), (155, 180, 205), (250, 252, 255), (190, 205, 225), (90, 115, 145), (60, 80, 105), (160, 190, 220), (150, 235, 255)),
    "water":      ((175, 215, 225), (120, 165, 180), (210, 245, 245), (150, 190, 195), (55, 95, 120), (35, 65, 90), (105, 155, 180), (120, 240, 255)),
    "tide":       ((165, 205, 205), (115, 155, 160), (225, 250, 245), (165, 200, 195), (40, 80, 95), (25, 55, 70), (85, 135, 150), (100, 255, 230)),
    "abyss":      ((75, 95, 120), (45, 60, 85), (45, 55, 80), (25, 32, 52), (18, 20, 32), (30, 35, 52), (65, 80, 110), (255, 215, 70)),
    "dark":       ((38, 34, 46), (22, 19, 28), (26, 23, 32), (14, 12, 18), (18, 18, 24), (32, 32, 42), (62, 62, 78), (255, 215, 55)),
    "shadow":     ((28, 26, 34), (16, 15, 22), (20, 18, 26), (10, 9, 14), (15, 15, 20), (28, 28, 38), (55, 55, 70), (255, 230, 60)),
    "necro":      ((135, 165, 135), (90, 120, 95), (225, 235, 215), (160, 175, 155), (55, 65, 55), (35, 45, 38), (90, 105, 85), (150, 255, 120)),
    "witch":      ((135, 210, 190), (85, 145, 130), (95, 55, 120), (60, 30, 80), (55, 30, 65), (35, 18, 45), (95, 60, 110), (255, 90, 220)),
    "earth":      ((200, 165, 120), (150, 115, 80), (190, 175, 150), (140, 125, 105), (110, 80, 45), (75, 52, 30), (155, 120, 75), (220, 190, 90)),
    "nature":     ((180, 195, 145), (125, 145, 100), (210, 210, 185), (155, 155, 135), (90, 70, 40), (60, 45, 25), (130, 105, 65), (160, 255, 110)),
    "crystal":    ((210, 200, 235), (155, 145, 185), (240, 235, 255), (180, 175, 200), (105, 95, 145), (70, 60, 105), (165, 150, 210), (200, 170, 255)),
    "beastmaster":((205, 165, 120), (155, 115, 75), (150, 90, 55), (100, 55, 32), (95, 70, 45), (65, 45, 28), (140, 105, 70), (255, 200, 90)),
}


def _hero_palette(hero, color):
    """Палитра мага: мантия, кожа, борода, автомат и глаза — по характеру героя."""
    r, g, b = color
    skin, skin_sh, beard, beard_sh, gun, gun_sh, gun_hi, eye = _HERO_LOOK.get(
        hero, ((230, 195, 155), (175, 140, 105), (235, 235, 235), (175, 175, 175), (60, 60, 70), (35, 35, 45), (120, 120, 135), (30, 30, 40)))
    p = {
        "#b9d4f0": _hex(color),
        "#6e96cd": _hex((r * 0.55, g * 0.55, b * 0.55)),
        "#f0f8ff": _hex((r * 1.2 + 25, g * 1.2 + 25, b * 1.2 + 25)),
        "#78e1ff": _hex((min(255, r + 60), min(255, g + 60), min(255, b + 20))),
        "#f0c496": _hex(skin), "#c8966e": _hex(skin_sh),
        "#eeeef2": _hex(beard), "#b4b6c4": _hex(beard_sh),
        "#2e303a": _hex(gun), "#525664": _hex(gun_sh), "#8c92a0": _hex(gun_hi),
        "#1e1828": _hex(eye),
    }
    if hero == "shadow":                    # совсем чёрный маг: мантия-тень и жёлтые глаза
        p.update({"#b9d4f0": "#1b1922", "#6e96cd": "#0d0c12",
                  "#f0f8ff": "#3a3548", "#78e1ff": "#ffd646"})
    return p


MAGE_MODEL = "mage3d"            # общая модель мага из 3D: 16 направлений (dir0…dir15); нет файла — старый маг
for _hero, _color in HERO_COLOR.items():
    if (SPRITES_DIR / f"{MAGE_MODEL}.json").exists():
        VARIANTS[f"mage_{_hero}"] = (MAGE_MODEL, {})              # пока одинаковый у всех (перекраска — потом)
    elif not (SPRITES_DIR / f"mage_{_hero}.json").exists():       # свой лист — рисуется как есть
        VARIANTS.setdefault(f"mage_{_hero}", ("mage", _hero_palette(_hero, _color)))


_drop_own_sheets()
_MODEL_PALETTES = SPRITES_DIR / f"{MAGE_MODEL}_palettes.json"     # перекраска модели под героев (tools/mage_palettes.py)
_palettes = json.loads(_MODEL_PALETTES.read_text(encoding="utf-8")) if _MODEL_PALETTES.exists() else {}
for _hero in HERO_COLOR:                 # модель 3D главнее и своих листов героев
    if (SPRITES_DIR / f"{MAGE_MODEL}.json").exists():
        VARIANTS[f"mage_{_hero}"] = (MAGE_MODEL, _palettes.get(_hero, {}))


def _file(name):
    """Файл, из которого рисуется спрайт name (вариант — общий файл с перекраской)."""
    return VARIANTS.get(name, (name, {}))[0]


def recolor(img, palette):
    """Заменяет цвета пикселей по словарю {"#исходный": "#новый"}, прозрачность сохраняется.
    Ключ "hue" — повернуть оттенок всех пикселей на столько градусов (мобы-варианты)."""
    img = img.copy()
    if not palette:
        return img
    if "hue" in palette:
        shift = palette["hue"]
        for y in range(img.get_height()):
            for x in range(img.get_width()):
                c = img.get_at((x, y))
                if c.a:
                    h, s, v, a = c.hsva
                    c.hsva = ((h + shift) % 360, s, v, a)
                    img.set_at((x, y), c)
        return img
    swap = {hex_rgb(a): hex_rgb(b) for a, b in palette.items()}
    for y in range(img.get_height()):
        for x in range(img.get_width()):
            r, g, b, a = img.get_at((x, y))
            new = swap.get((r, g, b))
            if new and a:
                img.set_at((x, y), (*new, a))
    return img


def sheet_frames(path):
    """Лист кадров: <имя>.png и <имя>.json {"size": N, "frames": {"idle": [столбец, строка], …}} — кадры N×N."""
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    img, n = pygame.image.load(path), int(meta["size"])
    return {name: img.subsurface((c * n, r * n, n, n)).copy() for name, (c, r) in meta["frames"].items()}


@lru_cache(maxsize=None)
def _frames(file):
    """Кадры файла: {имя: Surface}. Лист .png + .json важнее текстового .sprite, тот — одиночного .png."""
    sheet = SPRITES_DIR / f"{file}.png"
    if sheet.with_suffix(".json").exists():
        return sheet_frames(sheet)
    text = SPRITES_DIR / f"{file}.sprite"
    if text.exists():
        return spritefile.load(text)
    return {"idle": pygame.image.load(sheet)}


@lru_cache(maxsize=None)
def own_melee(name):
    """В листе героя свой удар (кадры melee_wind/melee_hit с оружием) — общий меч поверх не рисуется."""
    path = SPRITES_DIR / f"{name}.json"
    return path.exists() and bool(json.loads(path.read_text(encoding="utf-8")).get("own_melee"))


@lru_cache(maxsize=None)
def sheet_scale(name):
    """Множитель размера героя из его листа ("scale" в .json; нет — 1): генератор рисует фигуры разной массы."""
    path = SPRITES_DIR / f"{_file(name)}.json"
    own = float(json.loads(path.read_text(encoding="utf-8")).get("scale", 1.0)) if path.exists() else 1.0
    return own * VARIANT_SCALE.get(name, 1.0)


@lru_cache(maxsize=None)
def sheet_flag(name, key):
    """Флаг из листа спрайта (.json): например "roll" — моб катится."""
    path = SPRITES_DIR / f"{_file(name)}.json"
    return path.exists() and bool(json.loads(path.read_text(encoding="utf-8")).get(key))


@lru_cache(maxsize=None)
def sheet_value(name, key, default=None):
    """Число из листа спрайта (.json): например "walk_fps" — скорость шага моба."""
    path = SPRITES_DIR / f"{_file(name)}.json"
    return json.loads(path.read_text(encoding="utf-8")).get(key, default) if path.exists() else default


@lru_cache(maxsize=None)
def own_sheet(name):
    """Спрайт рисуется из листа кадров (assets/sprites/<файл>.json): масштаб по пикселям, без зеркала у направлений."""
    return (SPRITES_DIR / f"{_file(name)}.json").exists()


def display_factor(name):
    """Во сколько раз спрайт крупнее старого 32-пиксельного мага на экране (лист: ширина/32 × scale)."""
    if not own_sheet(name):
        return 1.0
    return _base(name, frame_names(name)[0]).get_width() / 32 * sheet_scale(name)


def dir_count(name):
    """Сколько направлений (dir0, dir1…) в листе спрайта; 0 — нет (старый маг: вправо и зеркально влево)."""
    names = set(frame_names(name))
    n = 0
    while f"dir{n}" in names:
        n += 1
    return n


def dir_frame(name, aim):
    """Кадр направления по прицелу (радианы, 0 — вправо, ось Y вниз): ближайший из dir0…dirN-1."""
    n = dir_count(name)
    return f"dir{round((math.degrees(aim) % 360) / (360 / n)) % n}" if n else "idle"


def walk_frames(name, prefix="walk"):
    """Сколько кадров шага (walk1, walk2… или run1…) у спрайта."""
    names = set(frame_names(name))
    n = 0
    while f"{prefix}{n + 1}" in names:
        n += 1
    return n


def frame_names(name):
    file, _ = VARIANTS.get(name, (name, {}))
    return list(_frames(file))


@lru_cache(maxsize=None)
def _overlay(file):
    """Правка пикселей кадров ({file}_eyes.json, tools/mage_eyes.py): {кадр: [(x, y, rgb)]}. Ставится до перекраски:
    глаза чёрные (палитры чёрный не трогают), пиксели под ними — кожа модели, у героя становятся его кожей."""
    path = SPRITES_DIR / f"{file}_eyes.json"
    meta_path = SPRITES_DIR / f"{file}.json"
    if not path.exists() or not meta_path.exists():
        return {}
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    n = int(meta["size"])
    cells = {}
    for x, y, color in json.loads(path.read_text(encoding="utf-8")).get("pixels", []):
        cells.setdefault((x // n, y // n), []).append((x % n, y % n, hex_rgb(color)))
    return {name: cells[(c, r)] for name, (c, r) in meta["frames"].items() if (c, r) in cells}


@lru_cache(maxsize=None)
def _base(name, frame="idle"):
    """Кадр спрайта в цветах героя; нет такого кадра — idle (или первый). Глаза (_overlay) — до перекраски."""
    file, palette = VARIANTS.get(name, (name, {}))
    frames = _frames(file)
    key = frame if frame in frames else "idle" if "idle" in frames else next(iter(frames))
    img = frames[key]
    over = _overlay(file).get(key, ())
    if over:                                  # до перекраски: кожа модели станет кожей героя, чёрный — останется
        img = img.copy()
        for x, y, rgb in over:
            if img.get_at((x, y)).a:
                img.set_at((x, y), (*rgb, img.get_at((x, y)).a))
    return recolor(img, palette)


@lru_cache(maxsize=512)
def sprite(name, size, flip=False, white=False, alpha=255, frame="idle"):
    """Спрайт нужного размера: по пикселям (без размытия), зеркально, белый силуэт, прозрачность.
    size — на холст 32×32; лист героя крупнее (48×48 с полями) — во столько же раз больше, пиксель тот же."""
    base = _base(name, frame)
    if own_sheet(name):
        size = round(size * base.get_width() / 32 * sheet_scale(name))
    img = pygame.transform.scale(base, (size, size))
    if flip:
        img = pygame.transform.flip(img, True, False)
    if white:
        img = pygame.mask.from_surface(img).to_surface(setcolor=(255, 255, 255, 255),
                                                     unsetcolor=(0, 0, 0, 0))
    if alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    return screen_ready(img)


def screen_ready(img):
    """Картинка в формате экрана (convert_alpha). PNG грузится как RGBA, экран — BGRA: без перевода каждый blit
    переставляет байты каждого пикселя — в 15–20 раз медленнее (в браузере — непосильно). Экрана нет — как есть."""
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        return img.convert_alpha()
    return img


def sprite_size(name):
    """Размер исходной картинки (w, h)."""
    return _base(name).get_size()


@lru_cache(maxsize=None)
def sprite_image(name, size):
    """Картинка (например, фон) растянутая до size=(w, h) по пикселям."""
    return screen_ready(pygame.transform.scale(_base(name), size))


TILE_PX = 128                         # тайл на экране — не мельче этого (32×32 — вчетверо)
TILE_SCALE = 2                        # тайл земли рисуется вдвое крупнее (пиксели как у магов)
GROUND_SATURATION = 0.8              # нуар: цвет земель приглушён (1 — как в тайле, 0 — серый)
GROUND_BRIGHTNESS = 1.1               # и темнее


TREE_SATURATION = 0.85                # деревья — тоже приглушены, но не так, как земля (это предметы)
TREE_BRIGHTNESS = 0.95


# своя гамма отдельных земель: (насыщенность, яркость, оттенок — множители R, G, B)
GROUND_TONE = {
    "air": (1.5, 1.1, (0.9, 1.0, 1.12)),      # небесный камень — ярче и голубее, не серый
    "ash": (0.9, 1.1, (0.95, 0.85, 1.2)),       # пепел Тьмы — с фиолетовым
}


def noir(tile, saturation=None, brightness=None, tint=(1.0, 1.0, 1.0)):
    """Тайл земли в общей гамме: меньше цвета, темнее (по пикселю; тайл маленький, считается раз)."""
    sat = GROUND_SATURATION if saturation is None else saturation
    bright = GROUND_BRIGHTNESS if brightness is None else brightness
    out = tile.copy()
    for y in range(out.get_height()):
        for x in range(out.get_width()):
            r, g, b, a = out.get_at((x, y))
            grey = 0.3 * r + 0.59 * g + 0.11 * b
            out.set_at((x, y), tuple(max(0, min(255, round((grey + (c - grey) * sat) * bright * t)))
                                     for c, t in zip((r, g, b), tint)) + (a,))
    return out


def has_tile(name):
    """Есть ли бесшовный тайл земли assets/sprites/tile_<name>.png."""
    return (SPRITES_DIR / f"tile_{name}.png").exists()


def tree_name(prefix, ground):
    """Спрайт земли (assets/sprites/<prefix>_<земля>.png: tree, tree2, rock); нет своего — нейтральный."""
    return f"{prefix}_{ground}" if (SPRITES_DIR / f"{prefix}_{ground}.png").exists() else f"{prefix}_neutral"


@lru_cache(maxsize=64)
def tree_image(ground, alpha=255, prefix="tree"):
    """Дерево (или камень, prefix="rock") земли, приглушённое, и строка его основания (низ) в картинке."""
    img = noir(pygame.image.load(SPRITES_DIR / f"{tree_name(prefix, ground)}.png"), TREE_SATURATION, TREE_BRIGHTNESS)
    img = screen_ready(img)
    rect = img.get_bounding_rect()
    if alpha < 255:
        img = img.copy()
        img.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
    return img, rect.bottom


@lru_cache(maxsize=32)
def tiled_image(name, size, origin=(0, 0)):
    """Земля из бесшовного тайла tile_<name>, уложенного повтором на size=(w, h); origin — точка поля, с которой
    начинается раскладка (соседние куски одной земли — без шва)."""
    tile = noir(pygame.image.load(SPRITES_DIR / f"tile_{name}.png"), *GROUND_TONE.get(name, ()))
    k = max(TILE_SCALE, TILE_PX // max(1, tile.get_width()))   # мелкий тайл (Block textures 32×32) — крупнее
    tile = pygame.transform.scale(tile, (tile.get_width() * k, tile.get_height() * k))
    tw, th = tile.get_size()
    out = pygame.Surface(size)
    ox, oy = -(origin[0] % tw), -(origin[1] % th)
    for x in range(ox, size[0], tw):
        for y in range(oy, size[1], th):
            out.blit(tile, (x, y))
    return screen_ready(out)


@lru_cache(maxsize=32)
def recolored_image(name, palette, size):
    """Картинка с заменой цветов (palette — кортеж пар «#было», «#стало»), растянутая до size."""
    return screen_ready(pygame.transform.scale(recolor(_base(name), dict(palette)), size))


def reload_all():
    """Сбросить кэш — следующая отрисовка перечитает PNG с диска."""
    for f in (_frames, _overlay, _base, sprite, sprite_image, tiled_image, tree_image, recolored_image, portrait, own_melee, outline, sheet_scale, sheet_flag, sheet_value):
        f.cache_clear()


def sprite_px(radius, pixels=32):
    """Сколько пикселей поля в одном пикселе спрайта персонажа с кругом попадания radius."""
    return radius * 2 * SPRITE_TO_HITBOX / pixels


UNIT_EDGE = (12, 12, 18)              # тёмный контур мага: отделяет фигуру от пёстрой земли
UNIT_SHADOW_ALPHA = 110               # тень под ногами мага


@lru_cache(maxsize=32)
def _shadow(w, h):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (0, 0, 0, UNIT_SHADOW_ALPHA), s.get_rect())
    return s


@lru_cache(maxsize=256)
def tinted(name, size, flip, frame, tint, alpha=255):
    """Спрайт, перекрашенный умножением на tint (зомби — позеленевший моб)."""
    img = sprite(name, size, flip, False, 255, frame).copy()
    img.fill((*tint, alpha), special_flags=pygame.BLEND_RGBA_MULT)
    return screen_ready(img)


def draw_unit(surf, name, center, radius, facing, white=False, alpha=255, frame="idle", edge=False, tint=None):
    """Рисует спрайт (кадр frame) по центру круга попадания radius; facing=-1 — смотрит влево.
    edge — маг на поле: тень под ногами и тёмный контур (виден на любой земле)."""
    size = max(8, round(radius * 2 * SPRITE_TO_HITBOX))
    img = tinted(name, size, facing < 0, frame, tint, alpha) if tint and not white \
        else sprite(name, size, facing < 0, white, alpha, frame)
    if edge and alpha == 255:
        sh = _shadow(max(4, round(size * 0.6)), max(2, round(size * 0.2)))
        surf.blit(sh, sh.get_rect(center=(center[0], center[1] + size * 0.42)))
    glow = SPRITE_GLOW.get(name)
    if edge and not glow and not white:
        ring = outline(name, size, facing < 0, frame, UNIT_EDGE)
        surf.blit(ring, ring.get_rect(center=center))
    if glow and not white:                 # тёмный герой: цветной контур, чтобы не терялся на тёмной земле
        ring = outline(name, size, facing < 0, frame, glow)
        surf.blit(ring, ring.get_rect(center=center))
    surf.blit(img, img.get_rect(center=center))


@lru_cache(maxsize=256)
def outline(name, size, flip, frame, color):
    """Силуэт спрайта цвета color, раздутый на пиксель спрайта во все стороны (для контура под ним)."""
    img = sprite(name, size, flip, False, 255, frame)
    step = max(1, round(img.get_width() / _base(name, frame).get_width()))
    mask = pygame.mask.from_surface(img).to_surface(setcolor=(*color, 200), unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((img.get_width() + 2 * step, img.get_height() + 2 * step), pygame.SRCALPHA)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        out.blit(mask, (step + dx * step, step + dy * step))
    return screen_ready(out)


@lru_cache(maxsize=64)
def portrait(hero, size, flip=False):
    """Портрет героя для выбора (assets/portraits/<герой>.png) по пикселям; нет файла — None."""
    path = SPRITES_DIR.parent / "portraits" / f"{hero}.png"
    if not path.exists():
        return None
    img = pygame.transform.scale(pygame.image.load(path), (size, size))
    return pygame.transform.flip(img, True, False) if flip else img
