"""«Из пепла»: пока окно открыто — над магом огненный ореол (соперник видит: убьёшь — встанет);
возрождение — столб пламени, расправленные огненные крылья и волна жара. Только круги, дуги и линии."""
import math

import pygame

DEEP = (210, 70, 20)
FLAME = (255, 140, 40)
GOLD = (255, 205, 80)
WHITE = (255, 248, 220)
RISE_TIME = 2.0                 # сколько длится анимация смерти и возрождения (сек)
APPEAR = 1.0                    # когда маг выходит из огня (= длительность эффекта "rebirth")


def _layer(size):
    return pygame.Surface((size, size), pygame.SRCALPHA), size // 2


def draw_ward_back(surf, pos, r, time):
    """За магом: жаркое свечение и огненный круг у ног."""
    x, y = pos
    size = int(r * 6) + 20
    layer, c = _layer(size)
    pulse = 0.5 + 0.5 * math.sin(time * 7)
    R = int(r * 1.7)
    for i, a in ((0, 60), (1, 90), (2, 130)):                  # свечение — к центру ярче
        pygame.draw.circle(layer, (*(DEEP, FLAME, GOLD)[i], int(a * (0.7 + 0.3 * pulse))), (c, c), int(R * (1 - 0.25 * i)))
    pygame.draw.ellipse(layer, (*GOLD, 220), (c - R, c + int(r * 0.6), 2 * R, int(r * 1.0)), 3)
    surf.blit(layer, (int(x - c), int(y - c)))


def draw_ward(surf, pos, r, left, total, time):
    """Окно «Из пепла» открыто: огненный обод вокруг мага с языками огня, угли вверх, дуга над полоской — сколько осталось."""
    x, y = pos
    size = int(r * 6) + 20
    layer, c = _layer(size)
    pulse = 0.5 + 0.5 * math.sin(time * 7)
    R = int(r * 1.7)
    pygame.draw.circle(layer, (*DEEP, 230), (c, c), R + 1, 4)                                  # обод
    pygame.draw.circle(layer, (*GOLD, int(190 + 60 * pulse)), (c, c), R, 2)
    for i in range(10):                                         # языки огня бегут по ободу вверх
        a = time * 2.2 + i * math.tau / 10
        fx, fy = c + math.cos(a) * R, c + math.sin(a) * R
        h = 4 + 4 * (0.5 + 0.5 * math.sin(time * 13 + i * 1.9))
        pygame.draw.circle(layer, (*FLAME, 220), (int(fx), int(fy)), int(h * 0.7))
        pygame.draw.circle(layer, (*WHITE, 220), (int(fx), int(fy - h * 0.4)), max(1, int(h * 0.3)))
    surf.blit(layer, (int(x - c), int(y - c)))
    for i in range(8):                                          # угли поднимаются
        ph = (time * 0.8 + i / 8) % 1.0
        ex = x + math.sin(i * 2.7 + ph * 5) * r * 1.2
        ey = y + r * 0.9 - ph * r * 3.0
        pygame.draw.rect(surf, GOLD if i % 2 else FLAME, (int(ex), int(ey), 2, 2))
    k = max(0.0, min(1.0, left / total)) if total else 0.0      # дуга над головой: сколько окна осталось
    if k > 0:
        rect = pygame.Rect(0, 0, int(r * 1.3), int(r * 1.3))
        rect.center = (int(x), int(y - r * 3.6))
        pygame.draw.circle(surf, (40, 14, 8), rect.center, rect.w // 2 + 2)
        pygame.draw.arc(surf, GOLD, rect, math.pi / 2, math.pi / 2 + math.tau * k, 3)
        pygame.draw.circle(surf, FLAME, rect.center, 2)


def draw_rise(surf, pos, r, since):
    """Смерть и возрождение: взрыв (большой бабах, искры во все стороны), костёр на месте мага;
    на APPEAR маг выходит из огня — за ним раскрываются огненные крылья. since — сек с момента смерти."""
    if not 0 <= since < RISE_TIME:
        return
    x, y = pos
    size = int(r * 16) + 40
    layer, c = _layer(size)
    if since < 0.5:                                             # взрыв
        k = since / 0.5
        ek = 1 - (1 - k) ** 3
        R = int(r * (1.5 + 5.5 * ek))
        a = int(255 * (1 - k))
        pygame.draw.circle(layer, (*DEEP, int(a * 0.6)), (c, c), R)
        pygame.draw.circle(layer, (*FLAME, int(a * 0.8)), (c, c), int(R * 0.75))
        pygame.draw.circle(layer, (*GOLD, a), (c, c), int(R * 0.5))
        if k < 0.4:
            pygame.draw.circle(layer, (*WHITE, int(255 * (1 - k / 0.4))), (c, c), int(R * 0.35))
        pygame.draw.circle(layer, (*GOLD, a), (c, c), R, 3)
        for i in range(16):                                     # искры разлетаются
            ang = i * math.tau / 16 + 0.3 * math.sin(i * 3.1)
            d = r * (1 + 7 * ek) * (0.8 + 0.3 * math.sin(i * 1.7))
            pygame.draw.circle(layer, (*(WHITE if i % 2 else GOLD), a), (int(c + math.cos(ang) * d), int(c + math.sin(ang) * d)), 3)
    if since < APPEAR + 0.3:                                    # костёр на месте мага; маг вышел — гаснет
        fade = 1.0 if since < APPEAR else (APPEAR + 0.3 - since) / 0.3
        grow = min(1.0, since / 0.25)
        pygame.draw.ellipse(layer, (*DEEP, int(200 * fade)), (c - r * 1.6, c + r * 0.3, r * 3.2, r * 1.1))   # угли
        for off, hgt, ph in ((-0.75, 0.6, 1.3), (0.75, 0.65, 2.1), (0.0, 1.0, 0.0)):   # три языка, средний выше
            for i in range(16):
                q = i / 16
                rad = max(2, int(r * (1.0 - 0.75 * q) * grow * (0.75 + 0.25 * math.sin(since * 25 + i + ph))))
                col = WHITE if q < 0.12 and off == 0 else GOLD if q < 0.45 else FLAME if q < 0.8 else DEEP
                py = c + r * 0.7 - r * 4.5 * hgt * grow * q
                px = c + off * r * (1 - 0.6 * q) + math.sin(since * 9 + q * 6 + ph) * r * 0.3 * q
                pygame.draw.circle(layer, (*col, int(255 * fade)), (int(px), int(py)), rad)
    if since >= APPEAR:                                         # крылья за вышедшим из огня
        k = (since - APPEAR) / (RISE_TIME - APPEAR)
        fade = 1.0 if k < 0.6 else (1 - k) / 0.4
        spread = min(1.0, k * 2.5)
        for side in (-1, 1):
            for j in range(6):
                a = -math.pi / 2 + side * (0.3 + 0.24 * j) * (0.4 + 0.6 * spread)
                ln = r * (4.4 - 0.5 * j) * (0.3 + 0.7 * spread)
                sx, sy = c + side * r * 0.3, c - r * 0.4
                for n in range(18):                             # перо: капли от толстой к тонкой, от золота к красному
                    q = n / 17
                    rad = max(1, int(r * 0.5 * (1 - 0.7 * q)))
                    col = GOLD if q < 0.35 else FLAME if q < 0.75 else DEEP
                    pygame.draw.circle(layer, (*col, int(255 * fade)),
                                       (int(sx + math.cos(a) * ln * q), int(sy + math.sin(a) * ln * q)), rad)
                pygame.draw.circle(layer, (*WHITE, int(255 * fade)),
                                   (int(sx + math.cos(a) * ln), int(sy + math.sin(a) * ln)), 2)
    surf.blit(layer, (int(x - c), int(y - c)))


def draw_flash(surf, pos, r, since):
    """Маг выходит из огня — золотое кольцо-вспышка поверх него."""
    k = (since - APPEAR) / 0.25
    if not 0 <= k < 1:
        return
    size = int(r * 8) + 20
    layer, c = _layer(size)
    pygame.draw.circle(layer, (*GOLD, int(220 * (1 - k))), (c, c), int(r * (1.0 + 2.5 * k)), max(2, int(r * 0.6)))
    surf.blit(layer, (int(pos[0] - c), int(pos[1] - c)))
