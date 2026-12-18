"""Мобы: волнами в середине поля, стоят, идут на обидчика, бьют при касании."""
import math

import pytest

from duel.config import (
    MOB_DAMAGE,
    BULLET_DAMAGE,
    BULLET_SPEED,
    MAX_HP,
    MOB_COUNT,
    MOB_DELAY,
    MOB_EVERY,
    MOB_TIERS,
    MOB_TOTAL_SLOTS,
    MOB_RADIUS,
    MONEY_DROP,
    MOB_RING_RADIUS,
    SHIELD_HP,
)
from duel.entities import Bullet
from duel.commands import Command
from tests.conftest import DT, new_match, step

pytestmark = pytest.mark.arena_map          # прежняя карта: арена мобов и кольца волн



def spawn(match):
    """Одна волна прямо сейчас; следующие не придут, пока тест сам не вызовет."""
    match.next_wave = 1e9
    match.mob_plan = []                          # поток по дорожкам — не здесь (tests/test_mob_lanes.py)
    match.spawn_mob_wave()                       # волна сразу на места
    for m in match.mobs:            # здесь — сама погоня и удар; агр и поводок — tests/test_mob_aggro.py
        m.home = None
    return match.mobs


def shoot_mob(match, mob, shooter):
    """Пуля из точки вплотную к мобу прямо в него (колонна рядом со слотом не мешает)."""
    vx = -BULLET_SPEED if shooter.x < mob.x else BULLET_SPEED
    gap = (mob.radius + 6) * (1 if vx < 0 else -1)
    match.bullets.append(Bullet(mob.x + gap, mob.y, vx, 0, shooter))
    step(match, 0.1)


def tier_hp(m):
    """Полные жизни моба его уровня: у стрелка — доля MOB_RANGED_HP."""
    from duel.config import MOB_RANGED_HP
    hp = MOB_TIERS[m.tier]["hp"]
    return max(1, round(hp * MOB_RANGED_HP)) if m.ranged else hp


def weak_hp(m):
    """Жизни слабого моба: у стрелка — доля MOB_RANGED_HP."""
    from duel.config import MOB_RANGED_HP
    hp = MOB_TIERS["weak"]["hp"]
    return max(1, round(hp * MOB_RANGED_HP)) if m.ranged else hp


def test_first_wave_comes_after_mob_delay(match):
    match.next_wave = MOB_DELAY                  # как в настоящей игре: сначала тишина, потом первая волна
    step(match)
    assert match.mobs == []
    step(match, MOB_DELAY)
    assert len(match.mobs) == MOB_COUNT
    assert all(m.tier == "weak" and m.hp == weak_hp(m) and
               m.money == round(MONEY_DROP * MOB_TIERS["weak"]["money_mult"]) for m in match.mobs)


def test_mobs_appear_on_their_ring_slots_and_stand():
    from duel.field import F
    places = []
    for seed in range(5):
        match = new_match(seed=seed)
        mobs = spawn(match)
        assert all(F().oval(m.x, m.y, -m.radius) <= 1 for m in mobs)                    # в арене (овал)
        assert all(abs(F().oval(m.x, m.y) - MOB_RING_RADIUS["outer"]) <= 0.05 for m in mobs)   # на внешнем кольце
        places.append(tuple((round(m.x), round(m.y)) for m in mobs))
    assert len(set(places)) > 1                 # слоты одни, но выбор и разброс разные
    before = [(m.x, m.y) for m in match.mobs]
    step(match, 2.0)
    assert [(m.x, m.y) for m in match.mobs] == before


def test_waves_grow_and_fill_slots(match):
    """Волны идут по таблице: слабые всегда, потом средние и сильные; больше слотов не влезает."""
    match.spawn_mob_wave()
    first = list(match.mobs)
    assert len(first) == MOB_COUNT and all(m.hp == weak_hp(m) for m in first)
    match.spawn_mob_wave()
    assert len(match.mobs) == 10 and all(m.tier == "weak" for m in match.mobs)
    assert all(m.hp == weak_hp(m) for m in first)               # старые не меняются
    for _ in range(20):
        match.spawn_mob_wave()
        assert len(match.mobs) <= MOB_TOTAL_SLOTS
        assert all(m.max_hp == tier_hp(m) for m in match.mobs)
        assert all(m.money == round(MONEY_DROP * MOB_TIERS[m.tier]["money_mult"]) for m in match.mobs)
    assert len(match.mobs) == MOB_TOTAL_SLOTS


def test_full_field_wave_changes_nobody(match):
    while len(match.mobs) < MOB_TOTAL_SLOTS and match.mob_wave < 30:
        match.spawn_mob_wave()
    assert len(match.mobs) == MOB_TOTAL_SLOTS
    before = [(m.hp, m.max_hp) for m in match.mobs]
    match.spawn_mob_wave()
    assert [(m.hp, m.max_hp) for m in match.mobs] == before


@pytest.mark.slow
def test_wave_interval_stays_fifteen_seconds(match):
    """На прежней карте с ареной волны не ускоряются — интервал всегда MOB_EVERY."""
    match.next_wave = 0
    times, wave = [], 0
    for _ in range(int(130 / DT)):
        match.blue.hp = match.red.hp = 10
        match.step(DT)
        if match.mob_wave != wave:
            wave = match.mob_wave
            times.append(match.match_time)
    gaps = [round(b - a) for a, b in zip(times, times[1:])]
    assert len(gaps) >= 5 and all(g == MOB_EVERY for g in gaps)


def test_after_third_minute_adds_one_to_each_ring(match):
    from collections import Counter
    def counts(wave):
        match.mobs = []
        match.mob_wave = wave
        match.spawn_mob_wave()
        return Counter(m.tier for m in match.mobs)
    # все мобы — на одном внешнем кольце (10 мест): сильным мест уже не остаётся
    assert counts(12) == Counter({"weak": 3, "medium": 7})                  # 13-я волна, 3:00
    assert counts(13) == Counter({"weak": 4, "medium": 6})                  # +1 слабый
    late = counts(21)
    assert late["weak"] <= 10 and late["medium"] <= 6 and late["strong"] <= 6
    assert counts(30)["weak"] <= 10 and counts(30)["medium"] <= 6 and counts(30)["strong"] <= 6


def test_wounded_mob_not_healed_by_wave(match):
    m = spawn(match)[0]
    shoot_mob(match, m, match.blue)
    hp = MOB_TIERS["weak"]["hp"]
    assert m.hp == hp - BULLET_DAMAGE
    match.spawn_mob_wave()
    assert m.hp == hp - BULLET_DAMAGE and m.max_hp == hp


def test_wave_timer_draws(game):
    spawn(game.match)
    game.refresh_snap()
    game.draw()


def test_mob_blocks_bullets_and_goes_for_shooter(match):
    m = spawn(match)[0]
    shoot_mob(match, m, match.blue)
    assert match.bullets == [] and m.hp == MOB_TIERS["weak"]["hp"] - BULLET_DAMAGE and m.target is match.blue
    x0 = m.x
    step(match, 1.0)
    assert m.x < x0                             # идёт к синему (влево)


def test_mob_switches_to_last_attacker(match):
    m = spawn(match)[0]
    shoot_mob(match, m, match.blue)
    shoot_mob(match, m, match.red)
    assert m.target is match.red


def test_mob_hits_on_contact_once_per_cooldown(match):
    b = match.blue
    m = spawn(match)[0]
    m.target = b
    m.x, m.y = b.x + 60, b.y
    hits, hp = [], b.hp
    for i in range(int(4.5 / DT)):
        match.step(DT)
        if b.hp < hp:
            hits.append(i * DT)
            hp = b.hp
    gaps = [b2 - a for a, b2 in zip(hits, hits[1:])]
    from duel.config import MOB_HIT_COOLDOWN, MOB_WINDUP
    assert len(hits) >= 3 and all(g == pytest.approx(MOB_HIT_COOLDOWN + MOB_WINDUP, abs=0.05) for g in gaps)


def test_shield_absorbs_mob_hit(match):
    b = match.blue
    match.give(b, "shield")
    m = spawn(match)[0]
    m.target = b
    m.x, m.y = b.x + 30, b.y
    step(match, 0.6)                              # замах, потом удар
    assert b.hp == MAX_HP and b.shield_hits == SHIELD_HP - MOB_DAMAGE


def test_mob_dies_after_three_hits(match):
    m = spawn(match)[0]
    for _ in range(-(-MOB_TIERS["weak"]["hp"] // BULLET_DAMAGE)):
        shoot_mob(match, m, match.blue)
    assert m not in match.mobs and len(match.mobs) == MOB_COUNT - 1


# --- деньги только из мобов

def test_no_money_without_mob_kills(match):
    step(match, 60)                              # мобов нет (фикстура их отключила)
    assert match.money == [] and match.artifacts == []


def kill_mob_at(match, killer, x, y):
    """Поставить моба в (x, y) и добить его пулями killer; моб стоит на месте."""
    m = spawn(match)[0]
    match.mobs = [m]
    m.x, m.y = x, y
    m.hp = 1                                    # одного выстрела хватит; моб ещё спокоен и стоит
    shoot_mob(match, m, killer)
    assert m not in match.mobs
    return m


def test_last_hit_pays_killer_at_once(match):
    """Моб добит — деньги сразу добившему (на любой земле, и на чужой), монета взлетает с моба; на земле ничего."""
    for killer, x in ((match.red, match.red.land[0] + 150), (match.red, match.blue.land[0] + 150)):
        before = killer.money
        m = kill_mob_at(match, killer, x, 300)
        assert killer.money == before + m.money
        assert match.money == [] and not match.artifacts


def test_money_lies_for_a_while_then_vanishes(match, monkeypatch):
    from duel.config import MONEY_LIFETIME
    from duel.rules import terrain
    monkeypatch.setattr(terrain, "INCOME", 0)           # без пассивного дохода: считаем только монету
    from duel.entities import Money
    r = match.red
    coin = Money(r.land[0] + 150, 150)
    match.money = [coin]
    step(match, MONEY_LIFETIME - 1)
    assert match.money == [coin] and 0.5 < coin.life < 1.5   # ещё лежит, таймер почти вышел
    r.x, r.y = coin.x, coin.y
    step(match)
    assert match.money == [] and r.money == coin.amount
    coin2 = Money(r.land[0] + 150, 150)
    match.money = [coin2]
    step(match, MONEY_LIFETIME + 0.1)
    assert match.money == []                                 # не подобрали — пропал


def test_ammo_packs_still_expire(match):
    from duel.config import AMMO_LIFETIME
    from duel.entities import AmmoPack
    pack = AmmoPack(match.blue.land[1] - 50, 150)
    match.ammo_packs = [pack]
    step(match, AMMO_LIFETIME + 0.5)
    assert pack not in match.ammo_packs                  # пачки точек снабжения лежат до подбора — это другие


# --- баг: моб «сел» на игрока сверху или снизу, и его невозможно было убить

@pytest.mark.parametrize("dy", [-40, 40])
def test_mob_sitting_on_player_can_be_killed(match, dy):
    """Моб пришёл сверху или снизу. Игрок стоит и стреляет прямо — моб должен умереть."""
    b = match.blue
    b.ammo = 100
    m = spawn(match)[0]
    match.mobs = [m]
    m.target = b
    m.x, m.y = b.x, b.y + dy
    for _ in range(int(6 / DT)):
        b.cooldown = 0
        match.fire(b)
        match.step(DT)
        if not match.mobs:
            break
    assert match.mobs == [], f"моб жив: hp={m.hp}, dx={m.x - b.x:.0f}, dy={m.y - b.y:.0f}"


def test_mob_killable_while_player_moves(match):
    """Игрок бегает вверх-вниз и стреляет прямо — моб всё равно должен быть убиваемым."""
    b = match.blue
    b.ammo = 200
    m = spawn(match)[0]
    match.mobs = [m]
    m.target = b
    m.x, m.y = b.x + 40, b.y
    for i in range(int(10 / DT)):
        move = (0, -1) if (i // 60) % 2 else (0, 1)
        b.cooldown = 0
        b.moving = 0
        bullets = b.shoot()                     # прямо, независимо от движения
        match.bullets.extend(bullets)
        match.step(DT, {"blue": Command(move=move)})
        if not match.mobs:
            break
    assert match.mobs == [], f"моб жив: hp={m.hp}, dx={m.x - b.x:.0f}, dy={m.y - b.y:.0f}"


# --- замедление и быстрые пули действуют и на мобов

def mob_on(match, target, x):
    m = spawn(match)[0]
    match.mobs = [m]
    m.target = target
    m.x, m.y = x, target.y
    return m


def moved_in(match, m, seconds=0.5):
    x0 = m.x
    step(match, seconds)
    return abs(m.x - x0)


def test_slowfoe_slows_mobs_coming_at_me(match):
    from duel.config import SLOW_BULLET_FACTOR
    normal = moved_in(match, mob_on(match, match.blue, 450))
    match.give(match.blue, "slowfoe")
    slow = moved_in(match, mob_on(match, match.blue, 450))
    assert slow == pytest.approx(normal * SLOW_BULLET_FACTOR, rel=0.05)
    # на моба, который идёт на соперника, замедление синего не действует
    assert moved_in(match, mob_on(match, match.red, 450)) == pytest.approx(normal, rel=0.05)


def test_fastshots_speeds_mobs_going_after_opponent(match):
    from duel.config import FAST_BULLET_FACTOR
    normal = moved_in(match, mob_on(match, match.red, 550))
    match.give(match.blue, "fastshots")
    fast = moved_in(match, mob_on(match, match.red, 550))
    assert fast == pytest.approx(normal * FAST_BULLET_FACTOR, rel=0.05)
    # моба, который идёт на самого синего, быстрые пули синего не ускоряют
    assert moved_in(match, mob_on(match, match.blue, 450)) == pytest.approx(normal, rel=0.05)


# --- дальнобойные мобы

def ranged_on(match, target, x, y):
    from duel.entities import Mob
    match.obstacles = []                          # колонны — не здесь (видимость — tests/test_obstacles.py)
    m = Mob(x, y, 5, ranged=True)
    m.target = target
    match.mobs = [m]
    return m


def test_every_third_mob_of_wave_is_ranged(match):
    from duel.config import MOB_RANGED_EVERY
    match.spawn_mob_wave()                       # первая волна: 4 моба
    assert sum(m.ranged for m in match.mobs) == MOB_COUNT // MOB_RANGED_EVERY == 1


def test_calm_ranged_mob_does_not_shoot_or_move(match):
    from duel.entities import Mob
    m = Mob(500, 300, 5, ranged=True)
    match.mobs = [m]
    match.blue.x, match.blue.y = 300, 300
    step(match, 3)
    assert match.mob_shots == [] and (m.x, m.y) == (500, 300)


def test_ranged_mob_pokes_then_backs_off(match):
    """Стрелок «ткнул и убежал»: далеко — идёт, не стреляя; выстрелил — пятится, пока перезаряжается."""
    from duel.config import MOB_RANGE
    b = match.blue
    b.x, b.y = 60, 300
    b.hp = 1000
    m = ranged_on(match, b, 560, 300)
    step(match, 0.5)
    assert m.x < 560 and match.mob_shots == []   # далеко — идёт и не стреляет
    for _ in range(600):
        step(match)
        if match.mob_shots:
            break
    assert match.mob_shots                        # подошёл на выстрел — выстрелил
    near = math.hypot(m.x - b.x, m.y - b.y)
    assert near <= MOB_RANGE
    step(match, 0.6)
    assert math.hypot(m.x - b.x, m.y - b.y) > near + 10   # и отходит


def test_ranged_mob_shoots_on_cooldown(match):
    from duel.config import MOB_SHOT_COOLDOWN
    b = match.blue
    b.x, b.y = 200, 300
    ranged_on(match, b, 330, 300)
    b.hp = 1000
    # первый выстрел — сразу; дальше не чаще MOB_SHOT_COOLDOWN (между ними отходит и снова подходит)
    times, n, t = [], 0, 0.0
    while t < 8:
        step(match)
        t += DT
        if len(match.mob_shots) > n:
            times.append(t)
        n = len(match.mob_shots)
    assert times[0] < 0.1 and len(times) >= 3
    assert all(b2 - a2 >= MOB_SHOT_COOLDOWN - 0.05 for a2, b2 in zip(times, times[1:]))
    assert b.hp < 1000


def test_mob_shot_flies_limited_range(match):
    from duel.config import MOB_RANGE
    from duel.entities import MobShot
    b = match.blue
    b.x, b.y = 100, 300
    shot = MobShot(380, 300, b)
    b.y = 600                                    # маг отбежал — снаряд летит в пустую точку
    match.mob_shots = [shot]
    step(match, 3)
    assert match.mob_shots == [] and b.hp == MAX_HP
    assert shot.travelled == pytest.approx(MOB_RANGE, abs=10)


def test_mob_shot_blocked_by_shield(match):
    from duel.entities import MobShot
    b = match.blue
    b.x, b.y = 200, 300
    match.give(b, "shield")
    match.mob_shots = [MobShot(320, 300, b)]
    step(match, 1)
    assert b.hp == MAX_HP and b.shield_hits == SHIELD_HP - MOB_DAMAGE


def test_mob_shot_speed_follows_slow_and_fast(match):
    from duel.config import FAST_BULLET_FACTOR, SLOW_BULLET_FACTOR
    from duel.entities import MobShot
    b, r = match.blue, match.red

    def flown(seconds=0.2):                       # быстрый снаряд за это время не долетает до MOB_RANGE
        s = MobShot(380, 100, b)
        match.mob_shots = [s]
        step(match, seconds)
        return s.travelled

    b.x, b.y = 100, 600
    normal = flown()
    match.give(b, "slowfoe")
    assert flown() == pytest.approx(normal * SLOW_BULLET_FACTOR, rel=0.05)
    b.effects.clear()
    match.give(r, "fastshots")                    # «быстрые пули» у соперника цели
    assert flown() == pytest.approx(normal * FAST_BULLET_FACTOR, rel=0.05)


def test_wall_reflects_mob_shot_into_owner_bullet(match):
    from duel.entities import Mob, MobShot
    b = match.blue
    b.x, b.y = 100, 300
    match.blue.reach = 110   # курсор в 110 px перед магом
    match.apply_item(b, "wall")                   # стена между магом и снарядом
    match.obstacles = []                          # колонны не на пути отражённой пули
    shooter = Mob(450, 300, 5, ranged=True)
    shooter.shot_cd = 99                          # сам больше не стреляет
    match.mobs = [shooter]
    match.mob_shots = [MobShot(330, 300, b)]      # ближе дальности выстрела (MOB_RANGE) до стены
    step(match, 0.6)                              # снаряд долетел до стены (~0,46 с) и отразился
    assert not match.mob_shots and b.hp == MAX_HP
    assert [x.owner for x in match.bullets] == [b] and match.bullets[0].vx > 0   # летит обратно
    step(match, 1.0)
    shooter.shot_cd = 99
    assert shooter.hp == 5 - BULLET_DAMAGE and shooter.target is b                               # и попала в моба


# --- удар ближнего моба: замах, удар, промах; дальнобойный вблизи не бьёт

def mob_at(match, target, dx=30, ranged=False):
    from duel.entities import Mob
    m = Mob(target.x + dx, target.y, 5, ranged=ranged)
    m.target = target
    match.mobs = [m]
    return m


def test_mob_winds_up_then_hits(match):
    from duel.config import MOB_WINDUP
    b = match.blue
    m = mob_at(match, b)
    step(match, MOB_WINDUP / 2)
    assert m.windup > 0 and b.hp == MAX_HP          # замахнулся, ещё не ударил
    events = []
    for _ in range(int(MOB_WINDUP * 60) + 2):
        events += match.step(DT)
    assert b.hp == MAX_HP - m.damage and m.swing > 0 and m.swing_hit
    assert any(e[0] == "mob_swing" and e[3] for e in events)


def test_dodge_during_windup_misses(match):
    from duel.config import MOB_WINDUP
    b = match.blue
    b.x, b.y = 200, 300
    m = mob_at(match, b)
    step(match, MOB_WINDUP / 2)
    assert m.windup > 0
    b.y += 120                                      # отбежал
    step(match, MOB_WINDUP + 3 * DT)
    assert b.hp == MAX_HP and m.swing > 0 and not m.swing_hit


def test_ranged_mob_does_not_melee(match):
    b = match.blue
    m = mob_at(match, b, dx=20, ranged=True)
    m.shot_cd = 99                                  # и не стреляет — проверяем только касание
    step(match, 3.0)
    assert b.hp == MAX_HP and m.windup == 0


def test_mob_attack_draws(game):
    from duel.config import MOB_WINDUP
    mob_at(game.match, game.match.blue)
    step(game.match, MOB_WINDUP / 2)
    game.refresh_snap()
    game.draw()
    step(game.match, MOB_WINDUP + 3 * DT)
    game.refresh_snap()
    assert game.snap["mobs"][0]["swing"] > 0
    game.draw()


# --- круглая арена

def test_ammo_and_clones_outside_arena(match):
    from duel.entities import Clone
    from duel.field import F
    for p in match.players:
        for _ in range(200):
            x, y = p.random_spot(20)
            assert not F().in_arena(x, y, 20) and p.land[0] <= x <= p.land[1]
        for _ in range(50):
            c = Clone(p)
            for _ in range(60):                                # бродит — но не в арену и не с земли
                c.update(DT, match.other(p))
                assert not F().in_arena(c.x, c.y, c.radius - 0.05)
                assert p.land[0] <= c.x <= p.land[1]


# ------------------------------------------------------------------ артефакт — по месту гибели моба

def test_drop_lies_where_mob_died(match):
    """Моба никто не добил (сгорел на земле) — монета падает на месте гибели."""
    from duel.config import ARENA
    m = spawn(match)[0]
    m.x, m.y = ARENA[0] + 40, ARENA[1]
    m.last_attacker = None
    match.drop_money(m)
    coin = match.money[0]
    assert (coin.x, coin.y) == (ARENA[0] + 40, ARENA[1])


def test_strong_mob_hits_for_three(match):
    from duel.entities import Mob
    b = match.blue
    b.hp = 10
    m = Mob(b.x + b.radius + MOB_RADIUS + 4, b.y, hp=18, tier="strong", damage=3)
    m.target = b
    match.mobs = [m]
    step(match, 0.5)
    assert b.hp == 7                                  # сильный бьёт на 3


def test_strong_ranged_shot_has_damage_three(match):
    from duel.entities import Mob
    b = match.blue
    m = Mob(b.x + 100, b.y, hp=18, ranged=True, tier="strong", damage=3)
    m.target = b
    m.shot_cd = 0
    shot = m.shoot(0.0)
    assert shot is not None and shot.damage == 3
