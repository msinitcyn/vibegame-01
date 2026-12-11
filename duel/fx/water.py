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
    size = int(2 * r + 24)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    pts = []
    for i in range(40):
        a = i * 2 * math.pi / 40
        wob = 1 + 0.07 * math.sin(a * 3 + time * 1.3) + 0.035 * math.sin(a * 7 - time * 0.9)
        pts.append((c + math.cos(a) * r * wob, c + math.sin(a) * r * 0.72 * wob))
    pygame.draw.polygon(layer, body, pts)
    pygame.draw.lines(layer, edge, True, pts, 2)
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


ACID_DARK = (40, 80, 130)          # «Ледяной дождь» (вид — acidrain): наледь, иней, град
ACID_MID = (140, 210, 245)
ACID_LIGHT = (235, 250, 255)
CLOUD_DARK = (80, 100, 125)
CLOUD_LIGHT = (170, 190, 210)


def _rnd(i, k):
    """Псевдослучайное 0..1 — одно и то же для капли i (без хранения частиц)."""
    v = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return v - math.floor(v)


def draw_acid(surf, a, time):
    """Ледяной дождь: на земле — наледь с инеем, сверху — туча, между — градины;
    градина падает — ледяные брызги. Каждый тик урона (ACID_TICK) — вспышка по всей луже. Только круги и линии."""
    from ..config import ACID_TICK, ACID_TIME
    x, y, r = float(a["x"]), float(a["y"]), float(a.get("r", 90))
    life = float(a.get("life", 1))
    age = ACID_TIME - life
    fade = min(1.0, age / 0.4, life / 0.5)
    pulse = (age % ACID_TICK) / ACID_TICK
    flash = max(0.0, 1.0 - pulse / 0.25)
    size = int(2 * r + 60)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    # лужа: тёмная середина, светлый край; на тике — вспышка
    pygame.draw.circle(layer, (*ACID_DARK, int(60 * fade)), (c, c), int(r))
    pygame.draw.circle(layer, (*ACID_MID, int((25 + 60 * flash) * fade)), (c, c), int(r * 0.92))
    pygame.draw.circle(layer, (*ACID_DARK, int(40 * fade)), (c, c), int(r * 0.6))
    n = 40                                            # край — шипящий пунктир
    for i in range(n):
        ang = i * 2 * math.pi / n + time * 0.4
        wob = r * (1 + 0.04 * math.sin(time * 6 + i * 2.3))
        pygame.draw.circle(layer, (*ACID_LIGHT, int(170 * fade)),
                           (int(c + math.cos(ang) * wob), int(c + math.sin(ang) * wob)), 2 if i % 2 else 1)
    for i in range(12):                               # иней: снежинки-звёздочки на наледи мерцают
        d = r * 0.8 * math.sqrt(_rnd(i, 2))
        ang = 2 * math.pi * _rnd(i, 3)
        bx, by = int(c + math.cos(ang) * d), int(c + math.sin(ang) * d)
        tw = 0.5 + 0.5 * math.sin(time * 3 + i * 1.9)
        col = (*ACID_LIGHT, int((90 + 140 * tw) * fade))
        s = 2 + int(2 * tw)
        pygame.draw.line(layer, col, (bx - s, by), (bx + s, by), 1)
        pygame.draw.line(layer, col, (bx, by - s), (bx, by + s), 1)
        pygame.draw.line(layer, col, (bx - s + 1, by - s + 1), (bx + s - 1, by + s - 1), 1)
    # струи: падают наискось, у земли — брызги
    for i in range(26):
        ph = (time * 1.6 + _rnd(i, 4)) % 1.0
        cyc = int(time * 1.6 + _rnd(i, 4))
        d = r * 0.95 * math.sqrt(_rnd(i, 5 + cyc))
        ang = 2 * math.pi * _rnd(i, 6 + cyc)
        gx, gy = c + math.cos(ang) * d, c + math.sin(ang) * d
        if ph < 0.75:
            k = ph / 0.75
            h = 46 * (1 - k)                          # высота над землёй
            sx, sy = gx + h * 0.35, gy - h
            pygame.draw.line(layer, (*ACID_MID, int(160 * fade)), (int(sx), int(sy)), (int(sx + 2), int(sy - 7)), 1)
            pygame.draw.circle(layer, (*ACID_LIGHT, int(230 * fade)), (int(sx), int(sy)), 2)   # градина
        else:
            k = (ph - 0.75) / 0.25
            pygame.draw.circle(layer, (*ACID_LIGHT, int(200 * fade * (1 - k))), (int(gx), int(gy)), 2 + int(6 * k), 1)
            for s in (-1, 1):
                pygame.draw.circle(layer, (*ACID_LIGHT, int(220 * fade * (1 - k))),
                                   (int(gx + s * 6 * k), int(gy - 5 * k + 6 * k * k)), 1)
    # туча: лёгкие клубы по краю сверху — лужа и маги под ней видны
    for i in range(9):
        ang = math.pi + i * math.pi / 8 + 0.15 * math.sin(time * 0.6 + i)
        pr = r * (0.16 + 0.05 * _rnd(i, 7))
        px = c + math.cos(ang) * r * 0.85
        py = c + math.sin(ang) * r * 0.7 - r * 0.15
        pygame.draw.circle(layer, (*CLOUD_DARK, int(85 * fade)), (int(px), int(py)), int(pr))
        pygame.draw.circle(layer, (*CLOUD_LIGHT, int(70 * fade)), (int(px - pr * 0.25), int(py - pr * 0.3)),
                           int(pr * 0.55))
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


SURGE_COL = (80, 175, 235)
SURGE_FOAM = (225, 245, 255)


def draw_surge(surf, s, time):
    """Фронт «Волны»: выгнутый гребень с пеной и полоса воды позади (линии, без polygon)."""
    from ..config import WAVE_WIDTH
    x, y, a = float(s["x"]), float(s["y"]), float(s["ang"])
    dx, dy = math.cos(a), math.sin(a)
    nx, ny = -dy, dx
    half = WAVE_WIDTH / 2
    pad = 40
    size = int(WAVE_WIDTH + 2 * pad)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size / 2

    def pt(across, back):
        bend = (1 - (across / half) ** 2) * 10           # середина гребня впереди краёв
        return (c + nx * across - dx * (back - bend), c + ny * across - dy * (back - bend))

    for back, alpha, w in ((26, 60, 10), (16, 110, 8), (7, 170, 6)):   # вода за гребнем
        pts = [pt(-half + i * WAVE_WIDTH / 12, back) for i in range(13)]
        pygame.draw.lines(layer, (*SURGE_COL, alpha), False, pts, w)
    crest = [pt(-half + i * WAVE_WIDTH / 12, 0) for i in range(13)]
    pygame.draw.lines(layer, (*SURGE_COL, 230), False, crest, 5)
    pygame.draw.lines(layer, (*SURGE_FOAM, 240), False, crest, 2)
    for i in range(7):                                    # брызги пены на гребне
        t = (i + 0.5) / 7
        across = -half + t * WAVE_WIDTH
        wob = math.sin(time * 9 + i * 1.7) * 3
        px, py = pt(across, -3 + wob)
        pygame.draw.circle(layer, (*SURGE_FOAM, 200), (int(px), int(py)), 2)
    surf.blit(layer, (int(x - c), int(y - c)))


def draw_drop(surf, x, y, angle):
    """Капля «Брызг»: голубая бусина с хвостиком и бликом."""
    dx, dy = math.cos(angle), math.sin(angle)
    for i, r in ((3, 1), (2, 2)):
        pygame.draw.circle(surf, (70, 160, 225), (int(x - dx * i * 3), int(y - dy * i * 3)), r)
    pygame.draw.circle(surf, (20, 60, 110), (int(x), int(y)), 4)
    pygame.draw.circle(surf, (110, 200, 250), (int(x), int(y)), 3)
    pygame.draw.circle(surf, (235, 250, 255), (int(x - 1), int(y - 1)), 1)
