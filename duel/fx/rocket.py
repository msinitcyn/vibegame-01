"""«Ракета»: метка падения на земле, ракета на дуге с тенью, взрыв — огонь по всему кругу."""
import math

import pygame

from ..sprites import sprite_image

ROCKET_SIZE = (44, 22)                # спрайт ракеты на поле (assets/sprites/rocket.png, 64×32)
INK = (20, 10, 8)


def draw_mark(surf, rk, time):
    """Куда упадёт: пунктирный круг взрыва и крест в центре; чем ближе падение — тем ярче и чаще мигает."""
    k = rk["k"]
    x, y, r = int(rk["tx"]), int(rk["ty"]), int(rk["r"])
    blink = 0.5 + 0.5 * math.sin(time * (6 + 14 * k))
    alpha = int(70 + 150 * k * (0.6 + 0.4 * blink))
    layer = pygame.Surface((2 * r + 6, 2 * r + 6), pygame.SRCALPHA)
    c = r + 3
    pygame.draw.circle(layer, (255, 90, 30, int(25 + 45 * k)), (c, c), r)
    n = 28                                                  # пунктир по краю
    for i in range(n):
        if i % 2:
            continue
        a0, a1 = i * 2 * math.pi / n + time * 0.8, (i + 1) * 2 * math.pi / n + time * 0.8
        p0 = (c + math.cos(a0) * r, c + math.sin(a0) * r)
        p1 = (c + math.cos(a1) * r, c + math.sin(a1) * r)
        pygame.draw.line(layer, (255, 230, 160, alpha), p0, p1, 3)
    arm = 10
    pygame.draw.line(layer, (255, 240, 200, alpha), (c - arm, c - arm), (c + arm, c + arm), 3)
    pygame.draw.line(layer, (255, 240, 200, alpha), (c - arm, c + arm), (c + arm, c - arm), 3)
    surf.blit(layer, (x - c, y - c))


def draw_rocket(surf, rk, time):
    """Тень на земле и ракета над ней на высоте дуги, носом по ходу полёта."""
    gx, gy, h = rk["x"], rk["y"], rk["h"]
    shadow = pygame.Surface((30, 12), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 90), shadow.get_rect())
    surf.blit(shadow, (int(gx - 15), int(gy - 6)))
    ang = math.degrees(math.atan2(rk["vy"], rk["vx"]))
    img = pygame.transform.rotate(sprite_image("rocket", ROCKET_SIZE), -ang)
    surf.blit(img, img.get_rect(center=(int(gx), int(gy - h))))


def draw_blast(surf, b, time):
    """Взрыв: вспышка, затем языки огня по всему кругу, которые опадают; дым кверху."""
    x, y, r = b["x"], b["y"], b["r"]
    age = b["total"] - b["life"]
    k = age / max(0.01, b["total"])                         # 0 → 1
    if age < 0.15:                                          # вспышка
        flash = pygame.Surface((2 * r + 4, 2 * r + 4), pygame.SRCALPHA)
        pygame.draw.circle(flash, (255, 240, 190, int(200 * (1 - age / 0.15))), (r + 2, r + 2),
                           int(r * (0.4 + 0.6 * age / 0.15)))
        surf.blit(flash, (int(x - r - 2), int(y - r - 2)))
    glow = pygame.Surface((2 * r + 4, 2 * r + 4), pygame.SRCALPHA)
    pygame.draw.circle(glow, (255, 80, 20, int(90 * (1 - k))), (r + 2, r + 2), r)
    pygame.draw.circle(glow, (60, 20, 10, int(120 * (1 - k))), (r + 2, r + 2), r, 3)
    surf.blit(glow, (int(x - r - 2), int(y - r - 2)))
    fade = 1 - k
    for i in range(40):                                     # языки огня, рассыпаны по кругу
        rnd = (math.sin(i * 12.9898) * 43758.5453) % 1.0
        rnd2 = (math.sin(i * 78.233) * 12345.678) % 1.0
        d = r * math.sqrt(rnd) * min(1.0, 0.3 + age / 0.2)
        a = rnd2 * 2 * math.pi
        fx, fy = x + math.cos(a) * d, y + math.sin(a) * d
        flick = 0.5 + 0.5 * math.sin(time * (12 + rnd * 8) + i)
        hgt = (10 + 16 * rnd2) * (0.6 + 0.4 * flick) * fade
        if hgt < 2:
            continue
        w = 5
        sway = math.sin(time * 7 + i) * 3
        outer = [(fx - w, fy + 2), (fx + sway, fy - hgt), (fx + w, fy + 2)]
        pygame.draw.polygon(surf, INK, [(px, py + 1) for px, py in outer])
        pygame.draw.polygon(surf, (230, 60, 15), outer)
        pygame.draw.polygon(surf, (255, 190, 60), [(fx - w * 0.5, fy + 1), (fx + sway * 0.6, fy - hgt * 0.55),
                                                  (fx + w * 0.5, fy + 1)])
    for i in range(8):                                      # дым
        q = (k + i / 8) % 1.0
        sx = x + math.sin(i * 2.1) * r * 0.6
        sy = y - q * 50 + math.cos(i * 1.3) * r * 0.3
        smoke = pygame.Surface((30, 30), pygame.SRCALPHA)
        pygame.draw.circle(smoke, (40, 34, 34, int(70 * (1 - q) * fade)), (15, 15), int(6 + q * 8))
        surf.blit(smoke, (int(sx - 15), int(sy - 15)))
