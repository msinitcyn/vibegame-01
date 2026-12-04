"""Экран «Настройки»: страницы, строки и действия — по `ScreenContext` и `SettingsView`."""
import pygame

from . import settings as cfg
from .ai_env import bot_levels
from .config import AMMO_COLOR, BG, BLUE, GREY, HEIGHT, WHITE, WIDTH
from .i18n import LANGS, get_lang, t as tr
from .range_overlay import SETTINGS as RANGE_ROWS


def _bot_level_name(level):
    """Как назвать бота в настройках: «обычный» или «ИИ fire-v2»."""
    return tr("bot_level.ai", name=level[3:]) if level.startswith("ai:") else tr("bot_level." + level)


def draw(ctx, view):
    """Страница настроек: строки со стрелками, подсказка и «←»."""
    s = ctx.app.screen
    s.fill(BG)
    title = "settings.advanced_title" if view.page == "advanced" else "settings.title"
    img = ctx.app.big.render(tr(title), True, WHITE)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 92)))
    rows = view.rows
    if not rows:
        return
    view.index = max(0, min(view.index, len(rows) - 1))
    row = rows[view.index]
    conf = ctx.app.settings
    rdir = conf.get("replay_dir", "")
    if row == "replay_dir":
        rdir += "_" if pygame.time.get_ticks() // 500 % 2 else " "
    if len(rdir) > 30:
        rdir = "…" + rdir[-29:]
    name = conf.get("name", "")
    if row == "name":
        name += "_" if pygame.time.get_ticks() // 500 % 2 else " "
    labels = {"lang": f"◀  {tr('settings.lang', lang=LANGS[get_lang()])}  ▶",
              "name": tr("settings.name", name=name) if name.strip() or row == "name"
              else tr("settings.name", name=tr("settings.name_empty")),
              "aim_mode": f"◀  {tr('settings.aim_mode', mode=tr('aim_mode.' + conf.get('aim_mode', 'move')))}  ▶",
              "aim_stick": f"◀  {tr('settings.aim_stick', n=conf.get('aim_stick', 6))}  ▶",
              "aim_mouse": f"◀  {tr('settings.aim_mouse', n=conf.get('aim_mouse', 5))}  ▶",
              "bot_level": f"◀  {tr('settings.bot_level', v=_bot_level_name(ctx.bot_level()))}  ▶",
              "music": f"◀  {tr('settings.music', n=conf.get('music_volume', 5))}  ▶",
              "sfx": f"◀  {tr('settings.sfx', n=conf.get('sfx_volume', 5))}  ▶",
              "keys": tr("settings.keys"),
              "updates": f"◀  {tr('settings.updates', v=tr('yes' if conf.get('check_updates', True) else 'no'))}  ▶",
              "check_now": tr("settings.check_now"),
              "crash_reports": f"◀  {tr('settings.crash', v=tr('yes' if conf.get('crash_reports') == 'yes' else 'no'))}  ▶",
              "advanced": tr("settings.advanced"),
              "quick_items": f"◀  {tr('settings.quick_items', v=tr('yes' if conf.get('quick_items', True) else 'no'))}  ▶",
              "save_replays": f"◀  {tr('settings.save_replays', v=tr('yes' if conf.get('save_replays', True) else 'no'))}  ▶",
              "dev_mode": f"◀  {tr('settings.dev_mode', v=tr('yes' if conf.get('dev_mode', False) else 'no'))}  ▶",
              **{k: f"◀  {tr('settings.' + k, v=tr('yes' if conf.get(k, False) else 'no'))}  ▶" for k in RANGE_ROWS},
              "replay_dir": tr("settings.replay_dir", path=rdir if rdir.strip() else tr("settings.replay_dir_default")),
              "replays": tr("settings.replays"),
              "addons": tr("settings.addons"),
              "back": tr("settings.back")}
    step = min(46, (HEIGHT - 230) // len(rows))
    for i, line in enumerate(rows):
        sel = i == view.index
        rect = pygame.Rect(0, 0, 460, step - 6)
        rect.center = (WIDTH // 2, 170 + i * step)
        pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=10)
        pygame.draw.rect(s, BLUE if sel else GREY, rect, 2, border_radius=10)
        txt = ctx.app.font.render(labels[line], True, WHITE if sel else GREY)
        s.blit(txt, txt.get_rect(center=rect.center))
        ctx.hit(rect, lambda i=i, rect=rect: click(ctx, view, i, rect),
                lambda i=i: setattr(view, "index", i))
    ctx.back_button()
    if row in ("updates", "check_now"):
        img = ctx.app.small.render(ctx.update_status_text(), True, AMMO_COLOR)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 170 + len(rows) * step + 24)))
    hint = ("settings.name_hint" if row == "name" else "settings.crash_hint" if row == "crash_reports"
            else "settings.replay_dir_hint" if row == "replay_dir" else "settings.hint")
    img = ctx.app.small.render(tr(hint), True, GREY)
    s.blit(img, img.get_rect(center=(WIDTH // 2, 170 + len(rows) * step)))
    if view.page == "advanced":
        img = ctx.app.tiny_text.render(tr("settings.replay_dir_now", path=str(ctx.replay_folder())), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 170 + len(rows) * step + 30)))
    pygame.display.flip()


def click(ctx, view, i, rect):
    """Щелчок по строке: со стрелками — левая/правая половина, остальные — как Enter."""
    view.index = i
    row = view.rows[i]
    if row in ("back", "keys", "check_now", "advanced", "replays", "addons"):
        ctx.on_key(pygame.KSCAN_RETURN)
    elif row not in ("name", "replay_dir"):
        left = ctx.ui_mouse is not None and ctx.ui_mouse[0] < rect.centerx
        ctx.on_key(pygame.KSCAN_LEFT if left else pygame.KSCAN_RIGHT)


def key(ctx, view, sc):
    """W/S — строка, A/D/Enter — изменить, Esc — назад; имя и путь набираются текстом."""
    K = pygame
    conf = ctx.app.settings
    rows = view.rows
    if not rows:
        return
    view.index = max(0, min(view.index, len(rows) - 1))
    row = rows[view.index]
    if row == "replay_dir":
        if sc == K.KSCAN_ESCAPE:
            ctx.close_settings()
        elif sc == K.KSCAN_BACKSPACE:
            ctx.set_replay_dir(conf.get("replay_dir", "")[:-1])
        elif sc == K.KSCAN_V and pygame.key.get_mods() & pygame.KMOD_CTRL:
            ctx.set_replay_dir(conf.get("replay_dir", "") + ctx.clipboard_text())
        elif sc == K.KSCAN_UP:
            view.index -= 1
        elif sc in (K.KSCAN_DOWN, K.KSCAN_RETURN, K.KSCAN_KP_ENTER):
            view.index += 1
        return
    if row == "name":
        if sc == K.KSCAN_ESCAPE:
            ctx.close_settings()
        elif sc == K.KSCAN_BACKSPACE:
            ctx.set_name(conf["name"][:-1])
        elif sc == K.KSCAN_UP:
            view.index -= 1
        elif sc in (K.KSCAN_DOWN, K.KSCAN_RETURN, K.KSCAN_KP_ENTER):
            view.index += 1
        return
    if sc in (K.KSCAN_ESCAPE, K.KSCAN_BACKSPACE):
        ctx.close_settings()
    elif sc in (K.KSCAN_W, K.KSCAN_UP):
        view.index = (view.index - 1) % len(rows)
    elif sc in (K.KSCAN_S, K.KSCAN_DOWN):
        view.index = (view.index + 1) % len(rows)
    elif row == "back" and sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE):
        ctx.close_settings()
    elif row == "aim_mode":
        if sc in (K.KSCAN_A, K.KSCAN_LEFT, K.KSCAN_D, K.KSCAN_RIGHT, K.KSCAN_RETURN, K.KSCAN_KP_ENTER,
                  K.KSCAN_SPACE):
            modes = cfg.AIM_MODES
            conf["aim_mode"] = modes[(modes.index(conf.get("aim_mode", "move")) + 1) % len(modes)]
            cfg.save(conf)
    elif row == "bot_level":
        step = {K.KSCAN_A: -1, K.KSCAN_LEFT: -1, K.KSCAN_D: 1, K.KSCAN_RIGHT: 1,
                K.KSCAN_RETURN: 1, K.KSCAN_KP_ENTER: 1, K.KSCAN_SPACE: 1}.get(sc)
        if step:
            levels = bot_levels()
            conf["bot_level"] = levels[(levels.index(ctx.bot_level()) + step) % len(levels)]
            cfg.save(conf)
    elif row in ("aim_stick", "aim_mouse"):
        step = {K.KSCAN_A: -1, K.KSCAN_LEFT: -1, K.KSCAN_D: 1, K.KSCAN_RIGHT: 1}.get(sc)
        if step:
            lo, hi = cfg.AIM_LEVELS
            conf[row] = max(lo, min(hi, conf.get(row, cfg.DEFAULTS[row]) + step))
            cfg.save(conf)
    elif row in ("music", "sfx"):
        step = {K.KSCAN_A: -1, K.KSCAN_LEFT: -1, K.KSCAN_D: 1, K.KSCAN_RIGHT: 1}.get(sc)
        if step:
            key = row + "_volume"
            lo, hi = cfg.VOLUME_LEVELS
            conf[key] = max(lo, min(hi, conf.get(key, 5) + step))
            cfg.save(conf)
            ctx.app.audio.set_volumes(conf.get("music_volume", 5), conf.get("sfx_volume", 5))
            if row == "sfx":
                ctx.app.audio.melee()
    elif row == "keys":
        if sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE, K.KSCAN_D, K.KSCAN_RIGHT):
            ctx.open_keys()
    elif row == "advanced":
        if sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE, K.KSCAN_D, K.KSCAN_RIGHT):
            ctx.open_advanced()
    elif row == "replays":
        if sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE, K.KSCAN_D, K.KSCAN_RIGHT):
            ctx.open_replays()
    elif row == "addons":
        if sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE, K.KSCAN_D, K.KSCAN_RIGHT) and ctx.addons:
            ctx.open_addons()
    elif row in ("quick_items", "save_replays", "dev_mode") + RANGE_ROWS:
        if sc in (K.KSCAN_A, K.KSCAN_LEFT, K.KSCAN_D, K.KSCAN_RIGHT, K.KSCAN_RETURN, K.KSCAN_KP_ENTER,
                  K.KSCAN_SPACE):
            default = {"quick_items": True, "save_replays": True}.get(row, False)
            conf[row] = not conf.get(row, default)
            cfg.save(conf)
    elif row == "crash_reports":
        if sc in (K.KSCAN_A, K.KSCAN_LEFT, K.KSCAN_D, K.KSCAN_RIGHT, K.KSCAN_RETURN, K.KSCAN_KP_ENTER,
                  K.KSCAN_SPACE):
            conf["crash_reports"] = "no" if conf.get("crash_reports") == "yes" else "yes"
            cfg.save(conf)
    elif row == "updates":
        if sc in (K.KSCAN_A, K.KSCAN_LEFT, K.KSCAN_D, K.KSCAN_RIGHT, K.KSCAN_RETURN, K.KSCAN_KP_ENTER,
                  K.KSCAN_SPACE):
            conf["check_updates"] = not conf.get("check_updates", True)
            cfg.save(conf)
            if conf["check_updates"]:
                ctx.start_update_check()
    elif row == "check_now":
        if sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE):
            ctx.check_updates_now()
    elif row == "lang":
        step = {K.KSCAN_A: -1, K.KSCAN_LEFT: -1, K.KSCAN_D: 1, K.KSCAN_RIGHT: 1,
                K.KSCAN_RETURN: 1, K.KSCAN_KP_ENTER: 1, K.KSCAN_SPACE: 1}.get(sc)
        if step:
            codes = list(LANGS)
            ctx.set_language(codes[(codes.index(get_lang()) + step) % len(codes)])
