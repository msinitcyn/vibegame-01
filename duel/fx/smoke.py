"""«Дым»: облако пепла — клубы клубятся и медленно плывут, края дрожат; вырастает и рассеивается."""
import math

import pygame


def draw_smoke(surf, sm, time):
    x, y, r = sm["x"], sm["y"], sm["r"]
    age = sm["total"] - sm["life"]
    grow = min(1.0, age / 0.35)                       # быстро разрастается
    fade = min(1.0, sm["life"] / 0.8)                 # и рассеивается в конце
    k = grow * fade
    size = int(2 * r + 60)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size / 2
    pygame.draw.circle(layer, (70, 66, 64, int(150 * k)), (int(c), int(c)), int(r * (0.55 + 0.45 * grow)))
    for i in range(26):                               # клубы: по кругу и внутри, медленно вращаются
        rnd = (math.sin(i * 12.9898) * 43758.5453) % 1.0
        rnd2 = (math.sin(i * 78.233) * 9631.17) % 1.0
        a = rnd2 * 2 * math.pi + time * (0.15 + 0.2 * rnd) * (1 if i % 2 else -1)
        d = r * (0.25 + 0.7 * math.sqrt(rnd)) * (0.6 + 0.4 * grow)
        px = c + math.cos(a) * d + math.sin(time * 1.3 + i) * 5
        py = c + math.sin(a) * d + math.cos(time * 1.1 + i * 1.7) * 5
        pr = int((18 + 22 * rnd2) * (0.7 + 0.3 * grow) * (1 + 0.08 * math.sin(time * 2 + i)))
        shade = 85 + int(55 * rnd)
        pygame.draw.circle(layer, (shade, shade - 4, shade - 8, int(120 * k)), (int(px), int(py)), pr)
        pygame.draw.circle(layer, (shade + 30, shade + 26, shade + 20, int(50 * k)),
                           (int(px - pr * 0.3), int(py - pr * 0.3)), max(1, pr // 2))
    for i in range(10):                               # искры и пепел внутри
        q = (time * 0.4 + i / 10) % 1.0
        a = i * 2.4 + time * 0.2
        px, py = c + math.cos(a) * r * 0.6 * q, c + math.sin(a) * r * 0.6 * q - q * 20
        pygame.draw.rect(layer, (255, 150, 60, int(160 * k * (1 - q))), (int(px), int(py), 2, 2))
    surf.blit(layer, (int(x - c), int(y - c)))
