"""Контекст экрана: партия, окно, сеть, кадр и стек — вместо всего `Game`.

Экран получает `ScreenContext` и не должен знать остальные поля `Game`. Пока в контексте есть
`game` — для старых хелперов (`hit`, `button`, `wrap`), которые ещё не вынесены в UI-модуль; новые
экраны должны использовать `ctx.app`/`ctx.session`/… и эти делегаты, а не `ctx.game` напрямую.
"""
class ScreenContext:
    """Всё, что нужно экрану: состояние и узкие делегаты UI."""

    def __init__(self, session, app, net_session, play_view, screen_stack, game):
        self.session = session
        self.app = app
        self.net_session = net_session
        self.play_view = play_view
        self.screen_stack = screen_stack
        self.game = game            # временно: hit/button/wrap ещё живут в Game

    # ------------------------------------------------------------------ UI-делегаты

    def hit(self, rect, click, hover=None):
        """Отметить кликабельное место на кадре."""
        self.game.hit(rect, click, hover)

    def hovered(self, rect):
        """Курсор над прямоугольником (для подсветки)."""
        return self.game.hovered(rect)

    def button(self, center, label, click, w=None, sel=False, color=None):
        """Кнопка — пока реализация в Game, но экран зовёт её через контекст."""
        return self.game.button(center, label, click, w=w, sel=sel, color=color)

    def wrap(self, text, width, font=None):
        """Разбить текст на строки по ширине."""
        return self.game.wrap(text, width, font)

    def apply_keys(self):
        """Перечитать раскладки после смены языка/настроек (пока в Game)."""
        self.game.apply_keys()

    def start_intro(self):
        """Показать вступление после выбора языка (пока в Game)."""
        self.game.first_start_intro()

    # ------------------------------------------------------------------ действия экранов (пока в Game)

    def back_button(self):
        """Кнопка «←» — назад, как Esc."""
        self.game.back_button()

    def on_key(self, sc):
        """Передать клавишу обычному обработчику Game (переходы экранов)."""
        self.game.on_key(sc)

    @property
    def ui_mouse(self):
        """Курсор в меню (для клика по половине строки)."""
        return self.game.ui_mouse

    @property
    def addons(self):
        """Аддоны (только настольная игра; None — нет)."""
        return self.game.addons

    def update_status_text(self, short=False):
        return self.game.update_status_text(short)

    def replay_folder(self):
        return self.game.replay_folder()

    def bot_level(self):
        return self.game.bot_level()

    def open_keys(self):
        self.game.open_keys()

    def open_replays(self, i=0):
        self.game.open_replays(i)

    def open_addons(self):
        self.game.open_addons()

    def open_advanced(self):
        self.game.open_advanced()

    def close_settings(self):
        self.game.close_settings()

    def check_updates_now(self):
        self.game.check_updates_now()

    def start_update_check(self):
        self.game.start_update_check()

    def net_keys_mode(self):
        return self.game.net_keys_mode()

    def set_language(self, code):
        self.game.set_language(code)

    def set_name(self, name):
        self.game.set_name(name)

    def set_replay_dir(self, path):
        self.game.set_replay_dir(path)

    def clipboard_text(self):
        from .client_menus import clipboard_text
        return clipboard_text()


def screen_context(game):
    """Собрать контекст из готовых объектов `Game`."""
    return ScreenContext(game.session, game.app, game.net_session, game.play_view,
                         game.screen_stack, game)
