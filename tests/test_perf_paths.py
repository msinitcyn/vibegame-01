"""Быстрые пути отрисовки и физики (0.12.1): дают то же, что медленные."""
import math
import random

import pygame

from duel import sprites
from duel.entities import Obstacle


def brute_crosses(o, x0, y0, x1, y1):
    """Прежняя проверка (без отсечения): перебор точек отрезка."""
    if not o.solid or o.gap(x0, y0) < 0:
        return o.solid
    dist = math.hypot(x1 - x0, y1 - y0)
    n = int(math.ceil(dist / max(1.0, o.thick))) if dist > 1e-9 else 0
    return any(o.gap(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) < 0 for i in range(1, n + 1))


def test_line_of_sight_matches_point_sampling():
    rng = random.Random(7)
    shapes = [Obstacle("column", 300, 300), Obstacle("wall_block", 250, 260, 0.7, 56),
              Obstacle("wall_block", 280, 330, math.pi / 2, 56)]
    checked = 0
    for o in shapes:
        for _ in range(400):
            x0, y0, x1, y1 = (rng.uniform(150, 450) for _ in range(4))
            fast = o.crosses(x0, y0, x1, y1)
            assert fast == brute_crosses(o, x0, y0, x1, y1), (o.kind, x0, y0, x1, y1)   # решение то же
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
