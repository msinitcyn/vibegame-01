"""PlayView — очередь ввода, отсчёт и показ партии; Game отдаёт их через адаптеры."""
from duel.play_view import PlayView


def test_play_view_defaults():
    v = PlayView()
    assert v.pending == {} and v.countdown == 0.0 and v.time_acc == 0.0
    assert v.popups == [] and v.win_time == 0 and v.go_flash == 0.0
    assert v.pick_field == {} and v.death_seen == {}


def test_game_adapters_read_and_write_play_view(game, monkeypatch):
    names = ("pending", "countdown", "time_acc", "popups", "win_time", "go_flash", "pick_field",
             "death_seen")
    for name in names:
        value = getattr(game.play_view, name) or object()
        monkeypatch.setattr(game, name, value)
        assert getattr(game.play_view, name) is value, name
        assert getattr(game, name) is value, name
        assert name not in game.__dict__, f"{name} завёл вторую копию на Game"


def test_restart_resets_play_view(game):
    game.pending = {"blue": "x"}
    game.popups = [["text", 0, 0, 1.0, (0, 0, 0)]]
    game.win_time = 5
    game.time_acc = 1.0
    game.death_seen = {"blue": 1}
    game.restart()
    assert set(game.pending) == {p.id for p in game.match.players}
    assert game.popups == [] and game.win_time == 0 and game.time_acc == 0.0
    assert game.death_seen == {}


def test_countdown_uses_play_view(game):
    game.countdown = 0.01
    assert game.count_down(0.02) is False
    assert game.countdown == 0.0 and game.go_flash > 0
