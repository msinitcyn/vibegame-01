"""Характеристики героев и фракции по шестиугольнику (config.HERO_STATS поверх общих констант)."""
from duel import config
from duel.entities import Bullet, Mob
from duel.heroes import FACTIONS, HERO_FACTION, faction_distance, stat
from duel.match import Match
from tests.conftest import step


def test_every_hero_has_a_faction_and_stats():
    for h in config.HEROES:
        assert HERO_FACTION[h] in FACTIONS and h in config.HERO_STATS
    assert len(FACTIONS) == 6


def test_faction_hexagon():
    assert faction_distance("fire", "fire") == 0
    assert faction_distance("fire", "light") == 1 and faction_distance("fire", "earth") == 1
    assert faction_distance("fire", "air") == 2
    for a, b in (("fire", "water"), ("light", "dark"), ("air", "earth")):
        assert faction_distance(a, b) == 3


def test_stats_default_to_common_constants():
    assert stat("fire", "hp") == config.MAX_HP and stat(None, "speed") == config.BASE_SPEED


def test_hero_numbers_apply_to_mage(monkeypatch):
    monkeypatch.setitem(config.HERO_STATS, "fire", {"hp": 50, "ammo": 7, "speed": 200, "melee_range": 60})
    m = Match(seed=1, heroes={"blue": "frost", "red": "fire"})
    r = m.red
    assert (r.hp, r.max_hp, r.ammo) == (50, 50, 7) and m.blue.hp == config.MAX_HP
    r.ground_slow = 1.0
    assert r.speed == 200
    r.x, r.y = m.blue.x + r.radius + m.blue.radius + 50, m.blue.y      # дальше обычной досягаемости, ближе своей
    hp = m.blue.hp
    m.melee(r)
    assert m.blue.hp == hp - config.MELEE_DAMAGE


def test_hero_set_before_start_takes_his_numbers(monkeypatch):
    monkeypatch.setitem(config.HERO_STATS, "dark", {"hp": 44})
    m = Match(seed=1)
    m.set_heroes({"blue": "dark", "red": "fire"})
    assert m.blue.hp == m.blue.max_hp == 44


def test_splash_hurts_mobs_around_the_hit(monkeypatch):
    monkeypatch.setitem(config.HERO_STATS, "frost", {"splash": 40})
    m = Match(seed=1, heroes={"blue": "frost", "red": "fire"})
    mine = [Mob(500, 300, hp=10), Mob(530, 300, hp=10), Mob(700, 300, hp=10)]
    m.mobs = list(mine)
    m.guardians = []
    b = Bullet(470, 300, 400, 0, m.blue)
    m.bullets = [b]
    step(m, 0.1)
    hp = [x.hp for x in mine]
    d = config.BULLET_DAMAGE
    assert hp == [10 - d, 10 - d, 10]          # попал в первого, сплеш задел второго, дальнего — нет
