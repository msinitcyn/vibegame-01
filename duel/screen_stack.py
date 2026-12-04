"""Стек экранов клиента: какой экран сейчас, куда вернуться и чем он рисуется.

`Game.state` — имя текущего экрана (совместимость), а сам стек хранит историю и запись `Screen` из
`duel/screen_table.py`. Экраны по-прежнему методы `Game`; стек — один владелец «где мы», чтобы новый
экран не заводил ещё одну строку состояния.

Переходы пока заменяют текущий экран (`replace`), как раньше; `push`/`pop` — для следующих шагов,
когда у экранов появится настоящая история (B3b).
"""
from .screen_table import SCREENS


class ScreenStack:
    """Текущий экран и история переходов; таблица экранов — `SCREENS`."""

    def __init__(self, start="menu", table=None):
        self.table = SCREENS if table is None else table
        self.history = [start]

    @property
    def name(self):
        """Имя текущего экрана — то, что раньше лежало в `Game.state`."""
        return self.history[-1]

    def current(self):
        """Запись `Screen` текущего экрана (None — партия/не таблица)."""
        return self.table.get(self.name)

    def replace(self, name):
        """Сменить текущий экран, не трогая историю (прежнее поведение `state = …`)."""
        self.history[-1] = name
        return name

    def push(self, name):
        """Открыть экран поверх текущего: `pop()` вернёт прежний."""
        self.history.append(name)
        return name

    def pop(self, fallback="menu"):
        """Закрыть верхний экран; на корне — заменить его на `fallback`."""
        if len(self.history) > 1:
            self.history.pop()
        else:
            self.history[-1] = fallback
        return self.name

    def reset(self, name="menu"):
        """Сбросить историю до одного экрана (новый запуск, выход в меню)."""
        self.history = [name]
        return name

    def __len__(self):
        return len(self.history)
