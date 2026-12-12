"""Старт партии: первые MOB_DELAY секунд — без зарядов посоха и мобов, с деньгами; потом волна и заряды."""
from duel.config import AMMO_SPAWN, MOB_DELAY, START_MONEY
from duel.heroes import stat_of
from duel.match import Match
from tests.conftest import DT, step


def test_before_start_no_charges_but_money():
    m = Match(seed=1)
    for p in m.players:
        assert p.ammo == 0 and p.money == START_MONEY
    step(m, MOB_DELAY - 0.5)
    assert not m.started and m.ammo_packs == []              # мобы первой волны уже идут по дорожкам
    assert all(p.ammo == 0 for p in m.players)
    m.blue.cooldown = 0
    m.fire(m.blue)
    assert m.bullets == []                                   # нечем стрелять


def test_first_wave_charges_the_staffs():
    m = Match(seed=1)
    events = []
    for _ in range(int((MOB_DELAY + 0.1) / DT)):
        events += m.step(DT)
    assert m.started and m.mobs
    for p in m.players:
        assert p.ammo == stat_of(p, "ammo") and p.charge_fx > 0
    assert {e[1] for e in events if e[0] == "charged"} == {"blue", "red"}


def test_packs_only_after_start():
    m = Match(seed=1)
    step(m, MOB_DELAY - 0.1)
    assert m.ammo_packs == []
    step(m, AMMO_SPAWN[1] + 0.5)
    assert m.ammo_packs


def test_heal_is_instant_and_cannot_be_interrupted():
    from duel.config import CAST_TIME, ITEM_COOLDOWN
    from tests.conftest import new_match, quiet
    m = quiet(new_match())
    b = m.blue
    b.hp = 1
    m.apply_item(b, "heal")
    assert "heal" not in CAST_TIME and b.hp > 1 and ITEM_COOLDOWN["heal"] == 3


def test_neutral_shop_sells_only_level_one():
    from duel.items import item_level, shop_items
    assert all(item_level(k) == 1 for k in shop_items("frost")["neutral"])
