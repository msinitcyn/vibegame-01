"""Расчёт урона для ботов: бёрст (сколько маг может нанести за окно времени, вложив всё) и размен.

Это оценка «на глаз», как прикидывает человек, — не точный расчёт: все пули попадают, касты ложатся на цель.
Промахи, уклонение и решения соперника сеть ИИ-бота учитывает сама — по признакам из этих чисел.

Бёрст атакующего по цели за окно W секунд:
  * подход: если цель дальше дальности, часть окна уходит на подход (по скорости атакующего);
  * готовые касты (CAST_BURST в duel/config/bots.py): жадно по урону на ману, пока хватает маны;
    перезарядка — готов, если откатится к моменту delay (отложенный бёрст);
  * пули: темп × урон × оставшееся время, не больше патронов; «Тройной», «Скорострельность» — множитель;
  * ближний бой — если цель в досягаемости после подхода;
  * «Жжение» — если цель стоит на земле атакующего и оно горит или готово;
  * контроль (заморозка, лассо…) — CONTROL_HIT_BONUS секунд пуль «без промаха» за секунду контроля;
  * «Порча» на цели — множитель ко всему.
Запас жизней цели — жизни + щит (+ готовый щит-каст, если хватает маны).

    from duel import damage
    b = damage.burst(match, me, foe, 3.0)      # b.total, b.casts, b.bullets, b.melee, b.land, b.control
    damage.lethal(match, foe, me, 3.0)         # (смертельно ли, запас)
    damage.trade(match, me, foe)               # Trade: моё время на убийство, его (худшее), размен
"""
import math

from . import config
from . import scaling
from .config import (BULLET_RANGE, CAST_AIM, CAST_BURST, CONTROL_HIT_BONUS, FOE_LAND_DPS, GEAR_REACH,
                     LAND_BURN_TIME, LAND_DAMAGE, MANA_REGEN, MELEE_COOLDOWN, MELEE_RANGE, TRADE_WINDOW, TTK_MAX)
from .heroes import stat_of
from .items import ITEM_RANGE, is_cast, mana_cost


def value(spec, level=1):
    """Число из записи CAST_BURST: имя константы (с ростом от уровня), "DURATION.x", "SUMMONS.x.y", число, ("inv", имя)."""
    if isinstance(spec, (int, float)):
        return float(spec)
    if isinstance(spec, tuple) and spec and spec[0] == "inv":
        v = value(spec[1], level)
        return 1.0 / v if v else 0.0
    head, _, rest = spec.partition(".")
    if head == "DURATION":
        return float(scaling.scaled(spec, level))
    if head == "SUMMONS":
        name, _, field = rest.partition(".")
        return float(config.SUMMONS[name][field])
    return float(scaling.scaled(spec, level))


class Burst:
    """Итог бёрста по источникам (жизни) и секунды контроля."""

    __slots__ = ("casts", "bullets", "melee", "land", "control", "mana_left", "used")

    def __init__(self):
        self.casts = self.bullets = self.melee = self.land = self.control = 0.0
        self.mana_left = 0.0
        self.used = []                     # какие касты вложены

    @property
    def total(self):
        return self.casts + self.bullets + self.melee + self.land

    def __repr__(self):
        return (f"Burst({self.total:.0f}: касты {self.casts:.0f} {self.used}, пули {self.bullets:.0f}, "
                f"удар {self.melee:.0f}, земля {self.land:.0f}, контроль {self.control:.1f} с)")


def cast_range(kind):
    """Дальность каста: прицел (CAST_AIM), дальность артефакта или дальность пули."""
    aim = CAST_AIM.get(kind)
    if aim and aim[0]:
        return aim[0]
    return ITEM_RANGE.get(kind) or BULLET_RANGE


def ready_casts(p, delay=0.0):
    """Касты мага из CAST_BURST, готовые к моменту delay: [(вид, мана)]."""
    out = []
    for kind in p.inventory.kinds():
        if kind and kind in CAST_BURST and p.inventory.cooldown(kind) <= delay:
            out.append((kind, mana_cost(kind) if is_cast(kind) else 0))
    return out


def _cast_damage(kind, level, window, active):
    """Урон каста за active секунд окна (то, что осталось после подхода); (урон, контроль, множитель пуль, усиление, на попадание)."""
    spec = CAST_BURST[kind]
    mode = spec[0]
    v = [value(x, level) for x in spec[1:]]
    if mode == "once":
        return v[0], 0.0, 1.0, 1.0, 0.0
    if mode == "dps":
        return v[0] * min(v[1], active), 0.0, 1.0, 1.0, 0.0
    if mode == "every":
        dmg, every, time = v[0], max(0.05, v[1]), v[2]
        count = v[3] if len(v) > 3 else 1.0
        return dmg * count * max(1, int(min(time, active) / every)), 0.0, 1.0, 1.0, 0.0
    if mode == "count":
        return v[0] * v[1], 0.0, 1.0, 1.0, 0.0
    if mode == "onhit":
        return 0.0, 0.0, 1.0, 1.0, v[0] * v[1]
    if mode == "weapon":
        return 0.0, 0.0, v[0], 1.0, 0.0
    if mode == "control":
        times = v[1] if len(v) > 1 else 1.0
        share = v[2] if len(v) > 2 else 1.0
        return 0.0, min(active, v[0] * times) * share, 1.0, 1.0, 0.0
    if mode == "amp":
        return 0.0, 0.0, 1.0, v[0], 0.0
    return 0.0, 0.0, 1.0, 1.0, 0.0                       # absorb — защитный, в урон не идёт


def cast_damage(kind, level, window):
    """Урон каста за окно (без подхода): для признаков варианта «начать заклинанием»."""
    return _cast_damage(kind, level, window, window)[0]


def burst(match, attacker, target, window, delay=0.0, dist=None):
    """Бёрст attacker по target за window секунд, начиная через delay секунд (перезарядки к тому времени)."""
    b = Burst()
    if attacker is None or target is None or getattr(attacker, "dead_at", None) is not None:
        return b
    level = getattr(attacker, "level", 1)
    d = math.hypot(target.x - attacker.x, target.y - attacker.y) if dist is None else dist
    speed = max(1.0, getattr(attacker, "speed", 120.0))
    mana = getattr(attacker, "mana", 0) + (MANA_REGEN * delay if delay > 0 else 0.0)
    # касты: жадно по урону на ману
    options = []
    for kind, cost in ready_casts(attacker, delay):
        active = window - max(0.0, d - cast_range(kind)) / speed
        if active <= 0:
            continue
        dmg, ctrl, wmul, amp, onhit = _cast_damage(kind, level, window, active)
        worth = dmg + ctrl * 10 + (wmul - 1) * 10 + (amp - 1) * 10 + onhit
        if worth <= 0:
            continue
        options.append((worth / max(1, cost), kind, cost, dmg, ctrl, wmul, amp, onhit))
    options.sort(reverse=True)
    weapon, amp, onhit = 1.0, 1.0, 0.0
    for _, kind, cost, dmg, ctrl, wmul, a, oh in options:
        if cost > mana:
            continue
        mana -= cost
        b.used.append(kind)
        b.casts += dmg
        b.control += ctrl
        weapon = max(weapon, wmul)
        amp = max(amp, a)
        onhit += oh
    b.mana_left = mana
    # пули
    shoot = window - max(0.0, d - BULLET_RANGE) / speed
    if shoot > 0 and getattr(attacker, "ammo", 0) > 0 and getattr(attacker, "can_fire", True):
        shot_cd = max(0.05, stat_of(attacker, "shot_cd") / weapon)
        per_shot = stat_of(attacker, "damage") * (len(attacker.shot_offsets()) if hasattr(attacker, "shot_offsets") else 1)
        shots = min(attacker.ammo, int(shoot / shot_cd) + 1)
        b.bullets = shots * (per_shot + onhit)
        b.bullets += min(b.control, shoot) * CONTROL_HIT_BONUS * per_shot / shot_cd
    # ближний бой
    reach = attacker.radius + target.radius + MELEE_RANGE + GEAR_REACH * attacker.inventory.gear.count("sword")
    close = window - max(0.0, d - reach) / speed
    if close > 0:
        b.melee = (int(close / MELEE_COOLDOWN) + 1) * stat_of(attacker, "melee_damage")
    # «Жжение»: цель на земле атакующего
    zone = match.zone_of(target.x, target.y)
    if attacker.team in match.land_owners(zone) and target.team not in match.land_owners(zone):
        left = attacker.land_burn if attacker.land_burn > 0 else (LAND_BURN_TIME if attacker.land_burn_cd <= delay else 0.0)
        if left > 0:
            b.land = FOE_LAND_DPS * LAND_DAMAGE * match.land_factor(target) * min(window, left)
    if amp != 1.0:
        b.casts, b.bullets, b.melee, b.land = b.casts * amp, b.bullets * amp, b.melee * amp, b.land * amp
    return b


def ehp(target, delay=0.0):
    """Запас жизней цели: жизни + щит (+ готовый каст щита, если на него хватает маны)."""
    hp = target.hp + getattr(target, "shield_hits", 0)
    for kind, cost in ready_casts(target, delay):
        spec = CAST_BURST[kind]
        if spec[0] == "absorb" and cost <= getattr(target, "mana", 0):
            hp += value(spec[1], getattr(target, "level", 1))
    return hp


def lethal(match, attacker, target, window, delay=0.0):
    """(смертельно ли, запас): бёрст attacker за окно против запаса жизней target; запас < 0 — не хватает."""
    margin = burst(match, attacker, target, window, delay).total - ehp(target, delay)
    return margin >= 0, margin


class Trade:
    """Размен: сколько секунд мне убивать соперника и ему — меня (худший случай: он вкладывает всё),
    и во сколько раз быстрее он убьёт меня, чем я его (лучший случай: он ничего не делает — 0)."""

    __slots__ = ("my_ttk", "foe_ttk", "worst", "best")

    def __init__(self, my_ttk, foe_ttk):
        self.my_ttk, self.foe_ttk = my_ttk, foe_ttk
        self.worst = min(TTK_MAX, my_ttk / max(0.01, foe_ttk))   # сколько раз он убьёт меня, пока я убиваю его
        self.best = 0.0

    def __repr__(self):
        return f"Trade(я убиваю за {self.my_ttk:.1f} с, он меня — за {self.foe_ttk:.1f} с, размен до {self.worst:.2f})"


def ttk(match, attacker, target, window=TRADE_WINDOW, delay=0.0):
    """Секунд на убийство target при темпе бёрста attacker за окно (не дольше TTK_MAX)."""
    rate = burst(match, attacker, target, window, delay).total / window
    return min(TTK_MAX, ehp(target, delay) / rate) if rate > 0 else TTK_MAX


def trade(match, me, foe, window=TRADE_WINDOW, delay=0.0):
    return Trade(ttk(match, me, foe, window, delay), ttk(match, foe, me, window, delay))
