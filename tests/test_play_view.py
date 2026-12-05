"""PlayView — очередь ввода, отсчёт и показ партии; Game оставляет только фасад countdown."""
from duel.play_view import PlayView


def test_play_view_defaults():
    v = PlayView()
    assert v.pending == {} and v.countdown == 0.0 and v.time_acc == 0.0
    assert v.popups == [] and v.win_time == 0 and v.go_flash == 0.0
    assert v.pick_field == {} and v.death_seen == {}


def test_play_view_owns_state_and_game_has_countdown_facade(game, monkeypatch):
    for name in ("pending", "time_acc", "popups", "win_time", "go_flash", "pick_field", "death_seen"):
        assert not hasattr(game, name), f"Game.{name} всё ещё адаптер"
    assert game.countdown is game.play_view.countdown
    monkeypatch.setattr(game, "countdown", 2.5)
    assert game.play_view.countdown == 2.5


def test_restart_resets_play_view(game):
    game.play_view.pending = {"blue": "x"}
    game.play_view.popups = [["text", 0, 0, 1.0, (0, 0, 0)]]
    game.play_view.win_time = 5
    game.play_view.time_acc = 1.0
    game.play_view.death_seen = {"blue": 1}
    game.restart()
    assert set(game.play_view.pending) == {p.id for p in game.match.players}
    assert game.play_view.popups == [] and game.play_view.win_time == 0 and game.play_view.time_acc == 0.0
    assert game.play_view.death_seen == {}


def test_countdown_uses_play_view(game):
    game.countdown = 0.01
    assert game.count_down(0.02) is False
    assert game.countdown == 0.0 and game.play_view.go_flash > 0
