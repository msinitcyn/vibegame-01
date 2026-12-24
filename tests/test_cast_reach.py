"""Касты за пределом дальности: «в точку» — встают на границе дальности по направлению к курсору;
целевые и «Лассо» — не срабатывают, мана и перезарядка не тратятся."""
import math

import pytest

from duel import scaling
from duel.config import BEAR_HP_SHARE, CLOUD_RANGE, TOP
from duel.match import Match


@pytest.fixture
def m():
    match = Match(seed=1, heroes={"blue": "storm", "red": "fire"})
    match.mobs = []
    b, r = match.blue, match.red
    b.x, b.y, r.x, r.y = 300, TOP + 300, 1100, TOP + 300
    b.mana = 500
    return match


@pytest.mark.parametrize("kind", ["foe_freeze", "manadrain", "lasso"])
def test_far_targeted_cast_does_nothing_and_keeps_mana(m, kind):
    b = m.blue
    b.aim, b.reach = 0.0, 2000.0                         # курсор далеко за дальностью
    slot = len(b.inventory.slots) - 1
    b.inventory.slots[slot].kind = kind
    mana = b.mana
    m.use_item(b, slot)
    assert b.mana == mana and b.inventory.cooldown(kind) == 0 and not b.busy


def test_teleport_goes_to_cursor_when_closer(m):
    b = m.blue
    b.aim, b.reach = 0.0, 120.0
    x0 = b.x
    m.apply_step(b, m.red, ("teleport", "aim"))
    assert b.x == pytest.approx(x0 + 120, abs=2)
    b.aim, b.reach = 0.0, 5000.0                         # дальше дальности — на границе к курсору
    x0 = b.x
    m.apply_step(b, m.red, ("teleport", "aim"))
    assert b.x == pytest.approx(x0 + scaling.of("TELEPORT_DIST", b), abs=2)


def test_cloud_stands_at_range_border_toward_cursor(m):
    b = m.blue
    b.aim, b.reach = 0.0, 5000.0
    m.apply_step(b, m.red, ("summon", "cloud", "turret"))
    s = m.summons[-1]
    assert math.hypot(s.x - b.x, s.y - b.y) == pytest.approx(CLOUD_RANGE, abs=2)
    b.aim, b.reach = math.pi / 2, 100.0
    m.apply_step(b, m.red, ("summon", "cloud", "turret"))
    s = m.summons[-1]
    assert (s.x, s.y) == pytest.approx((b.x, b.y + 100), abs=2)


def test_bear_has_share_of_mage_max_hp_and_gives_it_back(m):
    b = m.blue
    max0 = b.max_hp
    b.hp = 5
    m.apply_item(b, "bear")
    assert b.hp == b.max_hp == round(max0 * BEAR_HP_SHARE)
    m.end_bear(b)
    assert b.max_hp == max0 and b.hp == 5
