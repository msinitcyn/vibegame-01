"""NetSession — сеть и лобби в одном объекте; Game оставляет только фасад net."""
import time

from duel.net_session import NetSession


class FakeConn:
    """Соединение-заглушка: входящие сообщения, отправленные и закрытие."""

    def __init__(self, messages=()):
        self.messages = list(messages)
        self.sent = []
        self.closed = False

    def recv(self):
        out, self.messages = self.messages, []
        return out

    def send(self, msg):
        self.sent.append(msg)

    def flush(self):
        pass

    def close(self):
        self.closed = True


def test_net_session_defaults():
    s = NetSession(address="host", net_port=0, discovery_port=None)
    assert s.net is None and s.me is None and s.net_phase == "lobby" and s.net_end == "net.lost"
    assert s.address == "host" and s.net_port == 0 and s.discovery_port is None
    assert s.lobby_players == [] and s.net_seats == {}
    assert s.warmup is False and s.seeking is False


def test_net_session_owns_fields_and_game_has_net_facade(game, monkeypatch):
    names = (
        "me", "net_seats", "net_waiting", "net_phase", "net_paused", "net_hold", "net_menus",
        "net_pauses", "net_can_hold", "net_countdown", "net_room", "net_spectators", "net_test_mode",
        "net_bot_level", "net_bot_levels", "net_addr", "net_token", "net_end", "reconnect_until",
        "menu_sent", "lobby_conn", "lobby_addr", "lobby_server", "lobby_players", "lobby_games",
        "lobby_you", "lobby_index", "lobby_error", "lobby_notice", "lobby_id", "lobby_bots",
        "lobby_levels", "finder", "notice_until", "incoming", "outgoing", "seeking", "address",
        "join_error", "join_pick", "join_touched", "host_server", "net_port", "discovery_port",
        "warmup", "toast",
    )
    assert game.net is game.net_session.net
    for name in names:
        assert not hasattr(game, name), f"Game.{name} всё ещё адаптер"
    monkeypatch.setattr(game.net_session, "warmup", True)
    assert game.net_session.warmup is True


def test_enter_net_fills_net_session(game):
    conn = FakeConn()
    game.enter_net(conn, {"you": "blue", "room": "r1", "token": "tok"}, "127.0.0.1:5555")
    s = game.net_session
    assert s.net is conn and game.net is conn
    assert s.me == "blue" and s.net_room == "r1" and s.net_token == "tok"
    assert s.net_addr == "127.0.0.1:5555"
    assert s.net_phase == "lobby" and s.net_waiting is True and s.net_seats == {}


def test_state_message_updates_net_session(game):
    conn = FakeConn()
    game.enter_net(conn, {"you": "blue", "room": "r1", "token": "tok"})
    msg = {"type": "state", "seats": {"blue": {"name": "A"}}, "spectators": 2, "phase": "play",
           "countdown": 0, "tick": 1, "snap": game.snap, "events": []}
    assert game.on_net_message(msg, time.monotonic()) is None
    assert game.net_session.net_seats == {"blue": {"name": "A"}}
    assert game.net_session.net_phase == "play" and game.net_session.net_spectators == 2


def test_lobby_message_updates_net_session(game):
    conn = FakeConn([{"type": "lobby", "players": [{"id": "blue", "status": "seeking"}],
                      "games": [], "you": "blue", "server": "Srv", "bots": [{"level": "hard"}],
                      "levels": ["hard"], "admin": False}])
    game.net_session.lobby_conn = conn
    game.state = "lobby"
    game.lobby_frame()
    s = game.net_session
    assert s.lobby_players == [{"id": "blue", "status": "seeking"}]
    assert s.lobby_you == "blue" and s.lobby_server == "Srv"
    assert s.lobby_bots == [{"level": "hard"}] and s.lobby_levels == ["hard"]
    assert s.seeking is True


def test_leave_net_resets_net_session(game):
    conn = FakeConn()
    game.enter_net(conn, {"you": "blue", "room": "r1", "token": "tok"})
    game.net_session.incoming = {"from": "blue"}
    game.net_session.warmup = True
    game.leave_net("тест", voluntary=False)
    s = game.net_session
    assert s.net is None and s.lobby_conn is None and s.me is None
    assert s.warmup is False and s.incoming is None and s.outgoing is None
    assert s.seeking is False and s.reconnect_until is None
    assert s.net_waiting is False and s.toast is None
    assert conn.closed
