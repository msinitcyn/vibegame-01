"""Тьма и откат Воды: чёрная дыра, костяные руки, призрак «Отката». Только круги и линии (кадры CI)."""
import math
from pathlib import Path

import pygame

from . import INK

HOLE_RIM = (150, 80, 220)
HOLE_GLOW = (90, 40, 150)
BONE = (225, 215, 190)
BONE_DARK = (120, 105, 85)
WHITE = (255, 255, 255)


HOLE_FILE = Path(__file__).resolve().parents[2] / "assets" / "sprites" / "blackhole.png"
HOLE_FRAMES, HOLE_CELL, HOLE_FPS = 16, 96, 10
_hole = {}


def _hole_frame(i, size):
    """Кадр i вихря (лист 4×4 по 96 пикс., RetroDiffusion), растянутый до size по пикселям."""
    key = (i, size)
    if key not in _hole:
        if "sheet" not in _hole:
            try:
                img = pygame.image.load(str(HOLE_FILE))
                if pygame.display.get_surface() is not None:
                    img = img.convert_alpha()
            except (pygame.error, FileNotFoundError):
                img = None
            _hole["sheet"] = img
        sheet = _hole["sheet"]
        if sheet is None:
            return None
        cell = sheet.subsurface(((i % 4) * HOLE_CELL, (i // 4) * HOLE_CELL, HOLE_CELL, HOLE_CELL))
        _hole[key] = pygame.transform.scale(cell, (size, size))
    return _hole[key]


def draw_hole(surf, h, time):
    """Чёрная дыра: вихрь во весь круг притяжения (анимация), край круга — тонкий пунктир."""
    from ..config import HOLE_R
    x, y = float(h["x"]), float(h["y"])
    life, total = float(h["life"]), float(h["total"])
    fade = max(0.0, min(1.0, (total - life) / 0.3, life / 0.4))
    size = int(2 * HOLE_R * 1.1 * (0.6 + 0.4 * fade))      # вихрь в листе меньше холста — растянуть чуть больше круга
    img = _hole_frame(int(time * HOLE_FPS) % HOLE_FRAMES, size)
    if img is not None:
        img = img.copy()
        img.set_alpha(int(200 * fade))
        surf.blit(img, img.get_rect(center=(int(x), int(y))))
    n = 36
    for i in range(0, n, 2):                       # граница притяжения
        a0 = i * 2 * math.pi / n - time * 0.6
        a1 = a0 + math.pi / n
        pygame.draw.line(surf, HOLE_RIM, (int(x + math.cos(a0) * HOLE_R), int(y + math.sin(a0) * HOLE_R)),
                         (int(x + math.cos(a1) * HOLE_R), int(y + math.sin(a1) * HOLE_R)), 1)


def _bone(surf, a, b, w):
    a, b = (int(a[0]), int(a[1])), (int(b[0]), int(b[1]))
    pygame.draw.line(surf, INK, a, b, w + 3)
    pygame.draw.line(surf, BONE, a, b, w)


def _arm(x, y, k, grab, seed, time):
    """Сустав руки: плечо (из земли), локоть, кисть. grab = (tx, ty, g) — тянется к магу, g 0..1."""
    rise = 30 * k
    sway = math.sin(time * 2.2 + seed)
    elbow = (x + 6 * sway, y - rise * 0.55)
    wrist = (x + 3 * math.sin(time * 1.7 + seed * 2), y - rise)
    if grab:
        tx, ty, g = grab
        g = min(1.0, g)
        foot = (tx, ty + 12)                               # хватает за щиколотки
        bend = (x + (foot[0] - x) * 0.45, min(y, foot[1]) - 16)    # локоть — горбом над землёй
        elbow = (elbow[0] + (bend[0] - elbow[0]) * g, elbow[1] + (bend[1] - elbow[1]) * g)
        wrist = (wrist[0] + (foot[0] - wrist[0]) * g, wrist[1] + (foot[1] - wrist[1]) * g)
    return (x, y + 4), elbow, wrist


def _fingers(surf, wrist, base_ang, curl, length):
    """Четыре пальца по две фаланги и большой: curl 0 — растопырены, 1 — сжаты в кулак-захват."""
    for i in range(4):
        a = base_ang + (i - 1.5) * (0.42 - 0.22 * curl)
        knuckle = (wrist[0] + math.cos(a) * length * 0.55, wrist[1] + math.sin(a) * length * 0.55)
        a2 = a + curl * 1.6 * (1 if i >= 2 else -1) * 0.9 + curl * 0.6
        tip = (knuckle[0] + math.cos(a2) * length * 0.5, knuckle[1] + math.sin(a2) * length * 0.5)
        _bone(surf, wrist, knuckle, 2)
        _bone(surf, knuckle, tip, 2)
        pygame.draw.circle(surf, BONE_DARK, (int(tip[0]), int(tip[1])), 1)
    a = base_ang + 1.3 - curl * 0.9
    _bone(surf, wrist, (wrist[0] + math.cos(a) * length * 0.6, wrist[1] + math.sin(a) * length * 0.6), 2)


def _hand(surf, x, y, k, grab, seed, time, fingers=True):
    """Одна рука: яма в земле, кость до локтя, предплечье, кисть. Ждёт — пальцы медленно сжимаются-разжимаются;
    схватила — гнётся к магу и сжимает пальцы."""
    pygame.draw.ellipse(surf, (30, 22, 16), (int(x) - 16, int(y) + 2, 32, 11))
    shoulder, elbow, wrist = _arm(x, y, k, grab, seed, time)
    _bone(surf, shoulder, elbow, 5)
    _bone(surf, elbow, wrist, 4)
    pygame.draw.circle(surf, INK, (int(elbow[0]), int(elbow[1])), 5)
    pygame.draw.circle(surf, BONE, (int(elbow[0]), int(elbow[1])), 3)
    if k < 0.6 or not fingers:
        return
    ang = math.atan2(wrist[1] - elbow[1], wrist[0] - elbow[0])
    curl = min(1.0, grab[2] * 3) if grab else 0.25 + 0.25 * math.sin(time * 3 + seed)
    _fingers(surf, wrist, ang, curl, 14)


def draw_hands(surf, f, time):
    """Поле костяных рук: круг треснувшей земли и руки (схватившие — кисть рисуется поверх мага, см. draw_grips)."""
    from ..config import HANDS_R
    life, total = float(f["life"]), float(f["total"])
    k = min(1.0, (total - life) / 0.35, max(0.0, life) / 0.3 + 0.0001)
    x, y = int(f["x"]), int(f["y"])
    layer = pygame.Surface((2 * HANDS_R + 8, 2 * HANDS_R + 8), pygame.SRCALPHA)
    c = HANDS_R + 4
    pygame.draw.circle(layer, (40, 30, 20, int(60 * k)), (c, c), HANDS_R)
    pygame.draw.circle(layer, (*BONE_DARK, int(120 * k)), (c, c), HANDS_R, 2)
    surf.blit(layer, (x - c, y - c))
    for i, h in enumerate(f["hands"]):
        grab = (h[2], h[3], h[4] / 0.15) if len(h) > 2 else None
        _hand(surf, h[0], h[1], k, grab, i * 1.7, time, fingers=grab is None)


def draw_grips(surf, f, time):
    """Схватившая рука: предплечье и пальцы поверх мага — сжимают его ноги."""
    for i, h in enumerate(f["hands"]):
        if len(h) <= 2:
            continue
        grab = (h[2], h[3], h[4] / 0.15)
        _, elbow, wrist = _arm(h[0], h[1], 1.0, grab, i * 1.7, time)
        curl = min(1.0, grab[2] * 3)
        for side in (-1, 1):                               # пальцы обхватывают ноги с двух сторон
            _fingers(surf, (wrist[0] + side * 5, wrist[1]), -math.pi / 2 + side * (1.0 - 0.6 * curl), curl, 15)


def draw_ghost(surf, p, color, time):
    """«Откат»: куда маг вернётся — полупрозрачный круг его цвета со стрелкой-часами."""
    x, y = int(p["ghost"][0]), int(p["ghost"][1])
    r = int(p.get("r", 14))
    layer = pygame.Surface((4 * r, 4 * r), pygame.SRCALPHA)
    c = 2 * r
    pygame.draw.circle(layer, (*color, 50), (c, c), r)
    n = 16
    for i in range(0, n, 2):
        a0 = i * 2 * math.pi / n + time
        a1 = a0 + math.pi / n
        pygame.draw.line(layer, (*color, 170), (int(c + math.cos(a0) * r), int(c + math.sin(a0) * r)),
                         (int(c + math.cos(a1) * r), int(c + math.sin(a1) * r)), 2)
    a = -time * 2
    pygame.draw.line(layer, (*WHITE, 170), (c, c), (int(c + math.cos(a) * r * 0.7), int(c + math.sin(a) * r * 0.7)), 2)
    surf.blit(layer, (x - c, y - c))
