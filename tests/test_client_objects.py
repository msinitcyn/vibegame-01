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
