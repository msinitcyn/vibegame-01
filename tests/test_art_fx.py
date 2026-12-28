"""Каждый артефакт героя виден на поле: своя анимация, аура эффекта или вспышка срабатывания."""
import pygame

from duel.fx import arts
from duel.items import ARTIFACTS, HERO_ONLY_ITEMS, RETIRED_ITEMS
from duel.render import draw_effects, since_start

OWN_FX = {"triple", "rapid", "shield", "icewalk", "slowfoe", "firmground", "quake", "freeze", "overclock",
          "teleport", "gust", "shopsteal", "mobswap", "lasso", "beam", "firering", "trees", "watertrio", "acidrain",
          "clones", "zombies", "wall", "bear", "immune", "sentries", "landswap", "speedsteal", "clearfoe",
          "mobpeace", "invisible", "smoke", "rocket", "splash", "poison_flask"}   # дым, ракета, склянка — объекты на поле
RELEASE_STEPS = {"damage_area", "damage_line", "wave", "chain", "pull", "push", "teleport", "dash", "clear_bullets",
                 "steal_ammo", "steal", "damage", "zone", "summon"}     # зоны и призванные — сами объекты на поле
CUSTOM = {"freeze", "spellsteal", "evil_eye", "ash", "redemption", "cleanse", "mirage", "trial", "whirlpool", "tailwind", "surge",
          "tether", "hands", "blackhole", "rewind", "manadrain", "hawk", "avatar"}


def visible(kind):
    if kind in OWN_FX:
        return True
    for step in ARTIFACTS[kind].steps:
        if step[0] == "give" and (step[2] in arts.AURAS or step[2] in OWN_FX or step[2] == "mirage"):
            return True
        if step[0] in RELEASE_STEPS or (step[0] == "custom" and step[1] in CUSTOM):
            return True
    return False


def test_every_hero_artifact_shows_something():
    hidden = [k for k in HERO_ONLY_ITEMS if k not in RETIRED_ITEMS and not visible(k)]
    assert hidden == []


def test_auras_and_releases_draw_without_errors():
    surf = pygame.Surface((400, 300))
    me = {"id": "blue", "x": 150, "y": 150, "r": 16, "aim": 0.3, "team": "blue", "dead": None}
    foe = {"id": "red", "x": 260, "y": 170, "r": 16, "aim": 3.0, "team": "red", "dead": None}
    for name in arts.AURAS:
        for left in (0.05, 1.0, 5.0):
            u = {**me, "effects": {name: left}, "mirage": [200, 120], "evil_eye": True, "ash": 1.0}
            draw_effects(surf, u, time=1.3)
    for kind in HERO_ONLY_ITEMS:
        for age in (0.0, 0.3, 0.79):
            arts.draw_release(surf, kind, age, arts.RELEASE_TIME, (120, 140), me, foe, (200, 120, 80), 2.0,
                              lambda s, k, c, r: None, "shield")
    assert since_start("evasion", 1.0) >= 0
