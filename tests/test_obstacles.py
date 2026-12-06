"""Препятствия: одна физика для всех (duel/rules/obstacles.py) и «Стенки» на ней."""
import math

from duel.commands import Command
from duel.config import (
    BULLET_SPEED,
    ETHEREAL,
    MATERIAL_DAMAGE,
    MOB_HIT_COOLDOWN,
    MOB_RANGE,
    PHYSICAL,
    TOP,
    WALL_PACK_HP,
    WALL_PACK_LEN,
    WALL_PACK_W,
)
from duel.entities import Bullet, Mob, Obstacle
from duel.field import F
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


def test_mob_does_not_bash_wall_it_cannot_see_through():
    """Цель за непрозрачной стенкой — моб её не видит: обходит стенку туда, где видел, и стену не бьёт."""
    m = bare()
    m.blue.hp = 1000
    wall = wall_across(m, 450, 300)
    mob = Mob(400, 300, 5)
    mob.target, mob.home = m.red, None
    mob.seen_at = (470, 300)                                 # видел красного прямо за будущей стенкой
    m.red.x, m.red.y = 600, 300
    m.mobs = [mob]
    step(m, MOB_HIT_COOLDOWN * 2)
    assert wall.hp == WALL_PACK_HP and mob.bash is None             # стену не бил — обошёл
    assert mob.x > 450                                              # и вышел к цели


def test_mob_bashes_transparent_wall_when_it_sees_target():
    """Видит цель, а пройти и обойти не может — бьёт явным ударом (замах, дуга), раз в MOB_HIT_COOLDOWN."""
    m = bare()
    m.blue.hp = 1000
    wall = m.add_obstacle("wall_block", 450, TOP, math.pi / 2, F().bottom - TOP)     # во всю высоту — не обойти
    wall.opaque = False                                      # как стекло: держит, но видно
    mob = Mob(400, 300, 5)
    mob.target, mob.home = m.red, None
    m.red.x, m.red.y = 600, 300
    m.mobs = [mob]
    swings = 0
    was = 0.0
    for _ in range(int(MOB_HIT_COOLDOWN * 1.5 / DT)):
        m.step(DT)
        swings += mob.swing > was
        was = mob.swing
    assert mob.x < 450
    assert wall.hp == WALL_PACK_HP - 2 * mob.damage and swings == 2


def test_hidden_mage_is_lost_and_mob_goes_to_last_seen_spot():
    m = bare()
    b = m.blue
    b.apply("firmground")
    b.hp = 1000
    mob = Mob(400, 300, 5, ranged=True)
    mob.target, mob.home = b, None
    b.x, b.y = 250, 300
    m.mobs = [mob]
    m.step(DT)
    assert mob.seen_at == (b.x, b.y) and not mob.blind
    m.mob_shots = []
    wall_across(m, 330, 300)
    b.y = 300                                                 # стоит за стенкой
    step(m, 0.2)
    assert mob.blind and m.mob_shots == [] and mob.seen_at == (250, 300)
    step(m, 3.0)                                              # обходит стенку — снова видит
    assert not mob.blind


def test_mob_does_not_bash_indestructible():
    m = bare()
    col = m.add_obstacle("column", 450, 300)
    mob = Mob(400, 300, 5)
    mob.target, mob.home = m.red, None
    m.red.x, m.red.y = 600, 300
    m.mobs = [mob]
    step(m, 1.0)
    assert col in m.obstacles and mob.swing == 0 and mob.bash is None


def test_ranged_mob_does_not_see_or_shoot_through_wall():
    m = new_match()
    m.mobs = []
    m.obstacles = []
    b = m.blue
    b.apply("firmground")
    mob = Mob(500, 300, 5, ranged=True)
    m.mobs = [mob]
    b.x, b.y = 500 - MOB_RANGE * 0.5, 300
    m.add_obstacle("column", 500 - MOB_RANGE * 0.25, 300)
    assert not m.mob_sees(mob, b)
    mob.target = b
    step(m, 1.0)
    assert m.mob_shots == []
    m.obstacles = []
    assert m.mob_sees(mob, b)
    step(m, 1.0)
    assert m.mob_shots or b.hp < b.max_hp


def test_melee_mob_does_not_hit_through_wall():
    m = bare()
    b = m.blue
    b.apply("firmground")
    b.hp = 1000
    b.x, b.y = 300, 300
    wall_across(m, 300 + b.radius + WALL_PACK_W / 2 + 1, 300)
    mob = Mob(300 + b.radius + WALL_PACK_W + 14, 300, 5)
    mob.target, mob.home = b, None
    m.mobs = [mob]
    step(m, 2.0)
    assert b.hp == 1000


def test_mage_in_corner_of_two_walls_does_not_stick():
    m = bare()
    b = m.blue
    b.apply("firmground")
    b.x, b.y = 300, 300
    m.add_obstacle("wall_block", 320, 320 - WALL_PACK_LEN, math.pi / 2, WALL_PACK_LEN)   # вертикальная справа
    m.add_obstacle("wall_block", 320 - WALL_PACK_LEN, 320, 0.0, WALL_PACK_LEN)          # горизонтальная снизу
    walk(m, "blue", (1, 1), 0.5)                                            # жмётся в угол
    assert all(o.gap(b.x, b.y) >= b.radius - 0.5 for o in m.obstacles)
    walk(m, "blue", (-1, -1), 0.5)                                          # и спокойно уходит
    assert b.x < 290 and b.y < 290


def test_snapshot_has_one_obstacle_list():
    m = new_match()
    snap = snapshot(m)
    assert "guardians" not in snap and "trees" not in snap
    assert snap["obstacles"] == []                       # колонн в арене нет
    m.arena_columns()
    assert [o["kind"] for o in snapshot(m)["obstacles"]].count("column") == 4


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
