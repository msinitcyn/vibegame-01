"""Экран «Клавиши»: вкладки, ячейки и назначение — по `ScreenContext` и `KeysView`."""
import pygame

from . import keys as K
from . import settings as cfg
from .config import AMMO_COLOR, BG, BLUE, GREY, HEIGHT, WHITE, WIDTH
from .i18n import t as tr

KEY_ROWS = len(K.ACTIONS)          # строки действий; потом пауза | чат, потом «Сбросить»


def open_screen(ctx, view):
    """Открыть экран: сбросить выбор и включить набор, который сейчас действует."""
    view.col = view.row = 0
    view.wait = view.msg = None
    view.tab = "net" if ctx.net_keys_mode() else "hotseat"
    ctx.screen_stack.replace("keys")


def row_kind(row):
    """Что за строка: "key", "common" (пауза | чат), "reset"."""
    if row < KEY_ROWS:
        return "key"
    return "common" if row == KEY_ROWS else "reset"


def cols(view):
    """Сколько колонок клавиш: за одним компьютером — 2 игрока × 2, по сети — 2."""
    return 2 if view.tab == "net" else 4


def cell(view, col):
    """Колонка -> (набор, ячейка: 0 — основная, 1 — дополнительная)."""
    if view.tab == "net":
        return "net", col
    return ("blue", "red")[col // 2], col % 2


def save(ctx, custom):
    ctx.app.settings["keys"] = custom
    cfg.save(ctx.app.settings)
    ctx.apply_keys()


def tab_switch(ctx, view, tab=None):
    view.tab = tab or ("net" if view.tab == "hotseat" else "hotseat")
    view.wait = view.msg = None
    view.col = min(view.col, cols(view) - 1)


def draw(ctx, view):
    """Вкладки, ячейки действий, пауза/чат и «Сбросить по умолчанию»."""
    s = ctx.app.screen
    s.fill(BG)
    img = ctx.app.big.render(tr("keys.title"), True, WHITE)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 44)))
    for i, name in enumerate(("hotseat", "net")):
        ctx.button((WIDTH // 2 - 160 + i * 320, 96), tr("keys.tab_" + name),
                   lambda name=name: tab_switch(ctx, view, name), w=300, sel=view.tab == name)
    current = K.current(ctx.app.settings.get("keys"))
    row_h, top, step, cell_w, gap = 26, 160, 30, 128, 6
    n_keys = KEY_ROWS
    blocks = ([("blue", "keys.left", 40), ("red", "keys.right", 520)] if view.tab == "hotseat"
              else [("net", "keys.net", 250)])
    block_w = 440 if view.tab == "hotseat" else 500

    def draw_cell(rect, text, sel, waiting):
        on = sel or ctx.hovered(rect)
        pygame.draw.rect(s, (40, 46, 66) if on else (26, 29, 40), rect, border_radius=7)
        pygame.draw.rect(s, AMMO_COLOR if waiting else (BLUE if on else (60, 64, 80)), rect, 2,
                         border_radius=7)
        font = ctx.app.font if ctx.app.font.size(text)[0] <= rect.w - 10 else ctx.app.small
        img = font.render(text, True, AMMO_COLOR if waiting else WHITE)
        s.blit(img, img.get_rect(center=rect.center))

    for b, (group, title, x) in enumerate(blocks):
        img = ctx.app.small.render(tr(title), True, (200, 205, 220))
        s.blit(img, (x, top - 24))
        for i, slot_title in enumerate(("keys.slot1", "keys.slot2")):
            img = ctx.app.tiny_text.render(tr(slot_title), True, GREY)
            cx = x + block_w - 2 * cell_w - gap + i * (cell_w + gap) + cell_w // 2
            s.blit(img, img.get_rect(midbottom=(cx, top - 4)))
        for row, action in enumerate(K.ACTIONS):
            y = top + row * step
            name = "keys." + action + ("_" if action in ("left", "right") else "")
            sel_row = row == view.row
            img = ctx.app.small.render(tr(name), True, WHITE if sel_row else (200, 205, 220))
            s.blit(img, img.get_rect(midleft=(x + 4, y + row_h // 2)))
            for slot in range(K.SLOTS):
                col = b * 2 + slot
                rect = pygame.Rect(x + block_w - 2 * cell_w - gap + slot * (cell_w + gap), y, cell_w, row_h)
                waiting = view.wait == (group, action, slot)
                text = tr("keys.press") if waiting else K.label(current[group][action][slot])
                draw_cell(rect, text, (col, row) == (view.col, view.row), waiting)
                ctx.hit(rect, lambda col=col, row=row: pick(ctx, view, col, row),
                        lambda col=col, row=row: (setattr(view, "col", col), setattr(view, "row", row)))
    y = top + n_keys * step + 12
    for col, action in enumerate(K.COMMON_ACTIONS):
        rect = pygame.Rect(40 + col * 480, y, 440, row_h)
        waiting = view.wait == ("common", action, 0)
        sel = (col, n_keys) == (view.col, view.row)
        on = sel or ctx.hovered(rect)
        pygame.draw.rect(s, (40, 46, 66) if on else (26, 29, 40), rect, border_radius=8)
        pygame.draw.rect(s, AMMO_COLOR if waiting else (BLUE if on else (60, 64, 80)), rect, 2,
                         border_radius=8)
        img = ctx.app.small.render(tr("keys." + action), True, WHITE if on else (200, 205, 220))
        s.blit(img, img.get_rect(midleft=(rect.left + 12, rect.centery)))
        key = tr("keys.press") if waiting else K.label(current["common"][action][0])
        img = ctx.app.font.render(key, True, AMMO_COLOR if waiting else WHITE)
        s.blit(img, img.get_rect(midright=(rect.right - 12, rect.centery)))
        ctx.hit(rect, lambda col=col: pick(ctx, view, col, n_keys),
                lambda col=col: (setattr(view, "col", col), setattr(view, "row", n_keys)))
    reset_y = top + (n_keys + 1) * step + 28
    ctx.button((WIDTH // 2, reset_y), tr("keys.reset"), lambda: pick(ctx, view, view.col, n_keys + 1),
               w=320, sel=view.row > n_keys)
    if view.msg:
        img = ctx.app.small.render(view.msg, True, AMMO_COLOR)
        s.blit(img, img.get_rect(center=(WIDTH // 2, reset_y + 40)))
    img = ctx.app.small.render(tr("keys.fixed"), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 48)))
    img = ctx.app.small.render(tr("keys.hint_wait" if view.wait else "keys.hint"), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 24)))
    ctx.back_button()
    pygame.display.flip()


def key(ctx, view, sc):
    """Tab — вкладка, ↑/↓ — действие, ←/→ — клавиша, Enter — назначить, Delete — снять."""
    Kb = pygame
    if view.wait:
        if sc == Kb.KSCAN_ESCAPE:
            view.wait = None
            return
        if sc == Kb.KSCAN_DELETE:
            sc = None
        elif not K.valid(sc):
            view.msg = tr("keys.reserved", name=K.label(sc))
            return
        group, action, slot = view.wait
        save(ctx, K.assign(ctx.app.settings.get("keys"), group, action, slot, sc))
        view.wait, view.msg = None, None
        return
    kind = row_kind(view.row)
    if sc in (Kb.KSCAN_ESCAPE, Kb.KSCAN_BACKSPACE):
        ctx.screen_stack.replace("settings")
    elif sc == Kb.KSCAN_TAB:
        tab_switch(ctx, view)
    elif sc in (Kb.KSCAN_UP, Kb.KSCAN_W):
        view.row = max(0, view.row - 1)
    elif sc in (Kb.KSCAN_DOWN, Kb.KSCAN_S):
        view.row = min(KEY_ROWS + 1, view.row + 1)
        if row_kind(view.row) == "common":
            view.col = min(view.col, 1)
    elif sc == Kb.KSCAN_DELETE and kind == "key":
        group, slot = cell(view, view.col)
        save(ctx, K.assign(ctx.app.settings.get("keys"), group, K.ACTIONS[view.row], slot, None))
    elif sc in (Kb.KSCAN_LEFT, Kb.KSCAN_A, Kb.KSCAN_RIGHT, Kb.KSCAN_D):
        step = -1 if sc in (Kb.KSCAN_LEFT, Kb.KSCAN_A) else 1
        last = 1 if kind == "common" else cols(view) - 1
        view.col = max(0, min(last, view.col + step))
    elif sc in (Kb.KSCAN_RETURN, Kb.KSCAN_KP_ENTER, Kb.KSCAN_SPACE):
        pick(ctx, view, view.col, view.row)


def pick(ctx, view, col, row):
    """Выбрать ячейку: действие — ждём клавишу; пауза | чат; «Сбросить» — только эта вкладка."""
    kind = row_kind(row)
    view.col, view.row = col, row
    if kind == "common":
        view.wait = ("common", K.COMMON_ACTIONS[min(col, 1)], 0)
        view.msg = None
    elif kind == "reset":
        drop = ("net", "common") if view.tab == "net" else ("blue", "red", "common")
        save(ctx, {k: v for k, v in (ctx.app.settings.get("keys") or {}).items() if k not in drop})
        view.msg = tr("keys.reset_done")
    else:
        group, slot = cell(view, col)
        view.wait = (group, K.ACTIONS[row], slot)
        view.msg = None
