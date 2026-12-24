"""Эффекты мага как данные: модификаторы, флаги, дебаффы и оружейные улучшения.

Таблица читается в момент вызова: числа берутся из config, поэтому лаборатория может их крутить.
Порядок EFFECTS повторяет прежний порядок умножений в `Unit.speed_mult` и `Unit.radius`.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Effect:
    mods: dict = None
    flags: tuple = ()
    bad: bool = False
    weapon: bool = False
    stack: str = "add"          # add | reset
    duration: float = 0.0


def mul(name):
    return ("mul", name)


def mul_plus(name):
    return ("plus", name)


def mul_minus(name):
    return ("minus", name)


def _value(spec, rank=1):
    from . import config as c
    from . import scaling
    op, name = spec
    v = scaling.scaled(name, rank) if isinstance(name, str) else name   # сила — по рангу наложившего каста
    if op == "mul":
        return v
    if op == "plus":
        return 1.0 + v
    if op == "minus":
        return 1.0 - v
    raise ValueError(op)


# Порядок: grow2/shrink до bear — для размера; speed/bear/quickstep/sapped/slow — для скорости.
EFFECTS = {
    "mob_stun": Effect(flags=("stun",), bad=True, stack="reset", duration="MOB_STUN_TIME"),   # оглушил сильный моб
    "mob_slow": Effect({"speed": mul_minus("MOB_SLOW")}, bad=True, stack="reset", duration="MOB_SLOW_TIME"),   # …замедлил снаряд сильного стрелка
    "grow2": Effect({"size": mul(2.0)}, duration=7),
    "shrink": Effect({"size": mul(0.5)}, duration=7),
    "speed": Effect({"speed": mul(1.8)}, duration=7),
    "bear": Effect({"speed": mul("BEAR_SPEED"), "size": mul("BEAR_SIZE")},
                   flags=("nofire",), duration=10),
    "quickstep": Effect({"speed": mul_plus("SPEEDSTEAL")}, duration=6),
    "sapped": Effect({"speed": mul_minus("SPEEDSTEAL")}, bad=True, duration=6),
    "chilled": Effect({"speed": mul_minus("ACID_SLOW")}, bad=True, duration=1.0),   # под «Ледяным дождём»
    "soaked": Effect({"speed": mul_minus("WAVE_SLOW")}, bad=True, stack="reset", duration=0.15),   # в полосе «Волны»
    "slow": Effect({"speed": mul_minus("WATER_SLOW")}, bad=True, duration=5),
    "triple": Effect(weapon=True, duration="WEAPON_TIME"),
    "wavy": Effect(weapon=True, duration="WEAPON_TIME"),
    "rapid": Effect({"shot_cd": mul("RAPID_FACTOR")}, weapon=True, duration="WEAPON_TIME"),
    "slowfoe": Effect(flags=("slowfoe",), duration=5),
    "splash": Effect(flags=("splash",), duration=8),    # «Брызги»: попавший удар — веер капель
    "immune": Effect(flags=("immune",), duration=6),
    "nofire": Effect(flags=("nofire",), bad=True, duration=2),
    "freeze": Effect(flags=("frozen", "stun"), bad=True, duration=3.0),   # полный дизейбл: ни шагу, ни выстрела, ни удара, ни каста
    "noitems": Effect(flags=("noitems",), bad=True, duration=5),
    "invisible": Effect(flags=("invisible",), duration=6),
    "invert": Effect(flags=("invert",), bad=True, duration=5),
    "fastshots": Effect(flags=("fastshots",), duration=7),
    "evasion": Effect(flags=("evasion",), duration=6),
    "heal_potion": Effect(stack="reset", duration="POTION_TIME"),   # банка: жизни на время (rules/terrain.py), попадание сбивает
    "mana_potion": Effect(stack="reset", duration="POTION_TIME"),   # банка: мана на время
    "shield": Effect(flags=("shield",), duration=7),
    "lassoed": Effect(flags=("lassoed",), bad=True, duration=2.5),
    "quake": Effect(bad=True, stack="reset", duration=3.8),
    "landswap": Effect(flags=("landswap",), duration=6),
    "firmground": Effect(flags=("firmground",), duration=8),
    "icewalk": Effect(flags=("icewalk",), duration=8),
    "mobpeace": Effect(flags=("mobpeace",), duration=8),
    "raising": Effect(flags=("raising",), duration=0.6),
    "cloning": Effect(flags=("cloning",), duration=0.6),
    "watertrio": Effect(flags=("watertrio",), duration=10),
    "hexed": Effect({"taken": mul("HEX_TAKEN")}, bad=True, duration=5),
    "slowshot": Effect({"shot_cd": mul("RATESTEAL_CD")}, bad=True, duration="RATESTEAL_TIME"),
    "bloodrage": Effect({"shot_cd": mul(0.7)}, duration=6),
    "rebirth": Effect(flags=("invuln", "nofire", "stun", "noitems"), duration=1.0),   # «Из пепла»: в огне, встаёт
    "firewings": Effect(flags=("flying",), duration="FIREWINGS_TIME"),   # полёт (Match.fly): кончается по дистанции
    "explosive": Effect(flags=("explosive",), duration=6),
    "burnstrip": Effect(flags=("burnstrip",), duration=5),
    "lens": Effect(flags=("lens",), duration=2),
    "scorch": Effect({"shot_cd": mul(0.75)}, duration=6),
    "heal_mobs": Effect(flags=("heal_mobs",), duration=6),
    "redemption": Effect(flags=("redemption",), duration=4),
    "sealed": Effect(flags=("sealed",), bad=True, duration=5),
    "dome": Effect(flags=("dome",), duration=6),
    "guard": Effect({"taken": mul(0.7)}, duration=6),
    "oath": Effect({"reflect": mul(2.0)}, flags=("oath",), duration=6),
    "wrath": Effect({"dealt": mul(1.1)}, duration=8),
    "judgement": Effect(flags=("judgement",), bad=True, duration=4),
    "blessed": Effect(flags=("blessed",), duration=6),
    "trial": Effect(flags=("trial",), duration=1),
    "teleport": Effect(flags=("teleport",), duration=1),
    "shopsteal": Effect(flags=("shopsteal",), duration=1),
    "overclock": Effect({"speed": mul(1.3), "shot_cd": mul(0.75)}, duration=5),
    "homing": Effect(flags=("homing",), duration=6),
    "chain": Effect(flags=("chain",), duration=1),
    "static": Effect(flags=("static",), duration="STATIC_TIME"),
    "shocked": Effect(flags=("stun",), bad=True, duration="STATIC_STUN"),     # микростан «Статики» (выстрелил — дёрнуло)
    "nullified": Effect(flags=("nullified",), bad=True, duration="NULLIFY_TIME"),  # «Обнуление»: следующий каст — впустую
    "tornado": Effect(flags=("tornado",), duration=1),
    "airpit": Effect(flags=("stun",), bad=True, duration=1),
    "vortex": Effect(flags=("vortex",), duration=6),
    "updraft": Effect(flags=("updraft",), duration=3),
    "fog": Effect(flags=("fog",), duration=6),
    "haze": Effect(flags=("haze",), bad=True, duration=6),
    "mirage": Effect(flags=("mirage",), duration="MIRAGE_TIME"),
    "cloudwall": Effect(flags=("cloudwall",), duration=1),
    "regen": Effect(flags=("regen",), duration=6),
    "wave": Effect(flags=("wave",), duration=1),
    "ebb": Effect(flags=("ebb",), duration=1),
    "anchor": Effect({"speed": mul(0.0)}, bad=True, duration=4),
    "tethered": Effect({"speed": mul_minus("TETHER_SLOW")}, flags=("tethered",), bad=True, duration="TETHER_TIME"),   # «Воздушная петля»: на поводке
    "tentacle": Effect(flags=("tentacle",), duration=1),
    "pressure": Effect(flags=("pressure",), bad=True, duration=5),
    "dive": Effect(flags=("invuln", "nofire"), duration=2),
    "spellsteal": Effect(flags=("spellsteal",), duration=1),
    "backstab": Effect(flags=("backstab",), duration=6),
    "damage_steal": Effect({"dealt": mul(1.2)}, duration=6),
    "bone_cage": Effect(flags=("stun",), bad=True, duration=2),
    "gripped": Effect(flags=("frozen",), bad=True, duration="HANDS_HOLD"),   # схватила костяная рука: ни шагу
    "vampire": Effect(flags=("vampire",), duration=8),                     # «Вампиризм»
    "drained": Effect(flags=("drained",), bad=True, duration=8),           # «Высасывание маны»: мана не копится
    "raise": Effect(flags=("raise",), duration=1),
    "harvest": Effect(flags=("harvest",), duration=1),
    "evil_eye": Effect(flags=("evil_eye",), duration=5),
    "mark": Effect({"taken": mul(1.3)}, bad=True, duration=6),
    "cauldron": Effect(flags=("cauldron",), duration=5),
    "biome": Effect(flags=("biome",), duration=1),
    "thorns": Effect({"reflect": mul(3.0)}, flags=("thorns",), duration=6),
    "shards": Effect(flags=("shards",), duration=6),
    "druze": Effect(flags=("druze",), duration=1),
    "hawk": Effect(flags=("hawk",), duration=1),
    "pelts": Effect({"taken": mul(0.8)}, duration=6),
    "alpha": Effect(flags=("alpha",), duration=6),
    "mine": Effect(flags=("mine",), duration=1),

}


def _resolve(value):
    if isinstance(value, str):
        from . import config as c
        return getattr(c, value)
    return value


def durations():
    return {name: _resolve(e.duration) for name, e in EFFECTS.items()}


def bad_effects():
    return tuple(name for name, e in EFFECTS.items() if e.bad)


def weapon_effects():
    return tuple(name for name, e in EFFECTS.items() if e.weapon)


_FLAGS = None


def flags():
    """Флаг -> эффекты с ним. Таблица эффектов не меняется по ходу игры — считаем один раз (зовётся на каждую
    проверку «оглушён/заморожен» у каждого мага в каждом такте)."""
    global _FLAGS
    if _FLAGS is None:
        out = {}
        for name, e in EFFECTS.items():
            for flag in e.flags:
                out.setdefault(flag, set()).add(name)
        _FLAGS = out
    return _FLAGS


def has_flag(u, flag):
    """Есть ли у мага активный эффект с флагом."""
    effects = getattr(u, "effects", None)
    if not effects:
        return False
    return any(name in effects for name in flags().get(flag, ()))


def mult(u, stat):
    """Множитель характеристики от активных эффектов. Порядок — как в EFFECTS."""
    x = 1.0
    effects = getattr(u, "effects", None)
    if not effects:                       # чаще всего эффектов нет — не перебирать таблицу
        return x
    ranks = getattr(u, "effect_ranks", None) or {}
    for name, e in EFFECTS.items():
        if name in effects and e.mods:
            spec = e.mods.get(stat)
            if spec is not None:
                x *= _value(spec, ranks.get(name, 1))
    return x


def effect(name):
    return EFFECTS[name]
