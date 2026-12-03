"""Ветер: анимации кастов и срабатываний (телепорт, порыв, ускорение, кража из магазина).

Всё считается из снимка: доля каста k (0..1), возраст срабатывания age (с), время матча.
Цвета — белёсо-голубой воздух и акцент героя; числа — assets/effects/wind.json (если есть).
"""
import math

import pygame

from . import ease_out, params, rgb

AIR = (215, 245, 255)


def _air():
    return rgb(params("wind").get("air"), AIR)


def _layer(w, h):
    return pygame.Surface((int(w), int(h)), pygame.SRCALPHA)


def _arc(layer, color, center, radius, a0, span, width, alpha):
    """Дуга воздуха: от угла a0 на span радиан, толщина width."""
    if radius < 2 or alpha <= 0:
        return
    n = max(3, int(abs(span) * radius / 6))
    pts = [(center[0] + math.cos(a0 + span * i / n) * radius, center[1] + math.sin(a0 + span * i / n) * radius)
           for i in range(n + 1)]
    pygame.draw.lines(layer, (*color, int(max(0, min(255, alpha)))), False, pts, width)


def swirl(surf, pos, r, k, time, color, inward=True):
    """Общий каст Ветра: дуги воздуха кружат вокруг мага и стягиваются к нему (k — доля каста)."""
    size = int(r * 6 + 40)
    layer, c = _layer(size, size), size // 2
    air = _air()
    for i in range(5):
        q = (time * 1.6 + i / 5) % 1.0
        rad = r * (2.8 - 1.7 * q) if inward else r * (1.0 + 1.8 * q)
        a0 = time * 7.0 + i * 2 * math.pi / 5
        alpha = 255 * math.sin(math.pi * q) * (0.55 + 0.45 * k)
        _arc(layer, (255, 255, 255), (c, c), rad, a0, 1.5, 5, alpha * 0.25)     # мягкий ореол
        _arc(layer, air if i % 2 else color, (c, c), rad, a0, 1.5, 3, alpha)
    pygame.draw.circle(layer, (*air, int(50 + 70 * k)), (c, c), int(r * (1.1 + 0.3 * k)), 2)
    surf.blit(layer, layer.get_rect(center=(int(pos[0]), int(pos[1]))))


def mini_vortex(surf, pos, size, k, time, color):
    """Маленький вихрь (точка телепорта): растёт с кастом."""
    rr = size * (0.4 + 0.6 * ease_out(k))
    layer = _layer(rr * 3 + 10, rr * 3 + 10)
    c = layer.get_width() // 2
    air = _air()
    for i in range(3):
        _arc(layer, air if i != 1 else color, (c, c), rr * (0.45 + 0.28 * i), time * (9 - i * 2) + i * 2.1, 3.6, 3,
             230 * (0.5 + 0.5 * k))
    surf.blit(layer, layer.get_rect(center=(int(pos[0]), int(pos[1]))))


def teleport_cast(surf, pos, r, k, aim, time, color, dist=360):
    swirl(surf, pos, r, k, time, color)
    if aim is not None:
        to = (pos[0] + math.cos(aim) * dist, pos[1] + math.sin(aim) * dist)
        mini_vortex(surf, to, r * 1.2, k, time, color)


def puff(surf, pos, r, age, life, color):
    """Хлопок воздуха: кольцо и разлетающиеся завитки."""
    k = min(1.0, age / life)
    R = r * (0.8 + 1.8 * ease_out(k))
    layer = _layer(R * 2 + 20, R * 2 + 20)
    c = layer.get_width() // 2
    a = 255 * (1 - k)
    air = _air()
    pygame.draw.circle(layer, (*air, int(a * 0.8)), (c, c), int(R), 3)
    for i in range(6):
        ang = i * math.pi / 3 + 0.4
        _arc(layer, color if i % 2 else air, (c + math.cos(ang) * R * 0.6, c + math.sin(ang) * R * 0.6),
             R * 0.35, ang, 2.2, 3, a)
    surf.blit(layer, layer.get_rect(center=(int(pos[0]), int(pos[1]))))


def teleport_release(surf, frm, to, r, age, color, life=0.5):
    """Исчез — хлопок; появился — хлопок; между ними тает полоса ветра."""
    if age > life:
        return
    k = age / life
    puff(surf, frm, r, age, life, color)
    puff(surf, to, r, age * 0.8, life, color)
    dx, dy = to[0] - frm[0], to[1] - frm[1]
    d = math.hypot(dx, dy)
    if d < 4:
        return
    x0, y0 = min(frm[0], to[0]) - 10, min(frm[1], to[1]) - 10
    layer = _layer(abs(dx) + 20, abs(dy) + 20)
    nx, ny = -dy / d, dx / d
    air = _air()
    for j in (-1, 0, 1):
        pts = []
        for i in range(13):
            t = i / 12
            w = math.sin(t * math.pi * 3 + j) * 4 * (1 - k)
            pts.append((frm[0] + dx * t + nx * (w + j * r * 0.35) - x0, frm[1] + dy * t + ny * (w + j * r * 0.35) - y0))
        pygame.draw.lines(layer, (*(color if j == 0 else air), int(230 * (1 - k))), False, pts, 3 if j == 0 else 2)
    surf.blit(layer, (x0, y0))


def gust_cast(surf, pos, r, k, time, color):
    """Порыв набирается: воздух стягивается к магу, плотнее к концу каста."""
    swirl(surf, pos, r, k, time * 1.5, color, inward=True)


def gust_release(surf, pos, radius, age, color, life=0.45):
    """Порыв: кольцо дуг ветра расходится до радиуса порыва."""
    if age > life:
        return
    k = age / life
    R = radius * ease_out(k)
    layer = _layer(radius * 2 + 30, radius * 2 + 30)
    c = layer.get_width() // 2
    air = _air()
    a = 240 * (1 - k)
    for i in range(10):
        ang = i * 2 * math.pi / 10 + k * 0.6
        _arc(layer, (255, 255, 255), (c, c), R, ang, 0.42, 7, a * 0.25)
        _arc(layer, air if i % 2 else color, (c, c), R, ang, 0.42, 4, a)
        _arc(layer, air, (c, c), R * 0.75, ang + 0.3, 0.3, 2, a * 0.8)
    surf.blit(layer, layer.get_rect(center=(int(pos[0]), int(pos[1]))))


def overclock_trail(surf, pos, r, time, mx, my, color):
    """Ускорение: позади мага тянутся струи воздуха (стоит — струи кружат вокруг ног)."""
    size = int(r * 6 + 40)
    layer, c = _layer(size, size), size // 2
    air = _air()
    if mx or my:
        d = math.hypot(mx, my)
        bx, by = -mx / d, -my / d
        nx, ny = -by, bx
        for i in range(4):
            q = (time * 3.5 + i / 4) % 1.0
            off = (i - 1.5) * r * 0.35
            sx = c + bx * r * (0.6 + q * 0.8) + nx * off
            sy = c + by * r * (0.6 + q * 0.8) + ny * off
            ln = r * (1.1 - q * 0.6)
            pygame.draw.line(layer, (*(color if i % 2 else air), int(240 * (1 - q))), (sx, sy),
                             (sx + bx * ln, sy + by * ln), 3)
    else:
        for i in range(2):
            _arc(layer, air if i else color, (c, c + r * 0.7), r * 0.9, time * 6 + i * math.pi, 1.6, 1, 150)
    surf.blit(layer, layer.get_rect(center=(int(pos[0]), int(pos[1]))))


def shopsteal_cast(surf, pos, shop, r, k, time, color):
    """Кража: от мага к магазину соперника тянется лента ветра — доходит к концу каста."""
    swirl(surf, pos, r, k, time, color)
    if shop is None:
        return
    dx, dy = shop[0] - pos[0], shop[1] - pos[1]
    d = math.hypot(dx, dy)
    if d < 4:
        return
    reach = ease_out(min(1.0, k * 1.2))
    nx, ny = -dy / d, dx / d
    x0, y0 = min(pos[0], shop[0]) - 30, min(pos[1], shop[1]) - 30
    layer = _layer(abs(dx) + 60, abs(dy) + 60)
    air = _air()
    for j, col in ((0, color), (1, air)):
        pts = []
        for i in range(25):
            t = reach * i / 24
            w = math.sin(t * 14 - time * 10 + j * 1.5) * (6 + 6 * j) * math.sin(math.pi * max(t, 0.02) / max(reach, 0.05))
            pts.append((pos[0] + dx * t + nx * w - x0, pos[1] + dy * t + ny * w - y0))
        pygame.draw.lines(layer, (*col, 230 - 40 * j), False, pts, 4 - j)
    end = (pos[0] + dx * reach - x0, pos[1] + dy * reach - y0)
    pygame.draw.circle(layer, (*air, int(120 + 100 * k)), (int(end[0]), int(end[1])), int(4 + 5 * k), 2)
    surf.blit(layer, (x0, y0))


def shopsteal_release(surf, shop, pos, item, age, draw_icon, life=0.7):
    """Добытое летит из магазина к магу по дуге и садится на него."""
    if shop is None or age > life:
        return
    k = ease_out(age / life)
    x = shop[0] + (pos[0] - shop[0]) * k
    y = shop[1] + (pos[1] - shop[1]) * k - math.sin(math.pi * k) * 60
    if item:
        draw_icon(surf, item, (int(x), int(y)), 12)
    layer = _layer(40, 40)
    pygame.draw.circle(layer, (*_air(), int(160 * (1 - k))), (20, 20), 16, 2)
    surf.blit(layer, (x - 20, y - 20))
