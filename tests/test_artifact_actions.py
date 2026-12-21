"""Действие каждого артефакта нового героя: не «эффект есть», а мир изменился."""
import math

import pytest

from duel import config
from duel.effects import mult
from duel.entities import Bullet, Mob
from duel.field import F
from duel.items import ARTIFACTS
from duel.snapshot import snapshot
from duel.commands import Command
from tests.conftest import DT, new_match

OLD = {"fire", "frost", "nature", "dark", "light", "earth", "water"}
NEW = [k for k, a in ARTIFACTS.items() if a.hero and a.hero not in OLD]
assert len(NEW) == 68


def setup():
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + 90, b.y
    return m, b, r


def give(m, b, kind):
    b.items[0] = kind
    m.apply_item(b, kind)
    return m, b


@pytest.mark.parametrize("kind", NEW)
def test_artifact_actions(kind):
    m, b, r = setup()
    if kind == "hex":
        m.apply_item(b, "hex"); hp = r.hp
        m.bullets = [Bullet(r.x, r.y, 0, 0, b)]; m.update_bullets(DT)
        assert r.hp < hp
    elif kind == "ratesteal":
        m.apply_item(b, "ratesteal")
        assert "rapid" in b.effects and "slowshot" in r.effects
        assert mult(r, "shot_cd") > 1
    elif kind == "shadowstep":
        old = (b.x, b.y); m.apply_item(b, "shadowstep")
        assert (b.x, b.y) != old and F().left <= b.x <= F().right
    elif kind == "whirlpool":
        m.apply_item(b, "whirlpool"); z = m.pull_zones[-1]       # воронка у курсора
        r.x, r.y = z.x + 50, z.y; old = r.x; m.update_pull_zones(0.4)
        assert r.x < old
    elif kind == "napalm":
        mob = Mob(*F().arena, hp=30); m.mobs.append(mob); m.apply_item(b, "napalm")
        assert mob.hp == 30 - config.NAPALM_DAMAGE
    elif kind == "wolf":
        m.apply_item(b, "wolf"); assert m.summons and m.summons[0].kind == "wolf"
    elif kind == "cloud":
        m.apply_item(b, "cloud"); assert m.summons[0].kind == "cloud"
    elif kind == "bloodrage":
        m.apply_item(b, "bloodrage"); assert mult(b, "shot_cd") < 1
    elif kind == "ash":
        m.apply_item(b, "ash"); lives = b.lives; b.hp = 0; m.step(DT)
        assert b.dead_at is None and b.lives == lives and b.hp > 0
    elif kind == "firewings":
        old = (b.x, b.y); m.apply_item(b, "firewings")
        assert "firewings" in b.effects
        for _ in range(10):                   # полёт — не мгновенно
            m.step(DT)
        assert (b.x, b.y) != old and m.fire_trail
    elif kind == "heat":
        hp = r.hp; m.apply_item(b, "heat"); assert r.hp < hp
    elif kind == "explosive":
        m.apply_item(b, "explosive"); shots = b.shoot(); assert shots and shots[0].splash > 0
    elif kind == "mine":
        m.apply_item(b, "mine"); mine = m.summons[0]; hp = r.hp
        m.update_summons(0.1); assert not mine.alive and r.hp < hp
    elif kind == "rocket":
        hp = r.hp; b.aim = math.atan2(r.y - b.y, r.x - b.x); b.reach = math.hypot(r.x - b.x, r.y - b.y)
        m.apply_item(b, "rocket")
        for _ in range(int((config.ROCKET_FLIGHT + 0.2) / DT)):   # летит по дуге, взрыв — по прилёте
            m.step(DT)
        assert r.hp < hp
    elif kind == "burnstrip":
        r.x, r.y = F().arena[0], b.y; hp = r.hp
        m.apply_item(b, "burnstrip"); m.update_zones(0.5); assert r.hp < hp
    elif kind == "lens":
        b.aim = 0.0; r.x, r.y = b.x + 100, b.y; hp = r.hp
        m.apply_item(b, "lens"); assert r.hp < hp
    elif kind == "scorch":
        m.apply_item(b, "scorch"); assert mult(b, "shot_cd") < 1
    elif kind == "flash":
        m.bullets = [Bullet(b.x + 30, b.y, 0, 0, r)]; m.apply_item(b, "flash")
        assert not m.bullets[0].alive
    elif kind == "heal_mobs":
        mob = Mob(b.x + 30, b.y, hp=5); mob.target = r; m.mobs.append(mob)
        mob.hp = 2; m.apply_item(b, "heal_mobs"); m.update_specials(1.0)
        assert mob.hp > 2
    elif kind == "holy_ground":
        b.hp = 10; r.x, r.y = b.x + 10, b.y; m.apply_item(b, "holy_ground")
        m.update_zones(0.5); assert b.hp > 10 and r.hp < r.max_hp
    elif kind == "blessing":
        b.apply("slow"); m.apply_item(b, "blessing")
        assert "slow" not in b.effects and "shield" in b.effects
    elif kind == "redemption":
        m.apply_item(b, "redemption"); b.hp = 10; m.hurt_player(b, 5)
        b.tick_effects(5); assert b.hp >= 10
    elif kind == "seal_shop":
        m.apply_item(b, "seal_shop"); assert "sealed" in r.effects
        shop = m.shops[0]; r.x, r.y = shop.x, shop.y; r.money = 100
        kind_item = m.shop_stock(shop)[0]
        assert not m.buy(r, kind_item)
    elif kind == "dome":
        m.apply_item(b, "dome"); dome = m.summons[0]
        assert dome.behavior == "block"
        m.bullets = [Bullet(dome.x, dome.y, 0, 0, r)]; m.update_bullets(DT)
        assert dome.hp < dome.max_hp
    elif kind == "guard_aura":
        m.apply_item(b, "guard_aura"); assert mult(b, "taken") < 1
    elif kind == "oath":
        m.apply_item(b, "oath"); assert mult(b, "reflect") > 1
    elif kind == "wrath":
        base = b.hero and __import__("duel.heroes", fromlist=["stat_of"]).stat_of(b, "damage")
        m.apply_item(b, "wrath"); after = __import__("duel.heroes", fromlist=["stat_of"]).stat_of(b, "damage")
        assert after > base
    elif kind == "judgement":
        m.apply_item(b, "judgement"); m.update_specials(0.1); hp = r.hp
        r.x += 30; m.update_specials(1.0); assert r.hp < hp
    elif kind == "blessed_blade":
        b.hp = 10; r.x, r.y = b.x + 10, b.y; mob = Mob(b.x + 20, b.y, hp=20); m.mobs.append(mob)
        m.apply_item(b, "blessed_blade"); hp = r.hp; m.melee(b); assert r.hp < hp and b.hp > 10
    elif kind == "trial":
        old = (b.x, b.y); hp = r.hp; b.aim, b.reach = 0.0, 90.0; m.apply_item(b, "trial")   # курсор — на сопернике
        assert (b.x, b.y) != old and r.hp < hp
    elif kind == "teleport":
        old = (b.x, b.y); b.aim = 0; m.apply_item(b, "teleport")
        assert b.x > old[0] + 100
    elif kind == "shopsteal":
        m.apply_item(b, "shopsteal"); assert any(b.items)
    elif kind == "overclock":
        m.apply_item(b, "overclock"); assert b.speed > 126
    elif kind == "gust":
        m.bullets = [Bullet(b.x + 20, b.y, 0, 0, r)]; m.apply_item(b, "gust")
        assert not m.bullets[0].alive
    elif kind == "homing":
        m.apply_item(b, "homing"); r.x, r.y = b.x + 100, b.y + 100
        m.bullets = [Bullet(b.x, b.y, 400, 0, b)]; old = m.bullets[0].vy
        m.update_bullets(DT); assert m.bullets[0].vy != old
    elif kind == "chain":
        mob = Mob(r.x + 20, r.y, hp=20); m.mobs.append(mob); hp = r.hp
        m.apply_item(b, "chain"); assert r.hp < hp and mob.hp < 20
    elif kind == "static":
        m.apply_item(b, "static"); hp = r.hp; r.aim = math.pi; r.ammo = 10
        m.fire(r); assert r.hp == hp                       # просто выстрел — молнии нет
        m.bullets = [Bullet(b.x + 30, b.y, -400, 0, r)]
        for _ in range(10):
            m.update_bullets(DT)
        assert r.hp < hp                                   # попал — молния в ответ
    elif kind == "tornado":
        m.apply_item(b, "tornado"); t = m.summons[0]; old = (t.x, t.y)
        m.update_summons(0.5); assert (t.x, t.y) != old
    elif kind == "airpit":
        m.apply_item(b, "airpit"); assert r.stunned
    elif kind == "bulletvortex":
        m.apply_item(b, "bulletvortex"); m.bullets = [Bullet(b.x + 80, b.y, 400, 0, b)]
        m.update_bullets(DT); assert math.hypot(m.bullets[0].x - b.x, m.bullets[0].y - b.y) <= 100
    elif kind == "updraft":
        m.apply_item(b, "updraft"); assert m.mob_hidden(b)
    elif kind == "fog":
        m.apply_item(b, "fog"); assert m.hidden(b)
    elif kind == "haze":
        b.aim = 0; m.apply_item(b, "haze")            # «Попутный ветер» — полоса по прицелу
        w = m.winds[-1]
        assert w.factor(b.x + 60, b.y, 1, 0) > 1 > w.factor(b.x + 60, b.y, -1, 0)
    elif kind == "mirage":
        m.apply_item(b, "mirage")
        x0, y0 = b.x, b.y
        for _ in range(20):                           # маг идёт вправо-вниз — копия зеркально влево-вверх
            m.step(DT, {"blue": Command(move=(1, 1))})
        p = next(q for q in snapshot(m)["players"] if q["id"] == "blue")
        assert p["mirage"][0] < x0 < b.x and p["mirage"][1] < y0 < b.y
        foe_view = next(q for q in snapshot(m, "red")["players"] if q["id"] == "blue")
        assert (foe_view["x"], foe_view["y"]) == (round(b.mirage_x, 1), round(b.mirage_y, 1)) and not foe_view["mirage"]
    elif kind == "cloudwall":
        m.apply_item(b, "cloudwall"); assert m.summons[0].kind == "cloudwall"
    elif kind == "regen":
        b.hp = 10; m.apply_item(b, "regen"); b.tick_effects(1); assert b.hp > 10
    elif kind == "wave":
        b.aim = 0; r.x, r.y = b.x + 100, b.y; hp = r.hp
        m.apply_item(b, "wave")                       # фронты катятся по прицелу: ранят, не толкают
        for _ in range(60):
            m.update_surges(DT)
        assert r.hp < hp
    elif kind == "ebb":
        r.ammo = 10; b.ammo = 1; m.apply_item(b, "ebb")
        assert r.ammo < 10 and b.ammo > 1
    elif kind == "anchor":
        b.aim = 0; r.x, r.y = m.cursor_at(b, config.TETHER_RANGE)
        m.apply_item(b, "anchor"); assert "tethered" in r.effects
    elif kind == "tentacle":
        m.apply_item(b, "tentacle"); assert m.summons[0].kind == "tentacle"
    elif kind == "pressure":
        base = r.max_hp; m.apply_item(b, "pressure"); assert r.max_hp < base
        r.tick_effects(6); assert r.max_hp == base
    elif kind == "dive":
        m.apply_item(b, "dive"); hp = b.hp; m.hurt_player(b, 5); assert b.hp == hp and not b.can_fire
    elif kind == "spellsteal":
        r.last_cast = "shield"; b.items[0] = "spellsteal"; b.steal_slot = 0
        m.apply_item(b, "spellsteal")                 # последний каст соперника — в ячейку «Воровства»
        assert b.items[0] == "shield" and b.stolen == "shield"
    elif kind == "backstab":
        r.x, r.y = b.x + 10, b.y; m.apply_item(b, "backstab"); hp = r.hp; m.melee(b); assert r.hp < hp
    elif kind == "damage_steal":
        base = __import__("duel.heroes", fromlist=["stat_of"]).stat_of(b, "damage")
        m.apply_item(b, "damage_steal")
        assert __import__("duel.heroes", fromlist=["stat_of"]).stat_of(b, "damage") > base
    elif kind == "bone_cage":
        m.apply_item(b, "bone_cage"); assert m.bone_hands      # из земли лезут руки
    elif kind == "raise_mob":
        m.apply_item(b, "raise_mob"); assert m.summons[0].kind == "zombie"
    elif kind == "harvest":
        b.hp = 10; mob = Mob(b.x + 20, b.y, hp=1); m.mobs.append(mob)
        m.apply_item(b, "harvest"); mob.alive = False; m.bury_mobs(); assert b.hp > 10
    elif kind == "evil_eye":
        m.apply_item(b, "evil_eye"); r.items[0] = "speed"; hp = r.hp
        m.apply_item(r, "speed"); assert r.hp == hp and "speed" in r.effects
    elif kind == "mark":
        m.apply_item(b, "mark"); assert mult(r, "taken") > 1
    elif kind == "cauldron":
        hp = r.hp; m.apply_item(b, "cauldron"); m.update_zones(0.5)
        assert r.hp < hp and "slow" in r.effects
    elif kind == "biome_wall":
        m.apply_item(b, "biome_wall"); assert m.summons[0].kind == "biome"
    elif kind == "thorns":
        r.x, r.y = b.x + 10, b.y; m.apply_item(b, "thorns"); hp = r.hp; m.melee(r); assert r.hp < hp
    elif kind == "shards":
        m.apply_item(b, "shards"); m.bullets = [Bullet(b.x + 100, b.y, 0, 0, b)]
        m.add_obstacle("column", b.x + 100, b.y); m.update_bullets(DT); assert len(m.bullets) >= 3
    elif kind == "druze":
        m.apply_item(b, "druze"); assert m.summons[0].kind == "druze"
    elif kind == "hawk":
        m.apply_item(b, "hawk"); assert m.summons[0].kind == "hawk"
    elif kind == "pelts":
        m.apply_item(b, "pelts"); assert mult(b, "taken") < 1
    elif kind == "alpha":
        mob = Mob(b.x + 30, b.y, hp=5); mob.target = None; m.mobs.append(mob)
        m.apply_item(b, "alpha"); m.update_mobs(DT); assert mob.target is r
    else:
        raise AssertionError(kind)


def test_every_artifact_has_a_visible_icon():
    import pygame
    from duel.icons import draw_icon
    for kind in ARTIFACTS:
        surf = pygame.Surface((48, 48))
        surf.fill((0, 0, 0))
        draw_icon(surf, kind, (24, 24), 18)
        assert len({tuple(surf.get_at((x, y)))[:3] for x in range(48) for y in range(48)}) > 2, kind


def test_vortex_bullets_seek_target_under_cursor():
    """«Вихрь пуль» кончился: пули, что остались на орбите, доводятся на врага у курсора (в дальности выстрела)."""
    from duel.match import Match
    from duel.entities import Bullet
    m = Match(seed=1, heroes={"blue": "wind", "red": "frost"})
    b, r = m.players
    b.x, b.y = 300.0, 400.0
    r.x, r.y = 300.0, 150.0                           # враг выше мага; прицел — вправо, курсор — на враге
    m.apply_item(b, "bulletvortex")
    m.bullets = [Bullet(b.x + 80, b.y, 400, 0, b)]
    m.update_bullets(1 / 60)
    b.aim, b.reach = math.atan2(r.y - b.y, r.x - b.x), math.hypot(r.x - b.x, r.y - b.y)
    b.effects.pop("vortex")
    m.update_bullets(1 / 60)
    assert m.bullets[0].seek is r
    hp = r.hp
    for _ in range(120):
        m.update_bullets(1 / 60)
    assert r.hp < hp


def test_damage_zone_hurts_enemy_clone():
    """Зона с уроном по врагам бьёт и двойника врага — его жизни, без падения (сбор партий для ИИ, 0.18.0)."""
    from duel.match import Match
    from duel.entities import Clone
    from duel.entities.zones import Zone
    m = Match(seed=1, heroes={"blue": "light", "red": "dark"})
    b, r = m.players
    c = Clone(r)
    c.x, c.y = 600.0, 400.0
    m.clones.append(c)
    hp = c.hp
    m.zones.append(Zone(b, c.x, c.y, 80, 5.0, dps=10))
    m.update_zones(0.5)
    assert c.hp < hp
