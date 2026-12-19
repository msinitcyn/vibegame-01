"""Маршруты по тайлам (duel/routes.py): граф, цена шага для разных ходоков, разные маршруты, «Жжение», бюджет."""
import math
import time

import pytest

from duel import routes
from duel.config import FOE_LAND_DPS, LAND_DAMAGE, ROUTE_BUDGET_MS
from duel.entities import Mob
from duel.match import Match


@pytest.fixture
def m():
    match = Match(seed=3)
    match.mobs = []
    return match


def test_tiles_and_names(m):
    tm = routes.tile_map(m)
    assert tm.cols * tm.rows == 315 == len(tm.centers)
    cx, cy = m.field.cell_point(18, 5) if hasattr(m, "field") else tm.centers[tm.cols * 7 + 10]
    assert tm.name(tm.tile_of(cx, cy)) == "18-5"            # центр поля — клетка 18, подклетка 5


def test_wall_between_tiles_cuts_the_edge(m):
    m.obstacles = []
    tm = routes.tile_map(m)
    a = tm.cols * 7 + 10
    b = a + 1
    assert any(j == b for j, _ in tm.nbrs[a])
    (ax, ay), (bx, _) = tm.centers[a], tm.centers[b]
    m.add_obstacle("wall_block", (ax + bx) / 2, ay - 30, math.pi / 2, 60)    # короткая стенка между центрами
    m.__dict__.pop("_nav", None)                  # сетка обхода кешируется на такт — в тесте такт тот же
    tm = routes.tile_map(m)                                                    # препятствия поменялись — новый граф
    assert all(j != b for j, _ in tm.nbrs[a])


def test_detour_left_and_right(m):
    m.obstacles = []
    tm = routes.tile_map(m)
    y = tm.centers[tm.cols * 7][1]
    m.add_obstacle("wall_block", 600, y - 90, math.pi / 2, 180)              # стенка поперёк пути
    m.__dict__.pop("_nav", None)
    m.red.land_burn_cd = 1000.0                                               # чужая земля сейчас не страшна
    w = routes.Walker.of_player(m, m.blue)
    found = routes.find(m, w, (450, y), (750, y), n=6, deadline=time.perf_counter() + 1)
    assert any(min(p[1] for p in r.points) < y - 90 for r in found)          # обход сверху
    assert any(max(p[1] for p in r.points) > y + 90 for r in found)          # и снизу


def _cross_route(m):
    """Маршрут синего через землю красных: от своей базы до базы красного."""
    w = routes.Walker.of_player(m, m.blue)
    r = routes.find(m, w, (m.blue.x, m.blue.y), (m.red.x, m.red.y), n=1)[0]
    assert r.foe_land_s > 0
    return r


def test_burn_on_cooldown_costs_nothing(m):
    m.red.land_burn, m.red.land_burn_cd = 0.0, 1000.0
    r = _cross_route(m)
    assert r.dmg_now == 0 and r.dmg_worst == 0


def test_burn_ready_is_worst_not_now(m):
    m.red.land_burn, m.red.land_burn_cd = 0.0, 0.0
    r = _cross_route(m)
    dps = FOE_LAND_DPS * LAND_DAMAGE * m.land_factor(m.blue)
    assert r.dmg_now == 0
    assert r.dmg_worst == pytest.approx(dps * min(r.foe_land_s, 8.0), rel=0.05)


def test_burning_now_is_unavoidable(m):
    m.red.land_burn = 1000.0
    r = _cross_route(m)
    assert r.dmg_now > 0 and r.dmg_worst >= r.dmg_now


def test_mob_walks_mob_land_for_free(m, monkeypatch):
    monkeypatch.setattr(m, "on_mob_land", lambda x, y: True)                  # всё поле — земля мобов
    mage = routes.Costs(m, routes.Walker.of_player(m, m.blue))
    mob = routes.Costs(m, routes.Walker.of_mob(Mob(500, 300, 5)))
    assert max(mage.mobland) > 0
    assert max(mob.mobland) == 0 and not any(mob.foe_land)


def test_calm_mob_on_the_way_is_aggroed(m):
    m.obstacles = []
    tm = routes.tile_map(m)
    y = tm.centers[tm.cols * 7][1]
    x = Mob(600, y, 5)
    m.mobs = [x]
    w = routes.Walker.of_player(m, m.blue)
    r = routes.find(m, w, (450, y), (750, y), n=1)[0]
    assert x.id in r.mobs


def test_many_targets_fit_the_budget(m):
    w = routes.Walker.of_player(m, m.blue)
    tm = routes.tile_map(m)
    ends = [tm.centers[i] for i in range(0, len(tm.centers), 16) if tm.open[i]][:20]
    t = time.perf_counter()
    found = routes.find_many(m, w, (m.blue.x, m.blue.y), ends, n=10)
    spent = (time.perf_counter() - t) * 1000
    assert all(len(f) >= 1 for f in found)
    assert spent < ROUTE_BUDGET_MS * 3 + 20                                   # с запасом на медленную машину


def test_2v2_field_has_the_same_tiles_on_a_bigger_field():
    from duel.field import F
    m = Match(seed=2, mode="2v2")
    tm = routes.tile_map(m)
    assert tm.cols * tm.rows == 315
    assert tm.centers[-1][0] > 1200 * 0.9 or F().right > 1200                # поле больше — тайлы крупнее
    w = routes.Walker.of_player(m, m.blue)
    assert routes.find(m, w, (m.blue.x, m.blue.y), (m.red.x, m.red.y), n=2)
