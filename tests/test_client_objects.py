"""A11-2a: места и уход в меню — объекты `Seats`/`Away`, а не примеси `Game`."""
from duel.client_away import Away
from duel.client_seats import Seats
from duel.game import Game


def test_game_has_no_seats_or_away_mixins():
    names = {base.__name__ for base in Game.__mro__}
    assert "SeatsMixin" not in names and "AwayMixin" not in names
    for name in ("connected", "back_to_server", "disconnect", "show_toast", "chat_toast",
                 "background_net", "show_frame", "init_seats", "seat_options", "seat_args",
                 "seats_key", "pick_side", "set_seat", "draw_seats_row", "seat_rects"):
        assert name not in vars(Game), name


def test_objects_are_instances_and_not_the_game(game):
    assert isinstance(game.away, Away) and isinstance(game.seat_ctl, Seats)
    assert not any(value is game for value in vars(game.away).values())
    assert not any(value is game for value in vars(game.seat_ctl).values())


def test_context_exposes_objects(game):
    ctx = game.context
    assert ctx.away is game.away and ctx.seat_ctl is game.seat_ctl


def test_seat_state_lives_in_the_object(game):
    game.open_pick(100)
    assert game.seat_ctl.mode == "1v1"
    assert game.seat_ctl.who["blue"] == "kb:blue"
    for name in ("seat_mode", "seat_who", "seat_open", "seat_opt", "seat_focus",
                 "captain", "seat_who_2v2"):
        assert name not in game.__dict__, name            # второй копии состояния нет


def test_seat_change_resets_pick(game):
    from tests.test_heroes import pick_lineup
    game.open_pick(100)
    ses = game.pick_ctl.session
    pick_lineup(game, "blue", ["frost"])
    assert ses.sides["blue"].stage > 0
    game.seat_ctl.set_seat("red", "bot:hard")             # сменились игроки — выбор сторон заново
    assert ses.sides["blue"].stage == 0


def test_away_disconnect_leaves_net(game):
    game.net_session.toast = {"text": "x"}
    game.away.disconnect()
    assert game.net_session.net is None and game.net_session.toast is None


def test_admin_and_recent_are_objects(game):
    from duel.client_admin import Admin
    from duel.client_recent import Recent
    names = {base.__name__ for base in Game.__mro__}
    assert "AdminMixin" not in names and "RecentMixin" not in names
    assert isinstance(game.admin, Admin) and isinstance(game.recent, Recent)
    assert not any(value is game for value in vars(game.admin).values())
    assert not any(value is game for value in vars(game.recent).values())
    for name in ("admin_build", "admin_upload", "admin_message", "admin_row", "log_admin",
                 "open_admin", "open_recent", "recent_message", "recent_watch", "recent_rows",
                 "recent_wheel"):
        assert name not in vars(Game), name


def test_admin_and_recent_state_lives_in_objects(game):
    game.admin.list, game.admin.index = [], 0
    game.recent.list, game.recent.index = None, 0
    assert game.admin.list == [] and game.admin.index == 0
    assert game.recent.list is None and game.recent.index == 0
    for name in ("admin_list", "admin_index", "admin_back", "admin_uploading", "admin_notice",
                 "recent_list", "recent_index", "recent_mine", "recent_loading", "recent_parts"):
        assert name not in game.__dict__, name


def test_context_exposes_admin_and_recent(game):
    ctx = game.context
    assert ctx.admin is game.admin and ctx.recent is game.recent


def test_addon_screens_are_object(game):
    from duel.client_addons import AddonScreens
    names = {base.__name__ for base in Game.__mro__}
    assert "AddonsMixin" not in names
    assert isinstance(game.addon_screens, AddonScreens)
    assert not any(value is game for value in vars(game.addon_screens).values())
    for name in ("open_addons", "addons_list_rows", "open_addon_screen", "addon_build",
                 "addon_selectable", "addon_current", "addon_fire", "addon_text_click",
                 "addon_text_drag", "addon_selection_text", "addon_copy", "addon_text",
                 "addon_wheel", "addon_click", "addon_label", "mono"):
        assert name not in vars(Game), name


def test_addon_screen_state_lives_in_object(game):
    for name in ("addons_index", "addon_rows", "addon_screen", "addon_index", "addon_scroll",
                 "addon_sel", "addon_sel_anchor", "addon_drag", "addon_text_box",
                 "addon_notice_until", "addon_notice_text"):
        assert name not in game.__dict__, name
    game.addon_screens.list_index = 2
    game.addon_screens.index = 3
    assert game.addon_screens.list_index == 2 and game.addon_screens.index == 3


def test_context_exposes_addon_screens(game):
    assert game.context.addon_screens is game.addon_screens


def test_chat_is_object(game):
    from duel.client_chat import Chat
    names = {base.__name__ for base in Game.__mro__}
    assert "ChatMixin" not in names
    assert isinstance(game.chat, Chat)
    assert not any(value is game for value in vars(game.chat).values())
    for name in ("chat_key_code", "chat_reset", "chat_shown", "menu_console_key", "chat_key",
                 "console_wheel", "chat_send", "chat_type", "chat_command", "chat_system",
                 "chat_received", "draw_chat", "chat_line_images", "can_chat", "can_console",
                 "local_test", "has_bots", "test_context", "test_pids", "test_bot_pids",
                 "test_targets", "test_target_label", "test_mode_on", "test_mode_cmd",
                 "local_bots", "test_give", "test_ammo", "test_hp", "test_money",
                 "test_bot_cmd", "test_send", "console_get", "console_set", "settings_applied",
                 "console_scroll_by", "draw_console", "draw_netstats", "draw_bubbles",
                 "hint_keys"):
        assert name not in vars(Game), name


def test_chat_state_lives_in_object(game):
    for name in ("chat_typing", "chat_text", "chat_swallow", "chat_lines", "console",
                 "console_scroll", "console_hist", "console_hist_i", "show_netstats"):
        assert name not in game.__dict__, name
    game.chat.typing, game.chat.text = True, "привет"
    assert game.chat.typing and game.chat.text == "привет"


def test_context_exposes_chat(game):
    assert game.context.chat is game.chat


def test_net_client_is_object(game):
    from duel.client_net import NetClient
    names = {base.__name__ for base in Game.__mro__}
    assert "NetClientMixin" not in names
    assert isinstance(game.net_client, NetClient)
    assert not any(value is game for value in vars(game.net_client).values())
    for name in ("net_ping", "net_arrivals", "net_stats", "net_captains", "net_mode",
                 "net_heard", "net_log", "net_log_t0", "net_log_next", "net_lost_why",
                 "net_page_hidden", "net_frame_at", "net_pick_focus", "_net_pick_ctl",
                 "_net_pool_sent", "reconnect_tries", "reconnecting", "next_try",
                 "lost_at", "playback"):
        assert name not in game.__dict__, name


def test_net_client_entry_points_delegate(game):
    assert game.watching == game.net_client.watching
    game.net_mode = "2v2"
    game.net_captains = {"blue": "blue"}
    game.net_stats = {"red": {"ping": 41}}
    assert game.net_client.mode == "2v2"
    assert game.net_client.captains == {"blue": "blue"}
    assert game.net_client.stats == {"red": {"ping": 41}}


def test_lobby_is_object(game):
    from duel.client_lobby import Lobby
    names = {base.__name__ for base in Game.__mro__}
    assert "LobbyMixin" not in names
    assert isinstance(game.lobby, Lobby)
    assert not any(value is game for value in vars(game.lobby).values())
    for name in ("lobby_chat", "lobby_typing", "lobby_text", "lobby_swallow",
                 "entry_name", "entry_row", "acc_name", "acc_password", "acc_row",
                 "acc_error", "acc_register", "server_db", "server_info",
                 "warm_acc", "warm_bot", "connecting", "account_user", "account_admin"):
        assert name not in game.__dict__, name


def test_lobby_state_and_entry_points_delegate(game):
    game.entry_name = "Тест"
    assert game.lobby.entry_name == "Тест"
    game.account_user, game.account_admin = "Маша", True
    assert game.lobby.account_user == "Маша" and game.lobby.account_admin is True
    assert game.join_rows()[0] == "public"
    assert game.server_can("chat")           # без сведений о сервере — умеет


def test_held_keeps_identity_for_contexts(game):
    import pygame
    held = game.held
    game.held = set()
    assert game.held is held                   # объекты держат ссылку на тот же set
    game.held |= {pygame.KSCAN_W}
    assert pygame.KSCAN_W in game.lobby.ctx.held
    assert pygame.KSCAN_W in game.chat.ctx.held
    assert pygame.KSCAN_W in game.net_client.ctx.held


def test_menus_is_object(game):
    from duel.client_menus import Menus
    names = {base.__name__ for base in Game.__mro__}
    assert "MenusMixin" not in names
    assert isinstance(game.menus, Menus)
    assert not any(value is game for value in vars(game.menus).values())
    assert game.KEY_ROWS == Menus.KEY_ROWS and game.LAND_COLS == Menus.LAND_COLS


def test_menus_reads_and_writes_game_state(game):
    old = game.menu
    try:
        game.menu = ["help", "settings"]
        assert game.menus.ctx.menu == ["help", "settings"]
        game.menus.ctx.menu_index = 1
        assert game.menu_index == 1
        assert game.menus.base_menu() == game.base_menu()
        assert game.menus.land_items("fire") == game.land_items("fire")
    finally:
        game.menu = old
        game.menu_index = 0


def test_input_is_object(game):
    from duel.client_input import Input
    names = {base.__name__ for base in Game.__mro__}
    assert "InputMixin" not in names
    assert isinstance(game.input, Input)
    assert not any(value is game for value in vars(game.input).values())
    assert game.WALK_ARRIVE == Input.WALK_ARRIVE
    assert game.PAUSE_ROWS == Input.PAUSE_ROWS


def test_input_reads_game_state(game):
    game.ui_mouse = (10, 20)
    assert game.input.ctx.ui_mouse == (10, 20)
    game.input.ctx.mouse_quiet = True
    assert game.mouse_quiet is True
    game.mouse_quiet = False
    game.input.ctx.mouse_quiet = False
