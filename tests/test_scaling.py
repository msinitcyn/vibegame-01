"""Рост с рангом каста: таблица CAST_RANKS (у каждого каста — свои числа по рангам I … V), земля и кривая опыта."""
from duel import config, scaling
from duel.match import Match


def test_rank_table_values_and_text(monkeypatch):
    monkeypatch.setattr(config, "CAST_RANKS", {
        "rocket": {"ROCKET_DAMAGE": (config.ROCKET_DAMAGE, 30, 31, 32, 40)},
        "rapid": {"DURATION.rapid": (config.DURATION["rapid"], 7, 8, 9, 12)},
    })
    assert scaling.scaled("ROCKET_DAMAGE", 1) == config.ROCKET_DAMAGE
    assert scaling.scaled("ROCKET_DAMAGE", 2) == 30
    assert scaling.scaled("ROCKET_DAMAGE", 9) == 40                        # выше V — как на V
    assert scaling.scaled("DURATION.rapid", 5) == 12                        # длительность эффекта
    assert scaling.kind_of("DURATION.rapid") == "rapid"
    assert scaling.scaled("HOLY_R", 5) == config.HOLY_R                    # не в таблице — не растёт
    assert scaling.growth_text("ROCKET_DAMAGE") == "→ 40 (V)"
    assert scaling.growth_text("HOLY_R") == ""


def test_rank_table_covers_all_casts_and_starts_at_base():
    """У каждого каста героев что-то растёт; значение ранга I — сама константа; имя — у одного каста."""
    from duel.heroes import PLAYABLE_HEROES
    from duel.items import is_cast
    from duel.rules.economy import shop_items
    casts = {k for h in PLAYABLE_HEROES for k in shop_items(h)["land"] if is_cast(k)}
    assert casts <= set(config.CAST_RANKS)
    seen = set()
    for kind, table in config.CAST_RANKS.items():
        for name, values in table.items():
            assert len(values) == config.CAST_RANK_MAX, (kind, name)
            assert abs(float(values[0]) - float(scaling.base(name))) < 1e-9, (kind, name)
            assert name not in seen, name
            seen.add(name)


def test_foe_land_fades_with_level():
    m = Match(seed=1, heroes={"blue": "fire", "red": "earth"})
    p = m.players[0]
    p.level = 1
    assert m.land_factor(p) == 1.0 and m.land_slow(p) == config.FOE_LAND_SLOW
    p.level = config.LAND_IMMUNE_LEVEL
    assert m.land_factor(p) == 0.0 and m.land_slow(p) == 1.0


def test_xp_curve_has_25_rising_levels():
    xs = config.XP_LEVELS
    assert len(xs) == 25 and xs[0] == 0 and all(a < b for a, b in zip(xs, xs[1:]))


def test_cast_ranks_buy_price_level_power_and_sell():
    """Ранги кастов: повторная покупка в своём магазине поднимает ранг (цена × номер, уровень героя — по
    CAST_RANK_LEVELS), числа растут по CAST_RANKS, продажа возвращает долю всех рангов."""
    from duel.items import item_price
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    p = m.players[0]
    shop = next(s for s in m.shops if s.kind == p.team)
    p.x, p.y = shop.x, shop.y
    kind = "rocket"
    p.money = 10_000
    assert m.buy(p, kind) and p.inventory.rank(kind) == 1
    p.level = 25
    before = scaling.of("ROCKET_DAMAGE", p)
    assert before == config.ROCKET_DAMAGE                    # уровень героя силу каста не меняет
    p.level = config.CAST_RANK_LEVELS[1] - 1
    assert not m.buy(p, kind)                               # ранг II — ещё рано
    p.level = config.CAST_RANK_LEVELS[1]
    money = p.money
    assert m.buy(p, kind) and p.inventory.rank(kind) == 2
    assert money - p.money == item_price(kind) * 2
    assert scaling.of("ROCKET_DAMAGE", p) == config.CAST_RANKS["rocket"]["ROCKET_DAMAGE"][1]   # ранг — по таблице
    p.level = 25
    while p.inventory.rank(kind) < config.CAST_RANK_MAX:
        assert m.buy(p, kind)
    assert not m.buy(p, kind)                               # выше V — некуда
    from duel.items import mana_cost, mana_of
    assert mana_of(p, kind) == mana_cost(kind, config.CAST_RANK_MAX)            # общей скидки за ранг нет (CAST_RANK_MANA)
    assert p.inventory.max_charges(kind) == config.CAST_RANKS["rocket"]["CHARGE_ITEMS.rocket"][-1]   # ранг V — залп
    slot = p.inventory.kinds().index(kind)
    spent = sum(item_price(kind) * r for r in range(1, config.CAST_RANK_MAX + 1))
    assert m.sell_price(p, kind) == int(spent * config.CAST_SELL_SHARE)
    assert m.sell(p, slot) and p.inventory.rank(kind) == 1 and kind not in p.inventory.kinds()
