"""Роли сервера (--role): свой — только этот компьютер и без поиска в сети, для сети — виден, один на компьютер."""
import socket

import pytest

import duel.server as server


class FakeServer:
    """Вместо настоящего: запомнить, с чем запустили, и сразу «остановиться»."""
    made = []
    private_idle = None
    idle_limit = None

    def __init__(self, port, bot, **kw):
        self.kw = {"port": port, **kw}
        FakeServer.made.append(self)

    def run(self):
        raise KeyboardInterrupt


@pytest.fixture
def fake(monkeypatch):
    FakeServer.made.clear()
    monkeypatch.setattr(server, "Server", FakeServer)
    return FakeServer.made


def _run(tmp_path, *args):
    server.main(["--logs", str(tmp_path), "--db", str(tmp_path / "a.db"), "--content-port", "0", *args])


def test_own_role_is_local_and_hidden(fake, tmp_path):
    _run(tmp_path, "--role", "own", "--port", "0")
    s = fake[-1]
    assert s.kw["host"] == "127.0.0.1" and s.kw["discovery_port"] is None
    assert s.private_idle is not None and s.idle_limit is None      # выходит, когда игра закрылась


def test_lan_role_is_visible_and_idles_out(fake, tmp_path):
    _run(tmp_path, "--role", "lan")
    s = fake[-1]
    assert s.kw["host"] == "0.0.0.0" and s.kw["discovery_port"] is not None
    assert s.idle_limit == server.LAN_IDLE_MIN * 60


def test_explicit_flags_beat_role(fake, tmp_path):
    _run(tmp_path, "--role", "own", "--host", "0.0.0.0")
    assert fake[-1].kw["host"] == "0.0.0.0"


def test_no_role_keeps_old_defaults(fake, tmp_path):
    _run(tmp_path)
    s = fake[-1]
    assert s.kw["host"] == "0.0.0.0" and s.kw["discovery_port"] is not None and s.private_idle is None


def test_second_lan_server_refuses(tmp_path):
    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    port = busy.getsockname()[1]
    try:
        with pytest.raises(SystemExit, match="уже работает"):
            _run(tmp_path, "--role", "lan", "--host", "127.0.0.1", "--port", str(port), "--ws-port", "0",
                 "--no-discovery")
    finally:
        busy.close()
