"""Вид призывов по умолчанию: кружок цвета стороны с иконкой артефакта."""
import pygame

from ..icons import draw_icon
from ..items import ITEMS


def draw_summon(surf, sm, color):
    x, y, r = int(sm["x"]), int(sm["y"]), int(sm["r"])
    pygame.draw.circle(surf, (12, 12, 18), (x, y), r + 3)
    pygame.draw.circle(surf, color, (x, y), r, 2)
    if sm.get("kind") in ITEMS:
        draw_icon(surf, sm["kind"], (x, y), max(5, r - 5), level=False)
    else:
        pygame.draw.circle(surf, color, (x, y), max(3, r - 6))
    if sm.get("flash", 0) > 0:
        pygame.draw.circle(surf, (255, 255, 255), (x, y), r + 2, 1)
