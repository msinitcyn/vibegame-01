"""Пилотные артефакты новых героев: данные, шаги, магазин и бот."""
from duel.config import BULLET_DAMAGE, HEX_TAKEN, NAPALM_DAMAGE
from duel.entities import Bullet, Mob
from duel.field import F
from duel.items import shop_items
from duel.snapshot import snapshot
from tests.conftest import new_match


def test_shop_new_hero_gets_own_and_founder():
    witch = shop_items("witch")["land"]
    assert set(witch) == {"hex", "evil_eye", "mark", "cauldron"}
    storm = shop_items("storm")["land"]
    assert set(storm) == {"cloud", "homing", "chain", "static"}


def test_hex_increases_taken_damage():
    m = new_match(); b, r = m.blue, m.red
    m.apply_item(b, "hex")
    assert r.effects["hexed"] > 0
    hp = r.hp
    m.bullets = [Bullet(r.x, r.y, 0, 0, b)]
    m.update_bullets(0.016)
    assert r.hp == hp - BULLET_DAMAGE * HEX_TAKEN


def test_ratesteal_and_shadowstep():
    m = new_match(); b, r = m.blue, m.red
    m.apply_item(b, "ratesteal")
    assert "rapid" in b.effects and "slowshot" in r.effects
    r.x, r.y = b.x + 150, b.y
    m.apply_item(b, "shadowstep")
    assert b.x < r.x if r.dir > 0 else b.x > r.x
    assert F().left <= b.x <= F().right


def test_whirlpool_pulls_napalm_burns():
    m = new_match(); b, r = m.blue, m.red
    m.apply_item(b, "whirlpool")                         # воронка у курсора
    z = m.pull_zones[-1]
    r.x, r.y = z.x + 100, z.y
    m.update_pull_zones(0.4)
    assert r.x < z.x + 100
    mob = Mob(*F().arena, hp=30)
    m.mobs.append(mob)
    m.apply_item(b, "napalm")
    assert mob.hp == 30 - NAPALM_DAMAGE


def test_wolf_and_cloud_summon():
    m = new_match(); b = m.blue
    m.apply_item(b, "wolf")
    assert m.summons[0].kind == "wolf" and m.summons[0].behavior == "chase"
    m.summons.clear()
    m.apply_item(b, "cloud")
    assert m.summons[0].kind == "cloud" and m.summons[0].behavior == "turret"
    assert snapshot(m)["summons"][0]["kind"] == "cloud"


def test_bot_applies_pilot_by_hint():
    from duel.brain import SmartBot
    m = new_match(); b, r = m.blue, m.red
    b.items[0] = "hex"
    r.x, r.y = b.x + 100, b.y
    bot = SmartBot(m, "blue", seed=3)
    assert bot.ready_items(b, (r.x, r.y))
