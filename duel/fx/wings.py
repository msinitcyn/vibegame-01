"""«Огненные крылья»: в полёте — два огненных крыла, откинутых назад по ходу, шлейф пламени и искры;
на земле — горящий след (языки огня, тлеют и гаснут)."""
import math

import pygame

INK = (30, 10, 6)
DEEP = (200, 50, 10)
FLAME = (255, 120, 30)
CORE = (255, 210, 90)
TIP = (255, 245, 200)


def _rot(dx, dy, a):
    c, s = math.cos(a), math.sin(a)
    return dx * c - dy * s, dx * s + dy * c


def draw_flight(surf, pos, r, angle, time):
    """Полёт: крылья (сзади мага) и шлейф. angle — куда летит."""
    x, y = pos
    r = max(r, 16)
    back = angle + math.pi
    for i in range(14):                                     # шлейф: сгустки огня тянутся назад
        q = i / 14
        jitter = math.sin(time * 30 + i * 1.7) * 4 * q
        d = r * 0.6 + q * r * 3.2
        px, py = x + math.cos(back) * d + math.cos(back + math.pi / 2) * jitter, y + math.sin(back) * d + math.sin(
            back + math.pi / 2) * jitter
        rad = max(2, int(r * (0.75 - 0.6 * q)))
        col = CORE if q < 0.3 else FLAME if q < 0.65 else DEEP
        layer = pygame.Surface((2 * rad + 2, 2 * rad + 2), pygame.SRCALPHA)
        pygame.draw.circle(layer, (*col, int(230 * (1 - q))), (rad + 1, rad + 1), rad)
        surf.blit(layer, (int(px - rad - 1), int(py - rad - 1)))
    flap = math.sin(time * 22) * 0.18
    for side in (-1, 1):                                    # крылья: от плеч назад и в стороны, перья-языки
        root = _rot(-r * 0.1, side * r * 0.5, angle)
        rx, ry = x + root[0], y + root[1]
        pts = [(rx, ry)]
        for j in range(5):
            spread = side * (0.35 + 0.24 * j + flap)       # веер перьев: от бока к хвосту
            ln = r * (3.4 - 0.35 * j)
            a = back - spread
            pts.append((rx + math.cos(a) * ln, ry + math.sin(a) * ln))
        pts.append((rx + math.cos(back) * r * 0.6, ry + math.sin(back) * r * 0.6))
        pygame.draw.polygon(surf, INK, [(px + 1, py + 1) for px, py in pts])
        pygame.draw.polygon(surf, DEEP, pts)
        inner = [(rx, ry)] + [(rx + (px - rx) * 0.7, ry + (py - ry) * 0.7) for px, py in pts[1:-1]] + [pts[-1]]
        pygame.draw.polygon(surf, FLAME, inner)
        core = [(rx, ry)] + [(rx + (px - rx) * 0.4, ry + (py - ry) * 0.4) for px, py in pts[1:-1]] + [pts[-1]]
        pygame.draw.polygon(surf, CORE, core)
        for px, py in pts[1:-1]:                            # кончики перьев горят ярко
            pygame.draw.circle(surf, TIP, (int(px), int(py)), 2)
    for i in range(10):                                     # искры сыплются назад
        q = (time * 3 + i / 10) % 1.0
        a = back + math.sin(i * 2.3) * 0.7
        d = r * (0.8 + 3 * q)
        pygame.draw.rect(surf, TIP if i % 2 else CORE,
                         (int(x + math.cos(a) * d), int(y + math.sin(a) * d), 2, 2))


def draw_trail(surf, t, time):
    """Кусок горящего следа: угли и несколько языков пламени; к концу — только тлеющие угли."""
    x, y, r = t["x"], t["y"], t["r"]
    k = min(1.0, t["life"] / 1.0)                           # последнюю секунду гаснет
    seed = int(t.get("id") or 0)
    glow = pygame.Surface((2 * r + 4, 2 * r + 4), pygame.SRCALPHA)
    pygame.draw.circle(glow, (40, 14, 8, int(70 * max(0.3, k))), (r + 2, r + 2), int(r * 0.8))
    pygame.draw.circle(glow, (255, 100, 20, int(60 * k)), (r + 2, r + 2), int(r * 0.6))
    surf.blit(glow, (int(x - r - 2), int(y - r - 2)))
    for i in range(4):
        rnd = (math.sin((seed + i) * 12.9898) * 43758.5453) % 1.0
        fx = x + (rnd - 0.5) * r * 1.2
        fy = y + (((rnd * 7.3) % 1.0) - 0.5) * r * 0.8
        flick = 0.5 + 0.5 * math.sin(time * (11 + rnd * 7) + i * 2)
        hgt = (8 + 10 * rnd) * (0.6 + 0.4 * flick) * k
        if hgt < 2:
            pygame.draw.rect(surf, FLAME, (int(fx), int(fy), 2, 2))
            continue
        sway = math.sin(time * 6 + i + seed) * 2
        pygame.draw.polygon(surf, INK, [(fx - 4, fy + 2), (fx + sway, fy - hgt - 1), (fx + 4, fy + 2)])
        pygame.draw.polygon(surf, FLAME, [(fx - 3, fy + 1), (fx + sway, fy - hgt), (fx + 3, fy + 1)])
        pygame.draw.polygon(surf, CORE, [(fx - 1.5, fy + 1), (fx + sway * 0.6, fy - hgt * 0.5), (fx + 1.5, fy + 1)])
