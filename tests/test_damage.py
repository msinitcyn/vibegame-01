"""Расчёт урона (duel/damage.py): бёрст, смертельность, отложенный бёрст, размен; таблица CAST_BURST."""
import pytest

from duel import damage
from duel.config import (CAST_BURST, CAST_STATS, FIRE_RING_DPS, FIRE_RING_TIME, FOE_LAND_DPS, LAND_BURN_COOLDOWN,
                         LAND_BURN_TIME, LAND_DAMAGE, ROCKET_DAMAGE)
from duel.match import Match


@pytest.fixture
def m():
    match = Match(seed=1, heroes={"blue": "fire", "red": "light"})
    match.mobs = []
    match.red.x, match.red.y = match.blue.x + 150, match.blue.y       # рядом, на земле синего
    for p in (match.blue, match.red):
        p.ammo, p.mana = 0, 500
    match.blue.land_burn_cd = match.red.land_burn_cd = 1000.0          # «Жжение» не в счёт, если тест не про него
    return match


def test_every_damage_cast_is_in_the_table():
    for kind, stats in CAST_STATS.items():
        if any(what in ("damage", "dps") for what, _ in stats):
            assert kind in CAST_BURST, kind


def test_rocket_once(m):
    m.blue.inventory.add("rocket")
    b = damage.burst(m, m.blue, m.red, 2.0, dist=500)                # издалека: удар не достаёт, ракета — да
    assert b.casts == pytest.approx(ROCKET_DAMAGE) and b.used == ["rocket"] and b.melee == 0
    assert damage.burst(m, m.blue, m.red, 2.0, dist=1500).casts == 0     # дальше дальности: за окно не дойти


def test_fire_ring_is_capped_by_its_time(m):
    m.blue.inventory.add("firering")
    short = damage.burst(m, m.blue, m.red, 2.0, dist=100).casts
    long = damage.burst(m, m.blue, m.red, 30.0, dist=100).casts
    assert short == pytest.approx(FIRE_RING_DPS * 2.0)
    assert long == pytest.approx(FIRE_RING_DPS * FIRE_RING_TIME)


def test_freeze_adds_sure_hits_to_bullets(m):
    m.blue.ammo = 100
    plain = damage.burst(m, m.blue, m.red, 3.0).bullets
    m.blue.inventory.add("foe_freeze")
    frozen = damage.burst(m, m.blue, m.red, 3.0)
    assert frozen.control > 0 and frozen.bullets > plain


def test_no_mana_no_cast(m):
    m.blue.inventory.add("rocket")
    m.blue.mana = 0
    assert damage.burst(m, m.blue, m.red, 2.0).casts == 0


def test_delayed_burst_waits_for_cooldown(m):
    m.blue.inventory.add("rocket")
    m.blue.inventory.set_cooldown("rocket", 5.0)
    cd = m.blue.inventory.cooldown("rocket")
    assert damage.burst(m, m.blue, m.red, 2.0).casts == 0
    assert damage.burst(m, m.blue, m.red, 2.0, delay=cd + 0.1).casts == pytest.approx(ROCKET_DAMAGE)


def test_spent_land_burn_lowers_delayed_burst(m):
    m.blue.land_burn, m.blue.land_burn_cd = 0.0, 0.0                    # готово: красный стоит на земле синего
    dps = FOE_LAND_DPS * LAND_DAMAGE * m.land_factor(m.red)
    assert damage.burst(m, m.blue, m.red, 5.0).land == pytest.approx(dps * 5.0)
    m.blue.land_burn_cd = LAND_BURN_COOLDOWN                            # потратил — следующее через 30 с
    assert damage.burst(m, m.blue, m.red, 5.0).land == 0
    assert damage.burst(m, m.blue, m.red, 5.0, delay=LAND_BURN_COOLDOWN).land == pytest.approx(dps * min(5.0, LAND_BURN_TIME))


def test_lethal_and_margin(m):
    m.blue.inventory.add("rocket")
    m.red.hp = 5
    ok, margin = damage.lethal(m, m.blue, m.red, 2.0)
    assert ok and margin > 0
    m.red.hp = 10_000
    ok, margin = damage.lethal(m, m.blue, m.red, 2.0)
    assert not ok and margin < 0


def test_shield_counts_in_ehp(m):
    base = damage.ehp(m.red)
    m.red.inventory.add("shield")
    assert damage.ehp(m.red) > base


def test_trade_worst_and_best(m):
    m.blue.ammo = m.red.ammo = 50
    m.red.inventory.add("rocket") if "rocket" in CAST_BURST else None
    t = damage.trade(m, m.blue, m.red)
    assert t.my_ttk > 0 and t.foe_ttk > 0
    assert t.best == 0 and t.worst == pytest.approx(t.my_ttk / t.foe_ttk, rel=0.01)
