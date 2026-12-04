"""Состояние экранов «Настройки» и «Клавиши»: страница, строка, вкладка и ожидание клавиши.

Экраны пока остаются методами `Game`; объект убирает их поля из общего пространства имён и
становится опорой для перевода самих экранов на `ScreenContext` (следующий шаг B3c).
"""


class SettingsView:
    """Страница настроек: главная/дополнительно, выбранная строка и куда вернуться."""

    def __init__(self, main_rows, advanced_rows):
        self.main_rows = list(main_rows)
        self.advanced_rows = list(advanced_rows)
        self.page = "main"           # main / advanced
        self.back = "menu"           # куда вернуться из настроек: menu / play
        self.index = 0

    @property
    def rows(self):
        """Строки текущей страницы."""
        return self.advanced_rows if self.page == "advanced" else self.main_rows


class KeysView:
    """Экран назначения клавиш: вкладка, строка/колонка и ожидание нажатия."""

    def __init__(self):
        self.tab = "hotseat"         # hotseat / net
        self.col = 0
        self.row = 0
        self.wait = None             # (игрок, действие, номер клавиши) — ждём нажатия
        self.msg = None              # подсказка/ошибка внизу


def view_property(owner, name):
    """Свойство `Game.<name>` → `<owner>.<name>` (совместимость на время B3c)."""
    def get(self):
        return getattr(getattr(self, owner), name)

    def set_value(self, value):
        setattr(getattr(self, owner), name, value)

    return property(get, set_value, doc=f"Адаптер {owner}.{name} (duel/settings_view.py).")
