"""Управление: клавиши в любой раскладке, геймпады, меню."""
import math
import os
import sys

import pygame

from tests.test_heroes import pick_lineup

from duel.config import MAX_HP
import pytest

from duel.gamepad import PAD_FIRE, PAD_ITEM_BUTTONS
from tests.conftest import DT, FakePad, step


def test_keyboard_moves_by_scancode(game):
    b, r = game.match.blue, game.match.red
    yb, yr = b.y, r.y
    game.held = {pygame.KSCAN_W, pygame.KSCAN_DOWN}
    step(game, 0.2)
    assert b.y < yb and r.y > yr


def test_keyboard_moves_in_all_directions(game):
    b, r = game.match.blue, game.match.red
    b.x, r.x = 200, 800
    xb, xr = b.x, r.x
    game.held = {pygame.KSCAN_D, pygame.KSCAN_LEFT}
    step(game, 0.2)
    assert b.x > xb and r.x < xr


def test_diagonal_not_faster(game):
    b = game.match.blue
    b.x, b.y = 200, 300
    game.held = {pygame.KSCAN_D, pygame.KSCAN_S}
    step(game, 0.1)
    dist = math.hypot(b.x - 200, b.y - 300)
    assert dist == pytest.approx(b.speed * 0.1, rel=0.05)


@pytest.mark.arena_map
def test_mages_walk_everywhere_slower_on_foe_land_and_arena(game):
    """Маги заходят в арену и на чужую землю — там медленнее; на нейтральной полосе — как дома."""
    import math
    from duel.config import ARENA, ARENA_SLOW, BASE_SPEED, FOE_LAND_SLOW, TOP
    b = game.match.blue
    b.hp = 1000
    for (x, y), k in (((100, 300), 1.0), ((ARENA[0], TOP + 40), 1.0), ((ARENA[0], ARENA[1]), ARENA_SLOW),
                      ((900, 300), FOE_LAND_SLOW)):
        b.x, b.y = x, y
        assert b.speed == pytest.approx(BASE_SPEED * k), (x, y)
    b.x, b.y = ARENA[0] - 200, ARENA[1]
    game.held = {pygame.KSCAN_D}
    step(game, 1.0)
    assert math.hypot(b.x - ARENA[0], b.y - ARENA[1]) < 150      # вошёл в арену

def test_invert_swaps_both_axes(game):
    b = game.match.blue
    b.x, b.y = 200, 300
    b.apply("invert")
    game.held = {pygame.KSCAN_D, pygame.KSCAN_W}
    step(game, 0.1)
    assert b.x < 200 and b.y > 300


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_keyboard_fire_and_items(game, monkeypatch, instant):
    monkeypatch.setitem(game.settings, "quick_items", False)   # старый режим: выбрать, потом применить
    b, r = game.match.blue, game.match.red
    game.on_key(pygame.KSCAN_SPACE)
    game.on_key(pygame.KSCAN_RETURN)
    game.update(DT)                             # нажатия применяются в ближайшем такте
    assert [x.owner for x in game.match.bullets] == [b, r]
    r.items = ["speed"] * 4
    game.refresh_snap()
    for sc in (pygame.KSCAN_9, pygame.KSCAN_0, pygame.KSCAN_MINUS, pygame.KSCAN_EQUALS):
        game.on_key(sc)                         # первое нажатие — выбрать
        game.update(DT)
        assert r.items.count(None) < 4 and "speed" in r.items
        game.on_key(sc)                         # второе — применить
        game.update(DT)
    assert r.items == [None] * 4


def test_menu_keys(game):
    game.pads.pads = []                         # обе раскладки — у сторон (правая целится по движению)
    game.state = "menu"
    game.menu_index = 0
    # локального теста с ботом в меню больше нет; сетевая игра — пункт 3
    assert game.menu[:5] == ["play", "team", "net", "help", "settings"]
    game.on_key(pygame.KSCAN_RETURN)
    assert game.state == "pick"                 # сначала выбор героев
    game.on_key(pygame.KSCAN_SPACE)             # «Готов» левого — снова Пробел снимает
    assert game.pick_ctl.session.sides["blue"].stage == 1
    game.on_key(pygame.KSCAN_SPACE)
    assert game.pick_ctl.session.sides["blue"].stage == 0
    pick_lineup(game, "blue", ["frost", "water", "earth"])
    pick_lineup(game, "red", ["fire", "dark", "light"])
    assert game.state == "play" and game.match.blue.hp == MAX_HP
    game.on_key(pygame.KSCAN_ESCAPE)
    assert game.state == "play" and game.paused  # Esc в партии — пауза, а не выход
    game.on_key(pygame.KSCAN_ESCAPE)
    assert not game.paused                      # ещё раз — продолжаем
    game.on_key(pygame.KSCAN_ESCAPE)
    game.on_key(pygame.KSCAN_UP)                # «Выйти в меню» — последняя строка
    game.on_key(pygame.KSCAN_RETURN)
    assert game.state == "menu"
    game.on_key(pygame.KSCAN_ESCAPE)
    assert game.state == "menu" and game.menu_message   # Esc в меню игру не закрывает — подсказка
    game.on_key(pygame.KSCAN_4)
    assert game.state == "help"
    game.on_key(pygame.KSCAN_ESCAPE)
    assert game.state == "menu"
    game.on_key(pygame.KSCAN_3)
    assert game.state == "join"                 # «Играть по сети» — экран серверов
    game.on_key(pygame.KSCAN_ESCAPE)
    assert game.state == "menu"
    game.on_key(pygame.KSCAN_1)
    assert game.state == "pick"
    pick_lineup(game, "blue", ["frost", "water", "earth"])
    pick_lineup(game, "red", ["fire", "dark", "light"])
    assert game.state == "play" and game.match.blue.hp == MAX_HP


def with_pads(game):
    p0, p1 = FakePad(), FakePad()
    game.pads.pads = [(100, p0), (101, p1)]
    return p0, p1


def test_pads_move_players(game):
    p0, p1 = with_pads(game)
    b, r = game.match.blue, game.match.red
    yb, yr = b.y, r.y
    p0.stick_y = -30000
    p1.buttons = {pygame.CONTROLLER_BUTTON_DPAD_DOWN}
    step(game, 0.2)
    assert b.y < yb and r.y > yr
    xb, xr = b.x, r.x
    p0.stick_y, p0.stick_x = 0, 30000
    p1.buttons = {pygame.CONTROLLER_BUTTON_DPAD_LEFT}
    step(game, 0.2)
    assert b.x > xb and r.x < xr


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_pads_fire_and_items(game, instant):
    with_pads(game)
    b, r = game.match.blue, game.match.red
    game.on_pad(100, pygame.CONTROLLER_BUTTON_RIGHTSHOULDER)
    game.on_pad(101, PAD_FIRE)
    game.update(DT)
    assert [x.owner for x in game.match.bullets] == [b, r]
    r.items = ["speed"] * 4
    game.refresh_snap()
    for btn in PAD_ITEM_BUTTONS:
        game.on_pad(101, btn)                   # выбрать
        game.update(DT)
        game.on_pad(101, btn)                   # применить
        game.update(DT)
    assert r.items == [None] * 4


def test_r2_trigger_fires_once_per_press(game):
    from types import SimpleNamespace
    with_pads(game)
    from duel.gamepad import PAD_AIM_RESET
    press = SimpleNamespace(instance_id=101, axis=pygame.CONTROLLER_AXIS_TRIGGERRIGHT, value=32000)
    assert game.pads.axis_event(press) == PAD_AIM_RESET     # R2 — прицел прямо (стрельба — R1)
    assert game.pads.axis_event(press) is None


def test_pad_menu_navigation(game):
    with_pads(game)
    game.state = "menu"
    game.menu_index = 0
    game.on_pad(101, pygame.CONTROLLER_BUTTON_A)
    assert game.state == "pick"                                     # первый пункт — 1 vs 1
    game.on_pad(100, pygame.CONTROLLER_BUTTON_A)
    game.on_pad(101, pygame.CONTROLLER_BUTTON_A)
    pick_lineup(game, "blue", ["frost", "water", "earth"])
    pick_lineup(game, "red", ["fire", "dark", "light"])
    assert game.state == "play" and game.match.blue.hp == MAX_HP
    game.on_pad(100, pygame.CONTROLLER_BUTTON_START)
    assert game.state == "play" and game.paused             # Start — пауза
    game.on_pad(100, pygame.CONTROLLER_BUTTON_DPAD_UP)
    game.on_pad(100, pygame.CONTROLLER_BUTTON_A)
    assert game.state == "menu"


def test_help_pages(game):
    game.state = "menu"
    game.on_key(pygame.KSCAN_4)
    from duel.config import HELP_PAGES
    assert game.state == "help" and game.help_page == 0
    game.on_key(pygame.KSCAN_D)
    assert game.help_page == 1
    game.on_key(pygame.KSCAN_LEFT)
    assert game.help_page == 0
    game.on_key(pygame.KSCAN_LEFT)
    assert game.help_page == HELP_PAGES - 1     # по кругу
    game.on_key(pygame.KSCAN_RIGHT)             # снова «Об игре» — там списка нет
    game.on_key(pygame.KSCAN_RIGHT)             # «Маги»
    game.on_key(pygame.KSCAN_S)                 # второй артефакт вкладки
    assert game.help_index == 1
    game.on_key(pygame.KSCAN_RETURN)            # «Подробнее» — сценка во весь экран
    assert game.help_full
    game.draw_help()
    game.on_key(pygame.KSCAN_ESCAPE)            # назад к списку, не в меню
    assert not game.help_full and game.state == "help"
    for page in range(HELP_PAGES):
        game.help_tab(page)
        game.draw_help()
    game.on_key(pygame.KSCAN_ESCAPE)
    assert game.state == "menu"


def test_pick_uses_players_own_keys_and_ignores_mouse_jitter(game):
    """Выбор героев — назначенными клавишами игроков; дрожание мыши не сбивает выбор."""
    game.settings["keys"] = {"blue": {"left": pygame.KSCAN_J, "right": pygame.KSCAN_L, "fire": pygame.KSCAN_K}}
    game.apply_keys()
    game.settings["aim_mode"] = "move"
    try:
        game.open_pick(10)
        pick_lineup(game, "blue", ["frost", "water", "earth"], ready=False)
        pick_lineup(game, "red", ["fire", "dark", "light"], ready=False)
        ses = game.pick_ctl.session
        game.on_key(pygame.KSCAN_L)                  # свои клавиши: следующий герой
        chosen = ses.current("blue")
        assert chosen != "frost"
        game.on_key(pygame.KSCAN_K)                  # «Готов»
        assert ses.held("blue") == chosen
        game.mouse_quiet = True
        game.on_mouse_move((500, 400))
        assert ses.current("blue") == chosen
    finally:
        game.settings["keys"] = {}
        game.apply_keys()


def test_artifacts_tab_lands_grid(game):
    """«Обучение» → «Артефакты»: квадратики земель; Enter или щелчок — артефакты земли, A/D — соседняя, Esc — назад."""
    from duel.config import HELP_LANDS, HELP_TABS
    game.state = "help"
    game.help_tab(HELP_TABS.index("artifacts"))
    assert game.help_land is None and game.help_kinds() == []
    game.hits = []
    game.draw_help()
    tiles = [h for h in game.hits if h[0].w == 214]
    assert len(tiles) == len(HELP_LANDS) == 7     # центральный магазин и 6 фракций (нейтральных нет)
    game.on_key(pygame.KSCAN_S)                 # из центрального — ряд ниже: магазин Мороза
    assert HELP_LANDS[game.land_index] == "frost"
    game.on_key(pygame.KSCAN_RETURN)
    assert game.help_land == "frost" and "wave" in game.help_kinds()
    game.draw_help()
    game.on_key(pygame.KSCAN_D)                 # соседний магазин
    assert game.help_land == "dark"
    game.on_key(pygame.KSCAN_ESCAPE)            # к квадратикам, не в меню
    assert game.state == "help" and game.help_land is None
    game.hits = []
    game.draw_help()
    tile = [h for h in game.hits if h[0].w == 214][HELP_LANDS.index("fire")]
    game.on_mouse_move(tile[0].center)
    game.on_mouse_button(1)                     # щелчок — «Земля Огня»
    assert game.help_land == "fire" and "lasso" in game.help_kinds()
    game.on_key(pygame.KSCAN_ESCAPE)
    game.land_index = 0
    game.on_key(pygame.KSCAN_A)                 # левее первой земли — предыдущая вкладка
    assert HELP_TABS[game.help_page] == "mages"
    game.state = "menu"


def test_fullscreen_falls_back_and_never_crashes(game, monkeypatch):
    """Собранная игра на Linux: set_mode с SCALED падал «failed to create renderer» — F11 закрывал игру."""
    calls = []

    def flaky(size, flags=0, **kw):
        calls.append(os.environ.get("SDL_RENDER_DRIVER"))
        if os.environ.get("SDL_RENDER_DRIVER") != "software":
            raise pygame.error("failed to create renderer")
        return pygame.Surface(size)
    monkeypatch.setattr(pygame.display, "set_mode", flaky)
    monkeypatch.delenv("SDL_RENDER_DRIVER", raising=False)
    monkeypatch.setattr(pygame.version, "vernum", (2, 6, 1))   # порядок попыток — как у pygame 2.6
    switched = []
    monkeypatch.setattr(game.app, "window_fullscreen", lambda on: switched.append(on) or pygame.display.get_surface())
    was = game.app.fullscreen
    game.app.toggle_fullscreen()                       # из исходников set_mode первым, но он упал
    assert game.app.fullscreen != was and calls[0] is None and calls[-1] == "software" and not switched
    monkeypatch.setattr(pygame.display, "set_mode", lambda *a, **k: (_ for _ in ()).throw(pygame.error("нет")))
    monkeypatch.setattr(pygame.display, "toggle_fullscreen", lambda: (_ for _ in ()).throw(pygame.error("нет")))
    state = game.app.fullscreen
    game.app.toggle_fullscreen()                       # ничего не вышло — остаёмся как есть, без падения
    assert game.app.fullscreen == state and game.app.screen is not None


def test_garbage_collected_only_from_main_thread(game):
    """Автоматическая сборка мусора в игре выключена (иначе она шла бы и в потоке своего сервера и освобождала
    объекты pygame, пока главный поток рисует, — Segmentation fault); кадр собирает мусор сам."""
    import gc

    from duel.game import collect_garbage
    assert not gc.isenabled()
    for _ in range(gc.get_threshold()[0] + 10):
        [].append([])                                 # «мусор» без циклов не нужен — лишь счётчик
        x = []
        x.append(x)
    collect_garbage()
    assert gc.get_count()[0] < gc.get_threshold()[0]


def test_sdl_window_object_is_kept(game, monkeypatch):
    """pygame 2.6: объект окна SDL — один на всё время (новый на каждый F11 и выброшенный портил окно)."""
    monkeypatch.setattr(pygame.version, "vernum", (2, 6, 1))
    try:
        assert game.app.sdl_window() is game.app.sdl_window()
    finally:
        game.app.__dict__.pop("_sdl_window", None)         # не оставлять другим тестам (pygame 2.5 — окно пересоздаётся)


def test_fullscreen_on_pygame_25_recreates_window_first(game, monkeypatch):
    """pygame 2.5 (сборка): окно пересоздаётся — SCALED сам растягивает поле на весь экран."""
    calls, switched = [], []
    monkeypatch.setattr(pygame.version, "vernum", (2, 5, 2))
    monkeypatch.setattr(pygame.display, "set_mode", lambda size, flags=0, **kw: calls.append(flags) or pygame.Surface(size))
    monkeypatch.setattr(game.app, "window_fullscreen", lambda on: switched.append(on))
    was = game.app.fullscreen
    game.app.toggle_fullscreen()
    assert game.app.fullscreen != was and len(calls) == 1 and not switched


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_quick_item_use_is_default(game):
    assert game.settings.get("quick_items", True) is True
    r = game.match.red
    r.items = ["speed", None, None, None]
    game.refresh_snap()
    game.on_key(pygame.KSCAN_9)                   # один клик — сразу применить
    game.update(DT)
    assert "speed" in r.effects and r.items[0] is None
    assert not game.armed


def test_slow_item_use_applies_on_attack(game, monkeypatch):
    monkeypatch.setitem(game.settings, "quick_items", False)
    game.armed = {}
    game.start(10, {"blue": "fire", "red": "frost"}, bot=False)
    game.countdown = 0
    game.match.blue.items[0] = "speed"
    game.refresh_snap()
    game.press("blue", "slot", 0)                 # первое нажатие — выбрать
    assert game.armed.get("blue") == (0, "speed")
    game.press("blue", "fire")                    # атака применяет выбранное
    assert game.play_view.pending["blue"].use_slot == 0 and not game.play_view.pending["blue"].fire
    assert "blue" not in game.armed


def test_fullscreen_source_tries_set_mode_first(game, monkeypatch):
    """Из исходников pygame 2.6 set_mode пересоздаёт окно и сразу задаёт масштаб (в сборке — переключение окна)."""
    monkeypatch.delenv("SDL_RENDER_DRIVER", raising=False)
    monkeypatch.setattr(pygame.version, "vernum", (2, 6, 1))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    calls = []
    monkeypatch.setattr(pygame.display, "set_mode",
                        lambda size, flags=0, **kw: calls.append(flags) or pygame.Surface(size))
    monkeypatch.setattr(game.app, "window_fullscreen",
                        lambda on: (_ for _ in ()).throw(AssertionError("set_mode должен быть первым")))
    was = game.app.fullscreen
    game.app.toggle_fullscreen()
    assert game.app.fullscreen != was and len(calls) == 1


def test_fullscreen_frozen_2_6_switches_window_first(game, monkeypatch):
    """В собранной игре на pygame 2.6 set_mode падал — сначала переключаем само окно."""
    monkeypatch.setattr(pygame.version, "vernum", (2, 6, 1))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    switched = []
    monkeypatch.setattr(game.app, "window_fullscreen",
                        lambda on: switched.append(on) or pygame.display.get_surface())
    monkeypatch.setattr(pygame.display, "set_mode",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("set_mode не первым")))
    was = game.app.fullscreen
    game.app.toggle_fullscreen()
    assert game.app.fullscreen != was and switched == [not was]


def test_failed_fullscreen_keeps_old_screen(game, monkeypatch):
    """Неудачная попытка set_mode могла оставить поверхность размером с окно — её не подставляем."""
    old = game.app.screen
    monkeypatch.setattr(pygame.display, "set_mode",
                        lambda *a, **k: (_ for _ in ()).throw(pygame.error("failed to create renderer")))
    monkeypatch.setattr(pygame.display, "get_surface", lambda: pygame.Surface((1024, 768)))
    game.app.toggle_fullscreen()
    assert game.app.screen is old
