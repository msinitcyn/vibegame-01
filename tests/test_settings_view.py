"""SettingsView/KeysView — состояние настроек и клавиш; Game.state-поля остаются адаптерами."""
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


def test_game_settings_adapters(game, monkeypatch):
    for name, attr in (("settings_page", "page"), ("settings_back", "back"),
                       ("settings_index", "index"), ("main_rows", "main_rows"),
                       ("advanced_rows", "advanced_rows")):
        value = getattr(game.settings_view, attr)
        monkeypatch.setattr(game, name, value)
        assert getattr(game.settings_view, attr) is value, name
        assert name not in game.__dict__, f"{name} завёл вторую копию"


def test_settings_rows_follow_page(game):
    game.settings_page, game.settings_rows = "advanced", game.advanced_rows
    assert game.settings_rows is game.advanced_rows
    game.settings_index = 99
    game.settings_page, game.settings_rows, game.settings_index = "main", game.main_rows, 0
    assert game.settings_rows is game.main_rows and game.settings_index == 0


def test_game_keys_adapters(game, monkeypatch):
    for name, attr in (("keys_tab", "tab"), ("keys_col", "col"), ("keys_row", "row"),
                       ("keys_wait", "wait"), ("keys_msg", "msg")):
        value = getattr(game.keys_view, attr)
        monkeypatch.setattr(game, name, value)
        assert getattr(game.keys_view, attr) is value
        assert name not in game.__dict__, f"{name} завёл вторую копию"
