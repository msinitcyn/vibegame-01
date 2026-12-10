"""Объекты на поле и их правила: маг, двойник, пуля, стена, артефакт, пачка патронов, моб.

Здесь ничего не рисуется — экран рисует по снимку (duel/snapshot.py, duel/render.py).
Пакет разложен по смыслу (A8); старые импорты из duel.entities сохраняются реэкспортом."""

from .common import dist_to_segment, in_arena, push_out_of_arena, zone_at
from .mobs import Mob, MobShot
from .pickups import AmmoPack, Artifact, Money, Shop
from .projectiles import Beam, Bullet, _Point, make_bullets
from .obstacles import Obstacle
from .summons import Sentry, Summon
from .units import Clone, Player, Unit
from .zones import AcidRain, Blast, FireRing, FireTrail, IceTrail, PullZone, Rocket, Smoke, Wall, WaterPuddle, Zone

__all__ = [
    "Unit",
    "Player",
    "Clone",
    "Mob",
    "MobShot",
    "Bullet",
    "Beam",
    "_Point",
    "make_bullets",
    "Summon",
    "Sentry",
    "Obstacle",
    "Zone",
    "PullZone",
    "FireRing",
    "IceTrail",
    "WaterPuddle",
    "AcidRain",
    "Blast",
    "FireTrail",
    "Rocket",
    "Smoke",
    "Wall",
    "Artifact",
    "AmmoPack",
    "Money",
    "Shop",
    "zone_at",
    "in_arena",
    "push_out_of_arena",
    "dist_to_segment",
]
