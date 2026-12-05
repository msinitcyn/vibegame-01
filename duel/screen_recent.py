"""Экран «Последние игры»: последние сетевые партии сервера, список и просмотр повтора.

Экран получает `ScreenContext`; список и загрузка кусками — в объекте `Recent` (делегаты контекста).
Строку рисует общий `screen_replays.draw_row`.
"""
import pygame

from .config import BG, BLUE, GREY, HEIGHT, WHITE, WIDTH
from .i18n import t
from .screen_replays import draw_row

VISIBLE = 9


def rows(ctx):
    """Строки списка с учётом вкладки «все» / «мои»."""
    return rows_for(ctx.recent_list, ctx.recent_mine, {ctx.account_user, ctx.player_name()})


def rows_for(items, mine, names):
    """Общее правило вкладок: mine — «мои», names — мои имена (аккаунт и своё)."""
    items = items or []
    if mine:
        me = {x for x in names if x}
        items = [r for r in items if me & set((r.get("players") or {}).values())]
    return items


def players(r):
    """Имена сторон: бот — «бот» (по-местному)."""
    out = {}
    for pid, name in (r.get("players") or {}).items():
        out[pid] = t("name.bot") if name == "bot" else str(name)
    return out


def draw(ctx):
    s = ctx.app.screen
    s.fill(BG)
    img = ctx.app.big.render(t("recent.title"), True, WHITE)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 46)))
    for k, (key, mine) in enumerate((("recent.all", False), ("recent.mine", True))):   # вкладки
        rect = pygame.Rect(0, 0, 150, 30)
        rect.center = (WIDTH // 2 + (k * 2 - 1) * 82, 96)
        sel = ctx.recent_mine == mine
        pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=8)
        pygame.draw.rect(s, BLUE if sel else GREY, rect, 2 if sel else 1, border_radius=8)
        label = ctx.app.small.render(t(key), True, WHITE if sel else GREY)
        s.blit(label, label.get_rect(center=rect.center))
        ctx.hit(rect, lambda mine=mine: (setattr(ctx, "recent_mine", mine), setattr(ctx, "recent_index", 0)))
    items = rows(ctx)
    if ctx.recent_list is None:
        note = t("recent.loading")
    elif not items:
        note = t("recent.empty_mine" if ctx.recent_mine else "recent.empty")
    else:
        note = None
    if note:
        img = ctx.app.font.render(note, True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 240)))
    ctx.recent_index = max(0, min(ctx.recent_index, len(items) - 1)) if items else 0
    top = max(0, min(ctx.recent_index - VISIBLE // 2, len(items) - VISIBLE))
    from .logs import version
    mine = version()
    for k, r in enumerate(items[top:top + VISIBLE]):
        i = top + k
        sel = i == ctx.recent_index
        rect = pygame.Rect(0, 0, 880, 40)
        rect.center = (WIDTH // 2, 145 + k * 46)
        pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=8)
        pygame.draw.rect(s, BLUE if sel else GREY, rect, 2, border_radius=8)
        row = {"mode": r.get("mode") or "", "heroes": r.get("heroes") or {}, "winner": r.get("winner"),
               "time": r.get("time") or 0, "players": players(r), "tuning": [],
               "stamp": str(r.get("when") or "")}
        draw_row(ctx, row, rect, sel)
        ver = r.get("version")
        if ver and ver != mine:                        # старая версия — повтор может пойти иначе
            img = ctx.app.tiny_text.render(t("recent.old", v=ver), True, (230, 180, 110))
            s.blit(img, img.get_rect(midright=(rect.right - 10, rect.bottom - 8)))
        if ctx.recent_loading == r.get("id"):
            img = ctx.app.tiny_text.render(t("recent.loading_one"), True, (230, 200, 120))
            s.blit(img, img.get_rect(midright=(rect.right - 10, rect.top + 9)))
        ctx.hit(rect, lambda i=i: click(ctx, i))
    if len(items) > VISIBLE:
        img = ctx.app.tiny_text.render(f"{ctx.recent_index + 1} / {len(items)}", True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 145 + VISIBLE * 46 - 14)))
    img = ctx.app.small.render(t("recent.hint"), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 40)))
    if ctx.lobby_notice:
        img = ctx.app.font.render(ctx.lobby_notice, True, (230, 200, 120))
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 80)))
    ctx.back_button()
    pygame.display.flip()


def key(ctx, sc):
    K = pygame
    n = len(rows(ctx))
    if sc in (K.KSCAN_ESCAPE, K.KSCAN_BACKSPACE):
        ctx.state = "lobby"
    elif sc in (K.KSCAN_LEFT, K.KSCAN_RIGHT, K.KSCAN_A, K.KSCAN_D, K.KSCAN_TAB):
        ctx.recent_mine = not ctx.recent_mine
        ctx.recent_index = 0
    elif n and sc in (K.KSCAN_UP, K.KSCAN_W):
        ctx.recent_index = (ctx.recent_index - 1) % n
    elif n and sc in (K.KSCAN_DOWN, K.KSCAN_S):
        ctx.recent_index = (ctx.recent_index + 1) % n
    elif n and sc in (K.KSCAN_PAGEUP, K.KSCAN_PAGEDOWN):
        ctx.recent_index = max(0, min(n - 1, ctx.recent_index + (10 if sc == K.KSCAN_PAGEDOWN else -10)))
    elif n and sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE):
        ctx.recent_watch(ctx.recent_index)


def wheel(ctx, dy):
    n = len(rows(ctx))
    if n:
        ctx.recent_index = max(0, min(n - 1, ctx.recent_index - 3 * dy))


def click(ctx, i):
    """Щелчок: невыбранная — выбрать, выбранная — смотреть."""
    if i != ctx.recent_index:
        ctx.recent_index = i
    else:
        ctx.recent_watch(i)
