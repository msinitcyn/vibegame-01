"""Характеристики героев и фракции по шестиугольнику (config.HERO_STATS поверх общих констант)."""
import pytest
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
    m.start()                                 # старт уже был: заряды героя выданы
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


def test_mob_kill_gives_xp_and_level_grows_stats():
    from duel.heroes import stat_of
    m = Match(seed=1, heroes={"blue": "frost", "red": "fire"})
    b = m.blue
    hp, max_hp = b.hp, b.max_hp
    b.xp = config.XP_LEVELS[1] - config.XP_MOB["strong"]      # не хватает одного сильного моба до 2-го уровня
    mob = Mob(500, 300, hp=1, tier="strong")
    m.mobs = [mob]
    mob.hurt(b, 5)
    m.bury_mobs()
    assert b.xp == config.XP_LEVELS[1] and b.level == 2
    g = config.GROWTH
    assert b.max_hp == max_hp + g["hp"] and b.hp == hp + g["hp"]
    assert stat_of(b, "speed") == config.BASE_SPEED + g["speed"]
    assert ("level", "blue", 2) in m.events


def test_zombie_kill_gives_no_xp():
    m = Match(seed=1)
    z = Mob(500, 300, hp=1)
    z.zombie_of = m.red
    m.mobs = [z]
    z.hurt(m.blue, 5)
    m.bury_mobs()
    assert m.blue.xp == 0


def test_int_stats_grow_by_whole_steps():
    from duel.heroes import stat_at
    d = config.BULLET_DAMAGE
    assert stat_at("fire", "damage", 1) == d and stat_at("fire", "damage", 5) == d + int(4 * config.GROWTH["damage"])


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_high_level_artifact_needs_hero_level():
    from duel.items import need_level
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    b = m.blue
    shop = next(s for s in m.shops if s.kind == "blue")
    b.x, b.y = shop.x, shop.y
    b.money = 999
    assert config.ITEM_LEVEL["firering"] == 4 and need_level("firering") == config.ITEM_HERO_LEVEL[4]
    assert not m.buy(b, "firering") and b.money == 999          # слаб — не продают, деньги целы
    b.level = config.ITEM_HERO_LEVEL[4]
    assert m.buy(b, "firering")
    assert need_level("boots") == 1
