"""Анимации Воды: лужи, кислотный дождь и «Промахи» — по снимку, без хранения частиц в правилах."""
import math

import pygame


def draw_puddle(surf, w, time):
    """Лужа: вода — синяя с бликами и кругами, земля после обмена — коричневая."""
    x, y, r = float(w["x"]), float(w["y"]), float(w.get("r", 55))
    earth = bool(w.get("earth"))
    life = float(w.get("life", 1))
    if earth:
        body, edge, shine = (96, 70, 42, 150), (170, 128, 76, 220), (220, 184, 120)
    else:
        body, edge, shine = (30, 120, 170, 135), (110, 225, 255, 210), (210, 250, 255)
    size = int(2 * r + 12)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    pygame.draw.ellipse(layer, body, (c - r, c - r * 0.72, 2 * r, 1.44 * r))
    pygame.draw.ellipse(layer, edge, (c - r, c - r * 0.72, 2 * r, 1.44 * r), 2)
    for i in range(3):
        q = (time * 0.55 + i / 3) % 1.0
        rr = r * (0.35 + 0.55 * q)
        pygame.draw.ellipse(layer, (*shine, int(150 * (1 - q))),
                            (c - rr, c - rr * 0.55, 2 * rr, 1.1 * rr), 1)
    for i in range(5):
        a = time * 1.8 + i * 1.7
        sx = c + math.cos(a) * r * 0.62
        sy = c + math.sin(a * 1.3) * r * 0.30
        pygame.draw.circle(layer, (*shine, 210), (int(sx), int(sy)), 2)
    if life < 1.0:                                      # тает
        layer.set_alpha(max(0, int(255 * life)))
    surf.blit(layer, (int(x) - c, int(y) - c))


def draw_acid(surf, a, time):
    """Кислотный дождь: зелёное облако, падающие капли и всплески."""
    x, y, r = float(a["x"]), float(a["y"]), float(a.get("r", 90))
    life = float(a.get("life", 1))
    size = int(2 * r + 30)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    pygame.draw.circle(layer, (80, 180, 70, 55), (c, c), int(r))
    pygame.draw.circle(layer, (150, 240, 100, 190), (c, c), int(r), 2)
    for i in range(12):
        q = (time * 1.7 + i * 0.137) % 1.0
        sx = c + math.sin(i * 2.1) * r * 0.85
        sy = c - r + q * (2 * r)
        pygame.draw.line(layer, (190, 255, 120, int(220 * (1 - q))),
                         (int(sx), int(sy - 8)), (int(sx), int(sy)), 2)
        if q > 0.82:
            pygame.draw.circle(layer, (210, 255, 150, int(200 * (1 - q))), (int(sx), int(sy)), 3)
    if life < 0.4:
        layer.set_alpha(max(0, int(255 * life / 0.4)))
    surf.blit(layer, (int(x) - c, int(y) - c))


def draw_evasion(surf, p, age):
    """«Промахи»: вокруг мага бегут водяные кольца; видно недолго после уклонения/пока действует эффект."""
    x, y, r = float(p["x"]), float(p["y"]), float(p["r"])
    k = max(0.0, min(1.0, age / 0.45))
    size = int(2 * r + 36)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    for i in range(2):
        q = min(1.0, k - i * 0.18)
        if q <= 0:
            continue
        pygame.draw.circle(layer, (120, 225, 255, int(170 * (1 - q))),
                           (c, c), int(r + 4 + q * (r + 14)), 2)
    surf.blit(layer, (int(x) - c, int(y) - c))
