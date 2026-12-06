"""Полевые хелперы объектов: зона точки, арена и расстояние до отрезка."""

import math

from ..field import F


__all__ = [
    "zone_at",
    "in_arena",
    "push_out_of_arena",
    "dist_to_segment",
]


def zone_at(x, y):
    """Зона текущего поля в точке: "arena", "neutral", "blue" / "red" (Field.zone_at)."""
    return F().zone_at(x, y)


def in_arena(x, y, r=0.0):
    """Круг (x, y, r) задевает арену мобов текущего поля."""
    return F().in_arena(x, y, r)


def push_out_of_arena(x, y, r, side=None):
    """Вытолкнуть круг (x, y, r) из арены: с дорожки — вбок, к ближнему краю; из круга — по радиусу (в самом
    центре — в сторону side)."""
    for _ in range(3):
        lane = F().in_lane(x, y, r)
        if lane is None:
            break
        x0, _, x1, _ = F().lanes[lane]
        x = x0 - r - 0.01 if x - x0 < x1 - x else x1 + r + 0.01
    for _ in range(40):                       # срезанный угол у входа дорожки — прочь от середины арены
        if not F().in_chamfer(x, y):
            break
        ux, uy = x - F().arena[0], y - F().arena[1]
        u = math.hypot(ux, uy) or 1.0
        x, y = x + ux / u * 3, y + uy / u * 3
    dx, dy = x - F().arena[0], y - F().arena[1]
    k = F().oval(x, y, r)
    if k >= 1.0:
        return x, y
    if k < 1e-9:
        dx, dy = (-1 if (side or -1) > 0 else 1) * (F().arena_r + r), 0.0
        k = 1.0
    return F().arena[0] + dx / k * 1.0001, F().arena[1] + dy / k * 1.0001


def dist_to_segment(x, y, ox, oy, angle, a, b):
    """Расстояние от точки до отрезка луча из (ox, oy) по углу angle, от a до b по длине."""
    cos, sin = math.cos(angle), math.sin(angle)
    t = max(a, min(b, (x - ox) * cos + (y - oy) * sin))
    return math.hypot(x - (ox + cos * t), y - (oy + sin * t))
