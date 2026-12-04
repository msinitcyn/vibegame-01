"""Session — партия без окна: матч, снимок, пауза, повтор; адаптеры Game на месте."""
from duel.commands import Command
from duel.match import Match, STEP
from duel.replay import Player as ReplayPlayer, Recorder
from duel.session import Session
from duel.snapshot import snapshot


def fresh_match():
    """Матч без случайных пачек патронов и волн — как в conftest."""
    m = Match(seed=0)
    m.ammo_timer = {p: 1e9 for p in m.players}
    m.next_wave = 1e9
    return m


def test_empty_session_has_no_match():
    s = Session()
    assert s.match is None and s.snap == {}
    assert s.paused is False
    assert s.replay is None and s.recorder is None and s.rec_match is None


def test_attach_takes_snapshot_immediately():
    m = fresh_match()
    s = Session()
    assert s.attach(m) is m
    assert s.match is m
    assert s.snap == snapshot(m)
    assert s.snap["players"], "снимок снят с матча, а не пустой"


def test_refresh_after_step_replaces_snapshot():
    m = fresh_match()
    s = Session(m)
    before = s.snap
    events = s.step({p.id: Command() for p in m.players}, STEP)
    assert isinstance(events, list)
    assert s.snap is not before
    assert s.snap["time"] > before["time"]


def test_pause_and_replay_live_in_session(game):
    assert game.paused is False
    game.paused = True
    assert game.session.paused is True

    m = Match(seed=5)
    rec = Recorder(m, "test")
    for _ in range(5):
        rec.tick({})
        m.step(STEP, {})
    try:
        game.start_replay(rec.data(m))
        assert isinstance(game.replay, ReplayPlayer)
        assert game.session.replay is game.replay
        assert game.session.match is game.replay.match
    finally:
        game.replay = None
        game.start()


def test_game_adapters_read_and_write_session(game, monkeypatch):
    """Каждое поле партии на Game — свойство, а не вторая копия в __dict__."""
    values = {
        "match": fresh_match(),
        "snap": {"winner": None},
        "paused": True,
        "replay": None,
        "replay_speed": 2.0,
        "replay_paused": True,
        "replay_acc": 0.5,
        "replay_back": "replays",
        "recorder": object(),
        "rec_match": object(),
    }
    for name, value in values.items():
        monkeypatch.setattr(game, name, value)
        assert getattr(game.session, name) is value, name
        assert getattr(game, name) is value, name
        assert name not in game.__dict__, f"{name} завёл вторую копию на Game"


def test_game_refresh_snap_goes_through_session(game):
    game.session.snap = {}
    game.refresh_snap()
    assert game.snap is game.session.snap
    assert game.snap["players"]


def test_game_update_calls_session_step(game, monkeypatch):
    calls = []
    real = game.session.step

    def spy(commands, dt):
        calls.append(dt)
        return real(commands, dt)

    monkeypatch.setattr(game.session, "step", spy)
    game.update(STEP)
    assert calls == [STEP]
