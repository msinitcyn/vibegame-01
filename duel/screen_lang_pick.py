"""Экран первого запуска: выбор языка. Состояние — `LangPick`, отрисовка — по `ScreenContext`."""
import pygame

from . import settings
from .config import BG, HEIGHT, WHITE, WIDTH
from .i18n import LANGS, guess_lang, set_lang, t


class LangPick:
    """Выбранный язык, куда вернуться и нужен ли ролик после выбора."""

    LANG_ORDER = ("en", "ru", "fi")       # порядок на экране выбора языка

    def __init__(self):
        self.index = 0
        self.back = "menu"
        self.then_intro = False

    def order(self):
        """Языки в порядке экрана: сначала LANG_ORDER, потом остальные."""
        return ([c for c in self.LANG_ORDER if c in LANGS]
                + [c for c in LANGS if c not in self.LANG_ORDER])

    def open(self, back, then_intro=False):
        """Открыть выбор: подсветить язык системы, запомнить, куда вернуться."""
        codes = self.order()
        self.index = codes.index(guess_lang()) if guess_lang() in codes else codes.index("en")
        self.back, self.then_intro = back, then_intro


def draw(ctx, state):
    """Три кнопки с названиями языков; ↑/↓, Enter, мышь."""
    s = ctx.app.screen
    s.fill(BG)
    codes = state.order()
    for i, code in enumerate(codes):
        name = LANGS[code]
        rect = pygame.Rect(0, 0, 360, 56)
        rect.center = (WIDTH // 2, HEIGHT // 2 + (i - (len(codes) - 1) / 2) * 74)
        ctx.hit(rect, lambda code=code: choose(ctx, state, code),
                lambda i=i: setattr(state, "index", i))
        sel = i == state.index
        pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=12)
        pygame.draw.rect(s, (255, 230, 140) if sel else (60, 64, 80), rect, 3 if sel else 1,
                         border_radius=12)
        img = ctx.app.font.render(name, True, WHITE if sel else (200, 205, 220))
        s.blit(img, img.get_rect(center=rect.center))
    pygame.display.flip()


def key(ctx, state, sc):
    """↑/↓/Tab — выбор, Enter/Space — подтвердить."""
    K = pygame
    n = len(LANGS)
    if sc in (K.KSCAN_UP, K.KSCAN_W, K.KSCAN_LEFT, K.KSCAN_A):
        state.index = (state.index - 1) % n
    elif sc in (K.KSCAN_DOWN, K.KSCAN_S, K.KSCAN_RIGHT, K.KSCAN_D, K.KSCAN_TAB):
        state.index = (state.index + 1) % n
    elif sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE):
        choose(ctx, state, state.order()[state.index])


def choose(ctx, state, code):
    """Язык выбран: сохранить, применить и вернуться; дальше — ролик, если нужен."""
    ctx.app.settings["lang"], ctx.app.settings["lang_chosen"] = code, True
    settings.save(ctx.app.settings)
    set_lang(code)
    pygame.display.set_caption(t("title"))
    ctx.apply_keys()
    ctx.screen_stack.replace(state.back)
    if state.then_intro:
        ctx.start_intro()
