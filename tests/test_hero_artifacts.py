"""Артефакты героев: ледяная тропа, стена деревьев, притяжение тьмы, угасание от мага."""
import math

import pytest

from duel import config
from duel.commands import Command
from duel.config import (FIELD_RIGHT, FOE_LAND_DPS, HERO_FADE, MAX_HP, TOP, TREE_LENGTH,
                         TREE_TIME, TREE_W)
from duel.entities import Bullet, Mob
from tests.conftest import DT, new_match, step, cast_on



def walk(m, pid, move, seconds):
    for _ in range(round(seconds / DT)):
        m.step(DT, {pid: Command(move=move)})


# ------------------------------------------------------------------ ледяная тропа

def test_icewalk_no_burn_and_trail():
    m = new_match()
    b = m.blue
    b.x, b.y = 450, TOP + 40                             # нейтральная полоса у края поля
    m.apply_item(b, "icewalk")
    walk(m, "blue", (1, 0), 3.8)                         # уходит на землю красного (через полосу)
    assert b.on_foe_land() and b.hp == MAX_HP
    assert len(m.ice) > 10 and all(t.owner is b for t in m.ice)


def test_foe_on_trail_burns_and_own_trail_is_safe_after():
    m = new_match()
    b, r = m.blue, m.red
    b.x, b.y = 300, TOP + 40
    m.apply_item(b, "icewalk")
    walk(m, "blue", (1, 0), 1.5)
    b.effects.pop("icewalk")                             # эффект кончился, а след ещё лежит
    trail = m.ice[-3]
    b.x, b.y = trail.x, trail.y                          # Холод на своём следе на чужой земле
    r.x, r.y = m.ice[2].x, m.ice[2].y                    # красный — на следе (у себя или у синего)
    hp_b = b.hp
    b.land_burn = 5.0                                    # тропа жжёт, пока Холод включил «Жжение»
    step(m, 1.1)
    assert b.hp == hp_b                                  # своё — не жжёт
    assert r.hp <= MAX_HP - FOE_LAND_DPS                 # чужой след — жжёт


def test_trail_melts():
    m = new_match()
    b = m.blue
    m.apply_item(b, "icewalk")
    walk(m, "blue", (0, 1), 0.5)
    assert m.ice
    b.effects.pop("icewalk")
    step(m, 7.0)
    assert m.ice == []


# ------------------------------------------------------------------ стена деревьев

def nature(m, aim=0.0):
    b = m.blue
    b.x, b.y, b.aim = 200, TOP + 200, aim
    m.apply_item(b, "trees")
    step(m, 0.4)
    return next(o for o in m.obstacles if o.kind == "trees")


def test_trees_grow_and_block_mage():
    m = new_match()
    t = nature(m, aim=0.0)                               # стена вправо от синего
    assert t.length == TREE_LENGTH
    assert t.x + t.length + TREE_W / 2 <= FIELD_RIGHT + 0.01   # не выходит за поле
    r = m.red
    r.x, r.y = 400, t.y - 60                             # над стеной, идёт вниз: сквозь проходит, но ползёт и колется
    hp = r.hp = r.max_hp
    walk(m, "red", (0, 1), 1.0)
    assert r.y < t.y                                     # за секунду не прошёл
    assert r.hp < hp                                     # и уже исколот
    from duel.config import TREE_CROSS
    r.hp = r.max_hp
    walk(m, "red", (0, 1), 8.0)
    assert r.y > t.y + r.radius + TREE_W / 2             # прополз насквозь
    lost = (r.max_hp - r.hp) / r.max_hp
    assert TREE_CROSS * 0.7 < lost < TREE_CROSS * 1.2    # маг 1-го уровня сквозь стену I — около TREE_CROSS жизней


def test_trees_stop_bullets_shots_and_mobs():
    m = new_match()
    t = nature(m, aim=-math.pi / 2)                      # стена вверх от синего
    x = t.x
    m.bullets = [Bullet(x + 80, t.y - 100, -520, 0, m.red)]
    mob = Mob(x - 60, t.y - 100, 5)
    mob.target = m.red                                   # идёт к красному — справа, через стену
    m.red.x, m.red.y = x + 200, t.y - 100
    m.mobs = [mob]
    step(m, 0.5)
    assert m.bullets == []                               # пулю погасили деревья
    assert mob.x < x                                     # моб упёрся


def test_trees_fade_from_the_mage():
    m = new_match()
    t = nature(m)
    step(m, TREE_TIME - 0.4 - HERO_FADE / 2)             # середина угасания
    assert 0 < t.start < t.length                        # ближняя к магу часть уже исчезла
    step(m, HERO_FADE)
    assert not any(o.kind == "trees" for o in m.obstacles)


# ------------------------------------------------------------------ огненное лассо

def test_lasso_drags_foe_to_fire():
    m = new_match()
    b, r = m.blue, m.red
    b.x, b.y, r.x, r.y = 200, TOP + 40, 560, TOP + 40    # красный у центральной линии на своей земле
    r.hp = 1000
    m.apply_item(b, "lasso")
    assert "lassoed" in r.effects
    step(m, 2.0)
    assert r.x < 500                                     # затянут на землю синего


def test_lasso_cannot_be_escaped():
    m = new_match()
    b, r = m.blue, m.red
    b.x, b.y, r.x, r.y = 200, TOP + 40, 700, TOP + 40
    r.hp = 1000
    m.apply_item(b, "lasso")
    x0 = r.x
    walk(m, "red", (1, 0), 1.0)                          # бежит прочь
    assert r.x < x0                                      # всё равно тянет к Огню, только медленнее
    still = r.x
    m2 = new_match()
    m2.blue.x, m2.blue.y, m2.red.x, m2.red.y = 200, TOP + 40, 700, TOP + 40
    m2.red.hp = 1000
    m2.apply_item(m2.blue, "lasso")
    step(m2, 1.0)                                        # стоит — тянет быстрее
    assert m2.red.x < still


# ------------------------------------------------------------------ восставшие мертвецы

def dark_with_mobs(n=3, dist=60):
    m = new_match()
    m.set_heroes({"blue": "dark", "red": "fire"})
    b = m.blue
    b.x, b.y = 300, TOP + 200
    m.mobs = [Mob(b.x + dist + 30 * i, b.y, 5) for i in range(n)]
    m.next_wave = 1e9
    return m


def test_raise_up_to_max_nearest():
    from duel.config import ZOMBIE_MAX
    m = dark_with_mobs(n=4)
    m.apply_item(m.blue, "zombies")
    z = [x for x in m.mobs if x.zombie_of is m.blue]
    assert len(z) == ZOMBIE_MAX and z == m.mobs[:ZOMBIE_MAX]          # ближайшие
    far = dark_with_mobs(n=1, dist=400)
    far.apply_item(far.blue, "zombies")
    assert far.mobs[0].zombie_of is None                                # далеко — не оживает


def test_zombies_do_not_absorb_damage_for_owner():
    m = dark_with_mobs(n=2)
    b = m.blue
    m.apply_item(b, "zombies")
    m.bullets = [Bullet(b.x - 40, b.y, 520, 0, m.red)]
    step(m, 0.2)
    assert b.hp < MAX_HP                                 # пуля — в мага, зомби урон не забирают
    assert all(x.hp == 5 for x in m.zombies_of(b))


def test_own_bullets_pass_zombies_foe_bullets_hit():
    m = dark_with_mobs(n=1)
    b = m.blue
    m.apply_item(b, "zombies")
    z = m.mobs[0]
    z.x, z.y = 600, TOP + 40
    m.bullets = [Bullet(z.x - 60, z.y, 520, 0, b)]
    step(m, 0.2)
    assert z.hp == 5
    m.bullets = [Bullet(z.x + 60, z.y, -520, 0, m.red)]
    step(m, 0.2)
    assert z.hp < 5 and z.zombie_of is b


def test_zombie_attacks_mob_going_for_owner():
    m = dark_with_mobs(n=1)
    b = m.blue
    m.apply_item(b, "zombies")
    z = m.mobs[0]
    enemy = Mob(z.x + 120, z.y, 5)
    enemy.target = b
    m.mobs.append(enemy)
    step(m, 2.0)
    assert enemy.hp < 5 and enemy.target is z            # ударил зомби — моб злится на зомби, не на мага


def test_zombie_goes_for_foe_and_expires_without_drop():
    from duel.config import ZOMBIE_TIME
    m = dark_with_mobs(n=1)
    b, r = m.blue, m.red
    r.x, r.y = 470, TOP + 200                            # в пределах поводка от Тьмы
    r.hp = 1000                                          # зомби бьёт красного — не дать партии кончиться
    m.apply_item(b, "zombies")
    z = m.mobs[0]
    d0 = math.hypot(r.x - z.x, r.y - z.y)
    step(m, 1.0)
    assert math.hypot(r.x - z.x, r.y - z.y) < d0
    step(m, 4.0)
    assert r.hp < 1000                                   # дошёл и бьёт
    step(m, ZOMBIE_TIME)
    assert z not in m.mobs and m.artifacts == []


# ------------------------------------------------------------------ медведь

def test_bear_is_big_fast_melee_and_returns_old_hp():
    from duel.config import BASE_RADIUS, BEAR_HP_SHARE, BEAR_SIZE, BEAR_SPEED, DURATION
    m = new_match()
    b = m.blue
    b.hp = 6
    max0 = b.max_hp
    BEAR_HP = round(max0 * BEAR_HP_SHARE)
    speed0 = b.speed
    spot = (b.x, b.y)
    m.apply_item(b, "bear")
    assert b.hp == BEAR_HP and b.radius == BASE_RADIUS * BEAR_SIZE
    assert b.speed == pytest.approx(speed0 * BEAR_SPEED) and BEAR_SPEED > 1 and not b.can_fire   # быстрее мага
    assert BEAR_HP_SHARE == 1.3
    m.hurt_player(b, 10)
    assert b.hp == BEAR_HP - 10
    for _ in range(round(2 / DT)):                       # медведь ушёл
        m.step(DT, {"blue": Command(move=(0, 1))})
    assert b.y > spot[1] + 50
    step(m, DURATION["bear"])
    assert b.hp == 6 and "bear" not in b.effects and b.bear_saved is None and b.max_hp == max0
    assert b.y > spot[1] + 50                            # маг — там, где кончился медведь, а не где превратился


def test_bear_defeated_mage_returns_alive():
    """Медведя убили — маг не погибает: остаётся там, где кончился медведь, с прежними жизнями."""
    from duel.config import DEATH_TIME
    m = new_match()
    b = m.blue
    b.hp = 3
    m.apply_item(b, "bear")
    BEAR_HP = b.hp
    b.y += 80
    spot = (b.x, b.y)                                    # где медведя убили
    m.hurt_player(b, BEAR_HP + 5)
    assert b.hp == 3 and "bear" not in b.effects and b.bear_saved is None and (b.x, b.y) == spot
    step(m, DEATH_TIME + 0.1)
    assert b.dead_at is None and not m.winner


def test_bear_melee_reaches_further_and_hits_harder():
    from duel.config import BEAR_MELEE_DAMAGE, MELEE_RANGE
    m = new_match()
    b = m.blue
    m.apply_item(b, "bear")
    mob = Mob(b.x + b.radius + MELEE_RANGE + 30 + 18, b.y, 10)
    m.mobs = [mob]
    m.melee(b)
    assert mob.hp == 10 - BEAR_MELEE_DAMAGE


# ------------------------------------------------------------------ огненный круг

def ring_match():
    from duel.config import FIRE_RING_R
    m = new_match()
    b, r = m.blue, m.red
    r.hero = "frost"                                        # не огненный: круг его держит
    b.x, b.y, r.x, r.y = 150, TOP + 200, 450, TOP + 300      # соперник в радиусе кольца
    r.hp = 1000
    b.aim, b.reach = math.atan2(r.y - b.y, r.x - b.x), math.hypot(r.x - b.x, r.y - b.y)   # курсор — на сопернике
    m.apply_item(b, "firering")
    ring = m.rings[0]
    assert (ring.x, ring.y) == pytest.approx((r.x, r.y)) and r in ring.inside and b not in ring.inside
    return m, ring, FIRE_RING_R


def test_ring_traps_and_burns_at_wall():
    m, ring, R = ring_match()
    r = m.red
    step(m, 0.5)
    assert r.hp == 1000                                  # в середине не жжёт
    walk(m, "red", (0, 1), 1.5)                          # бежит к стене
    assert math.hypot(r.x - ring.x, r.y - ring.y) <= R - r.radius + 0.01
    assert r.hp <= 1000 - 4                              # ~1 с у стены — 4 жизни


def test_ring_bullets_out_die_in_pass():
    m, ring, R = ring_match()
    r, b = m.red, m.blue
    m.bullets = [Bullet(ring.x, ring.y - R + 20, 0, -520, r),        # изнутри наружу
                 Bullet(ring.x - R - 30, ring.y + 60, 520, 0, b)]    # снаружи внутрь
    step(m, 0.2)
    owners = [x.owner for x in m.bullets]
    assert r not in owners and b in owners


def test_ring_keeps_outsiders_out():
    m, ring, R = ring_match()
    b = m.blue
    b.hp = 1000
    b.effects["icewalk"] = 99                            # чужая земля не жжёт — проверяем только огонь
    b.x, b.y = ring.x - R - 60, ring.y
    walk(m, "blue", (1, 0), 1.0)
    assert math.hypot(b.x - ring.x, b.y - ring.y) >= R + b.radius - 0.01
    assert b.hp == 1000                                  # свой огонь не жжёт


# ------------------------------------------------------------------ чьи артефакты

def test_hero_items_are_only_in_their_own_shop():
    from duel.items import shop_items
    owners = {"shield": "frost", "foe_freeze": "frost", "rewind": "frost",
              "beam": "light", "mobpeace": "light", "trial": "light",
              "triple": "fire", "rapid": "fire",
              "poison_flask": "dark", "clones": "dark", "wall": "dark"}
    for hero in ("fire", "frost", "nature", "dark", "light"):
        land = set(shop_items(hero)["land"])
        for kind, owner in owners.items():
            assert (kind in land) == (hero == owner), (hero, kind)


# ------------------------------------------------------------------ звуки

@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_hero_items_have_sounds(game, instant):
    """У луча, огненного круга и медведя — свой звук: файл есть, звучит при применении."""
    from duel.config import ITEM_SOUNDS, SOUNDS_DIR
    for kind, (fname, _) in ITEM_SOUNDS.items():
        assert (SOUNDS_DIR / fname).is_file(), fname
    played = []
    game.app.audio.item = played.append
    m = game.match
    m.red.x, m.red.y = m.blue.x + 120, m.blue.y          # целевые касты («Заморозка») — соперник под прицелом
    m.blue.aim, m.blue.reach = 0.0, 120.0
    for kind in ITEM_SOUNDS:
        m.blue.items[0] = kind
        game.handle_events(m.step(DT, {"blue": Command(use_slot=0)}))
    assert played == list(ITEM_SOUNDS)
    if game.app.audio.enabled:
        assert set(game.app.audio.items) == set(ITEM_SOUNDS)


def test_zombie_stays_near_owner():
    from duel.config import ZOMBIE_LEASH
    m = dark_with_mobs(n=1)
    b, r = m.blue, m.red
    r.x, r.y = 900, TOP + 400                            # соперник далеко
    m.apply_item(b, "zombies")
    z = m.mobs[0]
    for _ in range(int(3 / DT)):
        m.step(DT, {"blue": Command(move=(0, 1))})       # Тьма уходит — зомби за ней
        assert math.hypot(z.x - b.x, z.y - b.y) <= ZOMBIE_LEASH + 0.01
    for _ in range(int(1 / DT)):                         # Тьма встала — зомби подтягивается
        m.step(DT, {"blue": Command()})
    assert math.hypot(z.x - b.x, z.y - b.y) < 120 and r.hp == MAX_HP


def test_own_trees_let_their_mage_pass_freely():
    """Сквозь свою «Стену деревьев» хозяин проходит свободно: без замедления и урона."""
    m = new_match()
    t = nature(m, aim=0.0)
    b = m.blue
    b.x, b.y = 400, t.y - 60
    hp = b.hp
    walk(m, "blue", (0, 1), 1.2)
    assert b.y > t.y + b.radius + TREE_W / 2 and b.hp == hp


# ------------------------------------------------------------------ дубовая кора

def test_bark_blocks_foe_artifacts_and_cleanses():
    m = new_match()
    b, r = m.blue, m.red
    cast_on(m, r, "foe_freeze")
    assert "freeze" in b.effects
    m.apply_item(b, "immune")
    assert "freeze" not in b.effects and "immune" in b.effects        # кора сняла заморозку
    for kind in ("foe_freeze", "foe_grow", "foe_nofire", "foe_invert", "foe_noitems", "lasso"):
        cast_on(m, r, kind)
    m.apply_item(r, "firering")
    assert not {"freeze", "grow2", "nofire", "invert", "noitems", "lassoed"} & set(b.effects)
    assert m.rings == []
    hp = b.hp
    m.hurt_player(b, 1)                                  # урон кора не гасит
    assert b.hp == hp - 1


def test_bark_ends():
    from duel.config import DURATION
    m = new_match()
    b, r = m.blue, m.red
    m.apply_item(b, "immune")
    step(m, DURATION["immune"] + 0.1)
    cast_on(m, r, "foe_freeze")
    assert "freeze" in b.effects


# ------------------------------------------------------------------ лесные стражи

def sentry_match():
    m = new_match()
    m.set_heroes({"blue": "nature", "red": "fire"})
    m.next_wave = 1e9
    b, r = m.blue, m.red
    r.hp = 1000
    b.add_item("sentries")
    slot = b.items.index("sentries")
    b.x = 300                                # от края своей земли: в 700 вправо — земля красных (от 900)
    b.aim, b.reach = 0.0, 700
    for _ in range(3):                       # три заряда — три стража (каждый — свой каст)
        m.use_item(b, slot)
        step(m, config.CAST_TIME.get("sentries", 0) + 0.05)
    return m, b, r


@pytest.mark.arena_map
@pytest.mark.consumables      # заряды стражей — механика расходников
def test_sentries_grow_on_foe_land():
    from duel.config import SENTRY_COUNT
    m, b, r = sentry_match()
    assert len(m.sentries) == SENTRY_COUNT
    assert all(r.in_land(st.x, st.y) for st in m.sentries)


@pytest.mark.consumables      # заряды стражей — механика расходников
def test_sentry_shoots_foe_in_range_only():
    from duel.config import SENTRY_RANGE
    m, b, r = sentry_match()
    st = m.sentries[0]
    m.sentries = [st]
    r.x, r.y = st.x, st.y + 150 if st.y < 400 else st.y - 150
    r.effects["icewalk"] = 99
    step(m, 2.0)
    assert r.hp < 1000                                   # попал
    from types import SimpleNamespace
    st.shot_timer = 0
    far = SimpleNamespace(x=st.x + SENTRY_RANGE + 1, y=st.y)
    assert st.update(DT, far) is None                    # дальше дальности — не стреляет
    near = SimpleNamespace(x=st.x + SENTRY_RANGE - 1, y=st.y)
    assert st.update(DT, near) is not None


@pytest.mark.consumables      # заряды стражей — механика расходников
def test_sentry_seed_does_not_hurt_nature_and_bullets_chop_it():
    from duel.entities import MobShot
    m, b, r = sentry_match()
    st = m.sentries[0]
    m.mob_shots = [MobShot(b.x - 30, b.y, b, owner=b)]   # семя летит прямо в Природу — не ранит
    hp = b.hp
    step(m, 0.3)
    assert b.hp == hp
    for _ in range(5):                                   # дерево держит пять пуль (SENTRY_HP)
        m.bullets = [Bullet(st.x - 60, st.y, 520, 0, r)]
        step(m, 0.2)
    assert st not in m.sentries


@pytest.mark.consumables      # заряды стражей — механика расходников
def test_sentries_wither():
    from duel.config import SENTRY_TIME
    m, b, r = sentry_match()
    r.x, r.y = 50, TOP + 40
    step(m, SENTRY_TIME + 0.1)
    assert m.sentries == []



# ------------------------------------------------------------------ уровни

def test_levels_cover_all_items():
    from duel.items import ITEMS, item_level
    assert {item_level(k) for k in ITEMS} == {1, 2, 3, 4}
    assert item_level("bear") == item_level("firering") == item_level("lasso") == 4
    assert {item_level(k) for k in ("zombies", "icewalk", "sentries")} == {3}


def test_zombie_stands_still_while_rising():
    from duel.config import ZOMBIE_RISE
    m = dark_with_mobs(n=1)
    b = m.blue
    m.apply_item(b, "zombies")
    z = m.mobs[0]
    x0, y0 = z.x, z.y
    step(m, ZOMBIE_RISE * 0.8)
    assert (z.x, z.y) == (x0, y0)                        # встаёт из-под земли — на месте
    step(m, 1.5)
    assert (z.x, z.y) != (x0, y0)                        # встал — идёт к хозяину


def test_clones_appear_in_a_cluster_and_mage_takes_a_random_spot():
    from duel.match import Match
    from duel.config import CLONE_SCATTER
    spots = set()
    for seed in range(8):
        m = Match(seed=seed, heroes={"blue": "dark", "red": "fire"})
        b = m.blue
        b.x, b.y = 200, TOP + 300
        x0, y0 = b.x, b.y
        m.apply_item(b, "clones")
        units = [b] + m.clones_of(b)
        assert len(units) == 3
        assert all(math.hypot(u.x - x0, u.y - y0) < b.radius * 3 for u in units)     # кучкой там, где маг
        assert "cloning" in b.effects
        spots.add((round(b.x - x0), round(b.y - y0)))
        before = [(c.x, c.y) for c in m.clones]
        step(m, CLONE_SCATTER * 0.5)
        assert [(c.x, c.y) for c in m.clones] == before                              # сначала стоят
    assert len(spots) > 1                                                            # маг — в разных местах


def test_mirror_reflection_is_shown():
    from duel.match import Match
    m = Match(seed=1, heroes={"blue": "dark", "red": "fire"})
    b, r = m.blue, m.red
    b.x, b.y, r.x, r.y = 300, TOP + 100, 500, TOP + 100
    m.blue.reach = 110   # курсор в 110 px перед магом
    m.apply_item(b, "wall")
    from duel.entities import Bullet
    m.bullets = [Bullet(r.x - 60, r.y, -520, 0, r)]
    step(m, 0.4)
    assert any(h[3] == "mirror" for h in m.hits) or m.bullets and m.bullets[0].owner is b


def test_ring_goes_under_cursor_capped_by_range():
    """Огненный круг — по прицелу, центр под курсором; курсор дальше дальности (или его нет) — на всю дальность."""
    from duel.commands import REACH_FAR, Command
    from duel.config import FIRE_RING_R, FIRE_RING_RANGE
    m = new_match()
    b = m.blue
    b.x, b.y = 200, TOP + 300
    aim = math.atan2(-60, 200)
    m.step(1 / 60, {"blue": Command(aim=aim, reach=150)})            # курсор в 150 px — кольцо там
    m.apply_item(b, "firering")
    ring = m.rings[-1]
    assert math.hypot(ring.x - b.x, ring.y - b.y) == pytest.approx(150, abs=0.5)
    assert math.atan2(ring.y - b.y, ring.x - b.x) == pytest.approx(aim)
    m.step(1 / 60, {"blue": Command(aim=0.0, reach=900)})            # дальше дальности — на всю дальность
    m.apply_item(b, "firering")
    assert math.hypot(m.rings[-1].x - b.x, m.rings[-1].y - b.y) == pytest.approx(FIRE_RING_RANGE, abs=0.5)
    m.step(1 / 60, {"blue": Command(aim=0.0, reach=REACH_FAR)})      # стик — тоже на всю дальность
    m.apply_item(b, "firering")
    assert m.rings[-1].x == pytest.approx(b.x + FIRE_RING_RANGE, abs=0.5)
    b.x, b.y = 900, TOP + 100
    m.step(1 / 60, {"blue": Command(aim=-math.pi / 2, reach=REACH_FAR)})   # к краю — не за поле
    m.apply_item(b, "firering")
    assert m.rings[-1].y >= TOP + FIRE_RING_R


def test_client_sends_distance_to_cursor(game):
    """Целишься мышью — в команде расстояние до перекрестия; стиком — «на всю дальность»."""
    from duel.commands import REACH_FAR
    game.start()
    b = game.snap["players"][0]
    game.settings["aim_mode"] = "stick"
    game.on_mouse_move((b["x"] + 120, b["y"] + 50))
    assert game.reach_for("blue") == pytest.approx(130, abs=1)
    assert game.reach_for("red") == REACH_FAR


def test_zombies_guard_owner_only_from_angry_mobs():
    """Зомби бьют только мобов, злых на хозяина, в радиусе вокруг хозяина — и дальнобойных у края их дальности;
    посторонних не трогают. Радиус зомби — не меньше дальности дальнобойного моба."""
    from duel.config import MOB_RANGE, ZOMBIE_LEASH, ZOMBIE_RISE
    assert ZOMBIE_LEASH >= MOB_RANGE
    m = dark_with_mobs(n=1)
    b = m.blue
    m.apply_item(b, "zombies")
    step(m, ZOMBIE_RISE + 0.1)
    calm = Mob(b.x + 60, b.y + 40, 6)                     # спокойный рядом — не трогают
    shooter = Mob(b.x + MOB_RANGE - 20, b.y, 6, ranged=True)   # дальнобойный злой — у края своей дальности
    shooter.target = b
    m.mobs += [calm, shooter]
    calm_far = Mob(b.x - 250, b.y + 150, 6)               # спокойный вне обзора — не трогают, он не трогает их
    m.mobs[-2] = calm_far
    step(m, 5.0)
    assert calm_far.hp == 6 and calm_far.target is None
    assert shooter.hp < 6


def test_mobs_go_for_zombies_and_hits_on_zombie_do_not_call_old_pack():
    """Мобы видят зомби, как магов, и идут на них (зомби отбиваются); удар по зомби из лагеря не злит
    его бывшую пачку."""
    from duel.config import ZOMBIE_RISE
    m = dark_with_mobs(n=1)
    b = m.blue
    z = m.mobs[0]
    z.ring, z.slot = "camp", (7, 0)
    mate = Mob(z.x + 400, z.y, 6)
    mate.ring, mate.slot, mate.home = "camp", (7, 1), (mate.x, mate.y)
    m.mobs.append(mate)
    m.apply_item(b, "zombies")
    assert z.zombie_of is b
    step(m, ZOMBIE_RISE + 0.1)
    z.hurt(m.red, 1)                                        # соперник бьёт зомби — бывшая пачка спокойна
    step(m, 0.2)
    assert mate.target is None
    wild = Mob(z.x + 55, z.y, 6)                           # в обзоре моба
    wild.home = (wild.x, wild.y)
    m.mobs.append(wild)
    step(m, 1.0)                                            # (позже моб добьёт зомби и отлечится дома)
    assert wild.target is z                                 # свободный моб пошёл на зомби
    assert wild.hp < 6                                      # зомби отбивается

def test_heal_goes_to_own_zombie_under_cursor_else_self():
    from duel.commands import Command
    from duel.config import HEAL_AMOUNT, ZOMBIE_RISE
    m = dark_with_mobs(n=1)
    b = m.blue
    m.apply_item(b, "zombies")
    z = m.mobs[0]
    step(m, ZOMBIE_RISE + 0.1)
    z.hp = 2
    b.hp = 5
    dx, dy = z.x - b.x, z.y - b.y
    m.step(1 / 60, {"blue": Command(aim=math.atan2(dy, dx), reach=math.hypot(dx, dy))})   # курсор на зомби
    m.apply_item(b, "heal")
    assert z.hp == min(z.max_hp, 2 + HEAL_AMOUNT) and b.hp == 5 and z.heal_fx > 0
    m.step(1 / 60, {"blue": Command(aim=0.0, reach=5)})       # курсор на себе — лечит себя
    m.apply_item(b, "heal")
    assert b.hp == 5 + HEAL_AMOUNT


def test_oak_bark_animation_draws_through_its_life():
    import pygame
    from duel.config import DURATION
    from duel.fx import mage as fx_mage
    surf = pygame.Surface((300, 300), pygame.SRCALPHA)
    total = DURATION["immune"]
    for since in (0.0, 0.2, 0.5, 2.0, total - 0.3, total - 0.01):
        fx_mage.draw_oak_bark(surf, (150, 150), 14, since, total - since, since)
    assert surf.get_bounding_rect().w > 0


def test_oak_bark_removes_lasso_and_nofire_and_deflects_new_spells():
    """Кора снимает уже наложенные заклинания (и лассо), а новые — отскакивают (видно в снимке)."""
    from duel.config import DEFLECT_FX
    from duel.snapshot import snapshot
    m = new_match()
    b, r = m.blue, m.red
    b.hero = "nature"
    m.apply_item(r, "lasso")
    m.apply_item(r, "foe_nofire")
    assert "lassoed" in b.effects and "nofire" in b.effects
    m.apply_item(b, "immune")
    assert "lassoed" not in b.effects and "nofire" not in b.effects
    m.apply_item(r, "lasso")
    assert "lassoed" not in b.effects
    snap = snapshot(m)
    assert snap["deflects"] and snap["deflects"][0]["kind"] == "lasso" and snap["deflects"][0]["to"] == "blue"
    step(m, DEFLECT_FX + 0.1)
    assert not snapshot(m)["deflects"]


def test_deflect_and_nofire_pictures_draw():
    import pygame
    from duel.fx import mage as fx_mage
    surf = pygame.Surface((400, 300), pygame.SRCALPHA)
    for k in (0.1, 0.44, 0.5, 0.7, 0.99):
        fx_mage.draw_deflect(surf, "lasso", (350, 150), (100, 150), 14, k, k)
    for since in (0.0, 0.1, 1.0, 3.9):
        fx_mage.draw_nofire(surf, (100, 150), 14, since, 4 - since, since)
    assert surf.get_bounding_rect().w > 0


def test_lasso_area_catches_clone_and_misses_outside():
    """Лассо накрывает область: двойник в ней — пойман, далёкая цель — нет."""
    from duel.entities import Clone
    m = new_match()
    b, r = m.blue, m.red
    r.hero = "dark"
    r.x, r.y = b.x + 300, b.y
    clone = Clone(r)
    clone.x, clone.y = b.x + 300, b.y + 150
    m.clones.append(clone)

    def throw(x, y):
        b.aim = math.atan2(y - b.y, x - b.x)
        b.reach = math.hypot(x - b.x, y - b.y)
        b.add_item("lasso")
        events = m.apply_item(b, "lasso") or []
        return events
    throw(clone.x - 40, clone.y + 60)                                     # ближе двойник
    assert "lassoed" in clone.effects and "lassoed" not in r.effects
    throw(b.x - 300, b.y - 200)                                           # область далеко — промах
    assert "lassoed" not in r.effects


def test_lasso_area_catches_two_enemy_heroes():
    from duel.match import Match
    m = Match(mode="2v2")
    b, r, r2 = m.blue, m.red, m.player("red2")
    b.x, b.y, b.aim, b.reach = 200, 300, 0.0, 380
    r.x, r.y = 560, 300
    r2.x, r2.y = 585, 300
    b.add_item("lasso")
    m.apply_item(b, "lasso")
    assert "lassoed" in r.effects and "lassoed" in r2.effects


def test_fire_mage_leaves_fire_ring_others_do_not():
    from duel.config import FIRE_RING_R
    from duel.entities import FireRing
    m = new_match()
    b, r = m.blue, m.red
    b.hero, r.hero = "fire", "frost"
    b.x, b.y = 500, 250
    r.x, r.y = 500, 250
    ring = FireRing(b, (500, 300), [b, r])
    b.y = 150
    ring.keep(b)                                       # огненный проходит
    assert b.y == 150
    r.y = 150
    ring.keep(r)                                       # остальных держит
    assert r.y > 150 and abs(math.hypot(r.x - 500, r.y - 300) - (FIRE_RING_R - r.radius)) < 1


@pytest.mark.consumables      # заряды стражей — механика расходников
def test_sentries_have_three_charges_and_follow_aim():
    from duel.config import SENTRY_COUNT
    from duel.snapshot import snapshot
    m = new_match()
    m.set_heroes({"blue": "nature", "red": "fire"})
    m.next_wave = 1e9
    b = m.blue
    b.add_item("sentries")
    slot = b.items.index("sentries")
    assert snapshot(m)["players"][0]["charges"][slot] == SENTRY_COUNT
    b.aim, b.reach = 0.0, 500
    cast = config.CAST_TIME.get("sentries", 0) + 0.05      # каждый страж — свой каст
    m.use_item(b, slot)
    step(m, cast)
    first = (m.sentries[-1].x, m.sentries[-1].y)
    b.reach = 650
    m.use_item(b, slot)
    step(m, cast)
    second = (m.sentries[-1].x, m.sentries[-1].y)
    assert first != second                          # природный сам выбирает точку
    assert b.item_charges[slot] == SENTRY_COUNT - 2


def test_every_hero_cast_has_stats_from_config():
    """Экран выбора: у каждого каста героя — характеристики из конфига (CAST_STATS), ссылки — на настоящие числа."""
    from duel.config import CAST_STATS, HERO_CASTS
    from duel.items import cast_stats
    for hero, casts in HERO_CASTS.items():
        for kind in casts:
            assert kind in CAST_STATS, (hero, kind)
            stats = cast_stats(kind)
            assert len(stats) >= 3 + len(CAST_STATS[kind]) - 1, kind      # цена, мана, кулдаун + свои
            assert all(label and value and "{" not in label + value for label, value, _ in stats), stats


def test_firewings_trail_burns_mobs():
    """Горящий след «Огненных крыльев» жжёт и мобов (кроме зомби команды хозяина следа)."""
    from duel.entities import Mob
    from duel.entities.zones import FireTrail
    m = new_match()
    m.next_wave = 1e9
    mob = Mob(600, 300)
    m.mobs = [mob]
    m.fire_trail = [FireTrail(m.blue, 600, 300)]
    hp = mob.hp
    step(m, 1.1)
    assert mob.hp < hp


# --- лесные стражи: цель

def sentry_at(m, x, y):
    from duel.entities.summons import Sentry
    st = Sentry(m.blue, x, y)
    st.shot_timer = 0.0
    m.sentries = [st]
    m.obstacles = []                                     # камни не загораживают
    return st


def test_sentry_shoots_nearest_foe_by_default():
    m = new_match()
    m.next_wave = 1e9
    m.mobs = []
    st = sentry_at(m, 600, 300)
    m.red.x, m.red.y = 750, 300
    assert m.sentry_target(st) is m.red


def test_sentry_shoots_what_its_owner_attacks_and_hits_mobs():
    from duel.entities import Mob
    m = new_match()
    m.next_wave = 1e9
    st = sentry_at(m, 600, 300)
    mob = Mob(700, 300)
    m.mobs = [mob]
    m.red.x, m.red.y = 620, 420                          # соперник ближе, но маг бьёт моба
    m.blue.attack_target = mob
    assert m.sentry_target(st) is mob
    hp = mob.hp
    step(m, 1.0)
    assert mob.hp < hp                                   # семя попало в моба


def test_sentry_order_by_click_and_reset():
    from duel.entities import Mob
    m = new_match()
    m.next_wave = 1e9
    st = sentry_at(m, 600, 300)
    mob = Mob(700, 300)
    m.mobs = [mob]
    m.red.x, m.red.y = 650, 300
    m.send_summon(m.blue, (700, 300, 2))                 # щелчок по мобу — приказ
    assert st.order is mob and m.sentry_target(st) is mob
    m.send_summon(m.blue, (600, 500, 2))                 # мимо — приказ снят
    assert st.order is None and m.sentry_target(st) is m.red


def test_static_strikes_back_ranged_hits_only():
    """«Статика»: в ответ на урон издалека — пуля соперника и снаряд дальнобойного моба — доля урона STATIC_SHARE
    уходит молнией стрелку, магу — остальное. Просто выстрел мимо — не бьёт; моба молния ранит, но злости на мага
    не прибавляет."""
    from duel.config import STATIC_SHARE
    m = new_match()
    b, r = m.blue, m.red
    m.apply_item(b, "static")
    hp = r.hp
    r.aim, r.ammo = 0.0, 10                             # стреляет в сторону — мимо
    m.fire(r)
    assert r.hp == hp
    mob = Mob(b.x + 120, b.y, hp=50, ranged=True)
    m.mobs.append(mob)
    mob.target, mob.shot_cd = b, 0.0
    s = mob.shoot(DT)
    assert s is not None and s.shooter is mob           # снаряд помнит стрелка
    s.x = b.x + 30                                      # долетит сразу
    m.mob_shots.append(s)
    hp_b, dmg = b.hp, s.damage
    for _ in range(20):
        m.update_mob_shots(DT)
    assert b.hp == pytest.approx(hp_b - dmg * (1 - STATIC_SHARE))
    assert mob.hp == pytest.approx(50 - dmg * STATIC_SHARE)


def test_static_splits_bullet_damage_by_rank():
    """«Статика» ранга V: пуля соперника — магу половина урона, вторая половина — молнией стрелявшему."""
    from duel import scaling
    from duel.entities import Bullet
    m = new_match()
    b, r = m.blue, m.red
    m.give(b, "static", by=b)
    b.effect_ranks["static"] = 5
    share = scaling.scaled("STATIC_SHARE", 5)
    assert share == pytest.approx(0.5)
    hp_b, hp_r = b.hp, r.hp
    bl = Bullet(b.x, b.y, 0.0, 0.0, r)
    m.bullet_hits_mage(bl, b)
    assert b.hp == pytest.approx(hp_b - bl.damage * (1 - share))
    assert r.hp == pytest.approx(hp_r - bl.damage * share)


def test_gust_damages_enemies_and_mobs_not_self():
    """«Порыв»: урон врагам и мобам в радиусе (сам маг — нет), потом отталкивает."""
    from duel.config import GUST_DAMAGE, GUST_R
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + GUST_R / 2, b.y
    mob = Mob(b.x - GUST_R / 2, b.y, hp=50)
    m.mobs.append(mob)
    hb, hr = b.hp, r.hp
    m.apply_item(b, "gust")
    assert b.hp == hb and r.hp == pytest.approx(hr - GUST_DAMAGE) and mob.hp == pytest.approx(50 - GUST_DAMAGE)
