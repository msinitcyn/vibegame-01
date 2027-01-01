"""Все настройки игры, разложенные по причинам изменения.

Старые имена сохранены: `import duel.config as config` и `from duel.config import X` работают как раньше,
`vars(config)` видит тот же набор имён для лаборатории (duel/tuning.py). Реэкспорт собран из `__all__`
подмодулей, а не звёздными импортами: pyflakes не умеет проверять `import *`, а набор имён должен быть
виден и лаборатории, и статическим проверкам.
"""
from . import adventure as _adventure
from . import balance as _balance
from . import bots as _bots
from . import field as _field
from . import net as _net
from . import paths as _paths
from . import visual as _visual

_EXPORTS = (_field, _balance, _bots, _visual, _net, _paths, _adventure)
__all__ = [name for module in _EXPORTS for name in getattr(module, "__all__", ())]
for _module in _EXPORTS:
    for _name in getattr(_module, "__all__", ()):
        globals()[_name] = getattr(_module, _name)

# производные таблицы эффектов (duel/effects.py) — старые имена оставлены для потребителей
from ..effects import bad_effects as _bad_effects, durations as _durations, weapon_effects as _weapon_effects  # noqa: E402
DURATION = _durations()
BAD_EFFECTS = _bad_effects()
WEAPON_ITEMS = _weapon_effects()
__all__ += ["DURATION", "BAD_EFFECTS", "WEAPON_ITEMS"]
