"""ScreenContext — узкий контекст экрана; первый переведённый экран — crash_ask."""
import pygame

from duel import settings
from duel.screen_context import ScreenContext


def test_context_points_to_state_objects(game):
    ctx = game.context
    assert isinstance(ctx, ScreenContext)
    assert ctx.session is game.session and ctx.app is game.app
    assert ctx.net_session is game.net_session and ctx.play_view is game.play_view
    assert ctx.screen_stack is game.screen_stack
    assert not hasattr(ctx, "game")          # экран не получает весь Game (B3c)
    assert ctx._game is game                 # ссылка только для делегатов внутри контекста


def test_context_button_and_wrap_delegate(game):
    ctx = game.context
    game.hits = []
    ctx.button((100, 100), "OK", lambda: None, w=80)
    assert len(game.hits) == 1 and game.hits[0][0].w == 80
    assert ctx.wrap("a b c", 1000, game.app.font) == ["a b c"]


def test_crash_ask_draws_through_context(game):
    game.state = "crash_ask"
    game.hits = []
    game.draw_crash_ask()                    # делегат -> screen_crash_ask.draw(ctx)
    assert len(game.hits) == 2               # «Да» и «Нет»


def test_crash_ask_answer_uses_app_and_stack(game, monkeypatch):
    monkeypatch.setattr(settings, "save", lambda cfg: None)
    game.state = "crash_ask"
    game.on_key(pygame.KSCAN_Y)              # клавиша через делегат
    assert game.app.settings["crash_reports"] == "yes"
    assert game.state == "menu"

    game.state = "crash_ask"
    game.on_key(pygame.KSCAN_N)
    assert game.app.settings["crash_reports"] == "no"
    assert game.state == "menu"


def test_ui_helpers_live_in_screen_ui(game):
    """hit/hovered/button/wrap вынесены из Game в duel/ui/screen.py (B3c)."""
    from duel.game import Game
    from duel.ui.screen import ScreenUI
    for name in ("hit", "hovered", "button", "wrap"):
        assert not hasattr(Game, name), name
    assert isinstance(game.ui, ScreenUI)
    assert game.hits is game.ui.hits
