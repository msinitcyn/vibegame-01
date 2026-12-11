"""Экран выбора героев — один для любого формата (за одним компьютером и по сети, 1×1 и 2×2, боты, 6 или 24 героя).

Рисует то, что даёт контроллер (duel/pick_control.py): `ctl.session` — стороны, пул, кто что держит; кнопки
стороны — `session.actions(ctl.actor, side)` с подписями из этапов формата. Экран не знает, что такое «Забил» или
«Готов», и не ветвится по режиму: сетка героев подстраивается под размер пула (`grid_layout`), а то, что разное у
режимов (ряд «кто играет» сверху, кнопки внизу по центру), передаёт вызывающий (`top`, `footer`).

Половина экрана на сторону: сверху (под рядом мест) — сетка героев, ниже — карточка (маг крупно или сценка
артефакта под курсором), внизу — кнопки стороны одной строкой.
"""
import math

import pygame

from .config import AMMO_COLOR, HEIGHT, HERO_COLOR, HERO_SPRITE, SPELL_TEXT, WHITE, WIDTH
from .demos import has_demo
from .heroes import card_stats
from .i18n import t as tr
from .icons import draw_icon
from .items import cast_stats, hero_casts, item_help, item_name
from .pick import PREVIEW
from .pick_control import neighbour, primary
from .sprites import draw_unit, own_sheet, sprite_size

GRID_TOP = 54                         # выше — ряд «кто играет»
GRID_GAP = 6
GRID_COLS = 8                         # больше в ряд не ставим: 24 героя — 3 ряда
GRID_MAX = 66                         # иконка героя, пикс (меньше, если не влезает по ширине)
BUTTONS_Y = HEIGHT - 22               # центр строки кнопок
BUTTON_W, BUTTON_H = 150, 28
CARD_BOTTOM = HEIGHT - 44
LOCKED_TEXT = (230, 160, 160)
SPELLS_PER_ROW = 4                   # касты на карточке: рядами по столько
SPELL_R = 24                          # иконка артефакта на карточке; квадрат под щелчок — 2·R + 8


GROWTH_COL = (120, 200, 120)            # рост с уровнем — зелёным (яркость отличает и без цвета)


def grid_layout(n, width):
    """(столбцов, рядов, размер иконки) для n героев в полосе шириной width."""
    cols = max(1, min(n, GRID_COLS))
    size = min(GRID_MAX, (width - 24 - (cols - 1) * GRID_GAP) // cols)
    return cols, math.ceil(n / cols), size


def side_area(side):
    half = WIDTH // 2
    return pygame.Rect(0 if side == "blue" else half, GRID_TOP, half, CARD_BOTTOM - GRID_TOP)


# ------------------------------------------------------------------ кадр

def draw(ctx, ctl, top, footer=None, focus=None):
    """Весь экран: фон, обе половины, кнопки сторон, footer() (кнопки по центру), top() — ряд мест поверх.
    focus — сторона, которую сейчас ведут клавиши (по сети, если можно выбирать и за бота): обведена."""
    ctl.sync()
    ses = ctl.session
    s = ctx.app.screen
    draw_backgrounds(ctx, ses)
    half = WIDTH // 2
    pygame.draw.line(s, (50, 54, 70), (half, 16), (half, HEIGHT - 8), 2)
    for side in ses.sides:
        area = side_area(side)
        draw_half(ctx, ctl, side, area)
        draw_buttons(ctx, ctl, side)
        if side == focus:
            pygame.draw.rect(s, WHITE, area.inflate(-6, 0), 1, border_radius=10)
    if footer:
        footer()
    top()


def draw_backgrounds(ctx, ses):
    """Фон половины — земля героя на её карточке."""
    s = ctx.app.screen
    for k, side in enumerate(ses.sides):
        bg = ctx.land_picture(ses.current(side), (WIDTH // 2, HEIGHT))
        s.blit(bg, (k * (WIDTH // 2), 0))
    shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    shade.fill((8, 8, 14, 55))
    s.blit(shade, (0, 0))


def draw_half(ctx, ctl, side, area, interactive=True):
    """Сетка героев и карточка стороны. Возвращает прямоугольник карточки."""
    card_y = draw_grid(ctx, ctl, side, area, interactive)
    card = pygame.Rect(area.x + 18, card_y, area.w - 36, area.bottom - card_y)
    draw_card(ctx, ctl, side, card, interactive)
    return card


def draw_grid(ctx, ctl, side, area, interactive):
    """Герои пула; щелчок — смотреть героя (если сторона ещё не держит). Возвращает y под сеткой."""
    s = ctx.app.screen
    ses = ctl.session
    pool = ses.pool
    blocked = ses.blocked(side)
    cur = ses.current(side)
    held = ses.held(side)
    can = interactive and ses.can_act(ctl.actor, side) and held is None
    cols, rows, size = grid_layout(len(pool), area.w)
    x0 = area.centerx - (cols * size + (cols - 1) * GRID_GAP) // 2
    flip = 1 if side == "blue" else -1
    for i, hero in enumerate(pool):
        r = pygame.Rect(x0 + (i % cols) * (size + GRID_GAP), area.y + (i // cols) * (size + GRID_GAP), size, size)
        if can:
            ctx.ui.hit(r, lambda side=side, h=hero: ctl.act(side, PREVIEW, h))
        s.blit(ctx.land_picture(hero, r.size), r)
        shade = pygame.Surface(r.size, pygame.SRCALPHA)
        shade.fill((10, 10, 16, 60 if hero == cur else 160))
        s.blit(shade, r)
        rad = size * (0.18 if own_sheet(HERO_SPRITE[hero]) else 0.36)
        draw_unit(s, HERO_SPRITE[hero], r.center, rad, flip, alpha=80 if hero in blocked else 255)
        on = hero == cur
        pygame.draw.rect(s, HERO_COLOR[hero] if on else (60, 64, 80), r, (4 if held else 3) if on else 1,
                         border_radius=8)
        tag = tr("pick.locked") if hero in blocked else "✓" if hero == held else None
        if tag:
            img = ctx.app.tiny_text.render(tag, True, LOCKED_TEXT if hero in blocked else AMMO_COLOR)
            s.blit(img, img.get_rect(midbottom=(r.centerx, r.bottom - 2)))
    return area.y + rows * size + (rows - 1) * GRID_GAP + 10


def status_text(ses, side):
    """Под именем героя: бот / забит / готов."""
    s = ses.sides[side]
    if s.bot:
        return tr("pick.chosen") if s.hero else tr("pick.bot_side")
    if s.stage == len(ses.stages):
        return tr("pick.ready_done")
    return tr("pick.chosen") if s.stage else None


def draw_card(ctx, ctl, side, card, interactive):
    """Карточка: маг крупно (или сценка артефакта под курсором), имя, артефакты, их описание."""
    s = ctx.app.screen
    ses = ctl.session
    hero = ses.current(side)
    color = HERO_COLOR[hero]
    spells = list(hero_casts(hero) or ctx.land_items(hero))     # набор кастов героя (8) — двумя рядами по 4
    per_row = SPELLS_PER_ROW
    rows = max(1, math.ceil(len(spells) / per_row))
    icon_r, icon_gap, row_gap = SPELL_R, 16, 10
    rows_h = rows * 2 * icon_r + (rows - 1) * row_gap
    view = pygame.Rect(card.x, card.y, card.w, max(60, min(card.w // 2, card.h - 95 - (rows_h - 2 * icon_r))))
    icons_y = view.bottom + 8
    rects = []
    for j, kind in enumerate(spells):
        row, col = divmod(j, per_row)
        n = min(per_row, len(spells) - row * per_row)
        ix0 = card.centerx - (n * 2 * icon_r + (n - 1) * icon_gap) // 2 + icon_r
        cx, cy = ix0 + col * (2 * icon_r + icon_gap), icons_y + row * (2 * icon_r + row_gap)
        rects.append((kind, pygame.Rect(cx - icon_r - 4, cy - icon_r - 4, 2 * icon_r + 8, 2 * icon_r + 8)))
    icons_y += (rows - 1) * (2 * icon_r + row_gap)          # подпись и описание — под последним рядом
    if interactive:                           # щелчок по касту — его сценка и характеристики; ещё раз или мимо — снова маг
        ctx.ui.hit(card, lambda side=side: ctx.pick_spell.__setitem__(side, None))
        for kind, r in rects:
            ctx.ui.hit(r, lambda side=side, k=kind: select_spell(ctx, side, None if ctx.pick_spell.get(side) == k else k))
    focus = (ctx.pick_spell or {}).get(side)
    if focus not in spells:
        focus = None
    if focus and has_demo(focus):
        ctx.draw_demo(focus, view)
    elif focus:
        draw_icon(s, focus, view.center, 60)
    else:
        fit = min(1.0, 40 / sprite_size(HERO_SPRITE[hero])[0])
        draw_unit(s, HERO_SPRITE[hero], (view.centerx, view.centery + 10), view.h * 0.42 * fit,
                  1 if side == "blue" else -1)
    left = side == "blue"                     # имя — во внутреннем верхнем углу карточки
    name = ctx.app.font.render(tr("hero." + hero), True, color)
    nx = card.right - 10 if left else card.x + 10
    rect = name.get_rect(topright=(nx, card.y + 6)) if left else name.get_rect(topleft=(nx, card.y + 6))
    back = pygame.Surface(rect.inflate(10, 4).size, pygame.SRCALPHA)
    back.fill((8, 8, 14, 175))
    s.blit(back, rect.inflate(10, 4))
    s.blit(name, rect)
    status = status_text(ses, side)
    if status:
        img = ctx.app.small.render(status, True, AMMO_COLOR)
        s.blit(img, img.get_rect(topright=(nx, rect.bottom + 3)) if left else img.get_rect(topleft=(nx, rect.bottom + 3)))
    for kind, r in rects:
        sel = kind == focus
        pygame.draw.circle(s, (20, 22, 30), r.center, icon_r + 4)
        draw_icon(s, kind, r.center, icon_r)
        hover = interactive and not sel and ctx.hovered(r)
        pygame.draw.circle(s, WHITE if sel else (150, 154, 172) if hover else (70, 74, 92), r.center, icon_r + 4,
                           3 if sel else 1)
    top = icons_y + icon_r + 6                # под иконками: выбранный каст — название, табличка, описание;
    area = pygame.Rect(card.x, top, card.w, max(1, card.bottom - top)).clip(s.get_rect())   # иначе — табличка мага
    bg = pygame.transform.average_color(s, area) if area.w and area.h else (0, 0, 0)
    light = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2] > 140   # светлая земля — тёмный текст
    title_col, text_col = ((95, 50, 10), (22, 22, 30)) if light else (SPELL_TEXT, WHITE)
    label_col, value_col = ((90, 80, 60), (20, 60, 130)) if light else ((150, 155, 175), (150, 210, 255))
    plate_col = (250, 246, 232, 175) if light else (8, 8, 14, 165)
    box = pygame.Rect(card.x + 6, top + 4, card.w - 12, 0)
    if not focus:
        rows = [(tr("stat." + k), v, g) for k, v, g in card_stats(hero)]
        draw_stats(s, ctx.app.small, rows, box, plate_col, label_col, value_col)
    else:
        img = ctx.app.font.render(item_name(focus), True, title_col)
        title = img.get_rect(center=(card.centerx, top + 14))
        tb = pygame.Surface(title.inflate(16, 4).size, pygame.SRCALPHA)
        pygame.draw.rect(tb, plate_col, tb.get_rect(), border_radius=6)
        s.blit(tb, title.inflate(16, 4))
        s.blit(img, title)
        box.y = title.bottom + 6
        y = draw_stats(s, ctx.app.small, cast_stats(focus), box, plate_col, label_col, value_col) + 6
        lines = ctx.wrap(item_help(focus, tail=False), card.w - 36, ctx.app.small)
        lines = lines[:max(0, (card.bottom - y - 10) // 18)]
        if lines:                                 # описание — своей подложкой под табличкой
            plate = pygame.Rect(card.x + 6, y, card.w - 12, 10 + 18 * len(lines))
            back = pygame.Surface(plate.size, pygame.SRCALPHA)
            pygame.draw.rect(back, plate_col, back.get_rect(), border_radius=8)
            s.blit(back, plate)
            ly = plate.y + 14
            for line in lines:
                img = ctx.app.small.render(line, True, text_col)
                s.blit(img, img.get_rect(center=(card.centerx, ly)))
                ly += 18
    if ses.held(side):
        pygame.draw.rect(s, color, card, 3, border_radius=10)


def draw_stats(s, font, stats, box, plate_col, label_col, value_col, cols=2, row_h=18):
    """Табличка: пары «подпись — значение» в cols колонок; растущие с уровнем (третье поле — как растут) —
    строками во всю ширину, с ростом справа. Возвращает низ таблички."""
    flat = [(lab, val) for lab, val, grow in stats if not grow]
    grow = [(lab, val, g) for lab, val, g in stats if g]
    rows = math.ceil(len(flat) / cols) + len(grow)
    plate = pygame.Rect(box.x, box.y, box.w, 8 + rows * row_h)
    back = pygame.Surface(plate.size, pygame.SRCALPHA)
    pygame.draw.rect(back, plate_col, back.get_rect(), border_radius=8)
    s.blit(back, plate)
    cell_w = (plate.w - 24) // cols
    for n, (label, value) in enumerate(flat):
        row, col = divmod(n, cols)
        x0, cy = plate.x + 12 + col * cell_w, plate.y + 4 + row * row_h + row_h // 2
        img = font.render(label, True, label_col)
        s.blit(img, img.get_rect(midleft=(x0 + 4, cy)))
        img = font.render(value, True, value_col)
        s.blit(img, img.get_rect(midright=(x0 + cell_w - 10, cy)))
        if col:                                   # тонкая черта между колонками
            pygame.draw.line(s, label_col, (x0 - 1, cy - 6), (x0 - 1, cy + 6))
    top = plate.y + 4 + math.ceil(len(flat) / cols) * row_h
    for n, (label, value, g) in enumerate(grow):  # рост с уровнем: подпись, значение на 1-м уровне, правило роста
        x0, cy = plate.x + 12, top + n * row_h + row_h // 2
        img = font.render(label, True, label_col)
        s.blit(img, img.get_rect(midleft=(x0 + 4, cy)))
        img = font.render(value, True, value_col)
        s.blit(img, img.get_rect(midright=(x0 + cell_w - 10, cy)))
        img = font.render(g, True, (30, 110, 40) if plate_col[0] > 128 else GROWTH_COL)
        s.blit(img, img.get_rect(midleft=(x0 + cell_w + 4, cy)))
    return plate.bottom


def draw_buttons(ctx, ctl, side):
    """Кнопки стороны одной строкой внизу её половины: действия, которые сейчас можно сделать."""
    ses = ctl.session
    acts = ses.actions(ctl.actor, side)
    half = WIDTH // 2
    cx = (half // 2 if side == "blue" else half + half // 2)
    n = len(acts)
    for k, (action, label) in enumerate(acts):
        x = cx + (k - (n - 1) / 2) * (BUTTON_W + 10)
        ctx.ui.button((int(x), BUTTONS_Y), tr(label), lambda side=side, a=action: ctl.act(side, a), w=BUTTON_W,
                      h=BUTTON_H, color=AMMO_COLOR if action == "advance" else None)


# ------------------------------------------------------------------ ввод

def move(ctl, side, step):
    """Листать героев стороны (←/→, крестовина)."""
    ses = ctl.session
    if ses.held(side) is None:
        ctl.act(side, PREVIEW, neighbour(ses, side, step))


def press(ctl, side):
    """«Выбрать» (выстрел, ✕): пройти этап, а если нечего — снять."""
    action = primary(ctl.session, ctl.actor, side)
    if action:
        ctl.act(side, action)


def release(ctl, side):
    """«Назад» (удар, ○): снять последний этап. False — снимать нечего."""
    ses = ctl.session
    if "back" in (a for a, _ in ses.actions(ctl.actor, side)):
        return ctl.act(side, "back")
    return False


def select_spell(ctx, side, kind):
    """Выбрать каст на карточке; его сценка начинается сначала."""
    ctx.pick_spell[side] = kind
    if kind is not None:
        ctx.memo.get("_demos", {}).pop(kind, None)


def spell_step(ctx, ctl, side, step):
    """Вверх/вниз: листать артефакты героя на карточке (сценки); за краем — снова маг."""
    spells = ctx.land_items(ctl.session.current(side))
    order = [None] + list(spells)
    cur = ctx.pick_spell.get(side)
    i = order.index(cur) if cur in order else 0
    select_spell(ctx, side, order[(i + step) % len(order)])
