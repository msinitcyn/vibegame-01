"""Водяной герой: лужи, кислотный дождь, промахи и замедление."""
import pytest
from duel.commands import Command
from duel.config import ACID_DAMAGE, ACID_TICK, HP_UNIT, FOE_LAND_SLOW, MONEY_DROP, TOP, WATER_DPS, WATER_SLOW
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


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_water_shot_leaves_a_puddle():
    m = new_match()
    b, r = m.blue, m.red
    b.hero = "water"
    b.x, b.y, r.x, r.y = 200, TOP + 120, 420, TOP + 120
    b.aim, b.reach = 0.0, 220
    b.add_item("watertrio")
    slot = b.items.index("watertrio")
    b.item_charges[slot] = 3
    m.use_item(b, slot)
    assert b.item_charges[slot] == 2
    assert any(getattr(x, "water", False) for x in m.bullets)
    for _ in range(90):
        m.step(DT)
    assert m.water and m.water[0].owner is b


def test_puddle_is_enemy_water_and_landswap_converts_only_old_puddles():
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + 120, b.y
    puddle = WaterPuddle(r.x, r.y, b)
    m.water.append(puddle)
    assert m.enemy_water(r) is puddle
    assert m.ground_slow(r) == FOE_LAND_SLOW
    assert m.danger(r) == (WATER_DPS, "water")
    b.x, b.y = r.x, r.y                         # хозяин лужи на своей же луже — не горит
    assert m.danger(b) == (0, None) and m.ground_slow(b) == 1
    b.x, b.y = 200, TOP + 120
    r.x, r.y = puddle.x, puddle.y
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
    mob = Mob(b.x + 210, b.y + 10, hp=20 * HP_UNIT)
    m.mobs = [mob]
    hp = (r.hp, mob.hp)
    m.apply_item(b, "acidrain")
    assert m.acid
    m.age_terrain(ACID_TICK)                    # дождь капает, а не бьёт один раз
    assert r.hp == hp[0] - ACID_DAMAGE and mob.hp == hp[1] - ACID_DAMAGE
    m.age_terrain(ACID_TICK)
    assert r.hp == hp[0] - 2 * ACID_DAMAGE and mob.hp == hp[1] - 2 * ACID_DAMAGE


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


def test_last_hit_pays_on_any_land():
    m = new_match()
    b = m.blue
    for x in (800, 200):                     # чужая земля и своя — деньги сразу добившему
        before = b.money
        mob = Mob(x, TOP + 100, hp=1)
        m.mobs = [mob]
        mob.hurt(b, 1)
        m.bury_mobs()
        assert m.money == [] and b.money == before + MONEY_DROP


def test_water_field_draws(game):
    g = game
    g.start(heroes={"blue": "water", "red": "fire"})
    g.session.match.water.append(WaterPuddle(g.session.match.blue.x + 80, g.session.match.blue.y, g.session.match.blue))
    from duel.entities import AcidRain
    g.session.match.acid.append(AcidRain(g.session.match.blue, g.session.match.red.x, g.session.match.red.y))
    g.session.match.blue.effects["evasion"] = 6
    g.session.match.blue.evade_flash = 0.2
    g.refresh_snap()
    g.draw()
    g.start()


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_water_lmb_uses_three_charges_without_ammo():
    m = new_match()
    b, r = m.blue, m.red
    b.x, b.y, r.x, r.y = 200, TOP + 120, 600, TOP + 120
    b.aim, b.reach = 0.0, 300
    b.ammo = 20
    b.add_item("watertrio")
    slot = b.items.index("watertrio")
    b.item_charges[slot] = 3
    for _ in range(3):
        b.cooldown = 0
        m.step(DT, {"blue": Command(use_slot=slot)})
        assert b.ammo == 20
        for _ in range(60):
            m.step(DT)
    assert b.items[slot] is None and slot not in b.item_charges and len(m.water) >= 1


def test_water_shot_does_not_bounce():
    from duel.field import F
    from duel.entities import Bullet
    m = new_match()
    b = m.blue
    bul = Bullet(F().right - 20, b.y, 500, 0, b)
    bul.water = True
    bul.water_range = 650
    m.bullets = [bul]
    m.update_bullets(0.2)
    assert not bul.alive and bul.bounces == 0 and m.water


def test_evasion_blocks_mob_shot():
    from duel.entities import MobShot
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + 120, b.y
    r.apply("evasion")
    class Always:
        def random(self):
            return 0.0
    r.rng = Always()
    shot = MobShot(r.x, r.y, r)
    m.mob_shots = [shot]
    hp = r.hp
    m.update_mob_shots(DT)
    assert r.hp == hp and not shot.alive


def test_water_volley_is_armed_and_item_stays(game):
    g = game
    g.start(heroes={"blue": "water", "red": "fire"})
    b = g.session.match.blue
    b.add_item("watertrio")
    slot = b.items.index("watertrio")
    g.refresh_snap()
    g.press("blue", "slot", slot)
    assert g.armed.get("blue") == (slot, "watertrio")
    g.press("blue", "fire")
    assert g.play_view.pending["blue"].use_slot == slot
    assert b.items[slot] == "watertrio"          # заряд ещё не истрачен
    g.start()
