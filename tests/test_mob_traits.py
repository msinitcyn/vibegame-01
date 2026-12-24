"""Особенности мобов (config.MOB_TRAITS): рывок, очередь, оглушение, замедление."""
from duel import config
from duel.entities import Mob
from tests.conftest import new_match, step


def angry(kind, dist):
    m = new_match()
    m.next_wave = 1e9
    b = m.blue
    b.hp = b.max_hp = 10000
    m.red.x, m.red.y = 1200, config.TOP + 60
    tier, how = kind.split("_")
    mob = Mob(b.x + dist, b.y, hp=500, ranged=how == "ranged", tier=tier, damage=3)
    mob.target, mob.aggro_t = b, 1e9
    m.mobs = [mob]
    return m, b, mob


def test_traits_by_kind():
    assert Mob(0, 0, tier="medium").trait == "dash" and Mob(0, 0, tier="weak").trait is None
    ball = Mob(0, 0, tier="strong")
    ball.roll = True
    assert ball.trait is None                            # колобки — свои правила


def test_medium_melee_dashes():
    m, b, mob = angry("medium_melee", 200)
    mob.dash_cd = 0.0
    x0 = mob.x
    step(m, 0.3)
    assert x0 - mob.x > config.MOB_SPEED * 0.3 * 1.8   # рывок: заметно быстрее обычного шага


def test_medium_ranged_fires_bursts():
    m, b, mob = angry("medium_ranged", 150)
    step(m, 1.0)
    assert 10000 - b.hp == 3 * config.MOB_BURST         # очередь — все снаряды попали


def test_strong_melee_stuns_every_nth_hit():
    m, b, mob = angry("strong_melee", 40)
    stunned = False
    for _ in range(600):
        step(m, 1 / 60)
        stunned = stunned or "mob_stun" in b.effects
        if mob.hits >= config.MOB_STUN_EVERY:
            break
    assert stunned


def test_strong_ranged_slows():
    m, b, mob = angry("strong_ranged", 150)
    speed = b.speed
    step(m, 1.0)
    assert "mob_slow" in b.effects and b.speed < speed
