"""Боссы и большой уровень приключения (openspec adventure-big-level-boss)."""
import math
import random
import statistics
import time

from duel import config
from duel.adventure import adventure_tick, center, make_level, path
from duel.commands import Command
from duel.entities import Mob
from duel.match import STEP, Match
from duel.rules.bosses import make_boss
from duel.snapshot import snapshot


def arena_with_boss(dx=250):
    """Пустое поле: синий маг и Таран справа от него на dx."""
    m = Match(seed=1, heroes={"blue": "fire", "red": "fire"})
    m.started = True
    m.mobs, m.obstacles, m.next_wave = [], [], math.inf
    me = m.blue
    boss = make_boss(Mob, "charger", me.x + dx, me.y)
    boss.target = me
    boss.aggro_t = 100.0
    boss.dash_cd = 0.0                        # рывок — сразу (на уровне первый — через полперезарядки)
    m.mobs.append(boss)
    m.number_new()
    return m, me, boss


def run(m, seconds, move=(0, 0)):
    for _ in range(round(seconds / STEP)):
        m.step(STEP, {"blue": Command(move=move), "red": Command()})


def test_boss_own_numbers_and_reward():
    m, me, boss = arena_with_boss()
    b = config.BOSSES["charger"]
    assert boss.tier == "boss" and boss.boss == "charger"
    assert boss.max_hp == b["hp"] and boss.radius == b["radius"] and boss.damage == b["damage"]
    money, xp = me.money, me.xp
    boss.hurt(me, boss.hp + 1)
    run(m, STEP)
    assert me.money - money == b["reward"]
    assert me.xp - xp == b["xp"] or me.level > 1
    snap = snapshot(m)
    assert not any(x.get("boss") for x in snap["mobs"])


def test_rally_calls_mobs_even_behind_wall():
    m, me, boss = arena_with_boss(600)
    calm = Mob(boss.x + 150, boss.y, 30)
    calm.speed_k = 0.0
    m.mobs.append(calm)
    m.add_obstacle("maze_wall", boss.x + 75, boss.y - 100, math.pi / 2, 200)    # стена между боссом и мобом
    run(m, 0.2)
    assert calm.target is me


def test_dash_dodged():
    """Замах виден: маг ушёл вбок за время замаха — рывок мимо, урона нет."""
    m, me, boss = arena_with_boss(250)
    hp = me.hp
    run(m, STEP)
    assert boss.dash is not None and boss.dash[0] == "windup"
    run(m, config.CHARGER_DASH_WINDUP - 2 * STEP)
    me.y -= 120                               # в конце замаха маг отпрыгнул вбок — точка рывка уже не там
    run(m, 3 * STEP)
    assert boss.dash is not None and boss.dash[0] == "run"
    me.y += 120 + 200                         # Таран бежит туда, где маг был; маг — далеко в стороне
    run(m, config.CHARGER_DASH_TIME + 0.1)
    assert me.hp == hp


def test_dash_hits_once_and_knocks_back():
    m, me, boss = arena_with_boss(250)
    hp, x0 = me.hp, me.x
    for _ in range(round((config.CHARGER_DASH_WINDUP + config.CHARGER_DASH_TIME + 0.2) / STEP)):
        run(m, STEP)
        if me.hp != hp:
            break
    assert hp - me.hp == config.CHARGER_DASH_DAMAGE and boss.dash is None     # сбил — раз и встал
    assert me.x < x0 - config.CHARGER_KNOCK / 2                   # отброшен от Тарана (он был справа)


def test_dash_stops_at_wall():
    m, me, boss = arena_with_boss(250)
    wall_x = me.x + 120
    m.add_obstacle("maze_wall", wall_x, me.y - 150, math.pi / 2, 300)
    hp = me.hp
    run(m, config.CHARGER_DASH_WINDUP + config.CHARGER_DASH_TIME + 0.2)
    assert me.hp == hp
    assert boss.x > wall_x


def test_boss_cell_aside_and_far():
    for seed in range(15):
        m = make_level(seed, "fire")
        lv = m.adventure
        assert len(lv.bosses) == config.ADVENTURE_DIFFICULTIES[config.ADVENTURE_DIFFICULTY]["bosses"]
        cell = lv.bosses[0]
        assert lv.dist[cell] >= config.ADVENTURE_BOSS_FAR * lv.dist[lv.finish]
        assert cell not in lv.camps and cell not in lv.shops and cell not in (lv.start, lv.finish)
        on_path = {c for e in path(lv.passages, lv.start, lv.finish) for c in e}
        assert cell not in on_path
        bosses = [x for x in m.mobs if getattr(x, "boss", None)]
        assert [(b.x, b.y) for b in bosses] == [center(*cell)]


def test_same_level_same_boss():
    a, b = make_level(8, "fire"), make_level(8, "fire")
    assert a.adventure.bosses == b.adventure.bosses


def test_big_level_size():
    cols, rows = config.ADVENTURE_CELLS
    assert cols * rows >= 96


def test_adventure_tick_in_budget():
    """Не тормозит: две минуты уровня (маг бегает, мобы гоняются), такт с снимком — медиана не больше бюджета."""
    m = make_level(3, "fire")
    rng = random.Random(1)
    times, move = [], (1, 0)
    for i in range(round(120 / STEP)):
        if i % 30 == 0:
            move = (rng.choice((-1, 0, 1)), rng.choice((-1, 0, 1)))
        t0 = time.perf_counter()
        m.step(STEP, {"blue": Command(move=move, fire=i % 10 == 0)})
        adventure_tick(m)
        if i % 2 == 0:
            snapshot(m, "blue")
        times.append((time.perf_counter() - t0) * 1000)
        if m.blue.dead_at is not None:
            m.blue.dead_at, m.blue.hp = None, m.blue.max_hp
    assert statistics.median(times) <= config.ADVENTURE_TICK_BUDGET, statistics.median(times)
