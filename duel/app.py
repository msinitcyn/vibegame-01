"""Окно, часы, звук, настройки и шрифты приложения — без партии и экранов.

`Game` владеет одним `App` и отдаёт его поля старыми именами (`game.screen`, `game.settings`, …)
через свойства-адаптеры. `App` же крутит главный и браузерный цикл, а `Game` остаётся кадром и
закрытием сети/своего сервера.

Партия — в `duel/session.py`; сеть и экраны — следующие шаги (`docs/arch-tasks/A5b.md`).
"""
import os
import sys

import pygame

from . import settings
from .audio import Audio
from .client_common import load_font, set_window_icon
from .config import HEIGHT, WIDTH
from .i18n import set_lang, t
from .logs import log
from .platform import WEB
from .update import Updater, restart


class App:
    """Окно и всё, что живёт дольше одной партии: звук, настройки, шрифты, часы."""

    def __init__(self, windowed=False):
        pygame.init()
        self.settings = settings.load()
        set_lang(self.settings["lang"])
        self.audio = Audio()
        self.audio.set_volumes(self.settings.get("music_volume", 5), self.settings.get("sfx_volume", 5))
        pygame.display.set_caption(t("title"))
        set_window_icon()             # до создания окна — так значок подхватывают все системы
        # SCALED: поле остаётся WIDTH×HEIGHT, а на экран растягивается с сохранением пропорций
        self.fullscreen = not windowed
        flags = pygame.SCALED if windowed else pygame.SCALED | pygame.FULLSCREEN
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
        try:
            pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_CROSSHAIR)     # курсор-перекрестие для прицела
        except pygame.error:
            pass
        self.clock = pygame.time.Clock()
        self.font = load_font(18, bold=True)
        self.measure_font = self.font          # шрифт для геометрии; подменяемый self.font его не меняет
        self.small = load_font(14)
        self.tiny = load_font(11, bold=True)
        self.tiny_text = load_font(12)
        self.big = load_font(56, bold=True)
        self.updater = Updater()               # новая версия: проверка — в run(), по настройке

    # ------------------------------------------------------------------ цикл

    def run(self, frame):
        """Главный цикл: крутить кадры, пока frame() возвращает True."""
        while frame():
            pass

    async def run_web(self, frame):
        """Браузер (pygbag): тот же кадр, но после каждого — отдать управление странице."""
        import asyncio
        while frame():
            await asyncio.sleep(0)

    def update_frame(self, draw):
        """Экран обновления: скачали и проверили — ставим. True — игре пора выйти."""
        u = self.updater
        if u.state != "ready":
            return False
        u.state = "installing"
        draw()
        target = u.install()
        if target is False:
            return False                  # ошибка — видна на экране, Esc — в меню
        pygame.quit()
        if target is not None:            # Linux: файл заменён — запускаемся заново
            restart(target)
        return True                       # Windows: установщик запущен — выходим

    # ------------------------------------------------------------------ окно

    def toggle_fullscreen(self):
        """F11: окно <-> полный экран. Окно пересоздаётся на том мониторе, где оно сейчас: просто
        toggle_fullscreen в Linux оставлял поле размером с прежний монитор в углу большого."""
        if WEB:
            pygame.display.toggle_fullscreen()
            return
        try:
            display = self.sdl_window().display_index
        except Exception:
            display = 0
        want = not self.fullscreen
        flags = pygame.SCALED | (pygame.FULLSCREEN if want else 0)
        # 1) из исходников пересоздаём окно: set_mode создаёт SCALED-рендерер с правильным масштабом.
        # 2) в собранной игре на pygame 2.6.1 set_mode падал «failed to create renderer» — там сначала
        # переключаем само окно SDL. 3–4) запасные: set_mode без display= и программная отрисовка.
        # pygame.display.toggle_fullscreen не берём: поле в углу большого экрана, а в ролике — падение SDL.
        recreate = lambda: pygame.display.set_mode((WIDTH, HEIGHT), flags, display=display)   # noqa: E731
        switch = lambda: self.window_fullscreen(want)                                         # noqa: E731
        # Из исходников set_mode пересоздаёт окно и сразу задаёт масштаб (так работало и в 2.5). В собранной
        # игре на pygame 2.6 он падал «failed to create renderer» — там переключаем само окно SDL.
        # Сборка сейчас на pygame 2.5, где пересоздание и так первое.
        if getattr(sys, "frozen", False) and pygame.version.vernum >= (2, 6):
            attempts = [switch, recreate,
                        lambda: pygame.display.set_mode((WIDTH, HEIGHT), flags),
                        self.software_mode(flags)]
        elif getattr(sys, "frozen", False):
            attempts = [recreate, switch,
                        lambda: pygame.display.set_mode((WIDTH, HEIGHT), flags),
                        self.software_mode(flags)]
        else:
            attempts = [recreate,
                        lambda: pygame.display.set_mode((WIDTH, HEIGHT), flags),
                        self.software_mode(flags)]
        old_screen = self.screen
        for attempt in attempts:
            try:
                surf = attempt()
            except Exception as e:                                 # pygame.error, нет _sdl2 и т. п.
                log.warning("полный экран: %s", e)
                continue
            # SCALED всегда отдаёт логическую поверхность WIDTH×HEIGHT; другая — признак неудачной попытки
            if surf is not None and surf.get_size() == (WIDTH, HEIGHT):
                self.screen, self.fullscreen = surf, want
                if attempt is not switch:
                    self.__dict__.pop("_sdl_window", None)   # окно пересоздано — старые объекты окна не годятся
                    self.__dict__.pop("_sdl_renderer", None)
                try:
                    pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_CROSSHAIR)   # set_mode мог сбросить курсор
                except pygame.error:
                    pass
                log.info("полный экран: %s, окно %s, кадр %s",
                         "пересоздание" if attempt is not switch else "окно SDL",
                         pygame.display.get_window_size(), surf.get_size())
                return
        log.warning("полный экран не переключился — остаёмся как есть")
        surf = pygame.display.get_surface()
        if surf is None or surf.get_size() != (WIDTH, HEIGHT):     # окно пропало/сломалось — вернуть прежнюю
            try:
                surf = pygame.display.set_mode((WIDTH, HEIGHT),
                                               pygame.SCALED | (pygame.FULLSCREEN if self.fullscreen else 0))
            except pygame.error:
                surf = old_screen
        self.screen = surf

    def sdl_window(self):
        """Окно SDL игры — один объект на всё время (pygame 2.6.1: каждый новый Window.from_display_module(),
        выброшенный после F11, портил окно — следующее переключение роняло игру)."""
        from pygame._sdl2.video import Window
        if pygame.version.vernum < (2, 6):    # pygame 2.5: как раньше — временный объект (держать его опасно:
            return Window.from_display_module()   # окно пересоздаётся при F11, а он остался бы на старом)
        window = self.__dict__.get("_sdl_window")
        if window is None:
            window = self._sdl_window = Window.from_display_module()
        return window

    def window_fullscreen(self, on):
        """Полный экран (на весь рабочий стол) или окно — у того же окна SDL, без пересоздания.
        Запасной путь для собранной игры на pygame 2.6; масштаб SCALED отсюда не чинится — им
        занимается set_mode (см. toggle_fullscreen)."""
        window = self.sdl_window()
        if on:
            window.set_fullscreen(desktop=True)
        else:
            window.set_windowed()
        # Масштаб SCALED живёт в рендерере самого pygame.display; Renderer.from_window() создаёт
        # отдельный рендерер, поэтому logical_size/viewport на нём ни на что не влияют. Из исходников
        # смену режима делает set_mode (пересоздаёт окно), здесь — только запасной путь для сборки.
        return pygame.display.get_surface()

    @staticmethod
    def software_mode(flags):
        """Попытка с программной отрисовкой (SDL_RENDER_DRIVER=software) — когда ускоренная не создаётся."""
        def attempt():
            os.environ["SDL_RENDER_DRIVER"] = "software"
            return pygame.display.set_mode((WIDTH, HEIGHT), flags)
        return attempt


def app_property(name):
    """Свойство `Game.<name>` → `Game.app.<name>` (совместимость; см. A5b)."""
    def get(self):
        return getattr(self.app, name)

    def set_value(self, value):
        setattr(self.app, name, value)

    return property(get, set_value, doc=f"Адаптер App.{name} (duel/app.py).")
