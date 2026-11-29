"""Водяной герой: лужи, кислотный дождь, промахи и замедление."""
from duel.commands import Command
from duel.config import FOE_LAND_SLOW, MONEY_DROP, TOP, WATER_DPS, WATER_SLOW
from duel.entities import Bullet, Mob, WaterPuddle
from tests.conftest import DT, new_match


def test_water_hero_and_items_exist():
    from duel.config import HEROES, HERO_ONLY_ITEMS
    from duel.items import ITEMS, shop_items
    assert "water" in HEROES
    for kind in ("watertrio", "acidrain", "evasion", "foe_slow"):
        assert HERO_ONLY_ITEMS[kind] == "water"
    assert {"watertrio", "acidrain", "evasion", "foe_slow"} <= set(ITEMS)
    assert {"watertrio", "acidrain", "evasion", "foe_slow"} <= set(shop_items("water")["land"])


def test_water_shot_leaves_a_puddle():
    m = new_match()
    b, r = m.blue, m.red
    b.hero = "water"
    b.x, b.y, r.x, r.y = 200, TOP + 120, 420, TOP + 120
    b.aim, b.reach = 0.0, 220
    b.add_item("watertrio")
    m.apply_item(b, "watertrio")
    assert b.water_shots == 3
    m.step(DT, {"blue": Command(fire=True)})
    assert any(getattr(x, "water", False) for x in m.bullets)
    for _ in range(90):
        m.step(DT)
    assert m.water and m.water[0].owner is b
    assert b.water_shots == 2


def test_puddle_is_enemy_water_and_landswap_converts_only_old_puddles():
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + 120, b.y
    puddle = WaterPuddle(r.x, r.y, b)
    m.water.append(puddle)
    assert m.enemy_water(r) is puddle
    assert m.ground_slow(r) == FOE_LAND_SLOW
    assert m.danger(r) == (WATER_DPS, "water")
    r.effects["icewalk"] = 2
    assert m.ground_slow(r) == 1 and m.danger(r)[0] == 0
    del r.effects["icewalk"]
    m.apply_item(b, "landswap")                 # обмен после выстрела — лужа стала землёй
    assert puddle.earth and m.danger(r) == (2, "earth")
    fresh = WaterPuddle(b.x + 200, b.y, b)
    m.water.append(fresh)                       # новый выстрел уже после обмена
    assert not fresh.earth


def test_acid_rain_damages_heroes_and_mobs():
    m = new_match()
    b, r = m.blue, m.red
    b.add_item("acidrain")
    b.aim, b.reach = 0.0, 200
    r.x, r.y = b.x + 200, b.y
    mob = Mob(b.x + 210, b.y + 10, hp=20)
    m.mobs = [mob]
    hp = (r.hp, mob.hp)
    m.apply_item(b, "acidrain")
    assert m.acid
    assert r.hp == hp[0] - 6 and mob.hp == hp[1] - 6


def test_evasion_blocks_a_ranged_hit(monkeypatch):
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + 120, b.y
    r.apply("evasion")
    class Always:
        def random(self):
            return 0.0
    r.rng = Always()
    m.bullets = [Bullet(r.x, r.y, 0, 0, b)]
    hp = r.hp
    m.update_bullets(DT)
    assert r.hp == hp and not m.bullets[0].alive


def test_slow_stacks_with_ground():
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + 120, b.y
    m.water.append(WaterPuddle(r.x, r.y, b))
    normal = r.speed
    r.apply("slow")
    assert r.speed < normal * (1 - WATER_SLOW) + 1


def test_money_is_not_dropped_on_enemy_land():
    m = new_match()
    b = m.blue
    mob = Mob(800, TOP + 100, hp=1)          # правая земля — чужая для синего
    m.mobs = [mob]
    mob.hurt(b, 1)
    m.bury_mobs()
    assert m.money == []
    mob = Mob(200, TOP + 100, hp=1)          # своя земля — деньги падают
    m.mobs = [mob]
    mob.hurt(b, 1)
    m.bury_mobs()
    assert m.money and m.money[0].amount == MONEY_DROP


def test_water_field_draws(game):
    g = game
    g.start(heroes={"blue": "water", "red": "fire"})
    g.match.water.append(WaterPuddle(g.match.blue.x + 80, g.match.blue.y, g.match.blue))
    from duel.entities import AcidRain
    g.match.acid.append(AcidRain(g.match.blue, g.match.red.x, g.match.red.y))
    g.match.blue.effects["evasion"] = 6
    g.match.blue.evade_flash = 0.2
    g.refresh_snap()
    g.draw()
    g.start()
