"""Герои: фракции (шестиугольник) и характеристики.

Фракции стоят по кругу: соседи похожи, напротив — враги (Огонь ↔ Вода, Свет ↔ Тьма, Воздух ↔ Земля).
Характеристика героя — число из config.HERO_STATS[герой], а если его там нет — общая константа config
(BASE_SPEED, MAX_HP…). Константы читаются в момент вызова: лаборатория их крутит.
"""
from . import config

FACTIONS = ("fire", "light", "air", "water", "dark", "earth")     # по кругу

HERO_FACTION = {
    "fire": "fire",
    "frost": "water", "water": "water",
    "nature": "earth", "earth": "earth",
    "light": "light",
    "dark": "dark",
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
}


def stat(hero, name):
    """Характеристика героя (hero=None — общая)."""
    own = config.HERO_STATS.get(hero) or {}
    return own[name] if name in own else getattr(config, STATS[name])


def stat_of(u, name):
    """Характеристика мага или его двойника/призыва (по герою хозяина)."""
    hero = getattr(u, "hero", None)
    if hero is None and getattr(u, "owner", None) is not None:
        hero = getattr(u.owner, "hero", None)
    return stat(hero, name)


def faction(hero):
    return HERO_FACTION.get(hero)


def faction_distance(a, b):
    """Расстояние фракций по кругу: 0 — та же, 1 — соседи, 2 — через одну, 3 — напротив (враги)."""
    i, j = FACTIONS.index(a), FACTIONS.index(b)
    d = abs(i - j) % len(FACTIONS)
    return min(d, len(FACTIONS) - d)
