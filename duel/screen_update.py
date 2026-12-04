"""Экран обновления: скачивание, проверка, установка, ошибка — по `ScreenContext`."""
import pygame

from .config import BAD_TEXT, BG, BLUE, GREY, WHITE, WIDTH
from .i18n import t as tr


def draw(ctx, u):
    """Скачивание с долей, проверка, установка или ошибка."""
    s = ctx.app.screen
    s.fill(BG)
    img = ctx.app.big.render(tr("update.title", v=u.latest or ""), True, WHITE)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 160)))
    state = u.state
    text = tr("update." + state) if state != "error" else tr("update.err." + (u.error or "download"))
    img = ctx.app.font.render(text, True, BAD_TEXT if state == "error" else WHITE)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 300)))
    if state == "downloading":
        bar = pygame.Rect(0, 0, 500, 22)
        bar.center = (WIDTH // 2, 350)
        pygame.draw.rect(s, (26, 29, 40), bar, border_radius=6)
        fill = bar.copy()
        fill.w = max(6, int(bar.w * u.progress))
        pygame.draw.rect(s, BLUE, fill, border_radius=6)
        pygame.draw.rect(s, GREY, bar, 2, border_radius=6)
        pct = ctx.app.small.render(f"{int(u.progress * 100)} %", True, WHITE)
        s.blit(pct, pct.get_rect(center=bar.center))
    hint = {"error": "update.hint_error", "downloading": "update.hint_back"}.get(state)
    if hint:
        img = ctx.app.small.render(tr(hint), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 430)))
    if state == "error":
        ctx.button((WIDTH // 2 - 110, 490), tr("update.retry"),
                   lambda: key(ctx, u, pygame.KSCAN_RETURN), w=200)
        ctx.button((WIDTH // 2 + 110, 490), tr("update.menu"),
                   lambda: key(ctx, u, pygame.KSCAN_ESCAPE), w=200)
    elif state == "downloading":
        ctx.button((WIDTH // 2, 490), tr("update.cancel"),
                   lambda: key(ctx, u, pygame.KSCAN_ESCAPE), w=200)
    img = ctx.app.small.render(tr("update.from", a=u.version, b=u.latest or ""), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 220)))
    pygame.display.flip()


def key(ctx, u, sc):
    """Esc — в меню (кроме проверки/установки), Enter — повторить после ошибки."""
    if sc in (pygame.KSCAN_ESCAPE, pygame.KSCAN_BACKSPACE) and u.state not in (
            "verifying", "installing", "ready"):
        ctx.screen_stack.replace("menu")
        if u.state == "error":
            u.state = "available"
    elif sc in (pygame.KSCAN_RETURN, pygame.KSCAN_KP_ENTER, pygame.KSCAN_SPACE) and u.state == "error":
        u.start()                              # ещё раз
