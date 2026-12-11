"""Радиусы на поле — для отладки и баланса (настройки «Дополнительно» и /set в консоли):

* show_cast_range — дальность кастов у мага: артефакты в инвентаре (огненный круг, лассо, кислота, вода, страж,
  зеркало и все с ITEM_RANGE), у Огня — его огненный круг; одинаковые дальности — один круг, подписи вместе;
* show_attack_range — удар мага, удар/выстрел мобов (у стрелка пунктир — ближе него он отходит), выстрел лесных стражей;
* show_aggro_range — обзор мобов волны (точки); у злого — круг ярче, радиус боя (пунктир: пока цель в нём, моб не
  отстаёт) и полоска терпения: сколько ещё погонится без нового урона.

Цвета — не главное (подписи и вид линии различают слои): каст — пунктир с подписью, атака — сплошная тонкая,
агр — точки. Только по снимку: работает и по сети, и в повторе.
"""
import math

import pygame

from .config import (
    ACID_RANGE,
    BASE_RADIUS,
    BEAR_REACH,
    FIRE_RING_RANGE,
    FIREWINGS_DIST,
    TELEPORT_DIST,
    GEAR_REACH,
    LASSO_RANGE,
    MELEE_RANGE,
    MOB_AGGRO_TIME,
    MOB_KITE_R,
    MOB_RANGE,
    MOB_REACH_EXTRA,
    SENTRY_PLACE_RANGE,
    SENTRY_RANGE,
    WALL_RANGE,
    WATER_RANGE,
)
from .entities.mobs import mob_behavior, mob_fight_range
from .items import ITEM_RANGE

SETTINGS = ("show_cast_range", "show_attack_range", "show_aggro_range")

CAST_RANGE = {**ITEM_RANGE, "firering": FIRE_RING_RANGE, "lasso": LASSO_RANGE, "acidrain": ACID_RANGE,
              "sentries": SENTRY_PLACE_RANGE, "watertrio": WATER_RANGE, "wall": WALL_RANGE,
              "firewings": FIREWINGS_DIST, "teleport": TELEPORT_DIST}

CAST_COLOR = (150, 200, 255)
ATTACK_COLOR = (235, 235, 235)
AGGRO_CALM = (120, 120, 130)
AGGRO_ANGRY = (255, 210, 90)


def enabled(conf):
    """Какие слои включены в настройках (кортеж имён из SETTINGS)."""
    return tuple(k for k in SETTINGS if conf.get(k))


def melee_reach(p):
    """До края цели: радиус мага + удар (+ меч за стак, + медведь)."""
    bear = "bear" in (p.get("effects") or {})
    return (p["r"] + p.get("reach", MELEE_RANGE) + GEAR_REACH * list(p.get("gear") or []).count("sword")
            + (BEAR_REACH if bear else 0))


def cast_ranges(p):
    """[(дальность, [артефакты])] мага — по возрастанию; одинаковые дальности вместе."""
    kinds = [k for k in (p.get("items") or []) if k in CAST_RANGE]
    if p.get("hero") == "fire" and "firering" not in kinds:
        kinds.append("firering")
    by_r = {}
    for k in kinds:
        names = by_r.setdefault(CAST_RANGE[k], [])
        if k not in names:
            names.append(k)
    return sorted(by_r.items())


def mob_attack_range(m):
    """Докуда бьёт/стреляет моб, от его центра (удар — до центра мага обычного размера)."""
    return MOB_RANGE if m.get("ranged") else m["r"] + BASE_RADIUS + MOB_REACH_EXTRA


def mob_sight(m):
    b = mob_behavior(m.get("behavior", "default"))
    return b["sight_ranged"] if m.get("ranged") else b["sight"]


def mob_fight(m):
    """Радиус боя моба — до центра мага обычного размера."""
    return mob_fight_range(m.get("ranged"), m["r"], BASE_RADIUS, mob_behavior(m.get("behavior", "default")))


def _dashed(surf, color, c, r, dash=10, width=1):
    n = max(12, int(2 * math.pi * r / dash))
    for i in range(0, n, 2):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        pygame.draw.arc(surf, color, (c[0] - r, c[1] - r, 2 * r, 2 * r), a0, a1, width)


def _dotted(surf, color, c, r, step=9):
    n = max(12, int(2 * math.pi * r / step))
    for i in range(n):
        a = 2 * math.pi * i / n
        pygame.draw.circle(surf, color, (int(c[0] + r * math.cos(a)), int(c[1] + r * math.sin(a))), 1)


def _label(surf, font, text, color, x, y):
    if font is None:
        return
    img = font.render(text, True, color)
    surf.blit(img, img.get_rect(midbottom=(int(x), int(y))))


def draw(surf, snap, conf, font=None, viewer=None):
    """Слои радиусов по настройкам conf. viewer — свой цвет (касты — только свои) или None — видно всех."""
    layers = enabled(conf)
    if not layers:
        return
    players = [p for p in snap.get("players", []) if p.get("dead") is None and not p.get("out") and not p.get("hidden")]
    mobs = [m for m in snap.get("mobs", []) if not m.get("zombie")]
    if "show_aggro_range" in layers:
        for m in mobs:
            c = (m["x"], m["y"])
            angry = m.get("aggro") is not None
            _dotted(surf, AGGRO_ANGRY if angry else AGGRO_CALM, c, mob_sight(m))
            if angry:
                _dashed(surf, AGGRO_ANGRY, c, mob_fight(m), dash=6)
                w = 28
                left = int(m["x"] - w / 2)
                top = int(m["y"] - m["r"] - 14)
                frac = max(0.0, min(1.0, m["aggro"] / MOB_AGGRO_TIME))     # больше терпения (урон издалека) — полная
                pygame.draw.rect(surf, (20, 20, 26), (left - 1, top - 1, w + 2, 5))
                pygame.draw.rect(surf, AGGRO_ANGRY, (left, top, int(w * frac), 3))
    if "show_attack_range" in layers:
        for m in mobs:
            pygame.draw.circle(surf, ATTACK_COLOR, (int(m["x"]), int(m["y"])), int(mob_attack_range(m)), 1)
            if m.get("ranged"):           # ближе — стрелок отходит
                _dashed(surf, ATTACK_COLOR, (m["x"], m["y"]), MOB_KITE_R, dash=4)
        for st in snap.get("sentries", []):
            pygame.draw.circle(surf, ATTACK_COLOR, (int(st["x"]), int(st["y"])), int(SENTRY_RANGE), 1)
        for p in players:
            pygame.draw.circle(surf, ATTACK_COLOR, (int(p["x"]), int(p["y"])), int(melee_reach(p)), 1)
    if "show_cast_range" in layers:
        for p in players:
            if viewer and p["id"] != viewer:
                continue
            for r, kinds in cast_ranges(p):
                _dashed(surf, CAST_COLOR, (p["x"], p["y"]), r)
                _label(surf, font, ", ".join(kinds), CAST_COLOR, p["x"], p["y"] - r - 2)
