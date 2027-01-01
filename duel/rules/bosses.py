"""Боссы (openspec adventure-big-level-boss): сбор мобов и суперсилы.

Босс — моб тира "boss" с полем boss = ключ BOSSES. Каждый такт правила мобов зовут boss_tick(match, m, dt):
злой босс собирает мобов (BOSS_RALLY_R, сквозь стены), потом суперсилы из BOSS_POWERS по списку powers босса.
Суперсила вернула True — босс занят (замах, рывок): обычный шаг и удар моба в этот такт не идут.
Новая суперсила нового босса — новая функция в BOSS_POWERS, общий код не меняется.
"""
import math

from ..config import (BOSS_RALLY_R, BOSSES, CHARGER_DASH_CD, CHARGER_DASH_DAMAGE, CHARGER_DASH_R,
                      CHARGER_DASH_SPEED, CHARGER_DASH_TIME, CHARGER_DASH_WINDUP, CHARGER_KNOCK)


def make_boss(mob_cls, boss, x, y):
    """Моб-босс boss (ключ BOSSES) в (x, y)."""
    b = BOSSES[boss]
    m = mob_cls(x, y, b["hp"], tier="boss", money=b["reward"], damage=b["damage"])
    m.boss = boss
    m.xp = b["xp"]
    m.radius = b["radius"]
    m.speed_k = b["speed"]
    m.home = (x, y)
    m.dash = None                     # Таран: None | ["windup", t] | ["run", t, ux, uy, попал]
    m.dash_cd = CHARGER_DASH_CD / 2
    return m


def boss_tick(match, m, dt):
    """Сбор и суперсилы босса; True — босс занят своей суперсилой (шаг и удар моба пропустить)."""
    rally(match, m)
    busy = False
    for power in BOSSES[m.boss]["powers"]:
        busy = BOSS_POWERS[power](match, m, dt) or busy
    return busy


def rally(match, m):
    """Злой босс: мобы без цели в BOSS_RALLY_R (не зомби, не призванные) идут на его цель и злятся, как от урона."""
    t = m.target
    if t is None:
        return
    for x in match.mobs:
        if x is m or not x.alive or x.target is not None or x.zombie_of is not None:
            continue
        if math.hypot(x.x - m.x, x.y - m.y) <= BOSS_RALLY_R:
            x.target = t
            x.aggro_t = max(x.aggro_t, m.aggro_t)
            x.returning = False
            x.seen_at = (t.x, t.y)


def charger_dash(match, m, dt):
    """Рывок Тарана: цель ближе CHARGER_DASH_R и видна — замах CHARGER_DASH_WINDUP (стоит), потом запоминает, где
    цель, и бежит туда CHARGER_DASH_SPEED до CHARGER_DASH_TIME или до препятствия; задел мага — урон раз за рывок
    и отброс CHARGER_KNOCK."""
    m.dash_cd = max(0.0, m.dash_cd - dt)
    d = m.dash
    t = m.target
    if d is None:
        if m.dash_cd > 0 or t is None or m.blind or m.windup > 0:
            return False
        if math.hypot(t.x - m.x, t.y - m.y) > CHARGER_DASH_R:
            return False
        m.dash = ["windup", CHARGER_DASH_WINDUP]
        m.facing = 1 if t.x >= m.x else -1
        return True
    if d[0] == "windup":
        d[1] -= dt
        if t is not None:
            m.facing = 1 if t.x >= m.x else -1
        if d[1] > 0:
            return True
        tx, ty = (t.x, t.y) if t is not None else (m.x + m.facing, m.y)
        k = math.hypot(tx - m.x, ty - m.y) or 1.0
        m.dash = ["run", CHARGER_DASH_TIME, (tx - m.x) / k, (ty - m.y) / k, False]
        match.emit("boss_dash", m.x, m.y)
        return True
    # бег
    d[1] -= dt
    ux, uy = d[2], d[3]
    m.x += ux * CHARGER_DASH_SPEED * dt
    m.y += uy * CHARGER_DASH_SPEED * dt
    stopped = match.push_body(m) is not None
    if not d[4]:
        for p in match.players:
            if p.dead_at is not None or p.offstage:
                continue
            if math.hypot(p.x - m.x, p.y - m.y) < p.radius + m.radius:
                d[4] = True
                if not p.shield_absorb(CHARGER_DASH_DAMAGE):
                    match.hurt_unit(p, CHARGER_DASH_DAMAGE, by=None)
                p.x += ux * CHARGER_KNOCK
                p.y += uy * CHARGER_KNOCK
                match.push_body(p)
                stopped = True            # сбил — останавливается
                break
    if stopped or d[1] <= 0:
        m.dash = None
        m.dash_cd = CHARGER_DASH_CD
    return True


BOSS_POWERS = {"dash": charger_dash}
