"""Рост с уровнем: правила CAST_GROWTH (линейно, процент, раз в N уровней, потолок), земля и кривая опыта."""
from duel import config, scaling
from duel.match import Match


def test_linear_percent_every_and_cap(monkeypatch):
    monkeypatch.setattr(config, "CAST_GROWTH", {
        "ROCKET_DAMAGE": {"add": 0.5, "max": 30},
        "BEAM_DAMAGE": {"pct": 10},
        "ACID_DAMAGE": {"add": 1, "every": 5},
    })
    assert scaling.scaled("ROCKET_DAMAGE", 1) == config.ROCKET_DAMAGE
    assert scaling.scaled("ROCKET_DAMAGE", 3) == config.ROCKET_DAMAGE + 1
    assert scaling.scaled("ROCKET_DAMAGE", 25) == 30                       # плато
    assert scaling.scaled("BEAM_DAMAGE", 3) == round(config.BEAM_DAMAGE * 1.1 ** 2, 2)
    assert scaling.scaled("ACID_DAMAGE", 5) == config.ACID_DAMAGE         # ещё не 5 уровней прироста
    assert scaling.scaled("ACID_DAMAGE", 6) == config.ACID_DAMAGE + 1
    assert scaling.scaled("HOLY_R", 25) == config.HOLY_R                  # не в таблице — не растёт
    assert scaling.growth_text("ROCKET_DAMAGE") == "+0.5/rank, max 30"
    assert scaling.growth_text("BEAM_DAMAGE") == "+10%/rank"
    assert scaling.growth_text("ACID_DAMAGE") == "+1 / 5 rank"
    assert scaling.growth_text("HOLY_R") == ""


def test_growth_rules_point_at_real_constants():
    for name, spec in config.CAST_GROWTH.items():
        assert isinstance(getattr(config, name), (int, float)), name
        assert ("add" in spec) != ("pct" in spec), name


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
    CAST_RANK_LEVELS), сила растёт только с рангом, продажа возвращает долю всех рангов."""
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
    assert scaling.of("ROCKET_DAMAGE", p) == round(config.ROCKET_DAMAGE * (1 + config.CAST_RANK_POWER), 2)
    p.level = 25
    while p.inventory.rank(kind) < config.CAST_RANK_MAX:
        assert m.buy(p, kind)
    assert not m.buy(p, kind)                               # выше V — некуда
    from duel.items import mana_cost, mana_of
    k = 1 - config.CAST_RANK_MANA * (config.CAST_RANK_MAX - 1)
    assert mana_of(p, kind) == mana_cost(kind, config.CAST_RANK_MAX) <= round(mana_cost(kind) * k) + 1 < mana_cost(kind)   # дешевле…
    p.inventory.set_cooldown(kind, 10.0)
    assert p.inventory.cooldown(kind) < 10.0                                     # …и перезарядка короче
    slot = p.inventory.kinds().index(kind)
    spent = sum(item_price(kind) * r for r in range(1, config.CAST_RANK_MAX + 1))
    assert m.sell_price(p, kind) == int(spent * config.CAST_SELL_SHARE)
    assert m.sell(p, slot) and p.inventory.rank(kind) == 1 and kind not in p.inventory.kinds()
