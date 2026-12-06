"""Мобы приходят в арену по двум дорожкам (сверху и снизу) и обходят препятствия (duel/rules/nav.py)."""
import math

from duel.config import MOB_DELAY, MOB_EVERY, TOP, WALL_PACK_HP
from duel.entities import Bullet, Mob
from duel.field import F
from duel.match import Match
from tests.conftest import DT


def run(m, seconds):
    events = []
    for _ in range(int(seconds / DT)):
        events += m.step(DT)
    return events


def far(m):
    """Маги — у дальних краёв своих земель: мобов не трогают."""
    m.blue.x, m.blue.y = m.blue.land[0] + 30, TOP + 40
    m.red.x, m.red.y = m.red.land[1] - 30, TOP + 40


def test_first_wave_trickles_from_both_lanes_before_its_time():
    m = Match(seed=4)
    far(m)
    seen = {}                                   # моб -> где впервые появился
    times = []
    for _ in range(int((MOB_DELAY + 0.1) / DT)):
        m.step(DT)
        for mob in m.mobs:
            if mob not in seen:
                seen[mob] = (mob.x, mob.y)
                times.append(m.match_time)
    n = sum(m.wave_composition(0).values())
    assert len(seen) == n and m.mob_wave == 1
    ys = [y for _, y in seen.values()]
    top = sum(1 for y in ys if y < F().arena[1])
    assert top in (n // 2, (n + 1) // 2)        # поровну сверху и снизу
    gates = [(x0 + x1) / 2 for x0, _, x1, _ in F().lanes]
    assert all(min(abs(x - g) for g in gates) < 6 for x, _ in seen.values())
    assert all(abs(y - TOP) < 20 or abs(y - F().bottom) < 20 for y in ys)
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert max(times) <= MOB_DELAY and min(gaps) > 1.0     # по одному, равномерно


def test_lane_mobs_walk_to_their_slots():
    m = Match(seed=4)
    far(m)
    run(m, MOB_DELAY + 0.1)
    m.next_wave, m.mob_plan = 1e9, []                  # вторая волна не выходит — смотрим первую
    run(m, 6)
    for mob in m.mobs:
        assert math.hypot(mob.x - mob.home[0], mob.y - mob.home[1]) < 2


def test_second_wave_spreads_over_the_interval():
    m = Match(seed=4)
    far(m)
    run(m, MOB_DELAY + 0.1)
    before = len(m.mobs)
    run(m, MOB_EVERY / 2)
    mid = len(m.mobs)
    run(m, MOB_EVERY / 2)
    assert before < mid < len(m.mobs) or len(m.mobs) == sum(m.mob_slot_counts().values())


def test_no_free_slot_no_mob():
    m = Match(seed=4)
    far(m)
    cap = sum(m.mob_slot_counts().values())
    for _ in range(3):
        m.spawn_mob_wave()
    full = len(m.mobs)
    run(m, MOB_DELAY + MOB_EVERY * 2)
    assert len(m.mobs) <= cap and len(m.mobs) >= full


def test_walking_mob_aggroes_on_damage_not_on_sight():
    m = Match(seed=4)
    far(m)
    run(m, MOB_DELAY / 2)
    mob = next(x for x in m.mobs if x.returning)
    m.blue.x, m.blue.y = mob.x - 60, mob.y              # рядом — но идущий на место не замечает
    m.step(DT)
    assert mob.target is None
    m.bullets.append(Bullet(mob.x - 20, mob.y, 400, 0, m.blue))
    run(m, 0.2)
    assert mob.target is m.blue


def test_mob_walks_around_column_to_home():
    m = Match(seed=4)
    m.obstacles = []
    far(m)
    m.next_wave, m.mob_plan = 1e9, []
    mob = Mob(300, 400, 5)
    mob.home = (420, 400)
    m.mobs = [mob]
    col = m.add_obstacle("column", 360, 400)
    mob.returning = True
    run(m, 3.0)
    assert math.hypot(mob.x - 420, mob.y - 400) < 2
    assert col.gap(mob.x, mob.y) > 0


def test_mob_walks_around_wall_to_mage():
    m = Match(seed=4)
    m.obstacles = []
    m.next_wave, m.mob_plan = 1e9, []
    b = m.blue
    b.apply("firmground")
    b.hp = 1000
    b.x, b.y = 300, 400
    m.add_obstacle("wall_block", 360, 400 - 28, math.pi / 2, 56)
    m.obstacles[-1].opaque = False                      # видит сквозь — но пройти нельзя: обходит
    mob = Mob(420, 400, 5)
    mob.target = b
    m.mobs = [mob]
    run(m, 4.0)
    assert b.hp < 1000                                  # дошёл и ударил
    assert m.obstacles[-1].hp == WALL_PACK_HP           # стенку не ломал — обошёл


def test_mobs_never_leave_mob_land_even_chasing():
    m = Match(seed=4)
    m.blue.apply("firmground")
    m.blue.hp = m.blue.max_hp = 10_000
    run(m, MOB_DELAY + 4)
    for mob in m.mobs:
        mob.target, mob.aggro_t = m.blue, 1e9
    m.blue.x, m.blue.y = 120, 400                          # на своей земле, далеко от овала
    for _ in range(int(6 / DT)):
        m.step(DT)
        for mob in m.mobs:
            assert F().mob_land_has(mob.x, mob.y, mob.radius - 0.5), (mob.x, mob.y)
    near = min(m.mobs, key=lambda x: x.x)
    assert near.x < F().arena[0] - F().arena_r + 40        # стоят у края овала со стороны мага


def test_lane_mob_walks_inside_its_lane():
    m = Match(seed=4)
    far(m)
    for _ in range(int((MOB_DELAY + 3) / DT)):
        m.step(DT)
        for mob in m.mobs:
            i = F().in_lane(mob.x, mob.y)
            if i is None:
                continue
            cut = F().chamfers[i][0][1]                    # начало косой среза
            if (mob.y < cut - mob.radius) if i == 0 else (mob.y > cut + mob.radius):
                x0, _, x1, _ = F().lanes[i]
                assert x0 + mob.radius - 0.5 <= mob.x <= x1 - mob.radius + 0.5


def test_arena_is_an_oval():
    assert F().ry < F().arena_r
    assert F().in_arena(F().arena[0] + F().arena_r - 5, F().arena[1])
    assert not F().in_arena(F().arena[0] + 60, F().arena[1] - F().ry - 5)


def test_lane_meets_oval_with_a_cut_corner():
    for i, poly in enumerate(F().chamfers):
        x0, _, x1, _ = F().lanes[i]
        edge = x1 if i == 1 else x0
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        assert F().in_chamfer(cx, cy) and F().in_arena(cx, cy)          # срез — тоже арена
        assert F().oval(cx, cy) > 1 and F().in_lane(cx, cy) is None       # вне овала и вне дорожки
        assert (cx < edge) if i == 0 else (cx > edge)                    # с внутренней стороны дорожки
