"""Значки артефактов — одинаковые на поле, в инвентаре и в справке."""

import math
import zlib

import pygame

from .config import AMMO_COLOR, ICON_ART_DIR, ICON_BG, MOB_IDLE_COLOR, MONEY_COLOR, RED, WHITE
from .items import ITEMS, ring_color


_CHARGES = {}


def _charges_icon(size):
    """Значок «charges» нужного размера — один раз на размер (рисуется каждый кадр: статус, пачки)."""
    if size not in _CHARGES:
        art = icon_asset("charges")
        img = None if art is None else pygame.transform.scale(art, (size, size))
        if img is not None and pygame.display.get_init() and pygame.display.get_surface() is not None:
            img = img.convert_alpha()
        _CHARGES[size] = img
    return _CHARGES[size]


def draw_ammo_icon(surf, center, r):
    """Значок зарядов посоха (статус, пачка на земле): картинка «charges», без неё — коробка с тремя патронами."""
    size = max(2, round(r * 2))
    art = _charges_icon(size)
    if art is not None:
        surf.blit(art, (round(center[0] - size / 2), round(center[1] - size / 2)))
        return
    cx, cy = center
    box = pygame.Rect(0, 0, round(r * 2), round(r * 1.5))
    box.center = (cx, cy)
    pygame.draw.rect(surf, (60, 50, 20), box, border_radius=2)
    pygame.draw.rect(surf, AMMO_COLOR, box, 1, border_radius=2)
    for i in (-1, 0, 1):
        x = cx + i * r * 0.55
        pygame.draw.line(surf, AMMO_COLOR, (x, box.top + 3), (x, box.bottom - 3), 2)




def draw_coin(surf, center, r):
    """Монета — значок денег в статусе и на поле."""
    cx, cy = center
    pygame.draw.circle(surf, (120, 82, 20), (cx, cy), r)
    pygame.draw.circle(surf, MONEY_COLOR, (cx, cy), r, max(1, r // 3))
    pygame.draw.circle(surf, (255, 245, 190), (cx - r * 0.3, cy - r * 0.3), max(1, r // 4))


def draw_icon(surf, kind, center, r, level=False):
    """Значок артефакта — одинаковый на поле, в инвентаре и в справке. Точек уровня больше нет (уровень и прочее
    о герое и его артефактах покажем потом в другом месте); level оставлен для старых вызовов."""
    _draw_icon(surf, kind, center, r)


ICON_ALIAS = {"splash": "watertrio", "bone_cage": "zombies", "zombies": "raise_mob", "vampirism": "damage_steal", "rewind": "dive", "manadrain": "ebb"}                      # вид -> чья картинка (своей пока нет)
USE_ASSETS = True                    # False — рисовать процедурно (экспорт PNG)
_asset_cache = {}


def icon_asset(kind):
    """Загруженная PNG-иконка 32×32 или None: пользователь может править её без кода."""
    if not USE_ASSETS:
        return None
    if kind not in _asset_cache:
        path = ICON_ART_DIR / f"{ICON_ALIAS.get(kind, kind)}.png"
        try:
            img = pygame.image.load(str(path)) if path.exists() else None
            if img is not None and pygame.display.get_surface() is not None:
                img = img.convert_alpha()
            _asset_cache[kind] = img
        except pygame.error:
            _asset_cache[kind] = None
    return _asset_cache[kind]


def _draw_icon(surf, kind, center, r):
    art = icon_asset(kind)
    if art is not None:
        size = max(2, round(r * 2))
        img = pygame.transform.scale(art, (size, size))
        surf.blit(img, img.get_rect(center=center))
        return
    cx, cy = center
    color = ITEMS[kind][1]
    ring = ring_color(kind)

    def P(u, v):
        return (cx + u * r, cy + v * r)

    w = max(2, int(r / 6))
    pygame.draw.circle(surf, ICON_BG, center, r)
    pygame.draw.circle(surf, ring, center, r, 2)

    if kind == "mana":                            # банка маны: круглая колба с горлышком (без многоугольников)
        pygame.draw.rect(surf, (200, 210, 230), (int(cx - r * 0.18), int(cy - r * 0.72), int(r * 0.36) + 1, int(r * 0.4) + 1))
        pygame.draw.circle(surf, (200, 210, 230), (int(cx), int(cy + r * 0.12)), int(r * 0.52))
        pygame.draw.circle(surf, color, (int(cx), int(cy + r * 0.12)), max(1, int(r * 0.42)))
        pygame.draw.circle(surf, (220, 235, 255), (int(cx - r * 0.15), int(cy - r * 0.02)), max(1, int(r * 0.1)))
        return
    if kind == "bloodrage":                       # сердце в огне: ярость крови
        pygame.draw.circle(surf, (45, 8, 16), P(-0.24, -0.17), r * 0.32)
        pygame.draw.circle(surf, (45, 8, 16), P(0.24, -0.17), r * 0.32)
        pygame.draw.polygon(surf, (45, 8, 16), [P(-0.56, -0.02), P(0.56, -0.02), P(0, 0.64)])
        pygame.draw.circle(surf, color, P(-0.24, -0.18), r * 0.27)
        pygame.draw.circle(surf, color, P(0.24, -0.18), r * 0.27)
        pygame.draw.polygon(surf, color, [P(-0.5, -0.02), P(0.5, -0.02), P(0, 0.58)])
        pygame.draw.polygon(surf, (255, 220, 80), [P(0, -0.38), P(0.2, -0.03),
                                                   P(0.1, 0.32), P(0, 0.16), P(-0.12, 0.34), P(-0.2, 0.0)])
        pygame.draw.polygon(surf, (255, 255, 210), [P(0, -0.18), P(0.08, 0.02), P(0, 0.13), P(-0.08, 0.02)])
        pygame.draw.circle(surf, (255, 80, 80), P(0.38, 0.3), r * 0.07)
        for rr in (0.62, 0.76):
            pygame.draw.arc(surf, (255, 150, 90), (*P(-rr, -rr), r * 2 * rr, r * 2 * rr), 0.8, 2.5, max(1, w - 1))
        return
    if kind == "ash":                             # пепел и поднимающийся феникс
        pygame.draw.ellipse(surf, (80, 65, 60), (*P(-0.52, 0.18), r * 1.04, r * 0.38))
        pygame.draw.ellipse(surf, color, (*P(-0.42, 0.12), r * 0.84, r * 0.22))
        pygame.draw.polygon(surf, color, [P(0, -0.62), P(0.22, -0.2), P(0.08, 0.05), P(0, 0.2),
                                          P(-0.12, 0.02), P(-0.28, -0.24)])
        pygame.draw.line(surf, (255, 225, 130), P(0, -0.35), P(0, 0.08), max(1, w))
        return
    if kind == "firewings":                       # крылья с огненным следом
        pygame.draw.polygon(surf, color, [P(-0.1, -0.1), P(-0.7, -0.5), P(-0.48, 0.18), P(-0.12, 0.25)])
        pygame.draw.polygon(surf, color, [P(0.1, -0.1), P(0.7, -0.5), P(0.48, 0.18), P(0.12, 0.25)])
        pygame.draw.polygon(surf, (255, 230, 120), [P(0, -0.5), P(0.16, -0.1), P(0, 0.45), P(-0.16, -0.1)])
        pygame.draw.line(surf, (255, 180, 70), P(-0.12, 0.48), P(0, 0.62), max(1, w))
        pygame.draw.line(surf, (255, 180, 70), P(0.12, 0.48), P(0, 0.62), max(1, w))
        return
    if kind == "heat":                            # жар: солнце с лучами и волнами
        pygame.draw.circle(surf, color, P(0, 0.12), r * 0.28, max(2, w))
        for k in range(8):
            a = k * math.pi / 4
            pygame.draw.line(surf, color, P(0.4 * math.cos(a), 0.12 + 0.4 * math.sin(a)),
                             P(0.62 * math.cos(a), 0.12 + 0.62 * math.sin(a)), max(1, w))
        for i, u in enumerate((-0.42, -0.14, 0.14, 0.42)):
            pygame.draw.arc(surf, (255, 220, 90), (*P(u - 0.08, -0.66), r * 0.24, r * 0.3),
                            2.9, 6.1, max(1, w))
        return

    if kind == "explosive":                       # бомба с фитилём
        pygame.draw.circle(surf, (38, 34, 42), P(0, 0.16), r * 0.4)
        pygame.draw.circle(surf, color, P(-0.12, 0.04), r * 0.22)
        pygame.draw.circle(surf, color, P(0.12, 0.1), r * 0.18)
        pygame.draw.circle(surf, (70, 62, 72), P(0, 0.16), r * 0.34, max(2, w))
        pygame.draw.line(surf, (160, 120, 70), P(0.05, -0.2), P(0.34, -0.52), max(2, w))
        pygame.draw.circle(surf, (255, 220, 70), P(0.38, -0.58), r * 0.12)
        pygame.draw.line(surf, (255, 235, 140), P(0.38, -0.72), P(0.38, -0.62), max(1, w))
        return
    if kind == "mine":                            # морская мина на цепи
        for k in range(8):
            a = k * math.pi / 4
            pygame.draw.line(surf, color, P(0.38 * math.cos(a), 0.38 * math.sin(a)),
                             P(0.72 * math.cos(a), 0.72 * math.sin(a)), max(2, w))
        pygame.draw.circle(surf, (28, 30, 38), P(0, 0), r * 0.42)
        pygame.draw.arc(surf, color, (*P(-0.42, -0.05), r * 0.84, r * 0.84), -1.1, 1.1, max(2, w))
        pygame.draw.circle(surf, (255, 90, 55), P(0, 0), r * 0.12)
        pygame.draw.line(surf, (90, 95, 110), P(-0.12, 0.4), P(0.12, 0.68), max(1, w))
        return
    if kind == "burnstrip":                       # горящая полоса земли
        pygame.draw.rect(surf, (38, 32, 34), (*P(-0.62, 0.18), r * 1.24, r * 0.3), border_radius=3)
        for u in (-0.38, 0.0, 0.38):
            pygame.draw.polygon(surf, (255, 150, 40), [P(u, 0.12), P(u + 0.18, 0.35), P(u, 0.1)])
            pygame.draw.polygon(surf, color, [P(u, 0.02), P(u + 0.12, 0.22), P(u - 0.04, 0.2)])
        return
    if kind == "lens":                            # линза и прожигающий луч
        pygame.draw.circle(surf, color, P(-0.12, -0.15), r * 0.36, max(2, w))
        pygame.draw.line(surf, color, P(0.14, 0.1), P(0.58, 0.5), max(2, w))
        pygame.draw.line(surf, (255, 220, 100), P(-0.38, 0.35), P(0.55, 0.35), max(1, w))
        pygame.draw.circle(surf, (255, 240, 160), P(-0.12, -0.15), r * 0.1)
        return
    if kind == "scorch":                          # выжженная земля и солнце
        pygame.draw.circle(surf, color, P(0, -0.25), r * 0.2, max(2, w))
        for k in range(8):
            a = k * math.pi / 4
            pygame.draw.line(surf, (255, 190, 80), P(0.3 * math.cos(a), -0.25 + 0.3 * math.sin(a)),
                             P(0.46 * math.cos(a), -0.25 + 0.46 * math.sin(a)), max(1, w))
        pygame.draw.lines(surf, color, False, [P(-0.55, 0.3), P(-0.2, 0.2), P(-0.05, 0.5),
                                                P(0.2, 0.22), P(0.55, 0.4)], max(2, w))
        return
    if kind == "flash":                           # вспышка
        for k in range(8):
            a = k * math.pi / 4
            pygame.draw.line(surf, (255, 245, 170), P(0.2 * math.cos(a), 0.2 * math.sin(a)),
                             P(0.7 * math.cos(a), 0.7 * math.sin(a)), max(2, w))
        pygame.draw.circle(surf, (255, 255, 225), P(0, 0), r * 0.2)
        pygame.draw.line(surf, (255, 255, 255), P(-0.8, 0.45), P(0.8, 0.45), max(1, w))
        return
    if kind == "rocket":                          # ракета с выхлопом
        pygame.draw.polygon(surf, color, [P(0, -0.68), P(0.24, -0.2), P(0.24, 0.3), P(-0.24, 0.3), P(-0.24, -0.2)])
        pygame.draw.polygon(surf, (70, 65, 75), [P(-0.24, 0.05), P(-0.52, 0.4), P(-0.24, 0.35)])
        pygame.draw.polygon(surf, (70, 65, 75), [P(0.24, 0.05), P(0.52, 0.4), P(0.24, 0.35)])
        pygame.draw.circle(surf, (180, 235, 255), P(0, -0.3), r * 0.1)
        pygame.draw.polygon(surf, (255, 210, 70), [P(-0.14, 0.32), P(0.14, 0.32), P(0, 0.68)])
        pygame.draw.polygon(surf, (255, 120, 40), [P(-0.08, 0.34), P(0.08, 0.34), P(0, 0.56)])
        return
    if kind == "heal_mobs":                       # лапа и крест: лечение мобов
        pygame.draw.ellipse(surf, color, (*P(-0.36, 0.05), r * 0.72, r * 0.5))
        for u in (-0.42, -0.14, 0.14, 0.42):
            pygame.draw.circle(surf, color, P(u, -0.28), r * 0.13)
        pygame.draw.line(surf, (245, 255, 235), P(0, -0.02), P(0, 0.28), max(2, w))
        pygame.draw.line(surf, (245, 255, 235), P(-0.14, 0.13), P(0.14, 0.13), max(2, w))
        return
    if kind == "holy_ground":                     # святая земля: круг, крест и лучи
        pygame.draw.ellipse(surf, color, (*P(-0.55, 0.15), r * 1.1, r * 0.45), max(2, w))
        pygame.draw.line(surf, color, P(0, -0.45), P(0, 0.05), max(2, w))
        pygame.draw.line(surf, color, P(-0.25, -0.2), P(0.25, -0.2), max(2, w))
        for u in (-0.45, 0.45):
            pygame.draw.line(surf, (255, 235, 120), P(u, -0.55), P(u, -0.35), max(1, w))
        return
    if kind == "blessing":                        # щит с крестом и искрой
        pygame.draw.polygon(surf, color, [P(0, -0.65), P(0.5, -0.35), P(0.35, 0.3), P(0, 0.62),
                                          P(-0.35, 0.3), P(-0.5, -0.35)])
        pygame.draw.line(surf, (255, 250, 210), P(0, -0.38), P(0, 0.28), max(2, w))
        pygame.draw.line(surf, (255, 250, 210), P(-0.2, -0.08), P(0.2, -0.08), max(2, w))
        pygame.draw.circle(surf, (255, 240, 120), P(0.45, -0.45), r * 0.1)
        return
    if kind == "redemption":                      # возврат урона: сердце в круге
        pygame.draw.arc(surf, color, (*P(-0.6, -0.6), r * 1.2, r * 1.2), 0.7, 5.8, max(2, w))
        pygame.draw.polygon(surf, color, [P(0.45, -0.65), P(0.75, -0.35), P(0.35, -0.25)])
        pygame.draw.circle(surf, color, P(-0.15, -0.05), r * 0.17)
        pygame.draw.circle(surf, color, P(0.15, -0.05), r * 0.17)
        pygame.draw.polygon(surf, color, [P(-0.33, 0.02), P(0.33, 0.02), P(0, 0.42)])
        return
    if kind == "seal_shop":                       # замок на магазине
        pygame.draw.rect(surf, color, (*P(-0.42, -0.1), r * 0.84, r * 0.68), border_radius=5)
        pygame.draw.arc(surf, color, (*P(-0.32, -0.65), r * 0.64, r * 0.7), 0, math.pi, max(3, w))
        pygame.draw.circle(surf, (25, 25, 32), P(0, 0.2), r * 0.12)
        pygame.draw.line(surf, (25, 25, 32), P(0, 0.2), P(0, 0.42), max(2, w))
        return
    if kind == "dome":                            # купол
        pygame.draw.arc(surf, color, (*P(-0.62, -0.3), r * 1.24, r * 1.24), 0, math.pi, max(2, w))
        pygame.draw.line(surf, color, P(-0.62, 0.32), P(0.62, 0.32), max(2, w))
        pygame.draw.line(surf, (255, 235, 160), P(-0.3, 0.05), P(-0.3, 0.3), max(1, w))
        pygame.draw.line(surf, (255, 235, 160), P(0.3, 0.05), P(0.3, 0.3), max(1, w))
        return
    if kind == "guard_aura":                      # щит и аура
        pygame.draw.polygon(surf, color, [P(0, -0.58), P(0.35, -0.35), P(0.28, 0.25), P(0, 0.55),
                                          P(-0.28, 0.25), P(-0.35, -0.35)])
        for rr in (0.55, 0.72):
            pygame.draw.arc(surf, color, (*P(-rr, -rr), r * 2 * rr, r * 2 * rr), 0.5, 2.6, max(1, w))
        return
    if kind == "oath":                            # скрещённые клинки и печать
        pygame.draw.line(surf, color, P(-0.55, -0.5), P(0.5, 0.45), max(2, w))
        pygame.draw.line(surf, color, P(0.55, -0.5), P(-0.5, 0.45), max(2, w))
        pygame.draw.polygon(surf, color, [P(-0.55, -0.5), P(-0.7, -0.35), P(-0.35, -0.35)])
        pygame.draw.polygon(surf, color, [P(0.55, -0.5), P(0.7, -0.35), P(0.35, -0.35)])
        pygame.draw.circle(surf, (255, 225, 130), P(0, 0), r * 0.14, max(2, w))
        return

    if kind == "wrath":                           # клинок в пламени гнева
        pygame.draw.line(surf, color, P(0, -0.62), P(0, 0.28), max(2, w))
        pygame.draw.polygon(surf, color, [P(0, -0.72), P(0.16, -0.5), P(0, -0.35), P(-0.16, -0.5)])
        pygame.draw.line(surf, color, P(-0.32, 0.18), P(0.32, 0.18), max(2, w))
        pygame.draw.polygon(surf, (255, 150, 50), [P(-0.38, 0.3), P(-0.12, 0.58), P(0, 0.38),
                                                   P(0.14, 0.62), P(0.38, 0.3)])
        return
    if kind == "judgement":                       # весы правосудия
        pygame.draw.line(surf, color, P(0, -0.55), P(0, 0.5), max(2, w))
        pygame.draw.line(surf, color, P(-0.58, -0.35), P(0.58, -0.35), max(2, w))
        pygame.draw.line(surf, color, P(-0.58, -0.35), P(-0.72, 0.12), max(2, w))
        pygame.draw.line(surf, color, P(0.58, -0.35), P(0.72, 0.12), max(2, w))
        pygame.draw.arc(surf, color, (*P(-0.9, 0.0), r * 0.4, r * 0.3), 0, math.pi, max(2, w))
        pygame.draw.arc(surf, color, (*P(0.5, 0.0), r * 0.4, r * 0.3), 0, math.pi, max(2, w))
        return
    if kind == "blessed_blade":                   # меч с нимбом
        pygame.draw.line(surf, (255, 245, 180), P(0, -0.55), P(0, 0.35), max(2, w))
        pygame.draw.polygon(surf, (255, 245, 180), [P(0, -0.68), P(0.12, -0.48), P(-0.12, -0.48)])
        pygame.draw.line(surf, color, P(-0.3, 0.3), P(0.3, 0.3), max(2, w))
        pygame.draw.arc(surf, color, (*P(-0.42, -0.72), r * 0.84, r * 0.3), 0, math.pi, max(2, w))
        pygame.draw.circle(surf, (255, 240, 140), P(0, -0.6), r * 0.07)
        return
    if kind == "trial":                           # рывок с мечом
        pygame.draw.line(surf, color, P(-0.1, -0.5), P(0.4, 0.3), max(2, w))
        pygame.draw.polygon(surf, color, [P(-0.1, -0.62), P(0.06, -0.38), P(-0.24, -0.3)])
        for y in (-0.2, 0.1, 0.4):
            pygame.draw.line(surf, (255, 220, 120), P(-0.65, y), P(-0.28, y), max(1, w))
        return
    if kind == "teleport":                        # два портала и стрелка
        pygame.draw.arc(surf, color, (*P(-0.7, -0.55), r * 0.5, r * 1.0), -1.2, 1.2, max(2, w))
        pygame.draw.arc(surf, color, (*P(0.2, -0.55), r * 0.5, r * 1.0), 1.9, 4.3, max(2, w))
        pygame.draw.line(surf, color, P(-0.25, 0), P(0.25, 0), max(2, w))
        pygame.draw.polygon(surf, color, [P(0.38, 0), P(0.12, -0.16), P(0.12, 0.16)])
        return
    if kind == "shopsteal":                       # сумка и вихрь
        pygame.draw.polygon(surf, color, [P(-0.3, -0.2), P(0.3, -0.2), P(0.42, 0.45), P(-0.42, 0.45)])
        pygame.draw.arc(surf, color, (*P(-0.22, -0.55), r * 0.44, r * 0.5), 0, math.pi, max(2, w))
        for y in (-0.55, -0.35):
            pygame.draw.arc(surf, (255, 220, 100), (*P(0.25, y), r * 0.4, r * 0.22), 2.6, 5.8, max(1, w))
        return
    if kind == "overclock":                       # часы со стрелками скорости
        pygame.draw.circle(surf, color, P(0, 0), r * 0.4, max(2, w))
        pygame.draw.line(surf, color, P(0, 0), P(0, -0.28), max(2, w))
        pygame.draw.line(surf, color, P(0, 0), P(0.22, 0.12), max(2, w))
        for y in (-0.35, 0, 0.35):
            pygame.draw.line(surf, (255, 220, 100), P(-0.7, y), P(-0.48, y), max(1, w))
        return
    if kind == "gust":                            # порыв ветра
        for y in (-0.42, 0.0, 0.42):
            pygame.draw.arc(surf, color, (*P(-0.7, y - 0.22), r * 1.2, r * 0.42), 0.2, 2.9, max(2, w))
            pygame.draw.line(surf, color, P(0.3, y), P(0.62, y), max(2, w))
            pygame.draw.polygon(surf, color, [P(0.75, y), P(0.55, y - 0.12), P(0.55, y + 0.12)])
        return

    if kind == "homing":                          # пуля с поворотом к цели
        pygame.draw.arc(surf, color, (*P(-0.6, -0.45), r * 1.2, r * 0.9), 0.6, 3.5, max(2, w))
        pygame.draw.polygon(surf, color, [P(0.55, -0.55), P(0.75, -0.35), P(0.45, -0.25)])
        pygame.draw.circle(surf, color, P(-0.15, 0.15), r * 0.14)
        pygame.draw.circle(surf, (255, 240, 150), P(-0.15, 0.15), r * 0.06)
        return
    if kind == "chain":                           # молния и звенья
        pygame.draw.polygon(surf, color, [P(-0.15, -0.65), P(0.15, -0.65), P(-0.02, -0.08),
                                          P(0.22, -0.08), P(-0.1, 0.65), P(0.02, 0.08), P(-0.22, 0.08)])
        pygame.draw.arc(surf, color, (*P(-0.7, -0.2), r * 0.45, r * 0.35), 1.4, 4.7, max(1, w))
        pygame.draw.arc(surf, color, (*P(0.25, -0.2), r * 0.45, r * 0.35), 1.4, 4.7, max(1, w))
        return
    if kind == "static":                          # искра-разряд
        pygame.draw.circle(surf, color, P(0, 0), r * 0.12)
        for k in range(6):
            a = k * math.pi / 3
            pygame.draw.line(surf, color, P(0.2 * math.cos(a), 0.2 * math.sin(a)),
                             P(0.62 * math.cos(a), 0.62 * math.sin(a)), max(1, w))
            pygame.draw.line(surf, color, P(0.4 * math.cos(a + 0.3), 0.4 * math.sin(a + 0.3)),
                             P(0.55 * math.cos(a + 0.3), 0.55 * math.sin(a + 0.3)), max(1, w))
        return
    if kind == "fog":                             # туман: полосы
        for y, ww in ((-0.3, 0.85), (0.0, 1.0), (0.3, 0.7)):
            pygame.draw.arc(surf, color, (*P(-ww / 2, y - 0.22), r * ww, r * 0.4), 0.1, 3.0, max(2, w))
        return
    if kind == "haze":                            # дымка: волнистые линии
        for u in (-0.4, 0.0, 0.4):
            pygame.draw.arc(surf, color, (*P(u - 0.2, -0.55), r * 0.4, r * 0.5), 2.7, 6.0, max(2, w))
            pygame.draw.arc(surf, color, (*P(u - 0.2, 0.0), r * 0.4, r * 0.5), 2.7, 6.0, max(2, w))
        return
    if kind == "mirage":                          # двойник-мираж
        pygame.draw.circle(surf, (120, 150, 200), P(-0.2, -0.25), r * 0.22, max(1, w))
        pygame.draw.polygon(surf, (120, 150, 200), [P(-0.55, 0.55), P(-0.2, -0.05), P(0.15, 0.55)], max(1, w))
        pygame.draw.circle(surf, color, P(0.22, -0.25), r * 0.22)
        pygame.draw.polygon(surf, color, [P(-0.15, 0.55), P(0.22, -0.05), P(0.58, 0.55)])
        return
    if kind == "cloudwall":                       # облачная стена
        for u, v, rr in ((-0.34, -0.3, 0.2), (0, -0.42, 0.26), (0.34, -0.3, 0.2)):
            pygame.draw.circle(surf, color, P(u, v), r * rr)
        pygame.draw.rect(surf, color, (*P(-0.5, -0.3), r * 1.0, r * 0.55), border_radius=4)
        for y in (-0.05, 0.22):
            pygame.draw.line(surf, (40, 45, 65), P(-0.4, y), P(0.4, y), max(1, w))
        return
    if kind == "tornado":                         # воронка смерча
        for i, (u, ww) in enumerate(((-0.55, 0.45), (-0.25, 0.7), (0.05, 0.95), (0.35, 0.55))):
            pygame.draw.ellipse(surf, color, (*P(-ww / 2, u), r * ww, r * 0.18), max(1, w))
        pygame.draw.line(surf, color, P(0, -0.35), P(0, 0.45), max(1, w))
        return
    if kind == "airpit":                          # восходящий вихрь
        pygame.draw.arc(surf, color, (*P(-0.45, -0.55), r * 0.9, r * 0.9), 0.2, 5.5, max(2, w))
        pygame.draw.arc(surf, color, (*P(-0.25, -0.25), r * 0.5, r * 0.5), 3.0, 6.1, max(1, w))
        pygame.draw.polygon(surf, color, [P(0, -0.7), P(-0.15, -0.45), P(0.15, -0.45)])
        return
    if kind == "bulletvortex":                    # пули по орбите
        pygame.draw.circle(surf, color, P(0, 0), r * 0.42, max(1, w))
        for k in range(3):
            a = -math.pi / 2 + k * 2 * math.pi / 3
            pygame.draw.circle(surf, color, P(0.42 * math.cos(a), 0.42 * math.sin(a)), r * 0.1)
        return
    if kind == "updraft":                         # восходящий поток
        for u in (-0.35, 0.0, 0.35):
            pygame.draw.line(surf, (255, 220, 100), P(u, 0.45), P(u, -0.3), max(1, w))
            pygame.draw.polygon(surf, color, [P(u, -0.6), P(u - 0.14, -0.3), P(u + 0.14, -0.3)])
        return

    if kind == "backstab":                        # кинжал за спиной
        pygame.draw.line(surf, (235, 235, 245), P(-0.35, 0.55), P(0.5, -0.55), max(2, w))
        pygame.draw.polygon(surf, (235, 235, 245), [P(0.6, -0.7), P(0.35, -0.45), P(0.5, -0.3)])
        pygame.draw.line(surf, color, P(-0.45, 0.35), P(-0.2, 0.6), max(2, w))
        pygame.draw.arc(surf, color, (*P(-0.65, -0.5), r * 0.9, r * 1.1), 0.8, 2.8, max(1, w))
        return
    if kind == "damage_steal":                    # коготь забирает силу
        pygame.draw.circle(surf, (235, 90, 100), P(0.15, -0.15), r * 0.24)
        pygame.draw.line(surf, color, P(-0.55, 0.55), P(0.05, -0.05), max(2, w))
        for u in (-0.45, -0.25, -0.05):
            pygame.draw.line(surf, color, P(u, 0.55), P(u + 0.28, 0.05), max(1, w))
        pygame.draw.arc(surf, color, (*P(-0.65, 0.1), r * 0.7, r * 0.6), 2.8, 5.9, max(1, w))
        return
    if kind == "bone_cage":                       # клетка из костей
        for u in (-0.35, 0.0, 0.35):
            pygame.draw.arc(surf, color, (*P(u - 0.18, -0.45), r * 0.36, r * 0.9), 1.5, 4.8, max(2, w))
        pygame.draw.arc(surf, color, (*P(-0.5, 0.25), r * 1.0, r * 0.35), 0, math.pi, max(2, w))
        pygame.draw.circle(surf, color, P(0, -0.25), r * 0.18)
        pygame.draw.circle(surf, (30, 30, 38), P(-0.07, -0.28), r * 0.04)
        pygame.draw.circle(surf, (30, 30, 38), P(0.07, -0.28), r * 0.04)
        return
    if kind == "raise_mob":                       # рука поднимает мертвеца
        pygame.draw.arc(surf, color, (*P(-0.5, -0.55), r * 0.9, r * 0.9), 0.4, 2.8, max(2, w))
        for u in (-0.4, -0.18, 0.04):
            pygame.draw.line(surf, color, P(u, 0.1), P(u, 0.55), max(2, w))
        pygame.draw.circle(surf, color, P(0.35, -0.35), r * 0.2)
        pygame.draw.circle(surf, (30, 30, 38), P(0.28, -0.38), r * 0.04)
        pygame.draw.circle(surf, (30, 30, 38), P(0.42, -0.38), r * 0.04)
        return
    if kind == "regen":                           # волна и сердце
        for y in (-0.3, 0.0, 0.3):
            pygame.draw.arc(surf, color, (*P(-0.55, y - 0.18), r * 1.1, r * 0.36), 0.2, 2.9, max(2, w))
        pygame.draw.circle(surf, (235, 110, 120), P(-0.12, -0.18), r * 0.15)
        pygame.draw.circle(surf, (235, 110, 120), P(0.12, -0.18), r * 0.15)
        pygame.draw.polygon(surf, (235, 110, 120), [P(-0.27, -0.12), P(0.27, -0.12), P(0, 0.18)])
        return
    if kind == "wave":                            # большая волна
        pygame.draw.arc(surf, color, (*P(-0.65, -0.5), r * 1.3, r * 1.25), 2.7, 6.1, max(3, w))
        pygame.draw.arc(surf, color, (*P(-0.4, 0.1), r * 0.9, r * 0.6), 0.0, 3.1, max(2, w))
        pygame.draw.circle(surf, (180, 240, 255), P(0.35, -0.2), r * 0.1)
        return
    if kind == "ebb":                             # отлив: волна и стрелка назад
        pygame.draw.arc(surf, color, (*P(-0.55, -0.3), r * 1.1, r * 0.8), 2.8, 6.0, max(2, w))
        pygame.draw.line(surf, color, P(-0.6, 0.3), P(0.55, 0.3), max(2, w))
        pygame.draw.polygon(surf, color, [P(-0.7, 0.3), P(-0.45, 0.16), P(-0.45, 0.44)])
        return
    if kind == "anchor":                          # якорь
        pygame.draw.line(surf, color, P(0, -0.55), P(0, 0.5), max(2, w))
        pygame.draw.circle(surf, color, P(0, -0.58), r * 0.1)
        pygame.draw.line(surf, color, P(-0.35, -0.3), P(0.35, -0.3), max(2, w))
        pygame.draw.arc(surf, color, (*P(-0.55, 0.0), r * 1.1, r * 0.7), 0, math.pi, max(2, w))
        return
    if kind == "tentacle":                        # щупальце
        pygame.draw.arc(surf, color, (*P(-0.65, -0.55), r * 1.1, r * 1.3), 0.4, 3.0, max(3, w))
        pygame.draw.arc(surf, color, (*P(-0.15, -0.25), r * 0.7, r * 0.9), 2.8, 5.7, max(2, w))
        for u, v in ((-0.15, 0.1), (0.1, 0.35), (0.3, 0.55)):
            pygame.draw.circle(surf, (235, 245, 255), P(u, v), r * 0.06)
        return
    if kind == "pressure":                        # давление глубины: стрелки внутрь
        pygame.draw.circle(surf, color, P(0, 0), r * 0.16)
        for k in range(4):
            a = k * math.pi / 2
            ux, uy = math.cos(a), math.sin(a)
            pygame.draw.line(surf, color, P(0.72 * ux, 0.72 * uy), P(0.34 * ux, 0.34 * uy), max(2, w))
            pygame.draw.polygon(surf, color, [P(0.28 * ux, 0.28 * uy),
                                              P(0.45 * ux - 0.12 * uy, 0.45 * uy + 0.12 * ux),
                                              P(0.45 * ux + 0.12 * uy, 0.45 * uy - 0.12 * ux)])
        pygame.draw.circle(surf, (255, 225, 120), P(0, 0), r * 0.07)
        return
    if kind == "dive":                            # погружение вниз
        pygame.draw.polygon(surf, color, [P(0, 0.6), P(-0.3, 0.1), P(-0.1, 0.1), P(-0.1, -0.55),
                                          P(0.1, -0.55), P(0.1, 0.1), P(0.3, 0.1)])
        for y in (0.35, 0.5):
            pygame.draw.arc(surf, (180, 230, 255), (*P(-0.6, y - 0.1), r * 0.5, r * 0.2), 0.2, 2.9, max(1, w - 1))
        return
    if kind == "spellsteal":                      # рука забирает руну
        pygame.draw.circle(surf, (255, 235, 120), P(0.15, -0.2), r * 0.22, max(2, w))
        for k in range(4):
            a = k * math.pi / 2 + math.pi / 4
            pygame.draw.line(surf, (255, 235, 120), P(0.15 + 0.25 * math.cos(a), -0.2 + 0.25 * math.sin(a)),
                             P(0.15 + 0.4 * math.cos(a), -0.2 + 0.4 * math.sin(a)), max(1, w))
        pygame.draw.line(surf, color, P(-0.6, 0.55), P(0.05, -0.05), max(2, w))
        for u in (-0.45, -0.2, 0.05):
            pygame.draw.line(surf, color, P(u, 0.55), P(u + 0.28, 0.0), max(1, w))
        return

    if kind == "harvest":                         # коса и зелёная душа
        pygame.draw.arc(surf, color, (*P(-0.1, -0.6), r * 1.1, r * 1.1), 0.2, 2.9, max(3, w))
        pygame.draw.line(surf, color, P(-0.5, 0.15), P(0.45, 0.55), max(2, w))
        pygame.draw.circle(surf, (120, 230, 140), P(0.35, 0.35), r * 0.16)
        pygame.draw.circle(surf, (235, 255, 230), P(0.35, 0.35), r * 0.06)
        return
    if kind == "evil_eye":                        # глаз с крюком-порчей
        pygame.draw.ellipse(surf, color, (*P(-0.6, -0.28), r * 1.0, r * 0.56), max(2, w))
        pygame.draw.circle(surf, color, P(-0.1, 0), r * 0.16)
        pygame.draw.circle(surf, (235, 70, 80), P(-0.1, 0), r * 0.07)
        pygame.draw.arc(surf, color, (*P(0.1, 0.15), r * 0.65, r * 0.55), 0.2, 2.7, max(2, w))
        pygame.draw.line(surf, color, P(0.65, 0.4), P(0.65, 0.7), max(1, w))
        return
    if kind == "mark":                            # метка-прицел
        pygame.draw.circle(surf, color, P(0, 0), r * 0.38, max(2, w))
        pygame.draw.circle(surf, color, P(0, 0), r * 0.12)
        for k in range(4):
            a = k * math.pi / 2
            pygame.draw.line(surf, color, P(0.48 * math.cos(a), 0.48 * math.sin(a)),
                             P(0.68 * math.cos(a), 0.68 * math.sin(a)), max(2, w))
        return
    if kind == "cauldron":                        # котёл с зельем
        pygame.draw.arc(surf, color, (*P(-0.55, -0.2), r * 1.1, r * 0.9), math.pi, 2 * math.pi, max(3, w))
        pygame.draw.line(surf, color, P(-0.55, 0.0), P(-0.4, 0.45), max(2, w))
        pygame.draw.line(surf, color, P(0.55, 0.0), P(0.4, 0.45), max(2, w))
        pygame.draw.line(surf, color, P(-0.4, 0.45), P(0.4, 0.45), max(2, w))
        pygame.draw.circle(surf, (130, 230, 150), P(-0.15, -0.2), r * 0.1)
        pygame.draw.circle(surf, (130, 230, 150), P(0.16, -0.3), r * 0.07)
        return
    if kind == "biome_wall":                      # стена с трещинами и лианой
        pygame.draw.rect(surf, color, (*P(-0.5, -0.4), r * 1.0, r * 0.8), border_radius=3)
        for y in (-0.18, 0.05, 0.26):
            pygame.draw.line(surf, (30, 35, 30), P(-0.42, y), P(0.42, y), max(1, w))
        pygame.draw.lines(surf, (110, 210, 120), False, [P(-0.2, 0.4), P(-0.3, 0.1), P(-0.1, -0.1)], max(1, w))
        return
    if kind == "thorns":                          # колючая лоза
        pygame.draw.lines(surf, color, False, [P(-0.55, 0.45), P(-0.25, 0.05), P(0.05, 0.2),
                                                P(0.35, -0.2), P(0.55, -0.5)], max(3, w))
        for u, v in ((-0.35, 0.22), (-0.12, 0.05), (0.2, 0.02), (0.42, -0.3)):
            pygame.draw.polygon(surf, color, [P(u, v), P(u + 0.12, v - 0.1), P(u + 0.02, v + 0.12)])
        return
    if kind == "shards":                          # пуля дробится
        pygame.draw.circle(surf, color, P(-0.45, 0.1), r * 0.12)
        for u, v in ((0.05, -0.45), (0.4, -0.15), (0.18, 0.42)):
            pygame.draw.polygon(surf, color, [P(u, v - 0.18), P(u + 0.18, v), P(u, v + 0.18), P(u - 0.14, v)])
        return
    if kind == "druze":                           # кристаллический друз
        pygame.draw.polygon(surf, color, [P(0, -0.65), P(0.3, -0.1), P(0.15, 0.55), P(-0.15, 0.55), P(-0.3, -0.1)])
        pygame.draw.polygon(surf, (180, 240, 255), [P(0, -0.65), P(0.12, -0.1), P(0, 0.2), P(-0.12, -0.1)])
        pygame.draw.line(surf, (255, 255, 255), P(0, -0.45), P(0, 0.1), max(1, w))
        return
    if kind == "hawk":                            # ястреб в полёте
        pygame.draw.polygon(surf, color, [P(0, -0.05), P(-0.65, -0.45), P(-0.3, 0.0), P(-0.12, 0.2)])
        pygame.draw.polygon(surf, color, [P(0, -0.05), P(0.65, -0.45), P(0.3, 0.0), P(0.12, 0.2)])
        pygame.draw.circle(surf, color, P(0, 0.02), r * 0.16)
        pygame.draw.polygon(surf, (255, 220, 100), [P(0.08, 0.0), P(0.3, 0.1), P(0.08, 0.16)])
        return
    if kind == "pelts":                           # шкура-броня
        pygame.draw.polygon(surf, color, [P(-0.5, -0.45), P(0.5, -0.45), P(0.42, 0.35),
                                          P(0.15, 0.55), P(0, 0.35), P(-0.15, 0.55), P(-0.42, 0.35)])
        for u in (-0.3, 0.0, 0.3):
            pygame.draw.line(surf, (70, 55, 40), P(u, -0.3), P(u, 0.25), max(1, w))
        return
    if kind == "alpha":                           # вожак: волк и звезда
        pygame.draw.circle(surf, color, P(0, 0.1), r * 0.36)
        pygame.draw.polygon(surf, color, [P(-0.42, -0.2), P(-0.2, 0.0), P(-0.45, 0.05)])
        pygame.draw.polygon(surf, color, [P(0.42, -0.2), P(0.2, 0.0), P(0.45, 0.05)])
        pygame.draw.circle(surf, (255, 230, 120), P(0.45, -0.5), r * 0.12)
        for k in range(4):
            a = k * math.pi / 2
            pygame.draw.line(surf, (255, 230, 120), P(0.45 + 0.16 * math.cos(a), -0.5 + 0.16 * math.sin(a)),
                             P(0.45 + 0.26 * math.cos(a), -0.5 + 0.26 * math.sin(a)), max(1, w))
        return

    if kind == "flare":                           # сигнальная ракета: хвост и вспышка
        pygame.draw.line(surf, (200, 120, 60), P(-0.45, 0.55), P(0.05, -0.05), max(2, w))
        pygame.draw.circle(surf, color, P(0.15, -0.2), r * 0.22)
        for k in range(8):
            a = k * math.pi / 4
            pygame.draw.line(surf, (255, 250, 220), P(0.15 + 0.3 * math.cos(a), -0.2 + 0.3 * math.sin(a)),
                             P(0.15 + 0.45 * math.cos(a), -0.2 + 0.45 * math.sin(a)), max(1, w // 2))
        return
    if kind == "triple":
        for v in (-0.5, 0, 0.5):
            pygame.draw.line(surf, color, P(-0.5, 0), P(0.55, v), w)
            pygame.draw.circle(surf, color, P(0.55, v), r * 0.12)
    elif kind == "shrink":
        pygame.draw.circle(surf, color, center, r * 0.6, 1)
        pygame.draw.circle(surf, color, center, r * 0.28)
    elif kind == "speed":
        for dx in (-0.35, 0.15):
            pygame.draw.lines(surf, color, False,
                              [P(dx, -0.4), P(dx + 0.35, 0), P(dx, 0.4)], w)
    elif kind == "wall":
        pygame.draw.rect(surf, (0, 0, 0), (*P(-0.2, -0.6), r * 0.2, r * 1.2))
        pygame.draw.rect(surf, color, (*P(0, -0.6), r * 0.2, r * 1.2))
        pygame.draw.rect(surf, (90, 40, 130), (*P(-0.2, -0.6), r * 0.4, r * 1.2), 1)
    elif kind == "rapid":
        for u in (-0.45, 0, 0.45):
            pygame.draw.circle(surf, color, P(u, 0), r * 0.15)
        pygame.draw.line(surf, color, P(-0.6, 0.35), P(0.6, 0.35), max(1, w // 2))
    elif kind == "fastshots":                     # пуля и полосы скорости
        pygame.draw.circle(surf, color, P(0.3, 0), r * 0.22)
        for dy, ln in ((-0.25, 0.45), (0, 0.65), (0.25, 0.45)):
            pygame.draw.line(surf, color, P(0.05 - ln, dy), P(0.0, dy), max(1, w - 1))
    elif kind == "slowfoe":                       # песочные часы
        pygame.draw.polygon(surf, color, [P(-0.4, -0.55), P(0.4, -0.55), P(0, 0)])
        pygame.draw.polygon(surf, color, [P(-0.4, 0.55), P(0.4, 0.55), P(0, 0)], 2)
    elif kind == "shield":
        pygame.draw.polygon(surf, color, [P(0, -0.6), P(0.5, -0.4), P(0.45, 0.15),
                                          P(0, 0.6), P(-0.45, 0.15), P(-0.5, -0.4)])
    elif kind == "heal":
        pygame.draw.rect(surf, color, (*P(-0.15, -0.55), r * 0.3, r * 1.1))
        pygame.draw.rect(surf, color, (*P(-0.55, -0.15), r * 1.1, r * 0.3))
    elif kind == "clones":
        pygame.draw.circle(surf, color, P(-0.2, -0.12), r * 0.32, 2)
        pygame.draw.circle(surf, color, P(0.2, 0.15), r * 0.32)
    elif kind == "wavy":
        pts = [P(-0.6 + i * 0.1, 0.3 * math.sin(i * 0.1 * 2 * math.pi / 0.6)) for i in range(13)]
        pygame.draw.lines(surf, color, False, pts, w)
    elif kind == "clearfoe":                      # пуля перечёркнута
        pygame.draw.circle(surf, color, center, r * 0.45, 2)
        pygame.draw.circle(surf, RED, center, r * 0.15)
        pygame.draw.line(surf, color, P(-0.32, 0.32), P(0.32, -0.32), w)
    elif kind == "foe_grow":                      # маленький шарик -> большой
        pygame.draw.circle(surf, color, P(-0.45, 0), r * 0.13)
        pygame.draw.line(surf, color, P(-0.28, 0), P(-0.05, 0), max(1, w // 2))
        pygame.draw.polygon(surf, color, [P(0.02, 0), P(-0.1, -0.1), P(-0.1, 0.1)])
        pygame.draw.circle(surf, color, P(0.3, 0), r * 0.3)
    elif kind == "foe_freeze":                    # снежинка
        for i in range(3):
            a = i * math.pi / 3
            dx, dy = 0.6 * math.cos(a), 0.6 * math.sin(a)
            pygame.draw.line(surf, color, P(-dx, -dy), P(dx, dy), w)
    elif kind == "foe_nofire":                    # пуля и красный крест
        pygame.draw.circle(surf, WHITE, center, r * 0.2)
        pygame.draw.line(surf, color, P(-0.45, -0.45), P(0.45, 0.45), w + 1)
        pygame.draw.line(surf, color, P(-0.45, 0.45), P(0.45, -0.45), w + 1)
    elif kind == "foe_noitems":                   # ячейка инвентаря, перечёркнутая
        pygame.draw.rect(surf, color, (*P(-0.4, -0.4), r * 0.8, r * 0.8), 2, border_radius=3)
        pygame.draw.circle(surf, WHITE, center, r * 0.14)
        pygame.draw.line(surf, color, P(-0.55, 0.55), P(0.55, -0.55), w + 1)
    elif kind == "cleanse":                       # галочка
        pygame.draw.lines(surf, color, False, [P(-0.45, 0.0), P(-0.12, 0.35), P(0.5, -0.4)], w + 1)
    elif kind == "invisible":                     # контур мага пунктиром
        for k in range(12):
            a = k * math.pi / 6
            if k % 2 == 0:
                pygame.draw.circle(surf, color, P(0.42 * math.cos(a), -0.05 + 0.42 * math.sin(a)), max(1, r * 0.07))
        pygame.draw.circle(surf, color, P(-0.14, -0.1), max(1, r * 0.08))
        pygame.draw.circle(surf, color, P(0.14, -0.1), max(1, r * 0.08))
    elif kind == "mobpeace":                      # белый флаг
        pygame.draw.line(surf, color, P(-0.35, -0.55), P(-0.35, 0.6), w)
        pygame.draw.polygon(surf, color, [P(-0.3, -0.55), P(0.5, -0.4), P(0.3, -0.18), P(0.5, 0.05),
                                          P(-0.3, 0.0)])
    elif kind == "mobswap":                       # моб и стрелка в сторону
        pygame.draw.circle(surf, MOB_IDLE_COLOR, P(-0.3, 0.05), r * 0.3)
        pygame.draw.circle(surf, (20, 20, 30), P(-0.38, -0.02), max(1, r * 0.06))
        pygame.draw.circle(surf, (20, 20, 30), P(-0.22, -0.02), max(1, r * 0.06))
        pygame.draw.line(surf, color, P(0.05, 0.05), P(0.5, 0.05), w)
        pygame.draw.polygon(surf, color, [P(0.62, 0.05), P(0.38, -0.18), P(0.38, 0.28)])
    elif kind == "beam":                          # звезда и длинный луч
        pygame.draw.line(surf, color, P(-0.35, 0.2), P(0.65, -0.25), w + 2)
        pygame.draw.line(surf, WHITE, P(-0.35, 0.2), P(0.65, -0.25), max(1, w // 2))
        for i in range(4):
            a = i * math.pi / 4
            pygame.draw.line(surf, color, P(-0.42 - 0.22 * math.cos(a), 0.22 - 0.22 * math.sin(a)),
                             P(-0.42 + 0.22 * math.cos(a), 0.22 + 0.22 * math.sin(a)), max(1, w // 2))
    elif kind == "bear":                          # морда медведя
        pygame.draw.circle(surf, color, P(-0.36, -0.36), r * 0.18)
        pygame.draw.circle(surf, color, P(0.36, -0.36), r * 0.18)
        pygame.draw.circle(surf, color, P(0, 0.02), r * 0.45)
        pygame.draw.circle(surf, (235, 210, 170), P(0, 0.18), r * 0.18)
        pygame.draw.circle(surf, (20, 16, 26), P(0, 0.12), max(2, r * 0.07))
        for u in (-0.17, 0.17):
            pygame.draw.circle(surf, (20, 16, 26), P(u, -0.08), max(2, r * 0.06))
    elif kind == "immune":                        # щит из коры
        pygame.draw.polygon(surf, color, [P(0, -0.5), P(0.42, -0.3), P(0.35, 0.2), P(0, 0.5),
                                          P(-0.35, 0.2), P(-0.42, -0.3)])
        for u in (-0.15, 0.15):
            pygame.draw.line(surf, (110, 75, 40), P(u, -0.35), P(u, 0.35), max(1, w // 2))
    elif kind == "sentries":                      # дерево и семя
        pygame.draw.rect(surf, (140, 95, 55), (*P(-0.08, 0.05), r * 0.16, r * 0.4))
        pygame.draw.circle(surf, color, P(0, -0.15), r * 0.36)
        pygame.draw.circle(surf, (230, 255, 160), P(0.42, -0.35), max(2, r * 0.1))
    elif kind == "firering":                      # кольцо огня
        pygame.draw.circle(surf, color, P(0, 0), r * 0.42, max(2, w))
        for k in range(8):
            a = k * math.pi / 4
            pygame.draw.circle(surf, (255, 220, 110), P(0.42 * math.cos(a), 0.42 * math.sin(a)), max(2, r * 0.07))
    elif kind == "zombies":                       # череп
        pygame.draw.circle(surf, color, P(0, -0.1), r * 0.42)
        pygame.draw.rect(surf, color, (*P(-0.22, 0.15), r * 0.44, r * 0.3))
        for u in (-0.16, 0.16):
            pygame.draw.circle(surf, (20, 16, 26), P(u, -0.12), max(2, r * 0.11))
    elif kind == "icewalk":                       # следы на льду
        for u, v in ((-0.4, 0.35), (-0.05, 0.0), (0.3, -0.35)):
            pygame.draw.polygon(surf, color, [P(u, v - 0.2), P(u + 0.14, v), P(u, v + 0.2), P(u - 0.14, v)])
    elif kind == "trees":                         # три ёлки в ряд
        for u in (-0.42, 0.0, 0.42):
            pygame.draw.polygon(surf, color, [P(u, -0.5), P(u + 0.2, 0.2), P(u - 0.2, 0.2)])
            pygame.draw.line(surf, (140, 95, 55), P(u, 0.2), P(u, 0.45), max(1, w // 2))
    elif kind == "lasso":                         # петля и верёвка
        pygame.draw.circle(surf, color, P(0.2, -0.15), r * 0.32, max(2, w - 1))
        pygame.draw.lines(surf, color, False, [P(-0.05, 0.1), P(-0.3, 0.3), P(-0.55, 0.25)], max(2, w - 1))
    elif kind == "foe_invert":                    # стрелки вверх и вниз
        pygame.draw.line(surf, color, P(-0.22, 0.55), P(-0.22, -0.45), w)
        pygame.draw.polygon(surf, color, [P(-0.22, -0.6), P(-0.42, -0.3), P(-0.02, -0.3)])
        pygame.draw.line(surf, color, P(0.22, -0.55), P(0.22, 0.45), w)
        pygame.draw.polygon(surf, color, [P(0.22, 0.6), P(0.42, 0.3), P(0.02, 0.3)])
    elif kind == "landswap":                      # две половины земли и стрелки навстречу
        pygame.draw.rect(surf, (110, 82, 50), (*P(-0.6, -0.42), r * 0.56, r * 0.84), border_radius=2)
        pygame.draw.rect(surf, (52, 96, 58), (*P(0.04, -0.42), r * 0.56, r * 0.84), border_radius=2)
        pygame.draw.line(surf, color, P(-0.42, -0.18), P(0.3, -0.18), w)
        pygame.draw.polygon(surf, color, [P(0.48, -0.18), P(0.26, -0.36), P(0.26, 0.0)])
        pygame.draw.line(surf, color, P(0.42, 0.2), P(-0.3, 0.2), w)
        pygame.draw.polygon(surf, color, [P(-0.48, 0.2), P(-0.26, 0.02), P(-0.26, 0.38)])
    elif kind == "firmground":                    # камень-плита под ногой, сверху — погасший огонёк
        pygame.draw.polygon(surf, color, [P(-0.6, 0.15), P(-0.2, -0.05), P(0.35, 0.0), P(0.6, 0.2),
                                          P(0.45, 0.5), P(-0.45, 0.5)])
        pygame.draw.line(surf, (90, 70, 45), P(-0.1, 0.05), P(0.0, 0.45), max(1, w // 2))
        pygame.draw.polygon(surf, (150, 120, 210), [P(0, -0.65), P(0.16, -0.32), P(0, -0.18), P(-0.16, -0.32)])
        pygame.draw.line(surf, (230, 90, 80), P(-0.3, -0.6), P(0.3, -0.12), max(2, w - 1))
    elif kind == "speedsteal":                    # шевроны скорости идут в руку (к магу)
        for dx in (0.25, -0.15):
            pygame.draw.lines(surf, color, False, [P(dx, -0.4), P(dx - 0.32, 0), P(dx, 0.4)], w)
        pygame.draw.circle(surf, (214, 150, 70), P(-0.52, 0), max(2, r * 0.14))
    elif kind == "quake":                         # трещина в земле и три волны толчков
        pygame.draw.lines(surf, color, False, [P(-0.55, 0.3), P(-0.2, 0.05), P(0.0, 0.35), P(0.25, 0.0),
                                               P(0.55, 0.25)], w)
        for u in (-0.35, 0.0, 0.35):
            pygame.draw.arc(surf, (240, 210, 150), (*P(u - 0.14, -0.62), r * 0.28, r * 0.28), 0.3, 2.84,
                            max(1, w // 2))
    elif kind == "watertrio":                     # три капли-выстрела
        for v in (-0.45, 0.0, 0.45):
            pygame.draw.polygon(surf, color, [P(0.0, v - 0.22), P(0.17, v + 0.1), P(-0.17, v + 0.1)])
            pygame.draw.line(surf, color, P(-0.45, v), P(-0.2, v), max(1, w - 1))
    elif kind == "acidrain":                      # туча и капли
        pygame.draw.circle(surf, color, P(-0.22, -0.3), r * 0.22)
        pygame.draw.circle(surf, color, P(0.1, -0.36), r * 0.28)
        pygame.draw.circle(surf, color, P(0.34, -0.24), r * 0.18)
        pygame.draw.rect(surf, color, (*P(-0.4, -0.25), r * 0.8, r * 0.22), border_radius=3)
        for u in (-0.3, 0.0, 0.3):
            pygame.draw.line(surf, color, P(u, 0.08), P(u - 0.05, 0.32), w)
            pygame.draw.circle(surf, color, P(u - 0.05, 0.42), max(1, r * 0.06))
    elif kind == "evasion":                       # силуэт и волны в стороны
        pygame.draw.circle(surf, color, P(0, -0.15), r * 0.22, 2)
        pygame.draw.arc(surf, color, (*P(-0.5, -0.55), r, r * 1.1), 0.6, 2.5, w)
        pygame.draw.arc(surf, color, (*P(-0.2, -0.55), r, r * 1.1), 0.6, 2.5, max(1, w - 1))
        pygame.draw.line(surf, color, P(0.3, 0.2), P(0.55, 0.45), w)
        pygame.draw.line(surf, color, P(0.55, 0.2), P(0.3, 0.45), w)
    elif kind == "foe_slow":                      # часы и стрелка вниз
        pygame.draw.circle(surf, color, P(-0.2, -0.12), r * 0.38, max(1, w))
        pygame.draw.line(surf, color, P(-0.2, -0.12), P(-0.2, -0.38), max(1, w))
        pygame.draw.line(surf, color, P(-0.2, -0.12), P(0.02, -0.02), max(1, w))
        pygame.draw.line(surf, color, P(0.38, -0.3), P(0.38, 0.38), w)
        pygame.draw.polygon(surf, color, [P(0.38, 0.55), P(0.22, 0.28), P(0.54, 0.28)])
    elif kind == "hex":                           # череп с глазом-порчей
        pygame.draw.circle(surf, color, P(0, -0.08), r * 0.4)
        pygame.draw.rect(surf, color, (*P(-0.22, 0.18), r * 0.44, r * 0.28))
        for u in (-0.16, 0.16):
            pygame.draw.circle(surf, (255, 230, 50), P(u, -0.12), max(2, r * 0.1))
        pygame.draw.line(surf, (20, 16, 26), P(-0.3, 0.45), P(0.3, 0.45), max(1, w // 2))
    elif kind == "ratesteal":                     # три пули и стрелка вверх
        for v in (-0.3, 0.0, 0.3):
            pygame.draw.rect(surf, color, (*P(-0.2, v - 0.08), r * 0.48, r * 0.14))
        pygame.draw.line(surf, color, P(-0.5, 0.45), P(-0.5, -0.45), w)
        pygame.draw.polygon(surf, color, [P(-0.5, -0.65), P(-0.68, -0.35), P(-0.32, -0.35)])
    elif kind == "shadowstep":                    # силуэт и след
        pygame.draw.circle(surf, (25, 22, 34), P(0, -0.2), r * 0.25)
        pygame.draw.polygon(surf, (25, 22, 34), [P(-0.32, 0.0), P(0.32, 0.0), P(0.18, 0.45), P(-0.18, 0.45)])
        for u in (-0.55, -0.35, -0.15):
            pygame.draw.circle(surf, color, P(u, 0.32), max(1, r * 0.05))
    elif kind == "whirlpool":                     # спираль
        pygame.draw.arc(surf, color, (*P(-0.5, -0.5), r, r), 0.2, 5.5, max(2, w))
        pygame.draw.circle(surf, color, P(0.05, 0.05), r * 0.12)
    elif kind == "napalm":                        # канистра и горящая лужа
        pygame.draw.polygon(surf, color, [P(-0.34, -0.55), P(0.34, -0.55), P(0.42, 0.0), P(0.28, 0.3),
                                          P(-0.28, 0.3), P(-0.42, 0.0)])
        pygame.draw.line(surf, (65, 55, 35), P(-0.18, -0.62), P(0.18, -0.62), max(2, w))
        pygame.draw.polygon(surf, (255, 210, 70), [P(0, 0.36), P(0.3, 0.58), P(0.12, 0.68),
                                                   P(-0.2, 0.64), P(-0.34, 0.52)])
        pygame.draw.circle(surf, (255, 120, 40), P(0, 0.52), r * 0.08)
    elif kind == "wolf":                          # морда волка
        pygame.draw.polygon(surf, color, [P(-0.55, -0.45), P(-0.25, -0.1), P(-0.55, 0.1)])
        pygame.draw.polygon(surf, color, [P(0.55, -0.45), P(0.25, -0.1), P(0.55, 0.1)])
        pygame.draw.circle(surf, color, P(0, 0.05), r * 0.38)
        for u in (-0.14, 0.14):
            pygame.draw.circle(surf, (255, 220, 70), P(u, -0.02), max(2, r * 0.07))
    elif kind == "cloud":                         # туча и молния
        for u, v, rr in ((-0.28, -0.25, 0.22), (0, -0.38, 0.3), (0.3, -0.22, 0.2)):
            pygame.draw.circle(surf, color, P(u, v), r * rr)
        pygame.draw.rect(surf, color, (*P(-0.4, -0.28), r * 0.8, r * 0.24), border_radius=3)
        pygame.draw.polygon(surf, (255, 230, 80), [P(0.05, 0.05), P(-0.12, 0.38), P(0.02, 0.38), P(-0.06, 0.62), P(0.22, 0.24), P(0.06, 0.24)])
    elif kind == "boots":                         # сапог
        pygame.draw.polygon(surf, color, [P(-0.3, -0.55), P(0.05, -0.55), P(0.05, 0.1), P(0.55, 0.22),
                                          P(0.55, 0.45), P(-0.3, 0.45)])
        pygame.draw.line(surf, (90, 60, 35), P(-0.3, 0.32), P(0.55, 0.32), max(1, w // 2))   # подошва
        pygame.draw.line(surf, (255, 235, 200), P(-0.3, -0.38), P(0.05, -0.38), max(1, w // 2))
    elif kind == "armor":                         # нагрудник
        pygame.draw.polygon(surf, color, [P(-0.5, -0.45), P(-0.18, -0.55), P(0, -0.35), P(0.18, -0.55),
                                          P(0.5, -0.45), P(0.38, 0.0), P(0.3, 0.5), P(-0.3, 0.5), P(-0.38, 0.0)])
        pygame.draw.line(surf, (90, 100, 120), P(0, -0.3), P(0, 0.45), max(1, w // 2))
        pygame.draw.line(surf, (90, 100, 120), P(-0.3, 0.05), P(0.3, 0.05), max(1, w // 2))
    elif kind == "gun":                           # автомат: ствол, корпус, магазин, приклад
        pygame.draw.rect(surf, color, (*P(-0.35, -0.2), r * 0.6, r * 0.25))
        pygame.draw.line(surf, color, P(0.2, -0.1), P(0.62, -0.1), max(2, w - 1))
        pygame.draw.polygon(surf, color, [P(-0.35, -0.2), P(-0.62, -0.1), P(-0.62, 0.15), P(-0.35, 0.05)])
        pygame.draw.polygon(surf, color, [P(-0.05, 0.05), P(0.12, 0.05), P(0.2, 0.5), P(0.03, 0.5)])
        pygame.draw.line(surf, (255, 160, 60), P(0.66, -0.1), P(0.75, -0.1), max(1, w // 2))     # вспышка
    elif kind == "sword":                         # меч вверх: клинок, гарда, рукоять
        pygame.draw.polygon(surf, color, [P(0, -0.65), P(0.1, -0.5), P(0.1, 0.2), P(-0.1, 0.2), P(-0.1, -0.5)])
        pygame.draw.line(surf, (200, 160, 70), P(-0.32, 0.22), P(0.32, 0.22), w)
        pygame.draw.line(surf, (140, 95, 55), P(0, 0.25), P(0, 0.55), w)
        pygame.draw.circle(surf, (200, 160, 70), P(0, 0.6), max(2, r * 0.08))
    else:
        # Уникальный значок: 5×5 руна из битов crc32 — у каждого артефакта свой рисунок.
        bits = zlib.crc32(kind.encode("utf-8"))
        cell = r * 0.20
        for yy in range(5):
            for xx in range(5):
                if bits & (1 << (yy * 5 + xx)):
                    c = P((xx - 2) * 0.24, (yy - 2) * 0.24)
                    pygame.draw.rect(surf, color, (c[0] - cell / 2, c[1] - cell / 2, cell, cell),
                                     border_radius=max(1, int(cell / 3)))
        pygame.draw.circle(surf, color, P(0, 0), r * 0.08)
