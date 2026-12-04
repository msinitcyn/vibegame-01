"""Экран «Отправлять отчёты о падениях?» — первый экран на `ScreenContext`.

Логика вынесена из `Game`: функции получают `ctx` и не читают `Game` напрямую (кроме делегатов
`ctx.hit`/`ctx.button`/`ctx.wrap`, которые пока живут в `Game`).
"""
import pygame

from . import settings
from .config import BG, GREY, WHITE, WIDTH
from .i18n import t as tr


def draw(ctx):
    """В прошлый раз игра упала: можно ли отправлять отчёты о падениях серверу."""
    s = ctx.app.screen
    s.fill(BG)
    img = ctx.app.big.render(tr("crash.title"), True, WHITE)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 170)))
    for i, line in enumerate(ctx.wrap(tr("crash.text"), 720, ctx.app.font)):
        img = ctx.app.font.render(line, True, (200, 205, 220))
        s.blit(img, img.get_rect(center=(WIDTH // 2, 250 + i * 30)))
    ctx.button((WIDTH // 2 - 170, 440), tr("crash.yes"), lambda: answer(ctx, True), w=300)
    ctx.button((WIDTH // 2 + 170, 440), tr("crash.no"), lambda: answer(ctx, False), w=300)
    img = ctx.app.small.render(tr("crash.hint"), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 510)))
    pygame.display.flip()


def answer(ctx, yes):
    """Ответ запомнить и вернуться в меню."""
    ctx.app.settings["crash_reports"] = "yes" if yes else "no"
    settings.save(ctx.app.settings)
    ctx.screen_stack.replace("menu")


def key(ctx, sc):
    """Y/Enter — да, N/Esc — нет."""
    K = pygame
    if sc in (K.KSCAN_Y, K.KSCAN_RETURN, K.KSCAN_KP_ENTER):
        answer(ctx, True)
    elif sc in (K.KSCAN_N, K.KSCAN_ESCAPE, K.KSCAN_BACKSPACE):
        answer(ctx, False)
