"""Герои: фракции (шестиугольник) и характеристики.

Фракции стоят по кругу: соседи похожи, напротив — враги (Огонь ↔ Вода, Свет ↔ Тьма, Воздух ↔ Земля).
Характеристика героя — число из config.HERO_STATS[герой], а если его там нет — общая константа config
(BASE_SPEED, MAX_HP…). Константы читаются в момент вызова: лаборатория их крутит.
"""
from . import config
from . import effects

FACTIONS = ("fire", "light", "air", "water", "dark", "earth")     # по кругу

# Релизный ростер: шесть основателей. Остальные герои остаются в данных/спрайтах
# и добавляются сюда по одному, когда готовы их скины и анимации.
PLAYABLE_HEROES = ("fire", "light", "wind", "frost", "dark", "earth")


HERO_FACTION = {
    # Огонь
    "fire": "fire", "phoenix": "fire", "bomber": "fire", "sun": "fire",
    # Свет
    "light": "light", "priest": "light", "warden": "light", "paladin": "light",
    # Воздух
    "wind": "air", "storm": "air", "tornado": "air", "mist": "air",
    # Вода
    "frost": "water", "water": "water", "tide": "water", "abyss": "water",
    # Тьма
    "dark": "dark", "shadow": "dark", "necro": "dark", "witch": "dark",
    # Земля
    "earth": "earth", "nature": "earth", "crystal": "earth", "beastmaster": "earth",
}

# характеристика -> общая константа config (значение по умолчанию для всех героев)
STATS = {
    "speed": "BASE_SPEED",              # бег, пикс/с
    "hp": "MAX_HP",                     # жизни в начале
    "ammo": "START_AMMO",               # патроны в начале
    "range": "BULLET_RANGE",            # путь пули, пикс (отскоки от стенок тратят этот путь)
    "shot_cd": "SHOT_COOLDOWN",         # пауза между выстрелами, с
    "damage": "BULLET_DAMAGE",          # урон пули
    "splash": "BULLET_SPLASH",          # радиус сплеша пули, пикс (0 — без сплеша)
    "melee_damage": "MELEE_DAMAGE",
    "melee_range": "MELEE_RANGE",       # досягаемость удара, пикс от края мага
    "melee_cd": "MELEE_COOLDOWN",       # пауза между ударами, с
    "mana": "MANA_MAX",                 # запас маны
    "attack": "ATTACK_STYLE",           # стиль основной атаки: bullet / ray / shotgun (не число, не растёт)
}
NUMBER_STATS = tuple(n for n in STATS if n != "attack")


CARD_STATS = ("hp", "mana", "speed", "shot_cd", "damage", "range", "ammo", "melee_damage", "melee_range", "splash")


def card_stats(hero):
    """Характеристики героя для таблички на экране выбора: [(ключ, значение, рост за уровень или "")]."""
    out = []
    for name in CARD_STATS:
        v = stat(hero, name)
        g = growth(hero, name)
        if name == "splash" and not v:
            continue
        if name == "shot_cd":                  # скорострельность понятнее в выстрелах в секунду
            out.append(("fire_rate", f"{1 / v:.1f}/s", ""))
            continue
        unit = {"speed": " px/s", "range": " px", "melee_range": " px", "splash": " px"}.get(name, "")
        out.append(({"damage": "bullet_damage"}.get(name, name), f"{v:g}{unit}", f"+{g:g}/lvl" if g else ""))
    out.insert(2, ("mana_regen", f"{config.MANA_REGEN:g}/s", ""))
    top = config.LAND_IMMUNE_LEVEL                # жжение и замедление чужой земли слабеют с уровнем
    out.append(("land_burn", "100%", f"-{100 / (top - 1):.1f}%/lvl, 0% at {top}"))
    return out


def stat(hero, name):
    """Характеристика героя (hero=None — общая)."""
    own = config.HERO_STATS.get(hero) or {}
    return own[name] if name in own else getattr(config, STATS[name])


INT_STATS = ("hp", "ammo", "damage", "melee_damage")    # целые: прирост копится, засчитывается целыми


def growth(hero, name):
    """Прирост характеристики за уровень (config.HERO_GROWTH[герой], иначе config.GROWTH)."""
    own = config.HERO_GROWTH.get(hero) or {}
    return own[name] if name in own else config.GROWTH.get(name, 0)


def stat_at(hero, name, level=1):
    """Характеристика героя на уровне level."""
    if name == "attack":
        return stat(hero, name)
    v = stat(hero, name) + growth(hero, name) * (level - 1)
    return int(v + 1e-9) if name in INT_STATS else v


def level_for(xp):
    """Уровень по опыту (с 1)."""
    return sum(1 for need in config.XP_LEVELS if xp >= need)


def stat_of(u, name):
    """Характеристика мага или его двойника/призыва (по герою и уровню хозяина).

    Эффекты учитываются только для боевых характеристик; скорость умножается отдельно в `Player.speed`.
    """
    who = u if hasattr(u, "hero") else getattr(u, "owner", None)
    v = stat_at(getattr(who, "hero", None), name, getattr(who, "level", 1))
    if name in ("shot_cd", "damage", "melee_damage", "range"):
        m = effects.mult(u, name)
        if m != 1.0:
            v *= m
    if name in ("damage", "melee_damage"):
        m = effects.mult(u, "dealt")
        if m != 1.0:
            v *= m
    return v


def faction(hero):
    return HERO_FACTION.get(hero)


def faction_distance(a, b):
    """Расстояние фракций по кругу: 0 — та же, 1 — соседи, 2 — через одну, 3 — напротив (враги)."""
    i, j = FACTIONS.index(a), FACTIONS.index(b)
    d = abs(i - j) % len(FACTIONS)
    return min(d, len(FACTIONS) - d)

# Роль героя по таймингу: early / mid / carry / support. В каждой фракции есть early и carry.
HERO_TIMING = {
    "fire": "mid", "phoenix": "carry", "bomber": "early", "sun": "mid",
    "light": "early", "priest": "support", "warden": "support", "paladin": "carry",
    "wind": "early", "storm": "carry", "tornado": "mid", "mist": "support",
    "frost": "support", "water": "mid", "tide": "early", "abyss": "carry",
    "dark": "mid", "shadow": "early", "necro": "carry", "witch": "support",
    "earth": "early", "nature": "support", "crystal": "mid", "beastmaster": "carry",
}
