"""App — окно, звук, настройки, шрифты и цикл; Game оставляет только фасад settings."""
import asyncio

from duel.app import App


def test_app_owns_window_state_and_game_has_settings_facade(game, monkeypatch):
    for name in ("audio", "screen", "fullscreen", "updater", "clock", "font", "measure_font",
                 "small", "tiny", "tiny_text", "big"):
        assert not hasattr(game, name), f"Game.{name} всё ещё адаптер"
    assert game.settings is game.app.settings
    monkeypatch.setattr(game.app, "fullscreen", False)
    assert game.app.fullscreen is False
    monkeypatch.setattr(game.app, "settings", {"lang": "en"})
    assert game.settings == {"lang": "en"}


def test_app_run_calls_frame_until_false(game):
    calls = []

    def frame():
        calls.append(len(calls))
        return len(calls) < 3

    game.app.run(frame)
    assert calls == [0, 1, 2]


def test_app_run_web_yields_between_frames(game):
    calls = []

    async def go():
        await game.app.run_web(lambda: calls.append(1) or len(calls) < 2)

    asyncio.run(go())
    assert calls == [1, 1]


def test_game_run_delegates_to_app(game, monkeypatch):
    seen = []
    monkeypatch.setattr(game, "start_update_check", lambda: None)
    monkeypatch.setattr(game.app, "run", lambda frame: seen.append(frame))
    game.run()
    assert seen == [game.frame]


def test_app_is_created_by_game(game):
    assert isinstance(game.app, App)
    assert game.app.screen is not None and game.app.clock is not None

