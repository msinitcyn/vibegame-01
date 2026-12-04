"""Старый импорт комнаты: имена живут в `duel/server/room.py` и `duel/server/runner.py`."""
import sys
import types

from .server import room as _room_impl
from .server import runner as _runner_impl
from .server.room import (HOLD, MAX_SPECTATORS, MODES, NAME_MAX, NET_REPORTS_KEEP, PIDS, SILENCE,
                          STAT_KEYS, TEAM_PIDS, Room, Seat, clean_name, clean_stats, team_of)
from .server.runner import RECENT_TICKS, SEND_EVERY, STATS_LOG_EVERY

__all__ = ["HOLD", "MAX_SPECTATORS", "MODES", "NAME_MAX", "NET_REPORTS_KEEP", "PIDS", "SILENCE",
           "STAT_KEYS", "TEAM_PIDS", "Room", "Seat", "clean_name", "clean_stats", "team_of",
           "RECENT_TICKS", "SEND_EVERY", "STATS_LOG_EVERY"]


class _CompatModule(types.ModuleType):
    """Подмена константы в старом `duel.room` действует и в новых модулях (тесты патчат STATS_LOG_EVERY)."""

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        for mod in (_room_impl, _runner_impl):
            if name in mod.__dict__:
                setattr(mod, name, value)


sys.modules[__name__].__class__ = _CompatModule
