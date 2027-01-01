"""Стили основной атаки героев (openspec hero-attack-styles): пуля, луч Света, копьё Воды, камень Земли, серп
Воздуха, сгусток Тьмы; картечь — стиль без героя (тест ставит его герою "shot")."""
import math

import pytest

from duel import config
from duel.commands import Command
from duel.entities import Mob
from duel.heroes import stat, stat_of
from duel.match import STEP, Match


def arena(hero, foe_dx=150, hp=500):
    """Маг hero стоит, моб перед ним на foe_dx вправо; мобы и препятствия — только свои."""
    m = Match(seed=1, heroes={"blue": hero, "red": "fire"})
    m.started = True
    m.mobs, m.obstacles, m.next_wave = [], [], math.inf
    me = m.blue
    me.ammo = 100
    mob = Mob(me.x + foe_dx, me.y, hp)
    mob.speed = 0.0
    m.mobs.append(mob)
    me.aim = 0.0
    return m, me, mob


def run(m, seconds, **cmd):
    for _ in range(round(seconds / STEP)):
        m.step(STEP, {"blue": Command(**cmd), "red": Command()})


def test_style_by_default_is_bullet():
    assert stat("fire", "attack") == config.ATTACK_STYLE == "bullet"
    assert stat("light", "attack") == "ray"
    assert stat("storm", "attack") == "bullet"
    assert all(stat(h, "attack") != "shotgun" for h in config.HEROES)     # картечь ни одному герою не назначена


def test_ray_held_on_mob_one_second():
    m, me, mob = arena("light", 150)
    ammo = me.ammo
    run(m, 1.0, hold=True)
    lost = mob.max_hp - mob.hp
    assert lost == pytest.approx(config.RAY_DPS * stat_of(me, "damage") / config.BULLET_DAMAGE, abs=1.5)
    assert ammo - me.ammo == int(1.0 / config.RAY_AMMO_EVERY)
    assert me.ray is not None
    assert mob.target is me                                   # моб злится на мага


def test_ray_pierces_everyone_on_its_way():
    m, me, mob = arena("light", 100)
    far = Mob(me.x + 200, me.y, 500)
    far.speed = 0.0
    m.mobs.append(far)
    run(m, 1.0, hold=True)
    assert mob.hp < mob.max_hp and far.hp < far.max_hp
    assert mob.max_hp - mob.hp == far.max_hp - far.hp         # насквозь — обоим поровну


def test_ray_released_stops():
    m, me, mob = arena("light", 150)
    run(m, 0.3, hold=True)
    run(m, 0.5)
    assert me.ray is None
    hp = mob.hp
    run(m, 0.5)
    assert mob.hp == hp


def test_ray_beyond_range_and_weaker_than_fire():
    m, me, mob = arena("light", config.RAY_RANGE + 80)
    run(m, 1.0, hold=True)
    assert mob.hp == mob.max_hp
    assert config.RAY_RANGE < config.BULLET_RANGE
    assert config.RAY_DPS < config.BULLET_DAMAGE / config.SHOT_COOLDOWN


def test_ray_stopped_by_wall():
    m, me, mob = arena("light", 200)
    m.add_obstacle("maze_wall", me.x + 100, me.y - 100, math.pi / 2, 200)
    run(m, 1.0, hold=True)
    assert mob.hp == mob.max_hp
    assert me.ray is not None and me.ray[0] < me.x + 101


def test_ray_no_ammo_no_ray():
    m, me, mob = arena("light", 150)
    me.ammo = 0
    run(m, 0.5, hold=True)
    assert me.ray is None and mob.hp == mob.max_hp


def test_ray_on_enemy_mage_shield_absorbs():
    m, me, mob = arena("light", 150)
    m.mobs = []
    foe = m.red
    foe.x, foe.y = me.x + 150, me.y
    hp = foe.hp
    run(m, 0.5, hold=True)
    assert foe.hp < hp


SHOTGUN_HERO = {"attack": "shotgun", "range": config.SHOTGUN_RANGE, "damage": config.SHOTGUN_DAMAGE,
                "shot_cd": config.SHOTGUN_SHOT_CD}


@pytest.fixture
def shotgun(monkeypatch):
    """Картечь ставит тест: Водe на время теста — стиль shotgun с его числами."""
    monkeypatch.setitem(config.HERO_STATS, "frost", dict(SHOTGUN_HERO))
    return "frost"


def one_shot(hero, dist):
    m, me, mob = arena(hero, dist)
    run(m, STEP, fire=True)
    run(m, 1.0)
    return mob.max_hp - mob.hp


def test_shotgun_close_beats_fire_bullet(shotgun):
    close = config.SHOTGUN_RANGE / 2
    assert one_shot(shotgun, close) > one_shot("fire", close)


def test_shotgun_far_misses(shotgun):
    assert one_shot(shotgun, config.SHOTGUN_RANGE + 60) == 0


def test_shotgun_fan_one_ammo_and_even(shotgun):
    m, me, mob = arena(shotgun, 150)
    ammo = me.ammo
    run(m, STEP, fire=True)
    pellets = [b for b in m.bullets if getattr(b, "pellet", False)]
    assert len(pellets) == config.SHOTGUN_PELLETS and me.ammo == ammo - 1
    assert stat(shotgun, "shot_cd") > config.SHOT_COOLDOWN


@pytest.mark.parametrize("hero", ["light", "frost", "earth", "wind", "dark"])
@pytest.mark.parametrize("effect", ["triple", "wavy", "explosive", "vortex", "rapid", "shards", "homing"])
def test_shot_artifacts_do_not_break_styles(hero, effect):
    m, me, mob = arena(hero, 150)
    me.effects[effect] = 5.0
    me.effect_full[effect] = 5.0
    run(m, 0.5, fire=True, hold=True)


@pytest.mark.parametrize("hero", ["light", "frost", "earth", "wind", "dark"])
def test_clone_shoots_without_errors(hero):
    from duel.entities import Clone
    m, me, mob = arena(hero, 150)
    m.clones.append(Clone(me))
    run(m, 3.0)


# ------------------------------------------------------------------ копьё, камень, серп, сгусток (п. 6)

def hero_mobs(hero, spots, hp=500):
    """Маг hero стреляет вправо; мобы в точках spots (dx, dy от мага), стоят."""
    m, me, _ = arena(hero, hp=hp)
    m.mobs = []
    for dx, dy in spots:
        mob = Mob(me.x + dx, me.y + dy, hp)
        mob.speed, mob.speed_k = 0.0, 0.0
        m.mobs.append(mob)
    m.number_new()
    return m, me, m.mobs


def shoot_once(m, seconds=1.5):
    run(m, STEP, fire=True)
    run(m, seconds)


def test_heroes_styles():
    assert stat("frost", "attack") == "spear" and stat("earth", "attack") == "bounce"
    assert stat("wind", "attack") == "push" and stat("dark", "attack") == "toxin"
    assert stat("frost", "shot_cd") == config.SHOT_COOLDOWN          # картечь ушла — и её пауза тоже


def test_spear_pierces_both():
    """Насквозь: два моба один за другим — оба теряют урон копья, каждый раз."""
    m, me, (a, b) = hero_mobs("frost", [(120, 0), (200, 0)])
    shoot_once(m)
    dmg = stat_of(me, "damage")
    assert a.max_hp - a.hp == dmg and b.max_hp - b.hp == dmg


def test_bounce_hits_three_weaker_each():
    """Прыгает: три моба рядом — ранены все, каждый следующий слабее."""
    m, me, mobs = hero_mobs("earth", [(150, 0), (150, 120), (260, 140), (900, 0)])
    shoot_once(m, 2.5)
    lost = [x.max_hp - x.hp for x in mobs]
    assert lost[0] > lost[1] > lost[2] > 0 and lost[3] == 0          # целей — не больше BOUNCE_COUNT
    assert lost[1] == max(1, round(lost[0] * (1 - config.BOUNCE_FALLOFF)))


def test_bounce_not_through_wall():
    m, me, (a, b) = hero_mobs("earth", [(150, 0), (150, 150)])
    m.add_obstacle("maze_wall", me.x + 100, me.y + 75, 0.0, 120)       # стена между мобами
    shoot_once(m, 2.0)
    assert a.hp < a.max_hp and b.hp == b.max_hp


def test_push_knocks_mob_away():
    """Отбросил: моб отлетает от мага на PUSH_DIST."""
    m, me, (a,) = hero_mobs("wind", [(150, 0)])
    x0 = a.x
    shoot_once(m, 0.6)
    assert a.hp < a.max_hp
    assert abs((a.x - x0) - config.PUSH_DIST) < 3


def test_push_stops_at_wall():
    m, me, (a,) = hero_mobs("wind", [(150, 0)])
    m.add_obstacle("maze_wall", me.x + 150 + a.radius + 30, me.y - 80, math.pi / 2, 160)
    x0 = a.x
    shoot_once(m, 0.6)
    assert a.hp < a.max_hp and 0 < a.x - x0 < config.PUSH_DIST - 10


def test_toxin_hit_and_poison():
    """Яд: TOXIN_HIT сразу и TOXIN_DPS × TOXIN_TIME за время яда."""
    m, me, (a,) = hero_mobs("dark", [(150, 0)])
    run(m, STEP, fire=True)
    for _ in range(round(0.6 / STEP)):
        m.step(STEP, {"blue": Command(), "red": Command()})
        if a.hp < a.max_hp:
            break
    assert a.max_hp - a.hp == config.TOXIN_HIT
    run(m, config.TOXIN_TIME + 0.5)
    want = config.TOXIN_HIT + config.TOXIN_DPS * config.TOXIN_TIME
    assert abs((a.max_hp - a.hp) - want) < 0.01


def test_toxin_refresh_not_stack():
    """Обновил: второе попадание — яд снова TOXIN_TIME, тик не вдвое."""
    m, me, (a,) = hero_mobs("dark", [(150, 0)])
    shoot_once(m, 1.0)
    tick = a.venom_tick
    me.shot_cd = 0.0
    shoot_once(m, 0.4)
    assert a.venom_tick == tick and a.venom > config.TOXIN_TIME - 0.5


@pytest.mark.parametrize("hero", ["frost", "earth", "wind", "dark"])
def test_style_bullets_hit_enemy_mage(hero):
    m, me, _ = hero_mobs(hero, [])
    foe = m.red
    foe.x, foe.y = me.x + 160, me.y
    hp = foe.hp
    shoot_once(m, 1.0)
    assert foe.hp < hp


def test_earth_bot_aims_at_the_crowd():
    """Бот Земли целится в группу (камню есть куда прыгать), прочие — в ближнего."""
    from duel.brain import SmartBot
    for hero, want in (("earth", 1), ("fire", 0)):
        m, me, mobs = hero_mobs(hero, [(120, 0), (300, 0), (320, 60), (340, -60)])
        for x in mobs:
            x.target = me
        bot = SmartBot(m, "blue")
        bot.pick_target(me, m.red)
        assert bot.target[1] is mobs[want], hero
