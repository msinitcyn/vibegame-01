"""Экран «Повторы»: записанные партии, новые сверху; Enter или щелчок — смотреть.

Экран получает `ScreenContext`; список, папки и защита от двойного щелчка — в `Game`
(делегаты контекста). Строку рисует общий `draw_row` — им же пользуются «Последние игры».
"""
import pygame

from .config import BG, BLUE, GREY, HEIGHT, HERO_COLOR, WHITE, WIDTH
from .i18n import t as tr

REPLAY_MODES = ("hotseat", "test", "warmup", "net", "net-bot", "lab")


def hero_name(h):
    """Герой строки повтора: в старых записях (0.11.x) — тройка на драфт, берём первого строкового."""
    if isinstance(h, (list, tuple)):
        h = next((x for x in h if isinstance(x, str)), None)
    return h if isinstance(h, str) else None


def draw(ctx):
    """«Повторы»: записанные партии, новые сверху; Enter или щелчок — смотреть."""
    s = ctx.app.screen
    s.fill(BG)
    img = ctx.app.big.render(tr("replays.title"), True, WHITE)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 50)))
    folders = ctx.replay_folders or [ctx.replay_folder()]
    i = ctx.replay_folder_i
    if i == 0:
        name = tr("replays.game_folder")
    elif folders[i].parent.name == "eval":            # проверка тренировки ИИ (ai_runs/<прогон>/eval/…)
        name = tr("replays.ai_folder", name=folders[i].name)
    else:
        name = tr("replays.lab_folder", name=folders[i].name)
    rows = ctx.replay_list
    label = f"◀  {name}  ({len(rows)})  ▶" if len(folders) > 1 else f"{name}  ({len(rows)})"
    rect = pygame.Rect(0, 0, 620, 30)
    rect.center = (WIDTH // 2, 97)
    img = ctx.app.small.render(label, True, (230, 200, 120) if i else GREY)
    s.blit(img, img.get_rect(center=rect.center))
    if len(folders) > 1:
        ctx.hit(rect, lambda: ctx.on_key(pygame.KSCAN_LEFT if ctx.ui_mouse and ctx.ui_mouse[0] < WIDTH // 2
                                         else pygame.KSCAN_RIGHT))
    if not rows:
        for k, line in enumerate(tr("replays.empty").split("\n")):
            img = ctx.app.font.render(line, True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 220 + k * 34)))
    visible = 9
    top = max(0, min(ctx.replay_index - visible // 2, len(rows) - visible))
    unread = next((r for r in rows[top:top + visible] if r.get("unread")), None)
    if unread:                                         # по одному файлу за кадр — меню не замирает
        ctx.read_replay_row(unread)
    for k, r in enumerate(rows[top:top + visible]):
        row_i = top + k
        sel = row_i == ctx.replay_index
        rect = pygame.Rect(0, 0, 880, 40)
        rect.center = (WIDTH // 2, 145 + k * 46)
        pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=8)
        pygame.draw.rect(s, BLUE if sel else GREY, rect, 2, border_radius=8)
        draw_row(ctx, r, rect, sel)
        ctx.hit(rect, lambda row_i=row_i: click(ctx, row_i))     # щелчок — выбрать, ещё щелчок — смотреть
    if len(rows) > visible:
        img = ctx.app.tiny_text.render(f"{ctx.replay_index + 1} / {len(rows)}", True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 145 + visible * 46 - 14)))
    img = ctx.app.small.render(tr("replays.hint"), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 62)))
    path = str(ctx.shown_replay_folder())
    while len(path) > 8 and ctx.app.tiny_text.size(tr("settings.replay_dir_now", path=path))[0] > WIDTH - 280:
        path = "…" + path[2:]                  # длинный путь — без начала, чтобы не налезал на «←»
    img = ctx.app.tiny_text.render(tr("settings.replay_dir_now", path=path), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 36)))
    ctx.button((70, HEIGHT - 30), "←", lambda: ctx.on_key(pygame.KSCAN_ESCAPE), w=80)
    pygame.display.flip()


def key(ctx, sc):
    """Клавиши списка: стрелки/PageUp/PageDown, ←/→ — папка, Enter — смотреть."""
    K = pygame
    n = len(ctx.replay_list)
    if sc in (K.KSCAN_ESCAPE, K.KSCAN_BACKSPACE):
        ctx.state = getattr(ctx, "replays_back", "settings")   # откуда открыли: «Дополнительно» или аддон
    elif n and sc in (K.KSCAN_UP, K.KSCAN_W):
        ctx.replay_index = (ctx.replay_index - 1) % n
    elif n and sc in (K.KSCAN_DOWN, K.KSCAN_S):
        ctx.replay_index = (ctx.replay_index + 1) % n
    elif sc in (K.KSCAN_LEFT, K.KSCAN_RIGHT, K.KSCAN_A, K.KSCAN_D) and len(ctx.replay_folders or []) > 1:
        step = -1 if sc in (K.KSCAN_LEFT, K.KSCAN_A) else 1
        ctx.replay_folder_i = (ctx.replay_folder_i + step) % len(ctx.replay_folders)
        ctx.load_replay_list()
    elif n and sc in (K.KSCAN_PAGEUP, K.KSCAN_PAGEDOWN):
        ctx.replay_index = max(0, min(n - 1, ctx.replay_index + (10 if sc == K.KSCAN_PAGEDOWN else -10)))
    elif n and sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE) and ctx.replays_ready():
        ctx.watch_replay(ctx.replay_index)


def click(ctx, i):
    """Щелчок по строке списка: невыбранная — выбрать, выбранная — смотреть."""
    if i != ctx.replay_index:
        ctx.replay_index = i
    elif ctx.replays_ready():
        ctx.watch_replay(i)


def draw_row(ctx, r, rect, sel):
    """Строка повтора: когда, режим, герои (цветом), кто победил, сколько длилась."""
    s = ctx.app.screen
    st = r["stamp"]                                    # 20261124-1228…
    when = f"{st[6:8]}.{st[4:6]} {st[9:11]}:{st[11:13]}" if len(st) >= 13 and st[8:9] == "-" else st
    x = rect.x + 16
    color = WHITE if sel else GREY
    mode = r["mode"]
    if r.get("unread") or r.get("broken"):
        img = ctx.app.small.render(f"{when}   {'…' if r.get('unread') else '?'}", True, color)
        s.blit(img, img.get_rect(midleft=(x, rect.centery)))
        return
    parts = [(when, color), (tr("replays.mode." + mode) if mode in REPLAY_MODES else mode, color)]
    heroes = r.get("heroes") if isinstance(r.get("heroes"), dict) else {}
    players = r.get("players") if isinstance(r.get("players"), dict) else {}
    for pid in ("blue", "red"):
        h = hero_name(heroes.get(pid))
        name = tr("hero." + h) if h else "?"
        who = players.get(pid)
        parts.append((name + (f" ({who})" if who else ""), HERO_COLOR.get(h, color) if h else color))
    w = r["winner"]
    wh = hero_name(heroes.get(w)) if w in ("blue", "red") else None
    win = (tr("win.draw") if w == "draw" else tr("replays.won", side=tr("hero." + wh)) if wh
           else tr("replays.won", side=tr("name." + w)) if w in ("blue", "red") else tr("replays.unfinished"))
    sec = int(r["time"] or 0)
    parts += [(win, HERO_COLOR.get(wh, color) if wh else color), (f"{sec // 60}:{sec % 60:02d}", color)]
    if r["tuning"]:
        parts.append(("⚙ " + ", ".join(r["tuning"]), (230, 200, 120)))
    for k, (text, c) in enumerate(parts):
        if k:
            sep = ctx.app.small.render("·" if k != 3 else "—", True, GREY)
            s.blit(sep, sep.get_rect(midleft=(x, rect.centery)))
            x += sep.get_width() + 10
        img = ctx.app.small.render(text, True, c)
        if x + img.get_width() > rect.right - 12:
            break
        s.blit(img, img.get_rect(midleft=(x, rect.centery)))
        x += img.get_width() + 10
