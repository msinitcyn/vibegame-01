"""Рост с уровнем: правила CAST_GROWTH (линейно, процент, раз в N уровней, потолок), земля и кривая опыта."""
from duel import config, scaling
from duel.match import Match


def test_linear_percent_every_and_cap(monkeypatch):
    monkeypatch.setattr(config, "CAST_GROWTH", {
        "ROCKET_DAMAGE": {"add": 0.5, "max": 10},
        "BEAM_DAMAGE": {"pct": 10},
        "ACID_DAMAGE": {"add": 1, "every": 5},
    })
    assert scaling.scaled("ROCKET_DAMAGE", 1) == config.ROCKET_DAMAGE
    assert scaling.scaled("ROCKET_DAMAGE", 3) == config.ROCKET_DAMAGE + 1
    assert scaling.scaled("ROCKET_DAMAGE", 25) == 10                       # плато
    assert scaling.scaled("BEAM_DAMAGE", 3) == round(config.BEAM_DAMAGE * 1.1 ** 2, 2)
    assert scaling.scaled("ACID_DAMAGE", 5) == config.ACID_DAMAGE         # ещё не 5 уровней прироста
    assert scaling.scaled("ACID_DAMAGE", 6) == config.ACID_DAMAGE + 1
    assert scaling.scaled("HOLY_R", 25) == config.HOLY_R                  # не в таблице — не растёт
    assert scaling.growth_text("ROCKET_DAMAGE") == "+0.5/lvl, max 10"
    assert scaling.growth_text("BEAM_DAMAGE") == "+10%/lvl"
    assert scaling.growth_text("ACID_DAMAGE") == "+1 / 5 lvl"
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
