"""Артефакты: таблица, справка, группы, цвета рамок. Названия и описания — в i18n."""

from .config import (
    FREEZE_BREAK_DAMAGE,
    QUAKE_EVERY,
    QUAKE_PULSES,
    QUAKE_STUN,
    SPEEDSTEAL,
    BEAM_DAMAGE,
    BEAM_LENGTH,
    ICE_LIFE,
    BEAR_HP,
    SENTRY_COUNT,
    SENTRY_HP,
    SENTRY_RANGE,
    SENTRY_TIME,
    FIRE_RING_DPS,
    FIRE_RING_R,
    FIRE_RING_RANGE,
    FIRE_RING_TIME,
    LASSO_R,
    LASSO_RANGE,
    WATER_SHOTS,
    PULL_RADIUS,
    PULL_FORCE,
    NAPALM_RADIUS,
    NAPALM_DAMAGE,
    HEX_TAKEN,
    SUMMONS,
    WATER_R,
    WATER_TIME,
    WATER_DPS,
    ACID_R,
    ACID_RANGE,
    ACID_DAMAGE,
    ACID_TIME,
    ACID_TICK,
    MISS_CHANCE,
    WATER_SLOW,
    ZOMBIE_LEASH,
    ZOMBIE_MAX,
    ZOMBIE_RADIUS,
    ZOMBIE_TIME,
    TREE_LENGTH,
    TREE_TIME,
    ATTACK_RING,
    CLONE_COUNT,
    CLONE_HP,
    CLONE_TIME,
    DURATION,
    WEAPON_ITEMS,
    FAST_BULLET_FACTOR,
    FOE_RING,
    GEAR_FIRE,
    GEAR_HP,
    GEAR_ITEMS,
    GEAR_REACH,
    GEAR_RING,
    GEAR_SPEED,
    GEAR_STACK,
    HEAL_AMOUNT,
    HEROES,
    HERO_SHOP_SIZE,
    RAPID_FACTOR,
    RETIRED_ITEMS,
    SELF_RING,
    SHIELD_HP,
    SHOT_COOLDOWN,
    WALL_RANGE,
    WALL_TIME,
    WEAPON_TIME,
)
from .i18n import t
from .heroes import HERO_FACTION
from . import config as _config


# Все артефакты полезные. kind: (на кого действует, цвет значка). Название — item_name(kind).
# Цели артефакта — флаги, их можно смешивать: на врага (маг другой команды и его двойники), на моба, на союзника
# (себя, союзника, своих двойников и зомби), на землю (точку под курсором). У целевого артефакта — зона: круг
# TARGET_RADIUS вокруг курсора; применяется к видимой цели, ближайшей к центру круга (на землю — к самой точке,
# если подходящей цели в круге нет). ITEM_RANGE — дальность от мага: дальше курсор не уводит (рисуется кругом).
FOE, MOB, ALLY, LAND = "foe", "mob", "ally", "land"
ITEM_TARGETS = {}                 # артефакт -> frozenset флагов; нет в словаре — без выбора цели (как раньше)
ITEM_RANGE = {}                   # артефакт -> дальность от мага, px; нет — без ограничения


from dataclasses import dataclass


@dataclass(frozen=True)
class Art:
    target: str                    # self | foe | land | gear
    color: tuple
    level: int = 1
    hero: str | None = None
    charges: int = 0
    steps: tuple = ()
    bot: str = "any"               # fight | farm | escape | any (подсказка боту)
    targets: frozenset = frozenset()
    range: int | None = None


def _give(who, effect):
    return ("give", who, effect)


def _custom(name):
    return ("custom", name)


def _art(target, color, level=1, hero=None, charges=0, steps=(), bot="any"):
    return Art(target, color, level, hero, charges, steps, bot)


ARTIFACTS = {
    # общие
    "triple": _art("self", (255, 210, 60), 1, "fire", steps=(_give("self", "triple"),)),
    "shrink": _art("self", (90, 230, 230), steps=(_give("self", "shrink"),)),
    "speed": _art("self", (120, 255, 120), steps=(_give("self", "speed"),)),
    "wall": _art("self", (225, 235, 255), 2, "dark", steps=(_custom("wall"),)),
    "rapid": _art("self", (255, 160, 40), 2, "fire", steps=(_give("self", "rapid"),)),
    "slowfoe": _art("self", (120, 210, 170), 2, "frost", steps=(_give("self", "slowfoe"),)),
    "fastshots": _art("self", (255, 150, 70), steps=(_give("self", "fastshots"),)),
    "shield": _art("self", (120, 200, 255), 2, "frost", steps=(_give("self", "shield"),)),
    "heal": _art("self", (255, 90, 120), steps=(_custom("heal"),), bot="escape"),
    "clones": _art("self", (200, 200, 210), 3, "dark", steps=(_custom("clones"),), bot="fight"),
    "wavy": _art("self", (255, 140, 255), steps=(_give("self", "wavy"),)),
    "clearfoe": _art("self", (150, 255, 200), 1, "light", steps=(_custom("clearfoe"),), bot="fight"),
    "cleanse": _art("self", (210, 255, 230), 2, steps=(_custom("cleanse"),), bot="escape"),
    "mobpeace": _art("self", (235, 245, 255), 1, "light", steps=(_custom("mobpeace"),), bot="escape"),
    "invisible": _art("self", (255, 250, 215), 2, "light", steps=(_custom("invisible"),), bot="escape"),
    "mobswap": _art("self", (255, 120, 210), 2, "dark", steps=(_custom("mobswap"),), bot="fight"),
    "beam": _art("self", (255, 236, 140), 2, "light", steps=(_custom("beam"),), bot="fight"),
    "icewalk": _art("self", (190, 235, 255), 3, "frost", steps=(_give("self", "icewalk"),)),
    "trees": _art("self", (100, 210, 90), 3, "nature", steps=(_custom("trees"),), bot="fight"),
    "lasso": _art("foe", (255, 130, 50), 4, "fire", steps=(_custom("lasso"),), bot="fight"),
    "zombies": _art("self", (175, 230, 140), 3, "dark", steps=(_custom("zombies"),), bot="fight"),
    "bear": _art("self", (200, 140, 80), 4, "nature", steps=(_custom("bear"),), bot="fight"),
    "immune": _art("self", (215, 175, 95), 3, "nature", steps=(_custom("immune"),), bot="escape"),
    "sentries": _art("self", (80, 190, 110), 3, "nature", 3, (_custom("sentries"),), "fight"),
    "firering": _art("foe", (255, 110, 40), 4, "fire", steps=(_custom("firering"),), bot="fight"),
    "landswap": _art("self", (196, 150, 84), 4, "earth", steps=(_custom("landswap"),)),
    "firmground": _art("self", (170, 140, 100), 2, "earth", steps=(_give("self", "firmground"),)),
    "speedsteal": _art("foe", (120, 205, 110), 2, "earth", steps=(_custom("speedsteal"),), bot="fight"),
    "quake": _art("foe", (214, 150, 70), 3, "earth", steps=(_give("foe", "quake"),), bot="fight"),
    "foe_grow": _art("foe", (190, 120, 255), steps=(_give("foe", "grow2"),), bot="fight"),
    "foe_freeze": _art("foe", (170, 220, 255), 2, "frost", steps=(_give("foe", "freeze"),), bot="fight"),
    "foe_nofire": _art("foe", (255, 110, 90), 2, steps=(_give("foe", "nofire"),), bot="fight"),
    "foe_invert": _art("foe", (255, 200, 90), steps=(_give("foe", "invert"),), bot="fight"),
    "foe_noitems": _art("foe", (255, 130, 170), 2, steps=(_give("foe", "noitems"),), bot="fight"),
    "watertrio": _art("self", (80, 200, 235), 3, "water", 3, (_custom("watertrio"),), "fight"),
    "acidrain": _art("land", (120, 220, 120), 4, "water", steps=(_custom("acidrain"),), bot="farm"),
    "evasion": _art("self", (150, 230, 255), 2, "water", steps=(_give("self", "evasion"),), bot="escape"),
    "foe_slow": _art("foe", (90, 170, 210), 2, "water", steps=(_give("foe", "slow"),), bot="fight"),
    # пилотные артефакты новых героев
    "hex": _art("foe", (150, 90, 200), 2, "witch", steps=(_give("foe", "hexed"),), bot="fight"),
    "ratesteal": _art("foe", (255, 190, 80), 3, "shadow", steps=(("steal", "rapid", "sapped"),), bot="fight"),
    "shadowstep": _art("self", (90, 70, 130), 4, "shadow", steps=(("teleport", "behind"),), bot="escape"),
    "whirlpool": _art("foe", (70, 170, 210), 3, "tide", steps=(("pull", PULL_RADIUS, PULL_FORCE),), bot="fight"),
    "napalm": _art("land", (230, 120, 40), 3, "bomber",
                   steps=(("damage_area", "mobs", "arena", NAPALM_RADIUS, NAPALM_DAMAGE),), bot="farm"),
    "wolf": _art("self", (170, 130, 80), 3, "beastmaster", steps=(("summon", "wolf", "chase"),), bot="fight"),
    "cloud": _art("self", (150, 190, 220), 4, "storm", steps=(("summon", "cloud", "turret"),), bot="fight"),
    # снаряжение
    "boots": _art("gear", (205, 150, 95)),
    "armor": _art("gear", (185, 200, 220)),
    "gun": _art("gear", (230, 205, 120)),
    "sword": _art("gear", (225, 235, 250)),
}

ITEMS = {name: (a.target, a.color) for name, a in ARTIFACTS.items()}
ITEM_LEVEL = {name: a.level for name, a in ARTIFACTS.items()}
HERO_ONLY_ITEMS = {name: a.hero for name, a in ARTIFACTS.items() if a.hero}
CHARGE_ITEMS = {name: a.charges for name, a in ARTIFACTS.items() if a.charges}
BAD_EFFECTS = _config.BAD_EFFECTS
ITEM_TARGETS = {name: a.targets for name, a in ARTIFACTS.items() if a.targets}
ITEM_RANGE = {name: a.range for name, a in ARTIFACTS.items() if a.range is not None}

# Справка: группы артефактов (экран «Артефакты» в меню). Заголовок — section_title(id).
HELP_SECTIONS = [
    ("defense", ["heal", "cleanse", "shrink"]),
    ("debuff", ["foe_grow", "foe_nofire", "foe_invert", "foe_noitems"]),
    # артефакты героев — свои страницы справки, по героям
    ("gear", ["boots", "armor", "gun", "sword"]),
    ("hero", ["beam", "clearfoe", "mobpeace", "invisible", "icewalk", "foe_freeze", "shield", "slowfoe",
              "trees", "bear", "immune", "sentries", "lasso", "firering", "triple", "rapid",
              "zombies", "mobswap", "clones", "wall", "landswap", "firmground", "speedsteal", "quake",
              "watertrio", "acidrain", "evasion", "foe_slow",
              "hex", "ratesteal", "shadowstep", "whirlpool", "napalm", "wolf", "cloud"]),
]


def item_level(kind):
    """Уровень артефакта 1..4 (по умолчанию 1)."""
    return ITEM_LEVEL.get(kind, 1)


def need_level(kind):
    """Уровень героя, с которого артефакт можно купить (по уровню артефакта; снаряжение — всегда)."""
    from . import config
    return 1 if kind in config.GEAR_ITEMS else config.ITEM_HERO_LEVEL.get(item_level(kind), 1)


def shop_items(hero):
    """Артефакты магазина стороны: снаряжение мобов, общие и личные для героя."""
    available = tuple(kind for kind in ITEMS if kind not in RETIRED_ITEMS)
    neutral = tuple(kind for kind in available if kind not in GEAR_ITEMS and kind not in HERO_ONLY_ITEMS)
    own = tuple(kind for kind in available if HERO_ONLY_ITEMS.get(kind) == hero)
    faction = HERO_FACTION.get(hero)
    faction_heroes = [h for h in HEROES if HERO_FACTION.get(h) == faction]
    first = faction_heroes[0] if faction_heroes else None
    founder = first if first and any(HERO_ONLY_ITEMS.get(k) == first for k in available) else None
    extra = (tuple(kind for kind in available if HERO_ONLY_ITEMS.get(kind) == founder)
             if founder else neutral)
    land = tuple(dict.fromkeys(own + extra))[:HERO_SHOP_SIZE]
    return {
        "mob": tuple(kind for kind in GEAR_ITEMS if kind in available),
        "neutral": neutral,
        "land": land,
    }


def item_name(kind):
    return t(f"item.{kind}", heal=HEAL_AMOUNT)


def section_title(section):
    return t(f"sec.{section}", t=f"{WEAPON_TIME:.0f}")


def item_help(kind):
    d = DURATION
    numbers = dict(
        shield_hits=SHIELD_HP, shield_hp=SHIELD_HP, shield=f"{d['shield']:g}", heal=HEAL_AMOUNT,
        shrink=f"{d['shrink']:g}", speed=f"{d['speed']:g}", slowfoe=f"{d['slowfoe']:g}",
        grow2=f"{d['grow2']:g}", freeze=f"{d['freeze']:g}", thaw=FREEZE_BREAK_DAMAGE, nofire=f"{d['nofire']:g}",
        invert=f"{d['invert']:g}", noitems=f"{d['noitems']:g}", triple=f"{d['triple']:.0f}",
        rapid_cd=f"{SHOT_COOLDOWN * RAPID_FACTOR:.1f}", cd=f"{SHOT_COOLDOWN:g}",
        rapid=f"{d['rapid']:.0f}", wavy=f"{d['wavy']:.0f}", clones=CLONE_COUNT,
        clone_time=f"{CLONE_TIME:.0f}", clone_hp=CLONE_HP, wall_time=f"{WALL_TIME:.0f}", wall_range=WALL_RANGE,
        fastshots=f"{d['fastshots']:g}", mobpeace=f"{d['mobpeace']:g}", invisible=f"{d['invisible']:g}",
        beam_len=BEAM_LENGTH, beam_dmg=BEAM_DAMAGE,
        icewalk=f"{d['icewalk']:g}", ice_life=f"{ICE_LIFE:g}", trees=f"{TREE_TIME:g}", tree_len=TREE_LENGTH,
        lasso=f"{d['lassoed']:g}", lasso_r=LASSO_R, lasso_range=LASSO_RANGE,
        bear=f"{d['bear']:g}", bear_hp=BEAR_HP, immune=f"{d['immune']:g}",
        sentries=SENTRY_COUNT, sentry_time=f"{SENTRY_TIME:g}", sentry_range=SENTRY_RANGE, sentry_hp=SENTRY_HP,
        ring_r=FIRE_RING_R, ring_range=FIRE_RING_RANGE, ring_time=f"{FIRE_RING_TIME:g}", ring_dps=FIRE_RING_DPS, zmax=ZOMBIE_MAX, zr=ZOMBIE_RADIUS, zleash=ZOMBIE_LEASH, ztime=f"{ZOMBIE_TIME:g}", fast=f"{FAST_BULLET_FACTOR:g}".replace(".", t("decimal")),
        water_shots=WATER_SHOTS, water_r=WATER_R, water_time=f"{WATER_TIME:g}", water_dps=WATER_DPS,
        acid_r=ACID_R, acid_range=ACID_RANGE, acid_dmg=ACID_DAMAGE, acid_time=f"{ACID_TIME:g}",
        acid_tick=f"{ACID_TICK:g}",
        miss_pct=round(MISS_CHANCE * 100), evasion=f"{d['evasion']:g}", water_slow=round(WATER_SLOW * 100), slow_time=f"{DURATION['slow']:g}",
        gear_speed=GEAR_SPEED, gear_hp=GEAR_HP, gear_fire=f"{GEAR_FIRE:g}".replace(".", t("decimal")),
        gear_reach=GEAR_REACH, gear_stack=GEAR_STACK,
        hexed=f"{HEX_TAKEN:g}".replace(".", t("decimal")), hex_time=f"{d['hexed']:g}",
        pull_r=PULL_RADIUS, pull_force=PULL_FORCE,
        napalm_r=NAPALM_RADIUS, napalm_dmg=NAPALM_DAMAGE,
        wolf_time=f"{SUMMONS['wolf']['time']:g}", wolf_dmg=SUMMONS['wolf']['damage'],
        cloud_time=f"{SUMMONS['cloud']['time']:g}", cloud_range=SUMMONS['cloud']['range'],
        cloud_dmg=SUMMONS['cloud']['damage'],
        landswap=f"{d['landswap']:g}", firmground=f"{d['firmground']:g}", steal=round(SPEEDSTEAL * 100),
        speedsteal=f"{d['sapped']:g}", quakes=QUAKE_PULSES, quake_every=f"{QUAKE_EVERY:g}".replace(".", t("decimal")),
        quake_stun=f"{QUAKE_STUN:g}".replace(".", t("decimal")),
    )
    return t(f"help.{kind}", **numbers)


ATTACK_ITEMS = WEAPON_ITEMS + ("clones", "wall", "fastshots", "beam", "trees", "zombies", "bear", "mobswap",
                              "sentries", "landswap", "watertrio", "acidrain",
                              "hex", "ratesteal", "shadowstep", "whirlpool", "napalm", "wolf", "cloud")
# эффект на игроке -> артефакт, чей значок показывать в статусе (если имена различаются)
EFFECT_ICON = {"lassoed": "lasso", "raising": "zombies", "cloning": "clones", "grow2": "foe_grow", "freeze": "foe_freeze", "nofire": "foe_nofire",
               "invert": "foe_invert", "noitems": "foe_noitems", "quickstep": "speedsteal", "sapped": "speedsteal",
               "slow": "foe_slow", "evasion": "evasion", "watertrio": "watertrio", "hexed": "hex"}
INSTANT_ITEMS = ()                                  # срабатывают при подборе, минуя инвентарь
# дебаффы: снимаются только временем или очищением, ничем другим


def ring_color(kind):
    """Цвет рамки артефакта: оранжевая — по сопернику, синяя — атака, зелёная — защита."""
    if ITEMS[kind][0] == "foe":
        return FOE_RING
    if ITEMS[kind][0] == "gear":
        return GEAR_RING
    if kind in ATTACK_ITEMS:
        return ATTACK_RING
    return SELF_RING
