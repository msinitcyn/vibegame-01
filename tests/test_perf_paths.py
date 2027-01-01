"""Быстрые пути отрисовки и физики (0.12.1): дают то же, что медленные."""
import math
import random

import pygame

from duel import sprites
from duel.entities import Obstacle


def brute_gap(o, x0, y0, x1, y1):
    """Частый перебор точек отрезка (шаг 0,1 пикс): ближе всего к поверхности — насколько (внутри — меньше 0)."""
    dist = math.hypot(x1 - x0, y1 - y0)
    n = max(1, int(math.ceil(dist / 0.1)))
    return min(o.gap(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1))


def test_line_of_sight_matches_point_sampling():
    rng = random.Random(7)
    shapes = [Obstacle("column", 300, 300), Obstacle("wall_block", 250, 260, 0.7, 56),
              Obstacle("wall_block", 280, 330, math.pi / 2, 56)]
    checked = 0
    for o in shapes:
        for _ in range(400):
            x0, y0, x1, y1 = (rng.uniform(150, 450) for _ in range(4))
            fast = o.crosses(x0, y0, x1, y1)
            g = brute_gap(o, x0, y0, x1, y1)
            if abs(g) > 0.2:                                   # впритирку к краю — перебору не верим
                assert fast == (g < 0), (o.kind, x0, y0, x1, y1)   # решение то же, что у частого перебора
            checked += fast
    assert checked > 50                                        # есть и пересечения, и промахи


def test_sweep_first_contact_unchanged_by_prefilter():
    o = Obstacle("wall_block", 100, 100, 0.0, 100)
    assert o.sweep(150, 0, 150, 50, 2) is None                 # не дошёл — отсечено габаритами
    t = o.sweep(150, 0, 150, 200, 2)
    assert t is not None and 0.3 < t < 0.6


def test_sprites_come_in_screen_format(game):
    screen = pygame.display.get_surface()
    sprites.sprite.cache_clear()
    img = sprites.sprite("mob_weak_melee", 40, False, False, 255, "dir0")
    probe = pygame.Surface((2, 2), pygame.SRCALPHA).convert_alpha(screen)
    assert img.get_masks() == probe.get_masks()
    sprites.sprite.cache_clear()
