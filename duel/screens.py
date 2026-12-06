"""Отрисовка экранов: диспетчер к `duel/ui/` (A11 close).

`screen_methods(game, name)` ищет имя в `PlayUI`/`MenuScreens`/`NetScreens`, создавая объект от
`ScreenContext`. `Game.__getattr__` зовёт его, поэтому таблица экранов и тесты видят прежние имена.
"""

from .ui.menus import MenuScreens
from .ui.net import NetScreens
from .ui.play import PlayUI

_MODULES = (PlayUI, MenuScreens, NetScreens)


def screen_methods(game, name):
    """Метод экрана по имени или AttributeError; каждый модуль получает `ScreenContext`."""
    for cls in _MODULES:
        if hasattr(cls, name):
            return getattr(cls(game.context), name)
    raise AttributeError(name)
