"""Ветер (набор кастов): поток «Попутного ветра», поводок «Воздушной петли», ястреб и его молния.

Всё из снимка: winds, players[].tether, summons (kind "hawk": dest, zap). Без polygon/smoothscale.
"""
import math

import pygame

from pathlib import Path

from . import INK, halo
from .light import _bolt

EAGLE_FILE = Path(__file__).resolve().parents[2] / "assets" / "sprites" / "eagle.png"
EAGLE_SIZE = 54                  # орёл на поле, пикс (размах крыльев)
EAGLE_ORBIT = 34                 # кружит над точкой по кругу такого радиуса
EAGLE_PERIOD = 3.2               # …за столько секунд круг
_eagle = {}

AIR = (215, 245, 255)
LOOP = (170, 225, 255)
HAWK_BOLT = (190, 225, 255)
WHITE = (255, 255, 255)


def draw_wind(surf, w, time):
    """Полоса потока: края и бегущие по ветру штрихи-шевроны (по ним видно, куда дует)."""
    x0, y0, ang, length, width = w["x"], w["y"], w["ang"], w["len"], w["w"]
    fade = min(1.0, w["life"] / 0.6, (w["total"] - w["life"]) / 0.3 + 0.2)
    dx, dy = math.cos(ang), math.sin(ang)
    nx, ny = -dy, dx
    layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    a_edge = int(90 * fade)
    for side in (-1, 1):                          # края полосы
        sx, sy = x0 + nx * width / 2 * side, y0 + ny * width / 2 * side
        pygame.draw.line(layer, (*AIR, a_edge), (int(sx), int(sy)),
                         (int(sx + dx * length), int(sy + dy * length)), 2)
    lanes = 5
    gap = 70
    for i in range(lanes):                        # штрихи бегут по ветру
        off = (i - (lanes - 1) / 2) * width / lanes
        shift = (time * 260 + i * 23) % gap
        t = shift
        while t < length:
            cx, cy = x0 + dx * t + nx * off, y0 + dy * t + ny * off
            k = 1.0 - abs(t / length - 0.5) * 1.4
            a = int(170 * fade * max(0.15, k))
            tail = 22
            pygame.draw.line(layer, (*AIR, a), (int(cx - dx * tail), int(cy - dy * tail)), (int(cx), int(cy)), 2)
            for s in (-1, 1):                     # шеврон на конце штриха
                hx = cx - dx * 7 + nx * 5 * s
                hy = cy - dy * 7 + ny * 5 * s
                pygame.draw.line(layer, (*WHITE, a), (int(hx), int(hy)), (int(cx), int(cy)), 2)
            t += gap
    surf.blit(layer, (0, 0))


def leash_points(a, b, length, n=12):
    """Поводок от a до b длиной length: прямой, если натянут; иначе провисает дугой (вниз экрана)."""
    ax, ay = a
    bx, by = b
    d = math.hypot(bx - ax, by - ay)
    slack = max(0.0, length - d)
    sag = min(60.0, math.sqrt(slack * max(d, 20.0)) * 0.6)    # прогиб растёт с запасом длины
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append((int(ax + (bx - ax) * t), int(ay + (by - ay) * t + sag * 4 * t * (1 - t))))
    return pts


def draw_tether(surf, p, color, time):
    """«Воздушная петля»: точка-якорь, сжимающийся круг и поводок к пойманному."""
    x, y, r = p["tether"]
    pos = (int(x), int(y))
    layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(layer, (*LOOP, 40), pos, int(r))
    n = 28                                        # круг — бегущим пунктиром (крутится)
    for i in range(n):
        if i % 2:
            continue
        a0 = i * 2 * math.pi / n + time * 1.5
        a1 = a0 + math.pi / n
        p0 = (x + math.cos(a0) * r, y + math.sin(a0) * r)
        p1 = (x + math.cos(a1) * r, y + math.sin(a1) * r)
        pygame.draw.line(layer, (*LOOP, 200), (int(p0[0]), int(p0[1])), (int(p1[0]), int(p1[1])), 2)
    surf.blit(layer, (0, 0))
    pts = leash_points(pos, (p["x"], p["y"]), r)    # поводок длиной r: ближе — провисает, у края — натянут
    pygame.draw.lines(surf, INK, False, pts, 5)
    pygame.draw.lines(surf, color, False, pts, 3)
    pygame.draw.lines(surf, WHITE, False, pts, 1)
    pygame.draw.circle(surf, INK, pos, 8)
    pygame.draw.circle(surf, LOOP, pos, 6)
    pygame.draw.circle(surf, WHITE, pos, 3)


def _eagle_img(deg, wing):
    """Орёл, повёрнутый на deg (шаг 10°), крылья «дышат» — ширина × wing (шаг 0.04). Без сглаживания."""
    key = (int(deg) // 10 * 10 % 360, round(wing / 0.04) * 0.04)
    if key not in _eagle:
        if "base" not in _eagle:
            try:
                img = pygame.image.load(str(EAGLE_FILE))
                if pygame.display.get_surface() is not None:
                    img = img.convert_alpha()
            except (pygame.error, FileNotFoundError):
                img = None
            _eagle["base"] = img
        base = _eagle["base"]
        if base is None:
            return None
        w = max(8, int(EAGLE_SIZE * key[1]))
        img = pygame.transform.scale(base, (w, EAGLE_SIZE))
        _eagle[key] = pygame.transform.rotate(img, key[0])
    return _eagle[key]


def eagle_pos(sm, time):
    """Где орёл сейчас (кружит над точкой) и куда летит (угол, рад). Летит в новую точку — прямо к ней."""
    x, y = sm["x"], sm["y"]
    if sm.get("dest"):
        return (x, y), math.atan2(sm["dest"][1] - y, sm["dest"][0] - x)
    phase = time * 2 * math.pi / EAGLE_PERIOD + (sm.get("id") or 0) * 1.7
    pos = (x + math.cos(phase) * EAGLE_ORBIT, y + math.sin(phase) * EAGLE_ORBIT)
    return pos, phase + math.pi / 2                 # по касательной (против часовой — по часовой на экране)


def draw_eagle(surf, sm, time):
    """Парящий орёл: тень на земле под ним, сам — выше и чуть в стороне, повёрнут по ходу полёта."""
    (ex, ey), heading = eagle_pos(sm, time)
    deg = -90 - math.degrees(heading)               # картинка смотрит вверх
    wing = 1.0 + 0.06 * math.sin(time * 2.4 + (sm.get("id") or 0))
    img = _eagle_img(deg, wing)
    if img is None:
        return False
    shadow = img.copy()
    shadow.fill((0, 0, 0, 90), special_flags=pygame.BLEND_RGBA_MULT)
    shadow.fill((0, 0, 0, 0), special_flags=pygame.BLEND_RGB_MULT)
    surf.blit(shadow, shadow.get_rect(center=(int(ex + 10), int(ey + 16))))
    surf.blit(img, img.get_rect(center=(int(ex), int(ey))))
    return True


def draw_hawk_extras(surf, sm, time, selected=False, cursor=None):
    """Ястреб: тень зоны удара, путь к точке, выделение (щелчок по нему) и молния."""
    from ..config import HAWK_R
    x, y = sm["x"], sm["y"]
    pos = (int(x), int(y))
    layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    pygame.draw.circle(layer, (*HAWK_BOLT, 26), pos, HAWK_R)
    pygame.draw.circle(layer, (*HAWK_BOLT, 70), pos, HAWK_R, 1)
    dest = sm.get("dest") or (cursor if selected else None)
    if dest:                                      # куда летит (или полетит — за курсором, пока выбран)
        d = math.hypot(dest[0] - x, dest[1] - y)
        steps = int(d // 14)
        for i in range(steps):
            if i % 2:
                continue
            a = (x + (dest[0] - x) * i / max(1, steps), y + (dest[1] - y) * i / max(1, steps))
            b = (x + (dest[0] - x) * (i + 1) / max(1, steps), y + (dest[1] - y) * (i + 1) / max(1, steps))
            pygame.draw.line(layer, (*WHITE, 170), (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), 2)
        pygame.draw.circle(layer, (*WHITE, 150), (int(dest[0]), int(dest[1])), 9, 2)
    surf.blit(layer, (0, 0))
    if selected:                                  # выбран щелчком — кольцо вокруг всего круга парения
        r = EAGLE_ORBIT + EAGLE_SIZE // 2 + 4 + int(2 * math.sin(time * 8))
        pygame.draw.circle(surf, INK, pos, r + 1, 4)
        pygame.draw.circle(surf, WHITE, pos, r, 2)
    draw_eagle(surf, sm, time)
    zap = sm.get("zap")
    if zap:
        age, tx, ty = zap
        if age < 0.22:                            # молния — из орла
            (ex, ey), _ = eagle_pos(sm, time)
            _bolt(surf, (ex, ey), (tx, ty), HAWK_BOLT, int(time * 30) + int(x), 7, 9, 3)
        halo(surf, (tx, ty), 14 + 30 * age, HAWK_BOLT, 0.35 * max(0.0, 1 - age / 0.35), 2)


def draw_selected(surf, pos, r, time, cursor=None):
    """Выбранный щелчком (зомби): пульсирующее кольцо и пунктир к курсору — туда пошлём."""
    pos = (int(pos[0]), int(pos[1]))
    rr = int(r + 2 * math.sin(time * 8))
    pygame.draw.circle(surf, INK, pos, rr + 1, 4)
    pygame.draw.circle(surf, WHITE, pos, rr, 2)
    if cursor is not None:
        dx, dy = cursor[0] - pos[0], cursor[1] - pos[1]
        d = math.hypot(dx, dy)
        n = int(d // 14)
        for i in range(n):
            if i % 2:
                continue
            a, b = i / max(1, n), (i + 1) / max(1, n)
            pygame.draw.line(surf, WHITE, (int(pos[0] + dx * a), int(pos[1] + dy * a)),
                             (int(pos[0] + dx * b), int(pos[1] + dy * b)), 2)
