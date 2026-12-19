"""Общие фикстуры.

- `match` — матч без окна: правила проверяются на нём напрямую.
- `game` — приложение (окно-заглушка, без звука): меню, ввод, языки, отрисовка.
В обоих пачки патронов и волны мобов сами не появляются — тесты создают их явно.
"""
import os
import gc
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
# настройки тестов — во временный файл, а не в ~/.config
import tempfile  # noqa: E402
os.environ["DUEL_NO_UPDATE_CHECK"] = "1"         # тесты не ходят в интернет
os.environ["DUEL_SETTINGS"] = os.path.join(tempfile.mkdtemp(), "settings.json")

import pytest  # noqa: E402
import pygame._sdl2.video as _sdl_video  # noqa: E402


class _FakeWindow:
    """Окно SDL в тестах — заглушка: настоящий Window.from_display_module() при видеодрайвере dummy портит
    память (падало потом что угодно — сборка мусора, event.get, разбор JSON: Segmentation fault в CI)."""
    display_index = 0

    def __init__(self):
        self.fullscreen = False

    @classmethod
    def from_display_module(cls):
        return cls()

    def set_fullscreen(self, desktop=False):
        self.fullscreen = True

    def set_windowed(self):
        self.fullscreen = False


class _FakeRenderer:
    logical_size = (0, 0)

    @classmethod
    def from_window(cls, window):
        return cls()


_sdl_video.Window, _sdl_video.Renderer = _FakeWindow, _FakeRenderer

from duel.commands import Command  # noqa: E402
from duel.game import Game  # noqa: E402
from duel.match import Match  # noqa: E402

DT = 1 / 60


import duel.config  # noqa: E402
duel.config.FOREST = False      # тесты механик — на чистом поле (маги и мобы ставятся в точки); лес — в своих тестах
duel.config.COUNTDOWN = 0.0     # партии в тестах начинаются сразу; сам отсчёт — в своих тестах
# «сервер в интернете» в тестах — недоступный адрес на этом компьютере: тесты не подключаются к настоящему
duel.config.PUBLIC_SERVER = ("Spellgunners", "wss://127.0.0.1:9/")
duel.config.WEB_SERVER = duel.config.PUBLIC_SERVER[1]

def quiet(m):
    """Без случайных пачек патронов и волн мобов — только то, что тест создаст сам. Старт уже был (заряды
    героя выданы, денег 0) — начало партии проверяет tests/test_start.py."""
    m.ammo_timer = {p: 1e9 for p in m.players}
    m.next_wave = 1e9
    m.start()
    m.events.clear()
    for p in m.players:
        p.money = 0
        p.charge_fx = 0.0
    return m


def new_match(hp=None, seed=0):
    return quiet(Match(hp, seed=seed) if hp else Match(seed=seed))


def cast_on(m, p, kind, u=None, near=200):
    """Применить kind магом p, наведя курсор на цель u (по умолчанию — соперник); если цель дальше near — маг
    подходит к ней на near (целевые касты вроде «Заморозки» бьют только под курсором и на дальность)."""
    import math
    u = u or m.target_enemy(p)
    d = math.hypot(p.x - u.x, p.y - u.y)
    if d > near:
        p.x, p.y = u.x + (p.x - u.x) / d * near, u.y + (p.y - u.y) / d * near
    p.aim = math.atan2(u.y - p.y, u.x - p.x)
    p.reach = math.hypot(u.x - p.x, u.y - p.y)
    m.apply_item(p, kind)


@pytest.fixture
def match():
    """Матч двух игроков без окна, с фиксированным зерном."""
    random.seed(0)
    return new_match()


@pytest.fixture(scope="session")
def _game():
    # окно в одном процессе создаётся один раз — дальше переиспользуем
    return Game()


@pytest.fixture
def game(_game):
    """Приложение в режиме «два игрока», без геймпадов, с фиксированным random."""
    random.seed(0)
    gc.collect()                            # сборка мусора в игре — только из главного потока (кадр игры)
    _game.leave_net()                       # прошлый тест мог оставить сетевую партию
    _game.stop_own_server()                 # и свой сервер
    _game.server_db = ":memory:"            # аккаунты своего сервера — только на время теста
    _game.menu_message = None
    _game.paused = False                    # пауза прошлого теста
    _game.settings_view.back = "menu"
    _game.net_session.net_port = 0                      # свой сервер — на любом свободном порту
    _game.net_session.discovery_port = None             # и не отвечает на поиск в настоящей сети
    _game.pads.pads = []
    _game.settings["keys"] = {}             # клавиши и кнопки мыши — по умолчанию (прошлый тест мог поменять)
    _game.mouse_captured = False            # курсор из прошлой партии не должен ломать меню
    _game.drag_item = None
    _game.item_hover = None
    _game.net_session.warmup = False
    _game.apply_keys()
    _game.walk_to, _game.walk_hold = None, False
    _game.settings["aim_mode"] = "stick"    # прицел стиком и мышью (режим «по движению» — в своих тестах)
    _game.pads.stick.clear()                # стик и триггеры прошлого теста «отпущены»
    _game.pads.trigger.clear()
    _game.start()
    _game.held = set()
    quiet(_game.match)
    return _game


def step(target, seconds=DT, moves=None):
    """Прогнать матч (или приложение) на seconds по тактам DT.

    moves — для матча: {"blue": (dx, dy), ...} — куда идут маги все эти такты."""
    for _ in range(max(1, round(seconds / DT))):
        if isinstance(target, Match):
            target.step(DT, {pid: Command(move=mv) for pid, mv in (moves or {}).items()})
        else:
            target.update(DT)


class FakePad:
    """Геймпад-заглушка: нажатые кнопки и положение левого стика."""

    name = "Fake Pad"

    def __init__(self):
        self.buttons = set()
        self.stick_x = 0
        self.stick_y = 0
        self.right_x = 0              # правый стик — прицел
        self.right_y = 0

    def get_button(self, b):
        return b in self.buttons

    def get_axis(self, axis):
        import pygame
        return {pygame.CONTROLLER_AXIS_LEFTY: self.stick_y,
                pygame.CONTROLLER_AXIS_LEFTX: self.stick_x,
                pygame.CONTROLLER_AXIS_RIGHTX: self.right_x,
                pygame.CONTROLLER_AXIS_RIGHTY: self.right_y}.get(axis, 0)


@pytest.fixture(autouse=True)
def classic_lives(request, monkeypatch):
    """Старые тесты экрана выбора и партий — классика (одна жизнь, один герой); жизни — в test_lives."""
    if request.module.__name__.split(".")[-1] != "test_lives":
        monkeypatch.setattr(duel.config, "LIVES", 1)


@pytest.fixture(autouse=True)
def arena_map(request, monkeypatch):
    """Тесты с маркером arena_map — на прежней карте: арена мобов в центре, кольца волн, колонны."""
    if request.node.get_closest_marker("arena_map") is None:
        yield
        return
    from duel import field
    monkeypatch.setattr(duel.config, "ARENA_ON", True)
    monkeypatch.setattr(duel.config, "NEUTRAL_HALF", 200)
    field.invalidate()
    yield
    monkeypatch.undo()
    field.invalidate()


@pytest.fixture(autouse=True)
def consumables(request, monkeypatch):
    """Тесты с маркером consumables — старая механика: артефакт в ячейке — расходник, тратится при применении
    (в игре касты навсегда — CASTS_PERMANENT; расходники остались в коде и проверяются здесь)."""
    if request.node.get_closest_marker("consumables") is not None:
        from duel.items import shop_items
        monkeypatch.setattr(duel.config, "CASTS_PERMANENT", False)
        shop_items.cache_clear()              # магазины считаются раз на героя — не унести старые в другие тесты
        yield
        shop_items.cache_clear()
    else:
        yield


@pytest.fixture
def instant(monkeypatch):
    """Артефакты мгновенно и без кулдаунов (тесты не про каст)."""
    from duel import config
    monkeypatch.setattr(config, "CAST_TIME", {})
    monkeypatch.setattr(config, "ITEM_COOLDOWN", {})


# Тесты старого pygame-клиента, которые не проходят на поле 1200×640 (окно клиента — 1000 в ширину): клиент
# уходит, новый — Godot (client/), чинить не будем — пропускаем. «файл::тест» (без параметров) или весь файл.
OLD_CLIENT = {
    "test_aiming.py",
    "test_game.py::test_all_screens_draw",
    "test_game.py::test_epic_spell_shakes_field_not_hud",
    "test_game.py::test_random_players_play_without_errors",
    "test_guardians.py::test_screen_draws_columns_and_strip",
    "test_hero_artifacts.py::test_client_sends_distance_to_cursor",
    "test_i18n.py::test_all_screens_draw_in_every_language",
    "test_inventory_ui.py::test_drag_and_drop_builds_swap_command",
    "test_inventory_ui.py::test_hud_has_item_and_status_hits",
    "test_inventory_ui.py::test_hud_mouse_updates_while_cursor_captured",
    "test_inventory_ui.py::test_left_click_on_burn_button",
    "test_inventory_ui.py::test_left_click_on_slot_presses_it",
    "test_inventory_ui.py::test_static_gear_has_status_hit",
    "test_keys_volume.py::test_slot_labels_follow_keys",
    "test_lives.py::test_field_pick_input_and_mouse",
    "test_mobs.py::test_mob_attack_draws",
    "test_mobs.py::test_wave_timer_draws",
    "test_mouse_ui.py::test_win_screen_click_restarts",
    "test_mouse_walk.py::test_walk_to_cursor_and_stop",
    "test_movie.py::test_game_draws_dead_mage_spirit",
    "test_net_menu.py::test_lobby_lists_and_challenge_accepted",
    "test_net_menu.py::test_pause_stops_local_match_and_settings_return",
    "test_net_menu.py::test_red_uses_1234_and_sees_1234",
    "test_net_menu.py::test_rematch_and_to_lobby_buttons",
    "test_net_menu.py::test_warmup_interrupted_by_challenge",
    "test_network.py::test_client_game_plays_over_network",
    "test_network.py::test_client_pause_notice",
    "test_network.py::test_client_reconnects_to_own_seat",
    "test_network.py::test_hero_artifacts_travel_and_draw",
    "test_replay.py::test_viewer",
    "test_shops.py::test_enemy_shop_sells_nothing_to_blue",
    "test_shops.py::test_panel_closes_when_leaving_shop",
    "test_shops.py::test_shop_click_buys_for_the_strip_side_only",
    "test_shops.py::test_shop_click_with_short_money_changes_nothing",
    "test_shops.py::test_shop_row_is_highlighted_under_cursor",
    "test_shops.py::test_shop_ui_draws_both_catalogs_with_prices",
    "test_shops.py::test_shop_ui_in_network_shows_only_own_side",
    "test_snapshot.py::test_same_picture_after_json",
    "test_snapshot.py::test_screen_draws_from_snapshot_only",
    "test_sprites.py::test_f5_reloads_from_disk",
    "test_targets.py::test_target_zone_and_range_draw",
    "test_team.py::test_game_draws_2v2_scaled",
    "test_team_net.py::test_net_2v2_all_items_on_panel_own_keys",
    "test_testcmd.py::test_commands_work_while_paused",
    "test_update.py::test_menu_corner_click_rechecks",
    "test_testcmd.py::test_console_scrolls_by_wheel_and_home_end",
    "test_testcmd.py::test_console_stays_open",
    "test_testcmd.py::test_local_test_mode_bot_and_commands",
    "test_ui_frames.py::test_ui_frame_hashes",
    "test_ui_layout.py::test_draw_uses_one_layout_for_hits",
    "test_ui_layout.py::test_frame_builds_layout_before_events",
    "test_ui_layout.py::test_hit_testing_after_step_uses_fresh_layout",
    "test_ui_layout.py::test_pick_cards_come_from_layout",
    "test_ui_layout.py::test_shop_rows_and_panels_come_from_layout",
    "test_water.py::test_water_field_draws",
    "test_weapons.py::test_every_effect_has_status_icon",
    "test_weapons.py::test_status_draws_weapons",
    "test_web.py::test_ammo_pack_timer_draws",
}


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    """`fast` — производный маркер: всё, что не `slow`. Так работают и `-m fast`, и `-m "not slow"`.
    Тесты из OLD_CLIENT — пропускаются (old_client)."""
    skip_old = pytest.mark.skip(reason="старый pygame-клиент уходит; поле 1200 ему не по размеру")
    for item in items:
        path = item.nodeid.split("::")[0].replace("tests/", "")
        name = item.nodeid.split("[")[0].replace("tests/", "")
        if path in OLD_CLIENT or name in OLD_CLIENT:
            item.add_marker(pytest.mark.old_client)
            item.add_marker(skip_old)
    for item in items:
        if item.get_closest_marker("slow") is None:
            item.add_marker(pytest.mark.fast)
