"""Свет: «Статика» (молния в стрелка), «Испытание» (рывок и удар мечом), «Обнуление» (знак над соперником и
пустой каст), «Мираж» (копия мага). Без draw.polygon и smoothscale — кадры сверяются в CI (pygame 2.5.2)."""
import math

import pygame

from . import INK, ease_out, halo

TAU = 2 * math.pi
WHITE = (250, 250, 240)

ZAP_TIME = 0.3                      # сколько видна молния «Статики» (= окно в снимке)
STATIC_COL = (200, 230, 255)
TRIAL_COL = (255, 214, 110)
NULL_COL = (255, 130, 170)
MIRAGE_COL = (255, 236, 170)


def _bolt(surf, a, b, col, seed, n=7, amp=9, width=3):
    """Ломаная молния из a в b: тёмная обводка, цветная середина, белая сердцевина."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / d, dx / d
    pts = [(ax, ay)]
    for i in range(1, n):
        off = math.sin(seed * 12.9898 + i * 78.233) * amp
        pts.append((ax + dx * i / n + nx * off, ay + dy * i / n + ny * off))
    pts.append((bx, by))
    pts = [(int(x), int(y)) for x, y in pts]
    pygame.draw.lines(surf, INK, False, pts, width + 3)
    pygame.draw.lines(surf, col, False, pts, width + 1)
    pygame.draw.lines(surf, WHITE, False, pts, max(1, width - 2))


def draw_zap(surf, p, time):
    """«Статика»: выстрелил — молния от Света в стрелка и искры вокруг него (p["zap"] — [возраст, x, y])."""
    zap = p.get("zap")
    if not zap:
        return
    age, fx_, fy = zap
    k = max(0.0, min(1.0, age / ZAP_TIME))
    pos = (p["x"], p["y"])
    seed = int(time * 30)
    if k < 0.6:
        _bolt(surf, (fx_, fy), pos, STATIC_COL, seed, 8, 10, 3)
    halo(surf, pos, p["r"] * (0.9 + 0.5 * k), STATIC_COL, 0.28 * (1 - k), 2)
    for i in range(5):                            # искры разлетаются от стрелка
        a = i * TAU / 5 + seed * 0.7
        d = p["r"] * (0.6 + 1.2 * ease_out(k))
        x, y = pos[0] + math.cos(a) * d, pos[1] + math.sin(a) * d
        e = (x + math.cos(a) * 6 * (1 - k), y + math.sin(a) * 6 * (1 - k))
        pygame.draw.line(surf, STATIC_COL, (int(x), int(y)), (int(e[0]), int(e[1])), 2)


def release_trial(surf, k, origin, me, col=TRIAL_COL):
    """«Испытание»: золотой след рывка (тени мага по пути) и дуга удара мечом у цели."""
    ox, oy = origin
    mx, my = me["x"], me["y"]
    r = me["r"]
    if k < 0.55:
        a = 1 - k / 0.55
        layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        pygame.draw.line(layer, (*col, int(200 * a)), (int(ox), int(oy)), (int(mx), int(my)), int(r * 0.9))
        pygame.draw.line(layer, (255, 255, 235, int(230 * a)), (int(ox), int(oy)), (int(mx), int(my)), 3)
        for i in range(1, 4):                     # тени по пути
            t = i / 4
            pygame.draw.circle(layer, (*col, int(110 * a * t)), (int(ox + (mx - ox) * t), int(oy + (my - oy) * t)),
                               int(r * 0.8), 2)
        surf.blit(layer, (0, 0))
    if k < 0.7:                                   # дуга меча — по направлению рывка
        ang = math.atan2(my - oy, mx - ox)
        s = 1 - k / 0.7
        rad = r * 2.0
        rect = pygame.Rect(0, 0, int(rad * 2), int(rad * 2))
        rect.center = (int(mx), int(my))
        sweep = 1.8 * ease_out(min(1.0, k / 0.35))
        start = -ang - 0.9                        # pygame.draw.arc: угол против часовой, ось Y вверх
        pygame.draw.arc(surf, INK, rect, start, start + sweep, 7)
        pygame.draw.arc(surf, col, rect, start, start + sweep, 4)
        halo(surf, (mx + math.cos(ang) * r * 1.4, my + math.sin(ang) * r * 1.4), r * 0.8 * s, WHITE, 0.6 * s, 3)


def aura_nullified(surf, pos, r, since, left, time):
    """«Обнуление» на маге: над головой — перечёркнутый круг, пульсирует (видно и ему, и всем)."""
    k = min(1.0, since / 0.25) * min(1.0, left / 0.3)
    if k <= 0.02:
        return
    x, y = int(pos[0]), int(pos[1] - r * 2.2 - 20)     # над полоской жизней
    s = int(9 + 1.5 * math.sin(time * 6))
    layer = pygame.Surface((s * 4, s * 4), pygame.SRCALPHA)
    c = s * 2
    a = int(235 * k)
    pygame.draw.circle(layer, (20, 10, 20, a), (c, c), s + 3)
    pygame.draw.circle(layer, (*NULL_COL, a), (c, c), s + 1, 3)
    d = int((s - 1) * 0.72)
    pygame.draw.line(layer, (*NULL_COL, a), (c - d, c + d), (c + d, c - d), 3)
    surf.blit(layer, (x - c, y - c))
    halo(surf, pos, r * 1.25, NULL_COL, 0.18 * k, 2)


def release_fizzle(surf, k, origin, item, draw_icon=None):
    """Каст под «Обнулением»: иконка заклинания всплывает, сереет, её перечёркивает, вокруг — серый пшик."""
    x, y = origin
    if draw_icon and item and k < 0.85:
        t = k / 0.85
        cy = y - 52 - 18 * ease_out(t)
        draw_icon(surf, item, (int(x), int(cy)), int(14 * (1 - 0.3 * t)))
        if t > 0.25:
            d = int(13 * min(1.0, (t - 0.25) / 0.2))
            pygame.draw.line(surf, INK, (int(x - d), int(cy + d)), (int(x + d), int(cy - d)), 6)
            pygame.draw.line(surf, NULL_COL, (int(x - d), int(cy + d)), (int(x + d), int(cy - d)), 3)
    for i in range(7):                            # серый дымок вокруг мага
        a = i * TAU / 7 + 0.4
        d = 10 + 26 * ease_out(k)
        pygame.draw.circle(surf, (120, 115, 125), (int(x + math.cos(a) * d), int(y + math.sin(a) * d)),
                           max(1, int(6 * (1 - k))))


def draw_copy(surf, img, center, time, alpha, haze_blit):
    """Копия «Миража»: себе — полупрозрачная дрожащая фигура в золотистом мареве."""
    haze_blit(surf, img, center, alpha + 18 * math.sin(time * 6), time, 2.0)


def mirage_link(surf, a, b, time):
    """Себе: тонкая пунктирная нить от мага к копии (где сопернику виден маг)."""
    ax, ay = a
    bx, by = b
    d = math.hypot(bx - ax, by - ay)
    if d < 8:
        return
    n = int(d / 12)
    shift = (time * 30) % 12
    for i in range(n):
        t0 = (i * 12 + shift) / d
        t1 = min(1.0, t0 + 5 / d)
        if t0 >= 1:
            break
        pygame.draw.line(surf, MIRAGE_COL, (int(ax + (bx - ax) * t0), int(ay + (by - ay) * t0)),
                         (int(ax + (bx - ax) * t1), int(ay + (by - ay) * t1)), 1)


def release_mirage(surf, k, origin):
    """Каст «Миража»: из точки каста расходятся два золотых кольца — маг «раздваивается»."""
    for j in range(2):
        t = max(0.0, min(1.0, k * 1.5 - j * 0.25))
        if 0 < t < 1:
            pygame.draw.circle(surf, MIRAGE_COL, (int(origin[0]), int(origin[1])), int(12 + 50 * ease_out(t)),
                               max(1, int(4 * (1 - t))))
    halo(surf, origin, 16, MIRAGE_COL, 0.3 * (1 - k), 2)


def reveal_flash(surf, img, center, since, reveal, haze_blit):
    """Сопернику: в настоящего мага попали — он на миг проступает белёсым силуэтом."""
    k = max(0.0, min(1.0, since / reveal))
    haze_blit(surf, img, center, 200 * (1 - k), 0.0, 1.0)
    halo(surf, center, img.get_width() * 0.3, WHITE, 0.3 * (1 - k), 2)


def vanish(surf, img, center, r, k, time, fx_mage):
    """Сопернику: настоящий маг только что скастовал «Мираж» — тает в золотистом мареве, искры летят вверх."""
    fx_mage.haze_blit(surf, img, center, 255 * (1 - k), time, 2.5 * k)
    fx_mage.invis_sparks(surf, center, r, k, rising=True)
