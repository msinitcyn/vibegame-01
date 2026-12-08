"""Поле: нейтральная полоса, замедление, арена открыта; каменные колонны арены."""
import math

from duel.commands import Command
from duel.config import ARENA, ARENA_R, BULLET_SPEED, FOE_LAND_DPS, MAX_HP, MOB_RADIUS, TOP
from duel.entities import Bullet, zone_at
from tests.conftest import DT, new_match, step
import pytest

pytestmark = pytest.mark.arena_map          # прежняя карта: арена мобов и кольца волн


def test_zones():
    assert zone_at(*ARENA) == "arena"
    assert zone_at(ARENA[0] + 100, TOP + 20) == "neutral" and zone_at(ARENA[0] - 100, TOP + 20) == "neutral"
    assert zone_at(150, 300) == "blue" and zone_at(850, 300) == "red"


def test_neutral_strip_does_not_burn_arena_does():
    m = new_match()
    b = m.blue
    b.x, b.y = ARENA[0] + 60, TOP + 30
    step(m, 3.0)
    assert b.hp == MAX_HP                            # нейтральная полоса
    b.x, b.y = ARENA
    assert m.danger(b) == (0, None)                  # арена мобов не жжёт
    m.red.land_burn = 1e9                            # земля красного жжёт, пока включено «Жжение земли»
    b.x, b.y = 900, TOP + 30
    step(m, 1.1)
    assert b.hp <= MAX_HP - FOE_LAND_DPS


def columns(m, side):
    return {o.look: o for o in m.obstacles if o.kind == "column" and o.side == side}


def all_columns(m):
    return [o for o in m.obstacles if o.kind == "column"]


def test_no_columns_in_arena_by_default():
    assert all_columns(new_match()) == []


def test_four_columns_on_posts_stay_still():
    m = new_match()
    m.arena_columns()                             # колонны — по вызову (сцены и проверки)
    assert len(all_columns(m)) == 4
    left, right = columns(m, "blue"), columns(m, "red")
    assert all(g.x < ARENA[0] for g in left.values()) and all(g.x > ARENA[0] for g in right.values())
    assert left["ranged"].y < ARENA[1] < left["melee"].y
    posts = [(g.x, g.y) for g in all_columns(m)]
    step(m, 1.0)
    assert m.mob_shots == [] and [(g.x, g.y) for g in all_columns(m)] == posts


def test_column_absorbs_bullets_and_is_indestructible():
    """Колонна — каменное препятствие: пуля гаснет о неё, колонна стоит (прочности нет)."""
    m = new_match()
    m.arena_columns()
    g = columns(m, "blue")["ranged"]
    b = Bullet(g.x + 60, g.y, -BULLET_SPEED, 0, m.red)
    m.bullets = [b]
    for _ in range(6):
        m.step(DT)
    assert not b.alive and m.bullets == [] and g in m.obstacles and g.hp is None


def test_column_blocks_mages_of_both_sides():
    m = new_match()
    m.arena_columns()
    m.blue.apply("firmground")
    for p in (m.blue, m.red):
        g = columns(m, "blue")["melee"]
        p.x, p.y, p.hp = g.x - 60, g.y, 1000
        for _ in range(int(1.0 / DT)):
            m.step(DT, {p.id: Command(move=(1, 0))})
        assert math.hypot(p.x - g.x, p.y - g.y) >= g.thick + p.radius - 0.5
        p.x, p.y = (200, 300) if p is m.blue else (800, 300)


def test_mobs_do_not_spawn_on_columns():
    for seed in range(12):
        m = new_match(seed=seed)
        m.arena_columns()
        for _ in range(10):
            m.spawn_mob_wave()
        for mob in m.mobs:
            assert all(math.hypot(mob.x - g.x, mob.y - g.y) > g.thick + MOB_RADIUS for g in all_columns(m))
        assert len(m.mobs) == 0 or all(math.hypot(m.x - ARENA[0], m.y - ARENA[1]) + m.radius <= ARENA_R
                                       for m in m.mobs)


def test_screen_draws_columns_and_strip(game):
    m = game.match
    m.arena_columns()
    m.blue.x, m.blue.y = ARENA[0] - 40, ARENA[1]
    m.step(DT, {"blue": Command()})
    game.refresh_snap()
    assert sum(o["kind"] == "column" for o in game.snap["obstacles"]) == 4
    game._field_bg = None
    game.draw()
