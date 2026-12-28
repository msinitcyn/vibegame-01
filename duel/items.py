"""Артефакты: таблица, справка, группы, цвета рамок. Названия и описания — в i18n."""

from functools import lru_cache
from .config import (
    FREEZE_BREAK_DAMAGE,
    QUAKE_EVERY,
    QUAKE_PULSES,
    ROCKET_DAMAGE,
    ROCKET_R,
    ROCKET_RANGE,
    SMOKE_R,
    SMOKE_RANGE,
    SMOKE_TIME,
    QUAKE_STUN,
    SPEEDSTEAL,
    BEAM_DAMAGE,
    BEAM_LENGTH,
    ICE_LIFE,
    BEAR_HP_SHARE,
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
    WALL_PACK_COUNT,
    RAPID_FACTOR,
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
    shelved: bool = False          # «на полке»: в игре нет (не в магазинах, справке и консоли), код остался


def _give(who, effect):
    return ("give", who, effect)


def _custom(name):
    return ("custom", name)


def _art(target, color, level=1, hero=None, charges=0, steps=(), bot="any", shelved=False):
    return Art(target, color, level, hero, charges, steps, bot, shelved=shelved)


ARTIFACTS = {
    # общие
    "triple": _art("self", (255, 210, 60), 1, "fire", steps=(_give("self", "triple"),)),
    "shrink": _art("self", (90, 230, 230), steps=(_give("self", "shrink"),)),
    "speed": _art("self", (120, 255, 120), steps=(_give("self", "speed"),), shelved=True),
    "wall": _art("self", (225, 235, 255), 2, "dark", steps=(_custom("wall"),)),
    "rapid": _art("self", (255, 160, 40), 2, "fire", steps=(_give("self", "rapid"),)),
    "slowfoe": _art("self", (120, 210, 170), 2, "frost", steps=(_give("self", "slowfoe"),)),
    "splash": _art("self", (90, 190, 240), 2, "frost", steps=(_give("self", "splash"),), bot="fight"),   # «Брызги»
    "fastshots": _art("self", (255, 150, 70), steps=(_give("self", "fastshots"),), shelved=True),
    "shield": _art("self", (120, 200, 255), 2, "frost", steps=(_give("self", "shield"),)),
    "heal": _art("self", (255, 90, 120), steps=(_custom("heal"),), bot="escape"),
    "charges": _art("self", (170, 150, 255), steps=(_custom("charges"),), bot="any"),     # заряды посоха
    "mana": _art("self", (90, 150, 255), steps=(_custom("mana"),), bot="any"),           # банка маны
    "heal_potion": _art("self", (255, 90, 120), steps=(_give("self", "heal_potion"),), bot="escape"),   # банка лечения
    "mana_potion": _art("self", (90, 150, 255), steps=(_give("self", "mana_potion"),), bot="any"),      # банка маны
    "clones": _art("self", (200, 200, 210), 3, "dark", steps=(_custom("clones"),), bot="fight"),
    "wavy": _art("self", (255, 140, 255), steps=(_give("self", "wavy"),), shelved=True),
    "clearfoe": _art("self", (150, 255, 200), 1, "light", steps=(_custom("clearfoe"),), bot="fight"),
    "cleanse": _art("self", (210, 255, 230), steps=(_custom("cleanse"),), bot="escape"),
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
    "speedsteal": Art("foe", (120, 205, 110), 2, "earth", steps=(_custom("speedsteal"),), bot="fight",   # цель — кликом
                      targets=frozenset({"foe"}), range=_config.SPEEDSTEAL_RANGE),
    "quake": Art("foe", (214, 150, 70), 3, "earth", steps=(_give("foe", "quake"),), bot="fight",
                 targets=frozenset({"foe"}), range=_config.QUAKE_RANGE),
    "foe_grow": _art("foe", (190, 120, 255), steps=(_give("foe", "grow2"),), bot="fight"),
    "foe_freeze": Art("foe", (170, 220, 255), 2, "frost", steps=(_custom("freeze"),), bot="fight",    # цель — кликом
                      targets=frozenset({"foe", "mob"}), range=_config.FREEZE_RANGE),
    "foe_nofire": _art("foe", (255, 110, 90), steps=(_give("foe", "nofire"),), bot="fight"),
    "foe_invert": _art("foe", (255, 200, 90), steps=(_give("foe", "invert"),), bot="fight"),
    "foe_noitems": _art("foe", (255, 130, 170), steps=(_give("foe", "nullified"),), bot="fight"),   # «Обнуление»
    "watertrio": _art("self", (80, 200, 235), 3, "water", 3, (_custom("watertrio"),), "fight"),
    "acidrain": _art("land", (120, 220, 120), 4, "water", steps=(_custom("acidrain"),), bot="farm",
                     shelved=True),       # на полке: вместо него у Мороза «Ледяной аватар»
    "avatar": _art("land", (170, 225, 255), 4, "water", steps=(_custom("avatar"),), bot="escape"),
    "evasion": _art("self", (150, 230, 255), 2, "water", steps=(_give("self", "evasion"),), bot="escape"),
    "foe_slow": _art("foe", (90, 170, 210), 2, "water", steps=(_give("foe", "slow"),), bot="fight"),
    # пилотные артефакты новых героев
    "hex": Art("foe", (150, 90, 200), 2, "witch", steps=(_give("foe", "hexed"),), bot="fight",
               targets=frozenset({"foe"}), range=_config.HEX_RANGE),
    "ratesteal": _art("foe", (255, 190, 80), 3, "shadow", steps=(("steal", "rapid", "slowshot"),), bot="fight"),
    "shadowstep": _art("self", (90, 70, 130), 4, "shadow", steps=(("teleport", "behind"),), bot="escape"),
    "whirlpool": Art("foe", (70, 170, 210), 3, "tide", steps=(_custom("whirlpool"),), bot="fight",   # воронка у курсора
                     range=_config.WHIRL_RANGE),
    "napalm": _art("land", (230, 120, 40), 3, "bomber",
                   steps=(("damage_area", "mobs", "arena", "NAPALM_RADIUS", "NAPALM_DAMAGE"),), bot="farm"),
    "wolf": _art("self", (170, 130, 80), 3, "beastmaster", steps=(("summon", "wolf", "chase"),), bot="fight"),
    "cloud": _art("self", (150, 190, 220), 4, "storm", steps=(("summon", "cloud", "turret"),), bot="fight"),

    # Огонь
    "bloodrage": _art("self", (220, 70, 55), 4, "phoenix", steps=(_give("self", "bloodrage"),), bot="fight"),
    "ash": _art("self", (190, 80, 45), 4, "phoenix", steps=(_custom("ash"),), bot="escape"),
    "firewings": _art("self", (255, 120, 40), 3, "phoenix", steps=(_custom("firewings"), _give("self", "firewings")), bot="escape"),
    "heat": _art("self", (240, 90, 40), 3, "phoenix", steps=(("damage_area", "all", "self", "HEAT_R", "HEAT_DAMAGE"),), bot="fight"),
    "explosive": _art("self", (240, 120, 40), 2, "bomber", steps=(_give("self", "explosive"),), bot="fight"),
    "mine": _art("self", (200, 170, 60), 2, "bomber", steps=(("summon", "mine", "mine"),), bot="fight"),
    "smoke": _art("self", (150, 140, 135), 3, "fire", steps=(_custom("smoke"),), bot="escape"),
    "rocket": _art("foe", (240, 90, 30), 3, "bomber", steps=(_custom("rocket"),), bot="fight"),
    "burnstrip": _art("land", (250, 110, 30), 2, "sun",
                       steps=(("zone", "neutral", "BURNSTRIP_R", "BURNSTRIP_TIME", None, None,
                               "BURNSTRIP_DAMAGE", False),), bot="farm"),
    "lens": _art("self", (255, 210, 70), 3, "sun", steps=(("damage_line", "LENS_LENGTH", "LENS_WIDTH", "LENS_DAMAGE"),), bot="fight"),
    "scorch": _art("self", (240, 180, 60), 2, "sun", steps=(_give("self", "scorch"),), bot="fight"),
    "flash": _art("self", (255, 245, 180), 1, "sun", steps=(("clear_bullets",),), bot="escape"),
    # Свет
    "heal_mobs": _art("self", (120, 220, 120), 2, "priest", steps=(_give("self", "heal_mobs"),), bot="farm"),
    "holy_ground": _art("self", (250, 230, 120), 3, "priest",
                          steps=(("zone", "self", "HOLY_R", "HOLY_TIME", None, None, "HOLY_DPS", True),), bot="fight"),
    "blessing": _art("self", (250, 240, 180), 2, "priest",
                        steps=(_custom("cleanse"), _give("self", "shield")), bot="support"),
    "redemption": _art("self", (255, 220, 120), 4, "priest",
                          steps=(_give("self", "redemption"), _custom("redemption")), bot="escape"),
    "seal_shop": _art("foe", (230, 190, 80), 2, "warden", steps=(_give("foe", "sealed"),), bot="fight"),
    "dome": _art("self", (180, 220, 255), 3, "warden", steps=(("summon", "dome", "block"),), bot="support"),
    "guard_aura": _art("self", (200, 220, 190), 3, "warden", steps=(_give("self", "guard"),), bot="support"),
    "oath": _art("self", (240, 220, 170), 2, "warden", steps=(_give("self", "oath"),), bot="fight"),
    "wrath": _art("self", (240, 100, 70), 3, "paladin", steps=(_give("self", "wrath"),), bot="fight"),
    "judgement": Art("foe", (230, 200, 90), 2, "paladin", steps=(_give("foe", "judgement"),), bot="fight",
                     targets=frozenset({"foe"}), range=_config.JUDGEMENT_RANGE),
    "blessed_blade": _art("self", (250, 235, 150), 3, "paladin", steps=(_give("self", "blessed"),), bot="fight"),
    "trial": Art("self", (240, 210, 100), 4, "paladin", steps=(_custom("trial"),), bot="fight",   # цель — кликом
                 targets=frozenset({"foe", "mob"}), range=_config.TRIAL_RANGE),
    # Воздух
    "teleport": _art("self", (150, 220, 255), 2, "wind", steps=(("teleport", "aim"),), bot="escape"),
    "shopsteal": _art("self", (180, 230, 240), 3, "wind", steps=(_custom("shopsteal"),), bot="farm"),
    "overclock": _art("self", (150, 240, 220), 2, "wind", steps=(_give("self", "overclock"),), bot="escape"),
    "gust": _art("self", (190, 240, 255), 2, "wind", steps=(("damage_area", "foes", "self", "GUST_R", "GUST_DAMAGE"),
                                                                    ("push", "GUST_R", "GUST_FORCE"), ("clear_bullets",)), bot="fight"),
    "homing": _art("self", (180, 220, 255), 3, "storm", steps=(_give("self", "homing"),), bot="fight"),
    "chain": _art("foe", (170, 210, 255), 3, "storm", steps=(("chain", "CHAIN_R", "CHAIN_DAMAGE"),), bot="fight"),
    "static": _art("self", (200, 230, 255), 2, "storm", steps=(_give("self", "static"),), bot="fight"),
    "tornado": _art("self", (180, 220, 240), 3, "tornado", steps=(("summon", "tornado", "tornado"),), bot="fight"),
    "airpit": _art("foe", (170, 210, 230), 2, "tornado", steps=(_give("foe", "airpit"),), bot="fight"),
    "bulletvortex": _art("self", (200, 230, 250), 3, "tornado", steps=(_give("self", "vortex"),), bot="fight"),   # «Вихрь пуль»
    "updraft": _art("self", (220, 240, 255), 2, "tornado", steps=(_give("self", "updraft"),), bot="escape"),
    "fog": _art("self", (210, 225, 235), 3, "mist", steps=(_give("self", "fog"),), bot="escape"),
    "haze": _art("self", (190, 210, 230), 2, "mist", steps=(_custom("tailwind"),), bot="fight"),   # «Попутный ветер»
    "mirage": _art("self", (220, 220, 240), 3, "mist", steps=(_custom("mirage"),), bot="escape"),
    "cloudwall": _art("self", (230, 235, 245), 3, "mist", steps=(("summon", "cloudwall", "block"),), bot="support"),
    # Вода
    "regen": _art("self", (100, 220, 220), 3, "tide", steps=(_give("self", "regen"),), bot="escape"),
    "wave": _art("foe", (80, 190, 240), 3, "tide", steps=(_custom("surge"),), bot="fight"),   # три медленные волны
    "ebb": _art("foe", (90, 180, 230), 2, "tide", steps=(("steal_ammo", "EBB_AMMO"),), bot="fight"),
    "anchor": Art("foe", (60, 120, 180), 3, "abyss", steps=(_custom("tether"),), bot="fight",       # «Воздушная петля»
                  range=_config.TETHER_RANGE),
    "tentacle": _art("self", (50, 100, 150), 3, "abyss", steps=(("summon", "tentacle", "block"),), bot="fight"),
    "pressure": _art("foe", (40, 90, 140), 2, "abyss", steps=(_give("foe", "pressure"),), bot="fight"),
    "dive": _art("self", (40, 100, 160), 4, "abyss", steps=(_give("self", "dive"),), bot="escape"),
    # Тьма
    "spellsteal": _art("foe", (150, 90, 200), 4, "shadow", steps=(_custom("spellsteal"),), bot="fight"),
    "backstab": _art("self", (100, 70, 140), 3, "shadow", steps=(_give("self", "backstab"),), bot="fight"),
    "damage_steal": _art("foe", (120, 80, 170), 3, "necro", steps=(_give("self", "damage_steal"),), bot="fight"),
    "bone_cage": Art("foe", (190, 190, 170), 3, "necro", steps=(_custom("hands"),), bot="fight",   # «Костяные руки»
                     range=_config.HANDS_RANGE),
    "vampirism": _art("self", (170, 30, 50), 2, "dark", steps=(_give("self", "vampire"),), bot="fight"),
    "poison_flask": Art("foe", (120, 220, 70), 1, "dark", steps=(_custom("poison_flask"),), bot="fight",
                        range=_config.FLASK_RANGE),                  # «Склянка с ядом»: точка у курсора
    "blackhole": Art("foe", (90, 40, 140), 4, "dark", steps=(_custom("blackhole"),), bot="fight",
                     range=_config.HOLE_RANGE, shelved=True),     # на полке: вместо неё у Тьмы «Склянка с ядом»
    "rewind": _art("self", (120, 200, 230), 3, "frost", steps=(_custom("rewind"),), bot="escape"),
    "manadrain": Art("foe", (90, 130, 230), 2, "earth", steps=(_custom("manadrain"),), bot="fight",   # цель — кликом
                     targets=frozenset({"foe"}), range=_config.DRAIN_RANGE),
    "raise_mob": _art("self", (120, 160, 100), 3, "necro", steps=(("summon", "zombie", "chase"),), bot="farm"),
    "harvest": _art("self", (100, 150, 90), 4, "necro",
                     steps=(_give("self", "harvest"),), bot="fight"),
    "evil_eye": _art("foe", (160, 80, 180), 3, "witch", steps=(_custom("evil_eye"),), bot="fight"),
    "mark": _art("foe", (200, 80, 160), 2, "witch", steps=(_give("foe", "mark"),), bot="fight"),
    "cauldron": _art("foe", (120, 180, 80), 2, "witch", steps=(("zone", "foe", "CAULDRON_R", "CAULDRON_TIME", None, "slow", "CAULDRON_DPS", False),), bot="fight"),
    # Земля
    "biome_wall": _art("self", (120, 160, 90), 3, "crystal", steps=(("summon", "biome", "block"),), bot="support"),
    "thorns": _art("self", (150, 190, 100), 2, "crystal", steps=(_give("self", "thorns"),), bot="fight"),
    "shards": _art("self", (180, 220, 240), 2, "crystal", steps=(_give("self", "shards"),), bot="fight"),
    "druze": _art("self", (160, 200, 220), 4, "crystal", steps=(("summon", "druze", "block"),), bot="support"),
    "hawk": Art("self", (180, 150, 90), 3, "beastmaster", steps=(_custom("hawk"),), bot="fight", range=_config.HAWK_RANGE),
    "pelts": _art("self", (160, 120, 70), 2, "beastmaster", steps=(_give("self", "pelts"),), bot="support"),
    "alpha": _art("self", (190, 140, 60), 4, "beastmaster", steps=(_give("self", "alpha"),), bot="fight"),
    # нейтральное
    "walls": _art("self", (180, 180, 190), charges=WALL_PACK_COUNT,
                    steps=(_custom("walls"),), bot="support"),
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
# на полке (Art.shelved): нет в магазинах, справке, консоли и наборах героев; код и эффекты остались
SHELVED_ITEMS = tuple(name for name, a in ARTIFACTS.items() if a.shelved)
RETIRED_ITEMS = SHELVED_ITEMS          # прежнее имя

# Справка: группы артефактов (экран «Артефакты» в меню). Заголовок — section_title(id).
HELP_SECTIONS = [
    ("defense", ["heal", "cleanse", "shrink"]),
    ("debuff", ["foe_grow", "foe_nofire", "foe_invert", "foe_noitems"]),
    # артефакты героев — свои страницы справки, по героям
    ("gear", ["boots", "armor", "gun", "sword"]),
    ("hero", ["beam", "clearfoe", "mobpeace", "invisible", "icewalk", "foe_freeze", "shield", "slowfoe", "splash", "vampirism", "blackhole", "rewind", "manadrain",
              "trees", "bear", "immune", "sentries", "lasso", "firering", "triple", "rapid",
              "zombies", "mobswap", "clones", "wall", "landswap", "firmground", "speedsteal", "quake",
              "watertrio", "acidrain", "evasion", "foe_slow",
              "hex", "ratesteal", "shadowstep", "whirlpool", "napalm", "wolf", "cloud"]),
]

# каждый новый артефакт должен быть на странице «герои» в справке
_help_known = {kind for _, kinds in HELP_SECTIONS for kind in kinds}
next(kinds for section, kinds in HELP_SECTIONS if section == "hero").extend(
    kind for kind in ARTIFACTS if kind not in _help_known and kind not in GEAR_ITEMS
    and kind not in RETIRED_ITEMS)
for _section, _kinds in HELP_SECTIONS:          # «на полке» — не в справке, даже если вписан в раздел
    _kinds[:] = [k for k in _kinds if k not in SHELVED_ITEMS]


def item_level(kind):
    """Уровень артефакта 1..4 (по умолчанию 1)."""
    return ITEM_LEVEL.get(kind, 1)


def need_level(kind, gear=None, rank=0):
    """Уровень героя, с которого артефакт можно купить. Снаряжение — по стаку (GEAR_LEVELS; gear — уже надетое
    снаряжение покупателя, без него — 1-й стак); касты навсегда — по следующему рангу (CAST_RANK_LEVELS; rank —
    ранг каста у покупателя, 0 — каста нет); остальное — по уровню артефакта."""
    from . import config
    if kind in config.GEAR_ITEMS:
        levels = config.GEAR_LEVELS
        if not levels:
            return 1
        return levels[min(list(gear or ()).count(kind), len(levels) - 1)]
    if config.CASTS_PERMANENT:
        levels = config.CAST_RANK_LEVELS
        return levels[min(int(rank), len(levels) - 1)] if is_cast(kind) and levels else 1
    return config.ITEM_HERO_LEVEL.get(item_level(kind), 1)


def _cfg_ash():
    from . import config
    return config.ASH_TIME, round(config.ASH_HP_SHARE * 100)


def hero_casts(hero):
    """Набор кастов героя (первый — родной) или () — у героя нет набора (старые магазины)."""
    from . import config
    return tuple(k for k in config.HERO_CASTS.get(hero, ()) if k not in SHELVED_ITEMS) if config.CASTS_PERMANENT else ()


def native_cast(hero):
    """Родной каст героя: с начала в ячейке, бесплатный, не продаётся (None — нет набора)."""
    from . import config
    casts = hero_casts(hero)
    return casts[0] if casts and config.NATIVE_CASTS else None


def is_cast(kind):
    """Каст навсегда (не расходник и не снаряжение) — при наборах кастов."""
    from . import config
    return (config.CASTS_PERMANENT and kind is not None and kind not in config.GEAR_ITEMS
            and kind not in INSTANT_ITEMS and kind not in config.POTIONS)


def item_price(kind, gear=None, rank=0):
    """Цена в магазине: касты навсегда — дороже (CAST_PRICE_MULT), следующий ранг — цена × его номер (rank —
    ранг у покупателя, 0 — каста нет); снаряжение — дорожает с каждым стаком (GEAR_PRICES; gear — уже надетое
    снаряжение покупателя), остальное — ITEM_PRICES."""
    from . import config
    if kind in config.GEAR_ITEMS and gear is not None and config.GEAR_PRICES:
        return config.GEAR_PRICES[min(list(gear).count(kind), len(config.GEAR_PRICES) - 1)]
    price = config.ITEM_PRICES.get(kind)
    if price is not None and is_cast(kind):
        price = int(price * config.CAST_PRICE_MULT) * (int(rank) + 1)
    return price


def ranks_value(kind, rank):
    """Сколько стоили ранги II … rank каста (ранг I родного каста — даром, его цену считает вызывающий)."""
    return sum(item_price(kind, rank=r - 1) or 0 for r in range(2, int(rank) + 1))


def mana_cost(kind, rank=1):
    """Сколько маны тратит каст: MANA_COST или цена ITEM_PRICES × MANA_COST_MULT; ранг каста — дешевле
    на CAST_RANK_MANA за каждый ранг после I."""
    from . import config
    base = config.MANA_COST[kind] if kind in config.MANA_COST else config.ITEM_PRICES.get(kind, 20) * config.MANA_COST_MULT
    return round(base * rank_mult(-config.CAST_RANK_MANA, rank))


def rank_mult(step, rank):
    """Множитель ранга: 1 + step за каждый ранг после I (step < 0 — уменьшение)."""
    return 1 + step * max(0, int(rank) - 1)


def mana_of(p, kind):
    """Мана каста kind у мага p (по его рангу)."""
    return mana_cost(kind, p.inventory.rank(kind))


@lru_cache(maxsize=None)
def shop_items(hero):
    """Артефакты магазина стороны: снаряжение мобов, общие и личные для героя. Таблицы постоянные — считается
    раз на героя (зовётся в каждом снимке для каждого магазина)."""
    available = tuple(kind for kind in ITEMS if kind not in RETIRED_ITEMS)
    neutral = tuple(kind for kind in available if kind not in GEAR_ITEMS and kind not in HERO_ONLY_ITEMS)
    own = tuple(kind for kind in available if HERO_ONLY_ITEMS.get(kind) == hero)
    faction = HERO_FACTION.get(hero)
    faction_heroes = [h for h in HEROES if HERO_FACTION.get(h) == faction]
    first = faction_heroes[0] if faction_heroes else None
    founder = first if first and any(HERO_ONLY_ITEMS.get(k) == first for k in available) else None
    extra = (tuple(kind for kind in available if HERO_ONLY_ITEMS.get(kind) == founder)
             if founder else tuple(kind for kind in neutral if kind not in NEUTRAL_ONLY))
    land = tuple(dict.fromkeys(own + extra))[:HERO_SHOP_SIZE]
    casts = hero_casts(hero)
    if casts:                         # касты навсегда: свой магазин — набор героя, нейтральные — расходники
        from . import config
        return {"mob": tuple(kind for kind in GEAR_ITEMS if kind in available),
                "neutral": tuple(config.CONSUMABLES),
                "land": (casts[1:] if config.NATIVE_CASTS else casts) + tuple(config.POTIONS)}   # и банки
    return {
        "mob": tuple(kind for kind in GEAR_ITEMS if kind in available),
        "neutral": neutral,
        "land": land,
    }


def item_name(kind):
    return t(f"item.{kind}", heal=HEAL_AMOUNT)


def section_title(section):
    return t(f"sec.{section}", t=f"{WEAPON_TIME:.0f}")


def item_help(kind, tail=True):
    """Описание артефакта с числами из конфига; tail — с хвостом «каст N с, кулдаун N с»."""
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
        bear=f"{d['bear']:g}", bear_hp=round(BEAR_HP_SHARE * 100), immune=f"{d['immune']:g}",
        sentries=SENTRY_COUNT, sentry_time=f"{SENTRY_TIME:g}", sentry_range=SENTRY_RANGE, sentry_hp=SENTRY_HP,
        ring_r=FIRE_RING_R, ring_range=FIRE_RING_RANGE, ring_time=f"{FIRE_RING_TIME:g}", ring_dps=FIRE_RING_DPS, zmax=ZOMBIE_MAX, zr=ZOMBIE_RADIUS, zleash=ZOMBIE_LEASH, ztime=f"{ZOMBIE_TIME:g}", fast=f"{FAST_BULLET_FACTOR:g}".replace(".", t("decimal")),
        water_shots=WATER_SHOTS, water_r=WATER_R, water_time=f"{WATER_TIME:g}", water_dps=WATER_DPS,
        acid_r=ACID_R, acid_range=ACID_RANGE, acid_dmg=ACID_DAMAGE, acid_time=f"{ACID_TIME:g}",
        acid_tick=f"{ACID_TICK:g}",
        miss_pct=round(MISS_CHANCE * 100), evasion=f"{d['evasion']:g}", water_slow=round(WATER_SLOW * 100), slow_time=f"{DURATION['slow']:g}",
        gear_speed=GEAR_SPEED, gear_hp=GEAR_HP, gear_fire=round(GEAR_FIRE * 100),
        gear_reach=GEAR_REACH, gear_stack=GEAR_STACK,
        hexed=f"{HEX_TAKEN:g}".replace(".", t("decimal")), hex_time=f"{d['hexed']:g}",
        pull_r=PULL_RADIUS, pull_force=PULL_FORCE,
        pack=_config.AMMO_PACK, flask=_config.MANA_FLASK, potion_heal=_config.POTION_HEAL,
        potion_mana=_config.POTION_MANA, potion_stack=_config.POTION_STACK, potion_time=f"{_config.POTION_TIME:g}",
        napalm_r=NAPALM_RADIUS, napalm_dmg=NAPALM_DAMAGE,
        wolf_time=f"{SUMMONS['wolf']['time']:g}", wolf_dmg=SUMMONS['wolf']['damage'],
        cloud_time=f"{SUMMONS['cloud']['time']:g}", cloud_range=SUMMONS['cloud']['range'],
        cloud_dmg=SUMMONS['cloud']['damage'],
        landswap=f"{d['landswap']:g}", firmground=f"{d['firmground']:g}", steal=round(SPEEDSTEAL * 100),
        speedsteal=f"{d['sapped']:g}", quakes=QUAKE_PULSES, rocket_range=ROCKET_RANGE, rocket_damage=ROCKET_DAMAGE, rocket_r=ROCKET_R, smoke_range=SMOKE_RANGE, smoke_r=SMOKE_R, smoke_time=f"{SMOKE_TIME:g}", ash_time=f"{_cfg_ash()[0]:g}", ash_hp=_cfg_ash()[1], quake_every=f"{QUAKE_EVERY:g}".replace(".", t("decimal")),
        quake_stun=f"{QUAKE_STUN:g}".replace(".", t("decimal")),
        static_share=round(_config.STATIC_SHARE * 100), static_time=f"{d['static']:g}",
        static_stun=f"{_config.STATIC_STUN:g}".replace(".", t("decimal")),
        static_every=f"{_config.STATIC_STUN_EVERY:g}".replace(".", t("decimal")),
        trial_range=_config.TRIAL_RANGE, trial_dmg=_config.TRIAL_DAMAGE,
        nullify=f"{d['nullified']:g}", mirage=f"{d['mirage']:g}",
    )
    return t(f"help.{kind}", **numbers) + (cast_help(kind) if tail else "")


def _stat_value(src):
    """Число характеристики из конфига: имя константы, "DURATION.эффект" или "SUMMONS.призыв.поле"."""
    from . import config
    head, _, rest = src.partition(".")
    if head == "DURATION":
        return config.DURATION[rest]
    if head == "SUMMONS":
        name, _, field = rest.partition(".")
        return config.SUMMONS[name][field]
    return getattr(config, src)


def _num_text(v):
    return (f"{v:g}" if isinstance(v, float) else str(v)).replace(".", t("decimal"))


STAT_UNIT = {"cooldown": " s", "cast": " s", "time": " s", "stun": " s", "range": " px", "radius": " px",
             "length": " px", "dps": "/s", "heal": "/s", "miss": "%", "slow": "%", "taken": "%", "boost": "%", "vamp": "%", "share": "%"}


def cast_stats_raw(kind):
    """Характеристики каста: [(что, значение, рост)] — цена, мана, кулдаун, каст, затем CAST_STATS; «что» —
    ключ stat.<что> в текстах (клиент на Godot переводит сам, см. content_pack.items_data)."""
    from . import config
    from . import scaling
    rows = [("price", str(item_price(kind)), "")]
    if is_cast(kind):
        rows.append(("mana", str(mana_cost(kind)), f"−{round(config.CAST_RANK_MANA * 100)}%/rank" if config.CAST_RANK_MANA else ""))
    cast, _, cooldown, _, _ = cast_spec(kind)
    if is_cast(kind):                         # перезарядка — как в игре: не меньше CAST_COOLDOWN + время эффекта
        cooldown = max(cooldown, config.CAST_COOLDOWN + config.DURATION.get(kind, 0.0))
    if cooldown > 0:
        rows.append(("cooldown", _num_text(round(cooldown, 1)),
                     f"−{round(config.CAST_RANK_COOLDOWN * 100)}%/rank" if is_cast(kind) and config.CAST_RANK_COOLDOWN else ""))
    if cast > 0:
        rows.append(("cast", _num_text(cast), ""))
    for what, src in config.CAST_STATS.get(kind, ()):
        v = _stat_value(src)
        if what in ("miss", "slow", "boost", "vamp", "share"):
            v = round(v * 100)
        elif what == "taken":
            v = round((v - 1) * 100)
        elif isinstance(v, float):
            v = round(v, 2)
        text = _num_text(v)
        rows.append((what, ("×" + text) if what == "count" else ("+" + text) if what == "taken" else text,
                     scaling.growth_text(src, k=100 if what in ("miss", "slow", "boost", "vamp", "share") else 1)))
    return rows


def cast_stats(kind):
    """Характеристики каста для таблички: [(подпись, значение с единицей, рост)] — на языке игры."""
    return [(t("stat." + what), value + STAT_UNIT.get(what, ""), grow) for what, value, grow in cast_stats_raw(kind)]


def cast_help(kind):
    """Хвост справки: время каста и кулдаун (пусто — мгновенно и без кулдауна)."""
    cast, _, cooldown, _, _ = cast_spec(kind)
    parts = []
    if cast > 0:
        parts.append(t("help.cast_time", t=f"{cast:g}".replace(".", t("decimal"))))
    if cooldown > 0:
        parts.append(t("help.cooldown", t=f"{cooldown:g}".replace(".", t("decimal"))))
    return (" " + " ".join(parts)) if parts else ""


ATTACK_ITEMS = WEAPON_ITEMS + ("clones", "wall", "fastshots", "beam", "trees", "zombies", "bear", "mobswap",
                              "sentries", "landswap", "watertrio", "acidrain",
                              "hex", "ratesteal", "shadowstep", "whirlpool", "napalm", "wolf", "cloud")
# эффект на игроке -> артефакт, чей значок показывать в статусе (если имена различаются)
EFFECT_ICON = {"lassoed": "lasso", "raising": "zombies", "cloning": "clones", "grow2": "foe_grow", "freeze": "foe_freeze", "nofire": "foe_nofire",
               "invert": "foe_invert", "noitems": "foe_noitems", "quickstep": "speedsteal", "sapped": "speedsteal",
               "slow": "foe_slow", "evasion": "evasion", "watertrio": "watertrio", "hexed": "hex",
               "slowshot": "ratesteal", "rebirth": "ash", "nullified": "foe_noitems", "shocked": "static"}
# у каждого нового эффекта есть свой артефакт с тем же именем — его значок и показываем
for _effect in DURATION:
    if _effect not in EFFECT_ICON and _effect in ITEMS:
        EFFECT_ICON[_effect] = _effect
EFFECT_ICON.update({"holy": "holy_ground", "sealed": "seal_shop", "guard": "guard_aura",
                    "blessed": "blessed_blade", "vortex": "bulletvortex", "raise": "raise_mob",
                    "biome": "biome_wall", "drained": "manadrain", "vampire": "vampirism", "gripped": "bone_cage",
                    "chilled": "acidrain", "tethered": "anchor"})
INSTANT_ITEMS = ("charges", "heal", "mana")                        # срабатывают при подборе или покупке, минуя инвентарь
NEUTRAL_ONLY = ("charges", "mana")                         # только в нейтральных магазинах (не в магазине героя)
AFTER_START = ("charges",) 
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


def cast_spec(kind):
    """Каст артефакта: (время каста, момент срабатывания, кулдаун, чем сбивается, обрывается ли действие).
    Числа — из duel/config/balance.py в момент вызова (лаборатория их крутит)."""
    from . import config
    cast = float(config.CAST_TIME.get(kind, 0.0))
    release = config.CAST_RELEASE.get(kind)
    release = cast if release is None else min(float(release), cast)
    return (cast, release, float(config.ITEM_COOLDOWN.get(kind, 0.0)),
            frozenset(config.CAST_INTERRUPT.get(kind, config.CAST_INTERRUPT_DEFAULT)), kind in config.CAST_BOUND)
