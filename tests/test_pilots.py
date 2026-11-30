"""Пилотные артефакты новых героев: данные, шаги, магазин и бот."""
from duel.config import HEX_TAKEN, HERO_SHOP_SIZE, NAPALM_DAMAGE
from duel.entities import Bullet, Mob
from duel.field import F
from duel.items import ARTIFACTS, shop_items
from duel.snapshot import snapshot
from tests.conftest import new_match


def test_shop_new_hero_gets_own_and_founder():
    witch = shop_items("witch")["land"]
    assert "hex" in witch and len(witch) == HERO_SHOP_SIZE
    assert {"zombies", "mobswap", "clones", "wall"} & set(witch)
    storm = shop_items("storm")["land"]
    assert "cloud" in storm and len(storm) == HERO_SHOP_SIZE
    assert all(ARTIFACTS[k].hero in ("storm", None) for k in storm)


def test_hex_increases_taken_damage():
    m = new_match(); b, r = m.blue, m.red
    m.apply_item(b, "hex")
    assert r.effects["hexed"] > 0
    hp = r.hp
    m.bullets = [Bullet(r.x, r.y, 0, 0, b)]
    m.update_bullets(0.016)
    assert r.hp == hp - 2 * HEX_TAKEN


def test_ratesteal_and_shadowstep():
    m = new_match(); b, r = m.blue, m.red
    m.apply_item(b, "ratesteal")
    assert "rapid" in b.effects and "sapped" in r.effects
    r.x, r.y = b.x + 150, b.y
    m.apply_item(b, "shadowstep")
    assert b.x < r.x if r.dir > 0 else b.x > r.x
    assert F().left <= b.x <= F().right


def test_whirlpool_pulls_napalm_burns():
    m = new_match(); b, r = m.blue, m.red
    r.x, r.y = b.x + 200, b.y
    m.apply_item(b, "whirlpool")
    m.update_pull_zones(0.4)
    assert r.x < b.x + 200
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
