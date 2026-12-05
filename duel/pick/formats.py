"""Форматы выбора — данные. Новый формат — новая строка в таблицах, без новых `if` в экране и на сервере.

Оси: где играют (WHERE: этапы подтверждения), пул героев (POOLS), правило исключения. Состав (1×1 / 2×2) и боты —
это стороны и их хозяева (`PickSession.set_roles`), их даёт тот, кто знает места: локальные списки «кто играет»
(duel/client_seats.py) или комната сервера (duel/server/room.py).
"""
from ..config import HEROES
from ..heroes import PLAYABLE_HEROES
from .model import PickSession, Stage

# этапы подтверждения людей: за одним компьютером — одна кнопка, по сети — «Забил» и «Готов»
WHERE = {
    "local": (Stage("ready"),),
    "net": (Stage("lock"), Stage("ready")),
}

POOLS = {"main": PLAYABLE_HEROES, "all": HEROES}     # основные 6 / все 24 (настройка pick_pool)

DEFAULT_EXCLUSION = "faction"                        # соперник взял героя — его фракция закрыта


def pool_of(name):
    return POOLS.get(name) or POOLS["main"]


def make_session(where, pool="main", preview=None, exclusion=DEFAULT_EXCLUSION):
    """Сессия выбора: where — "local" / "net", pool — "main" / "all"."""
    return PickSession(pool_of(pool), WHERE[where], exclusion, preview=preview)
