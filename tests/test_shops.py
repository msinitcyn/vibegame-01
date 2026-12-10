"""Магазины и деньги: награда с мобов, баланс в снимке, покупка и клики по полосам."""
import json

import pytest

from duel.config import (TOP, ARENA, BOTTOM, CONSUMABLES, GEAR_ITEMS, HERO_CASTS, GEAR_STACK, ITEM_PRICES, MONEY_DROP, SHOP_RADIUS,
                         SHOP_SPRITE_SIZE, SHOP_X, WIDTH)
from duel.entities import Mob, Money
from duel.items import HERO_ONLY_ITEMS, ITEMS, RETIRED_ITEMS, shop_items
from duel.match import Match
from duel.snapshot import snapshot
from tests.conftest import DT


@pytest.fixture
def match(match, monkeypatch):
    from duel.rules import economy
    match.level_gate = False                  # здесь — механика магазина; уровень героя — test_hero_stats
    monkeypatch.setattr(economy, "CARRY_MAX", 6)     # очередь вещей — старые правила (в игре 4, без очереди)
    return match


def stand(m, p, kind=None):
    """Поставить мага на постройку kind (по умолчанию — свой боковой магазин)."""
    shop = next(s for s in m.shops if s.kind == (kind or p.team))
    p.x, p.y = shop.x, shop.y
    return shop


def test_money_drop_is_plain_snapshot_data(match):
    match.drop_money(Mob(500, 300, 3))
    match.step(DT)
    snap = snapshot(match)
    assert snap["money"] and snap["money"][0]["amount"] == MONEY_DROP
    assert snap["money"][0]["id"] is not None
    assert "money" in snap["players"][0]
    assert json.loads(json.dumps(snap)) == snap


def test_money_has_lifetime_and_is_picked_by_touch():
    m = Match(seed=2)
    p = m.blue
    p.money = 0                                   # без стартовых денег
    coin = Money(p.x, p.y)
    m.money = [coin]
    m.step(0.01)
    assert m.money == [] and p.money == MONEY_DROP and m.stats[p.id]["earned"] == MONEY_DROP
    coin2 = Money(p.x + 200, p.y)
    coin2.life = 0.01
    m.money = [coin2]
    m.step(0.02)
    assert m.money == []


def test_shop_catalog_is_deterministic_and_priced():
    for hero in ("frost", "fire", "nature", "dark", "light", "earth"):
        catalog = shop_items(hero)
        assert set(catalog) == {"mob", "neutral", "land"}
        assert catalog["mob"] == GEAR_ITEMS
        assert not (set(catalog["neutral"]) & set(GEAR_ITEMS))
        assert not (set(catalog["neutral"]) & set(HERO_ONLY_ITEMS))
        if hero in HERO_CASTS:                                          # основные герои — касты навсегда
            assert set(catalog["neutral"]) == set(CONSUMABLES)          # нейтральные — расходники
            assert catalog["land"] == tuple(HERO_CASTS[hero])           # свой — 8 кастов героя
        assert all(k in ITEM_PRICES for kinds in catalog.values() for k in kinds)
    all_shop = set(shop_items("frost")["mob"] + shop_items("frost")["neutral"] + shop_items("frost")["land"])
    assert all_shop <= set(ITEMS) and not (all_shop & set(RETIRED_ITEMS))


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_buy_spends_money_and_uses_normal_inventory(match):
    p = match.blue
    stand(match, p)
    p.money = ITEM_PRICES["shield"] + 1
    assert match.buy(p, "shield")
    assert p.money == 1 and "shield" in p.items
    assert match.events[-1] == ("buy", "blue", "shield")
    assert match.stats[p.id]["bought"]["shield"] == 1 and match.stats[p.id]["spent"] == ITEM_PRICES["shield"]


def test_buy_rejects_short_money_wrong_hero_and_full_inventory(match):
    p = match.blue
    stand(match, p)
    p.money = ITEM_PRICES["shield"] - 1
    assert not match.buy(p, "shield") and p.money == ITEM_PRICES["shield"] - 1
    assert "shield" not in p.items
    p.money = 100
    assert not match.buy(p, "beam")                      # Луч — только у Света
    p.items = ["heal", "shield", "wall", "triple"]
    p.queue = ["cleanse", "foe_grow"]
    assert not match.buy(p, "icewalk") and p.money == 100
    assert p.queue == ["cleanse", "foe_grow"]


def test_buy_rejects_full_gear_stack_and_dead_mage(match):
    p = match.blue
    stand(match, p, "arena")
    p.money = 100
    p.gear = ["boots"] * GEAR_STACK
    assert not match.buy(p, "boots") and p.money == 100
    p.dead_at = 0.0
    assert not match.buy(p, "shield") and p.money == 100


@pytest.mark.consumables      # старые магазины: артефакты-расходники в любом магазине
def test_buy_uses_queue_and_gear_slot(match):
    p = match.blue
    stand(match, p)
    p.items = ["heal", "shield", "wall", "triple"]
    p.queue = ["cleanse"]
    p.money = 100
    assert match.buy(p, "icewalk")
    assert p.queue == ["cleanse", "icewalk"] and "icewalk" not in p.items
    stand(match, p, "arena")
    assert match.buy(p, "boots")
    assert p.gear == ["boots"] and all(k != "boots" for k in p.items)


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_buy_requires_standing_on_shop(match):
    p = match.blue
    p.money = 100
    assert not match.at_shop(p)
    assert not match.buy(p, "shield") and p.money == 100
    stand(match, p)
    assert match.at_shop(p)
    assert match.buy(p, "shield") and p.money == 80


def test_each_shop_sells_only_its_own_stock(match):
    shops = {s.kind: s for s in match.shops}
    assert match.shop_stock(shops["blue"]) == shop_items("frost")["land"]
    assert match.shop_stock(shops["red"]) == shop_items("fire")["land"]
    from duel.items import FOG_ONLY
    neutral = tuple(k for k in shop_items("frost")["neutral"] if k not in FOG_ONLY)   # без тумана — без ракеты
    assert match.shop_stock(shops["neutral_tl"]) == neutral
    assert match.shop_stock(shops["neutral_br"]) == neutral
    assert match.shop_stock(shops["arena"]) == GEAR_ITEMS


def test_shop_buildings_stand_at_edges_neutral_corners_and_arena(match):
    shops = {s.kind: s for s in match.shops}
    assert set(shops) == {"blue", "red", "neutral_tl", "neutral_br", "arena"}
    assert shops["blue"].x == SHOP_X and shops["red"].x == WIDTH - SHOP_X
    assert shops["neutral_tl"].x < ARENA[0] and shops["neutral_tl"].y < ARENA[1]
    assert shops["neutral_br"].x > ARENA[0] and shops["neutral_br"].y > ARENA[1]
    assert (shops["arena"].x, shops["arena"].y) == ARENA
    assert shops["blue"].y == BOTTOM - SHOP_RADIUS and shops["red"].y == TOP + SHOP_RADIUS   # дальние углы
    from duel.entities import zone_at
    assert zone_at(shops["neutral_tl"].x, shops["neutral_tl"].y) == "neutral"
    assert zone_at(shops["neutral_br"].x, shops["neutral_br"].y) == "neutral"
    assert SHOP_SPRITE_SIZE < 48


def test_casts_only_in_own_shop_neutral_sells_consumables(match):
    p = match.blue
    p.money = 100
    stand(match, p, "red")                           # чужой магазин: касты — только в своём
    assert not match.buy(p, "triple") and p.money == 100
    stand(match, p, "neutral_tl")                    # нейтральный магазин — банка маны
    assert match.buy(p, "mana") and p.money < 100
    p.money = 100
    stand(match, p, "arena")                         # магазин в арене
    assert match.buy(p, "boots") and p.gear == ["boots"]
    assert not match.buy(p, "shield")                # щита в арене нет


def shop_hit(game, side, kind):
    game.refresh_snap()
    game.draw()
    return next(h for h in game.shop_hits if h["side"] == side and h["kind"] == kind)


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_shop_ui_draws_both_catalogs_with_prices(game):
    game.start()
    game.countdown = 0
    game.match.blue.money = game.match.red.money = 100
    stand(game.match, game.match.blue)
    stand(game.match, game.match.red)
    game.refresh_snap()
    game.draw()
    blue = {h["kind"]: h["price"] for h in game.shop_hits if h["side"] == "blue"}
    red = {h["kind"]: h["price"] for h in game.shop_hits if h["side"] == "red"}
    expect_blue = set(shop_items("frost")["land"])
    expect_red = set(shop_items("fire")["land"])
    assert set(blue) == expect_blue and set(red) == expect_red
    assert all(price == ITEM_PRICES[kind] for kind, price in blue.items())
    assert "shield" in blue and "shield" not in red
    assert all(h["rect"].x < 120 for h in game.shop_hits if h["side"] == "blue")
    assert all(h["rect"].x > 880 for h in game.shop_hits if h["side"] == "red")
    assert len({h["rect"].x for h in game.shop_hits if h["side"] == "blue"}) == 1   # список вертикальный


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_shop_click_buys_for_the_strip_side_only(game):
    game.start()
    game.countdown = 0
    game.mouse_captured = False
    game.match.level_gate = False
    game.match.blue.money = game.match.red.money = 100
    stand(game.match, game.match.blue)
    stand(game.match, game.match.red)
    game.refresh_snap()
    hit = shop_hit(game, "blue", "shield")
    game.on_mouse_move(hit["rect"].center)
    game.on_mouse_button(1, hit["rect"].center)
    game.update()                                      # покупка — в ближайшем такте (команда такта, пишется в повтор)
    assert game.match.blue.money == 80 and "shield" in game.match.blue.items
    assert game.match.red.money == 100 and all(k is None for k in game.match.red.items)
    assert game.snap["players"][0]["money"] == 80
    hit = shop_hit(game, "red", "triple")
    game.on_mouse_move(hit["rect"].center)
    game.on_mouse_button(1, hit["rect"].center)
    game.update()
    assert game.match.red.money == 80 and "triple" in game.match.red.items
    assert game.match.blue.money == 80


def test_neutral_shop_panel_lists_consumables(game):
    game.start()
    game.countdown = 0
    game.mouse_captured = False
    stand(game.match, game.match.blue, "neutral_tl")
    game.refresh_snap()
    game.draw()
    blue = [h for h in game.shop_hits if h["side"] == "blue"]
    assert {h["kind"] for h in blue} == {"mana"}         # до старта — без зарядов
    assert len({h["rect"].x for h in blue}) == 1


def test_enemy_shop_sells_nothing_to_blue(game):
    game.start()
    game.countdown = 0
    game.mouse_captured = False
    game.match.blue.money = 100
    stand(game.match, game.match.blue, "red")
    game.refresh_snap()
    game.draw()
    blue = {h["kind"]: h for h in game.shop_hits if h["side"] == "blue"}
    assert "triple" not in blue                          # касты соперника синему не продаются
    assert game.match.blue.money == 100


def test_panel_closes_when_leaving_shop(game):
    game.start()
    game.countdown = 0
    game.mouse_captured = False
    stand(game.match, game.match.blue)
    game.refresh_snap()
    game.draw()
    assert game.shop_hits
    game.match.blue.x = game.match.shops[0].x + 200
    game.refresh_snap()
    game.draw()
    assert not game.shop_hits and not game.shops_visible()


def test_shop_click_with_short_money_changes_nothing(game):
    game.start()
    game.countdown = 0
    game.mouse_captured = False
    game.match.blue.money = 5
    stand(game.match, game.match.blue)
    game.refresh_snap()
    hit = shop_hit(game, "blue", "shield")
    game.on_mouse_move(hit["rect"].center)
    game.on_mouse_button(1, hit["rect"].center)
    assert game.match.blue.money == 5 and all(k is None for k in game.match.blue.items)


def test_shop_ui_in_network_shows_only_own_side(game):
    game.start()
    game.countdown = 0
    stand(game.match, game.match.blue)
    game.refresh_snap()
    game.net, game.net_session.me, game.net_session.net_waiting = object(), "blue", False
    game.server_info = {"version": "0.11.0", "features": {"shop"}}
    try:
        assert game.shops_visible()
        game.draw()
        assert {h["side"] for h in game.shop_hits} == {"blue"}
    finally:
        game.net, game.net_session.me = None, None
        game.server_info = None


def test_shop_ui_hides_when_server_cannot_buy(game):
    game.start()
    game.countdown = 0
    stand(game.match, game.match.blue)
    game.refresh_snap()
    game.net, game.net_session.me, game.net_session.net_waiting = object(), "blue", False
    game.server_info = {"version": "0.11.0", "features": set()}
    try:
        assert not game.shops_visible()
    finally:
        game.net, game.net_session.me = None, None
        game.server_info = None


def test_network_shop_click_sends_buy_not_local_purchase(game):
    class FakeNet:
        def __init__(self):
            self.sent = []

        def send(self, msg):
            self.sent.append(msg)

    game.start()
    game.countdown = 0
    game.match.blue.money = 100
    stand(game.match, game.match.blue)
    game.refresh_snap()
    game.net, game.net_session.me, game.net_session.net_waiting = FakeNet(), "blue", False
    game.server_info = {"version": "0.11.0", "features": {"shop"}}
    try:
        game.buy_item("blue", "shield")
        assert game.net.sent == [{"type": "buy", "kind": "shield"}]
        assert game.match.blue.money == 100                   # локально не списали
    finally:
        game.net, game.net_session.me = None, None
        game.server_info = None


def test_shop_row_is_highlighted_under_cursor(game):
    game.start()
    game.countdown = 0
    game.mouse_captured = False
    stand(game.match, game.match.blue)
    game.refresh_snap()
    game.draw()
    hit = next(h for h in game.shop_hits if h["side"] == "blue")
    game.ui_mouse = hit["rect"].center
    game.draw()
    assert {k: game.shop_hover[k] for k in ("side", "kind")} == {"side": "blue", "kind": hit["kind"]}
    game.ui_mouse = (hit["rect"].centerx, hit["rect"].centery + 500)
    game.draw()
    assert game.shop_hover is None


def test_shop_works_in_2v2(game):
    game.start(mode="2v2")
    game.countdown = 0
    stand(game.match, game.match.blue)
    game.refresh_snap()
    game.draw()
    assert len(game.match.players) == 4 and game.shops_visible()
    assert any(h["side"] == "blue" for h in game.shop_hits)


def test_buy_is_recorded_and_replayed():
    """Покупка — часть команды такта: повтор партии с покупкой воспроизводит её (деньги, артефакт)."""
    from duel.commands import Command
    from duel.match import Match, STEP
    from duel.replay import Player as ReplayPlayer, Recorder
    m = Match(seed=3, heroes={"blue": "fire", "red": "frost"})
    stand(m, m.blue)
    m.blue.money = 100
    kind = next(iter(m.shop_stock(m.shop_for(m.blue))))
    rec = Recorder(m, "test")
    for i in range(30):
        c = {"blue": Command(buy=kind if i == 5 else None)}
        rec.tick(c)
        m.step(STEP, c)
    assert m.blue.money < 100
    r = ReplayPlayer(rec.data(m))
    r.match.blue.money = 100                           # как в партии перед записью
    stand(r.match, r.match.blue)
    while not r.done:
        r.step()
    assert r.match.blue.money == m.blue.money and r.match.blue.items == m.blue.items
