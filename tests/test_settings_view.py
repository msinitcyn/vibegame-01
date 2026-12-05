"""SettingsView/KeysView — единственное место состояния настроек и клавиш (A11-1)."""
from duel.settings_view import KeysView, SettingsView


def test_settings_view_defaults_and_rows():
    v = SettingsView(["lang", "back"], ["replays", "back"])
    assert v.page == "main" and v.rows == ["lang", "back"]
    v.page = "advanced"
    assert v.rows == ["replays", "back"]
    v.index = 3
    assert v.index == 3


def test_keys_view_defaults():
    v = KeysView()
    assert v.tab == "hotseat" and v.col == v.row == 0
    assert v.wait is None and v.msg is None


def test_game_has_no_settings_adapters(game):
    for name in ("settings_page", "settings_back", "settings_index", "main_rows", "advanced_rows",
                 "settings_rows"):
        assert not hasattr(game, name), f"Game.{name} всё ещё адаптер"
    assert game.settings_view.page == "main"


def test_settings_rows_follow_page(game):
    game.settings_view.page = "advanced"
    assert game.settings_view.rows is game.settings_view.advanced_rows
    game.settings_view.index = 99
    game.settings_view.page, game.settings_view.index = "main", 0
    assert game.settings_view.rows is game.settings_view.main_rows and game.settings_view.index == 0


def test_game_has_no_keys_adapters(game):
    for name in ("keys_tab", "keys_col", "keys_row", "keys_wait", "keys_msg"):
        assert not hasattr(game, name), f"Game.{name} всё ещё адаптер"
    assert game.keys_view.tab == "hotseat"
