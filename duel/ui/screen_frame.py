"""Кадр экрана вне партии: таблица `screen_table` → метод экрана (A11 close).

`ScreenRouter` получает `ScreenContext`, поэтому `Game` больше не наследует `ScreenFrames`.
"""
import time


class ScreenRouter:
    """Кадр по таблице экранов и подготовка кадра (`prep_*`)."""

    def __init__(self, ctx):
        object.__setattr__(self, "ctx", ctx)

    def __getattr__(self, name):
        return getattr(self.ctx, name)

    def __setattr__(self, name, value):
        setattr(self.ctx, name, value)

    def screen_frame(self, dt):
        """Кадр экрана вне партии. False — это не экран таблицы (партия или обновление)."""
        self.away.background_net(dt)          # подключён к серверу, а на экране меню — сеть живёт дальше
        state = self.state
        screen = self.screen_stack.current()
        if screen is None or screen.draw is None:
            return False
        if screen.prep:
            getattr(self, screen.prep)(dt)
            if self.state != state:           # за подготовку экран сменился (нашёлся соперник…) — в след. кадре
                return True
        draw = getattr(self, screen.draw)
        draw(dt) if screen.draw_dt else draw()
        if self.chat.console and self.chat.typing:
            self.chat.draw_console(time.monotonic())    # консоль (~) открыта и вне партии
        return True

    def prep_lobby(self, dt):
        self.lobby_frame()                    # лобби, вход, аккаунт, «Последние игры», админ — слушают лобби

    def prep_settings(self, dt):
        if self.settings_view.back == "play" and self.net_session.warmup:
            self.background_play(dt)          # настройки с паузы разминки: лобби слушаем дальше

    def prep_join(self, dt):
        self.poll_connecting()                # браузер: подключение идёт без ожидания
        if self.net_session.finder:
            self.net_session.finder.poll()
        self.join_autopick()
