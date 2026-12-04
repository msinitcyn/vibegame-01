"""ScreenStack — текущий экран и история; Game.state остаётся совместимым именем."""
from duel.screen_stack import ScreenStack
from duel.screen_table import SCREENS


def test_stack_replace_push_pop_reset():
    stack = ScreenStack("menu")
    assert stack.name == "menu" and len(stack) == 1
    stack.replace("settings")
    assert stack.name == "settings" and stack.history == ["settings"]
    stack.push("keys")
    assert stack.name == "keys" and stack.history == ["settings", "keys"]
    assert stack.pop() == "settings"
    assert stack.pop() == "menu"              # корень — назад в fallback, а не пусто
    assert len(stack) == 1
    stack.push("help")
    assert stack.reset() == "menu" and stack.history == ["menu"]


def test_stack_current_returns_screen_record():
    stack = ScreenStack("menu")
    assert stack.current() is SCREENS["menu"]
    assert stack.current().draw == "draw_menu"
    stack.replace("play")
    assert stack.current() is None            # партия — не экран таблицы


def test_game_state_is_screen_stack(game):
    assert game.state == "play"                # фикстура начинает партию
    assert "state" not in game.__dict__, "state завёл вторую копию на Game"
    game.state = "help"
    assert game.screen_stack.name == "help" and game.screen_stack.history == ["help"]
    assert game.state == "help"


def test_screen_frame_uses_current_screen(game, monkeypatch):
    called = []
    monkeypatch.setattr(game, "draw_help", lambda: called.append("help"))
    game.state = "help"
    assert game.screen_frame(0) is True
    assert called == ["help"]
    game.state = "play"
    assert game.screen_frame(0) is False      # партию рисует play_frame, не таблица
