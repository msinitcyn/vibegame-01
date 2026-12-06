"""Лес: по FOREST_TREES деревьев на землю синих, землю красных и нейтральную полосу; честный расклад;
ствол держит всех и пули; срубленное дерево отрастает из пня."""
import math

import pytest

import duel.config as config
from duel.field import F
from duel.match import Match
from duel.snapshot import snapshot


@pytest.fixture(autouse=True)
def forest(monkeypatch):
    monkeypatch.setattr(config, "FOREST", True)


def trees(m):
    return [o for o in m.obstacles if o.kind == "tree"]


def test_twenty_trees_per_territory():
    m = Match(seed=1)
    looks = [o.look for o in trees(m)]
    for look in ("blue", "red", "neutral"):
        assert looks.count(look) == config.FOREST_TREES


def test_layout_is_fair_and_same_every_match():
    a, b = Match(seed=1), Match(seed=99)
    assert [(o.x, o.y) for o in trees(a)] == [(o.x, o.y) for o in trees(b)]
    blue = {(o.x, o.y) for o in trees(a) if o.look == "blue"}
    red = {(o.x, o.y) for o in trees(a) if o.look == "red"}
    mirrored = {(round(F().right - (x - F().left)), y) for x, y in blue}
    assert all(min(abs(x - rx) + abs(y - ry) for rx, ry in red) <= 1 for x, y in mirrored)


def test_trees_keep_out_of_arena_spawns_and_shops():
    m = Match(seed=1)
    for o in trees(m):
        assert F().oval(o.x, o.y) >= 1
        for p in m.players:
            assert math.hypot(o.x - p.x, o.y - p.y) > 60
        for s in m.shops:
            assert math.hypot(o.x - s.x, o.y - s.y) > s.radius + 20


def test_trunk_blocks_mage():
    m = Match(seed=1)
    t = trees(m)[0]
    assert m.blocked_at(t.x, t.y, m.blue.radius) is t


def test_felled_tree_leaves_stump_and_regrows():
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


def test_stump_waits_while_someone_stands_on_it():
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
