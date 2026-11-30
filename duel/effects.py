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


def _value(spec):
    from . import config as c
    op, name = spec
    v = getattr(c, name) if isinstance(name, str) else name
    if op == "mul":
        return v
    if op == "plus":
        return 1.0 + v
    if op == "minus":
        return 1.0 - v
    raise ValueError(op)


# Порядок: grow2/shrink до bear — для размера; speed/bear/quickstep/sapped/slow — для скорости.
EFFECTS = {
    "grow2": Effect({"size": mul(2.0)}, duration=7),
    "shrink": Effect({"size": mul(0.5)}, duration=7),
    "speed": Effect({"speed": mul(1.8)}, duration=7),
    "bear": Effect({"speed": mul("BEAR_SPEED"), "size": mul("BEAR_SIZE")},
                   flags=("nofire",), duration=10),
    "quickstep": Effect({"speed": mul_plus("SPEEDSTEAL")}, duration=6),
    "sapped": Effect({"speed": mul_minus("SPEEDSTEAL")}, bad=True, duration=6),
    "slow": Effect({"speed": mul_minus("WATER_SLOW")}, bad=True, duration=5),
    "triple": Effect(weapon=True, duration="WEAPON_TIME"),
    "wavy": Effect(weapon=True, duration="WEAPON_TIME"),
    "rapid": Effect({"shot_cd": mul("RAPID_FACTOR")}, weapon=True, duration="WEAPON_TIME"),
    "slowfoe": Effect(flags=("slowfoe",), duration=5),
    "immune": Effect(flags=("immune",), duration=6),
    "nofire": Effect(flags=("nofire",), bad=True, duration=4),
    "freeze": Effect(flags=("frozen",), bad=True, duration=3.0),
    "noitems": Effect(flags=("noitems",), bad=True, duration=5),
    "invisible": Effect(flags=("invisible",), duration=6),
    "invert": Effect(flags=("invert",), bad=True, duration=5),
    "fastshots": Effect(flags=("fastshots",), duration=7),
    "evasion": Effect(flags=("evasion",), duration=6),
    "shield": Effect(flags=("shield",), duration=7),
    "lassoed": Effect(flags=("lassoed",), bad=True, duration=3),
    "quake": Effect(bad=True, stack="reset", duration=3.8),
    "landswap": Effect(flags=("landswap",), duration=6),
    "firmground": Effect(flags=("firmground",), duration=8),
    "icewalk": Effect(flags=("icewalk",), duration=8),
    "mobpeace": Effect(flags=("mobpeace",), duration=8),
    "raising": Effect(flags=("raising",), duration=0.6),
    "cloning": Effect(flags=("cloning",), duration=0.6),
    "watertrio": Effect(flags=("watertrio",), duration=10),
    "hexed": Effect({"taken": mul("HEX_TAKEN")}, bad=True, duration=5),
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


def flags():
    out = {}
    for name, e in EFFECTS.items():
        for flag in e.flags:
            out.setdefault(flag, set()).add(name)
    return out


def has_flag(u, flag):
    """Есть ли у мага активный эффект с флагом."""
    effects = getattr(u, "effects", {})
    return any(name in effects for name in flags().get(flag, ()))


def mult(u, stat):
    """Множитель характеристики от активных эффектов. Порядок — как в EFFECTS."""
    x = 1.0
    effects = getattr(u, "effects", {})
    for name, e in EFFECTS.items():
        if name in effects and e.mods:
            spec = e.mods.get(stat)
            if spec is not None:
                x *= _value(spec)
    return x


def effect(name):
    return EFFECTS[name]
