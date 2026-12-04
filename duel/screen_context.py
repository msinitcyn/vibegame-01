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


def screen_context(game):
    """Собрать контекст из готовых объектов `Game`."""
    return ScreenContext(game.session, game.app, game.net_session, game.play_view,
                         game.screen_stack, game)
