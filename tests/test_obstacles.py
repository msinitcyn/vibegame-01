"""Препятствия: одна физика для всех (duel/rules/obstacles.py) и «Стенки» на ней."""
import math

from duel.commands import Command
from duel.config import (
    BULLET_SPEED,
    ETHEREAL,
    MATERIAL_DAMAGE,
    MOB_WALL_EVERY,
    PHYSICAL,
    TOP,
    WALL_PACK_HP,
    WALL_PACK_LEN,
    WALL_PACK_W,
)
from duel.entities import Bullet, Mob, Obstacle
from duel.snapshot import snapshot
from duel.heroes import stat_of
from tests.conftest import DT, new_match, step


def bare():
    """Матч без колонн арены — только то, что тест поставит сам."""
    m = new_match()
    m.obstacles = []
    return m


def wall_across(m, x, y, owner=None):
    """Вертикальная стенка с центром в (x, y)."""
    return m.add_obstacle("wall_block", x, y - WALL_PACK_LEN / 2, math.pi / 2, WALL_PACK_LEN, owner=owner)


def walk(m, pid, move, seconds):
    for _ in range(int(seconds / DT)):
        m.step(DT, {pid: Command(move=move)})


# ------------------------------------------------------------------ геометрия

def test_capsule_overlap_push_out_and_sweep():
    o = Obstacle("wall_block", 100, 100, 0.0, 100)          # отрезок (100..200, 100), толщина WALL_PACK_W
    half = WALL_PACK_W / 2
    assert o.overlaps(150, 100 + half + 5, 10) and not o.overlaps(150, 100 + half + 11, 10)
    x, y = o.push_out(150, 104, 10)
    assert x == 150 and abs(y - (100 + half + 10)) < 0.1
    assert o.overlaps(95, 100, 10)                           # торец — скруглённый
    t = o.sweep(150, 0, 150, 200, 2)
    assert t is not None and abs(150 * 0 + 200 * t - (100 - half - 2)) < 1.0
    assert o.sweep(150, 0, 150, 50, 2) is None
    assert o.crosses(150, 0, 150, 300) and not o.crosses(250, 0, 250, 300)


def test_nature_mask():
    o = Obstacle("column", 0, 0)
    assert o.holds(PHYSICAL) and not o.holds(ETHEREAL)


# ------------------------------------------------------------------ «Стенки»

def test_walls_item_places_wall_across_the_aim():
    m = bare()
    b = m.blue
    b.x, b.y, b.aim, b.reach = 200, TOP + 200, 0.0, 120
    m.apply_item(b, "walls")
    w = m.obstacles[0]
    assert w.kind == "wall_block" and w.owner is b and w.hp == WALL_PACK_HP
    cx = w.x + math.cos(w.angle) * w.length / 2
    cy = w.y + math.sin(w.angle) * w.length / 2
    assert abs(cx - (b.x + 120)) < 1 and abs(cy - b.y) < 1      # у курсора
    assert abs(math.cos(w.angle)) < 1e-6                       # поперёк прицела (прицел вправо — стенка вертикальная)


def test_wall_blocks_mages_of_both_teams():
    m = bare()
    m.blue.apply("firmground")
    for p in (m.blue, m.red):
        x = p.x + (80 if p is m.blue else -80)
        w = wall_across(m, x, p.y, owner=m.blue)
        p.hp = 1000
        walk(m, p.id, (1 if p is m.blue else -1, 0), 1.0)
        assert abs(p.x - x) >= p.radius + WALL_PACK_W / 2 - 0.5
        m.obstacles.remove(w)


def test_wall_stops_bullets_of_any_owner_and_breaks():
    m = bare()
    w = wall_across(m, 400, 300, owner=m.blue)
    for owner in (m.blue, m.red):
        m.bullets = [Bullet(340, 300, BULLET_SPEED, 0, owner)]
        step(m, 0.3)
        assert m.bullets == []
    assert w.hp < WALL_PACK_HP
    while w in m.obstacles:
        m.bullets = [Bullet(340, 300, BULLET_SPEED, 0, m.red)]
        step(m, 0.3)
    assert w not in m.obstacles


def test_melee_hurts_stone_less():
    m = bare()
    b = m.blue
    w = wall_across(m, b.x + b.radius + WALL_PACK_W / 2 + 4, b.y)
    b.melee_cd = 0
    m.melee(b)
    lost = WALL_PACK_HP - w.hp
    assert MATERIAL_DAMAGE[("stone", "melee")] < 1
    assert abs(lost - stat_of(b, "melee_damage") * MATERIAL_DAMAGE[("stone", "melee")]) < 1e-9


def test_mob_stops_at_wall_and_breaks_it():
    m = bare()
    m.blue.hp = 1000
    wall = wall_across(m, 450, 300)
    mob = Mob(400, 300, 5)
    mob.target = m.red
    mob.home = None
    m.red.x, m.red.y = 600, 300
    m.mobs = [mob]
    step(m, MOB_WALL_EVERY * 0.5)
    assert mob.x < 450                                       # упёрся
    assert wall.hp < WALL_PACK_HP                            # и бьёт стенку


def test_mage_in_corner_of_two_walls_does_not_stick():
    m = bare()
    b = m.blue
    b.apply("firmground")
    b.x, b.y = 300, 300
    m.add_obstacle("wall_block", 320, 260, math.pi / 2, WALL_PACK_LEN)     # вертикальная справа
    m.add_obstacle("wall_block", 210, 320, 0.0, WALL_PACK_LEN)             # горизонтальная снизу
    walk(m, "blue", (1, 1), 0.5)                                            # жмётся в угол
    assert all(o.gap(b.x, b.y) >= b.radius - 0.5 for o in m.obstacles)
    walk(m, "blue", (-1, -1), 0.5)                                          # и спокойно уходит
    assert b.x < 290 and b.y < 290


def test_snapshot_has_one_obstacle_list():
    m = new_match()
    snap = snapshot(m)
    assert "guardians" not in snap and "trees" not in snap
    assert [o["kind"] for o in snap["obstacles"]].count("column") == 4


def test_ethereal_body_passes_physical_wall_and_bullet_too():
    m = bare()
    b = m.blue
    b.apply("firmground")
    b.hp = 1000
    b.nature = ETHEREAL
    x = b.x + 60
    wall_across(m, x, b.y)
    walk(m, "blue", (1, 0), 1.0)
    assert b.x > x + WALL_PACK_W                             # прошёл насквозь
    shot = Bullet(x - 60, b.y - 40, BULLET_SPEED, 0, m.red)       # мимо мага, но через стенку
    shot.nature = ETHEREAL
    m.bullets = [shot]
    step(m, 0.25)
    assert shot.alive and shot.x > x
