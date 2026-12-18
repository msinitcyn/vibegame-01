"""Препятствия поля: фиксированный расклад (duel/rules/forest.py LAYOUT), симметричный поворотом на 180° вокруг
центра арены; сейчас стоят только камни (TREES_ON). Ствол держит всех; срубленное дерево отрастает из пня."""
import math

import pytest

import duel.config as config
import duel.rules.forest as forest
from duel.field import F
from duel.match import Match
from duel.snapshot import snapshot


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setattr(config, "FOREST", True)


def trees(m):
    return [o for o in m.obstacles if o.kind == "tree"]


def rocks(m):
    return [o for o in m.obstacles if o.kind == "rock"]


def test_only_rocks_while_trees_are_off():
    m = Match(seed=1)
    assert not trees(m) and rocks(m)


def test_layout_is_fixed_and_symmetric():
    a, b = Match(seed=1), Match(seed=99)
    assert [(o.x, o.y, o.kind) for o in a.obstacles] == [(o.x, o.y, o.kind) for o in b.obstacles]
    cx, cy = F().arena
    spots = [(o.x, o.y, o.kind) for o in a.obstacles]
    for x, y, kind in spots:                      # у каждого — пара той же породы, повёрнутая на 180°
        assert any(k == kind and abs(2 * cx - x - x2) + abs(2 * cy - y - y2) <= 1 for x2, y2, k in spots)


def test_obstacles_keep_off_mages_shops_and_mob_places():
    m = Match(seed=1)
    for cell in config.MOB_CELL_WEIGHT:                # кемпы встают на любой из этих клеток
        m.spawn_cell_mobs(cell, "weak", dict(config.MOB_TIERS["weak"]))
    slots = [m_.home for m_ in m.mobs]                 # места мобов кемпов
    for o in m.obstacles:
        for p in m.players:
            assert math.hypot(o.x - p.x, o.y - p.y) > 60
        for s in m.shops:
            assert math.hypot(o.x - s.x, o.y - s.y) > s.radius + 20
        for sx, sy in slots:                      # моб встаёт на своё место, камень не выталкивает
            assert math.hypot(o.x - sx, o.y - sy) > config.ROCK_R + config.MOB_RADIUS


@pytest.fixture
def with_trees(monkeypatch):
    monkeypatch.setattr(forest, "TREES_ON", True)


def test_trunk_blocks_mage(with_trees):
    m = Match(seed=1)
    t = trees(m)[0]
    assert m.blocked_at(t.x, t.y, m.blue.radius) is t


def test_felled_tree_leaves_stump_and_regrows(with_trees):
    m = Match(seed=1)
    t = trees(m)[0]
    n = len(trees(m))
    m.hurt_obstacle(t, config.TREE_HP, "bullet")
    m.fell_trees()
    m.age_obstacles(0.01)
    assert len(trees(m)) == n - 1 and len(m.stumps) == 1
    assert snapshot(m)["stumps"][0]["look"] == t.look
    m.regrow_trees(config.TREE_REGROW - 1)
    assert len(trees(m)) == n - 1
    m.regrow_trees(1.5)
    assert len(trees(m)) == n and m.stumps == []


def test_stump_waits_while_someone_stands_on_it(with_trees):
    m = Match(seed=1)
    t = trees(m)[0]
    m.hurt_obstacle(t, config.TREE_HP, "bullet")
    m.fell_trees()
    m.age_obstacles(0.01)
    m.blue.x, m.blue.y = t.x, t.y
    m.regrow_trees(config.TREE_REGROW + 1)
    assert len(m.stumps) == 1
    m.blue.x += 100
    m.regrow_trees(0.1)
    assert m.stumps == []
