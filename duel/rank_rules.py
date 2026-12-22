"""Правила рангов кастов у самих магов (duel/entities/units.py): веер, щит, засада из невидимости, толчки."""
import math

from . import scaling
from .config import QUAKE_EVERY


def fan_offsets(u):
    """Смещения пуль веера от прицела: FAN_COUNT пуль (по рангу «Веера») на ±45°."""
    n = max(2, int(scaling.scaled("FAN_COUNT", u.effect_ranks.get("triple", 1))))
    return tuple(-math.pi / 4 + math.pi / 2 * i / (n - 1) for i in range(n))


def shield_freeze(u, b, absorbed):
    """Ранг V «Щита»: лопнул от пули — стрелявший замерзает на SHIELD_FREEZE."""
    freeze = scaling.scaled("SHIELD_FREEZE", u.effect_ranks.get("shield", 1))
    shooter = getattr(b, "owner", None)
    if absorbed and freeze > 0 and "shield" not in u.effects and hasattr(shooter, "apply") \
            and getattr(shooter, "dead_at", None) is None:
        shooter.apply("freeze", freeze)


def ambush(u, shots):
    """Ранг V «Невидимости»: первый выстрел из неё — сильнее (INVIS_AMBUSH)."""
    if "invisible" in u.effects and not getattr(u, "ambush_used", True):
        u.ambush_used = True
        k = scaling.scaled("INVIS_AMBUSH", u.effect_ranks.get("invisible", 1))
        for b in shots:
            b.damage *= k
    return shots


def quake_stunned(u, left):
    """«Толчки»: оглушён ли сейчас (толчков и их сила — по рангу наложившего)."""
    rank = u.effect_ranks.get("quake", 1)
    since = scaling.scaled("DURATION.quake", rank) - left
    stun, pulses = scaling.scaled("QUAKE_STUN", rank), scaling.scaled("QUAKE_PULSES", rank)
    return since >= 0 and since % QUAKE_EVERY < stun and since < pulses * QUAKE_EVERY
