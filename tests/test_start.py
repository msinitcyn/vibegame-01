"""Старт партии: первые MOB_DELAY секунд — без зарядов посоха и мобов, с деньгами; потом волна и заряды."""
from duel.config import AMMO_PACK, AMMO_SPAWN, ITEM_PRICES, MOB_DELAY, START_MONEY
from duel.heroes import stat_of
from duel.match import Match
from tests.conftest import DT, step


def neutral(m):
    return next(s for s in m.shops if s.kind == "neutral_tl")


def stand_at(m, p, shop):
    p.x, p.y = shop.x, shop.y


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


def test_charges_sold_in_neutral_shop_only_after_start():
    m = Match(seed=1)
    b = m.blue
    stand_at(m, b, neutral(m))
    assert "charges" not in m.shop_stock(neutral(m))
    assert not m.buy(b, "charges") and b.money == START_MONEY
    m.start()
    ammo = b.ammo
    b.money = ITEM_PRICES["charges"]
    assert m.buy(b, "charges")
    assert b.ammo == ammo + AMMO_PACK and b.money == 0 and not any(b.inventory.kinds())     # сразу, мимо инвентаря
    side = next(s for s in m.shops if s.kind == "blue")
    assert "charges" not in m.shop_stock(side)               # у героя в магазине зарядов нет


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
