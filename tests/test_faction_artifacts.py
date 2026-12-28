"""Полный набор артефактов фракций: данные, магазин, применение и тексты."""
from duel.config import GEAR_ITEMS, HERO_CASTS, HERO_SHOP_SIZE, ITEM_PRICES, POTIONS, WALL_PACK_COUNT, WALL_PACK_HP
from duel.heroes import HERO_FACTION, HERO_TIMING
from duel.entities import Mob
from duel.field import F
from duel.items import ARTIFACTS, HERO_ONLY_ITEMS, ITEMS, SHELVED_ITEMS, item_help, item_name, shop_items
from tests.conftest import new_match


def test_every_hero_has_full_shop_and_every_artifact_is_priced():
    for hero in HERO_FACTION:
        own = [k for k, h in HERO_ONLY_ITEMS.items() if h == hero and k not in SHELVED_ITEMS]   # отложенные — не в магазине
        assert len(own) >= HERO_SHOP_SIZE, (hero, own)       # у Огня ещё и «Дым» (касты героя — HERO_CASTS)
        want = set(HERO_CASTS[hero]) | set(POTIONS) if hero in HERO_CASTS else set(own)   # основные — касты и банки
        assert set(shop_items(hero)["land"]) == want, hero
    assert set(ITEM_PRICES) == set(ITEMS)
    assert ITEMS["walls"][0] == "self" and ARTIFACTS["walls"].charges == WALL_PACK_COUNT


def test_every_artifact_has_texts_and_applies():
    for kind in ARTIFACTS:
        if kind in GEAR_ITEMS:
            continue
        assert item_name(kind) != f"item.{kind}"
        assert item_help(kind) != f"help.{kind}"
        m = new_match()
        m.apply_item(m.blue, kind)
        assert m.events and m.events[-1][0] == "used", kind


def test_timing_is_complete():
    assert set(HERO_TIMING) == set(HERO_FACTION)


def test_mine_explodes_and_wall_pack_blocks():
    m = new_match(); b, r = m.blue, m.red
    r.x, r.y = b.x + 30, b.y
    m.apply_item(b, "mine")
    mine = m.summons[0]
    hp = r.hp
    m.update_summons(0.1)
    assert not mine.alive and r.hp < hp
    m.obstacles = []
    m.apply_item(b, "walls")
    wall = m.obstacles[0]
    assert wall.kind == "wall_block" and wall.hp == WALL_PACK_HP and wall.shape == "capsule"
    m.hurt_obstacle(wall, 10, "bullet")
    assert wall.hp == WALL_PACK_HP - 10


def test_bot_readies_every_new_artifact():
    from duel.brain import SmartBot
    m = new_match(); b, r = m.blue, m.red
    r.x, r.y = b.x + 80, b.y
    bot = SmartBot(m, "blue", seed=5)
    m.mobs.append(Mob(*F().arena, hp=30))
    bot.remember()
    r.last_cast = "firering"                    # «Воровству» есть что украсть
    old_heroes = {"fire", "frost", "nature", "dark", "light", "earth", "water"}
    for kind, art in ARTIFACTS.items():
        if kind in GEAR_ITEMS or art.hero is None or art.hero in old_heroes or kind == "walls":
            continue
        b.items[0] = kind
        b.hp = b.max_hp // 4 if kind == "ash" else b.max_hp    # «Из пепла» — когда почти убили
        assert bot.ready_items(b, (r.x, r.y)), kind
