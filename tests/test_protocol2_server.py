"""Протокол v2 на сервере: клиент без правил играет с ботом, его состояние сходится с сервером."""
import json
import socket

from duel.net import Conn
from duel.protocol2 import schema, stream
from tests.test_network import make_server, wait
from tools.proto2_client import Proto2Client, hello_msg


def _record_sent(monkeypatch):
    """Что сервер отправил потоку v2 на каждом такте: {tick: снимок как по проводу}."""
    sent = {}
    orig = stream.Stream.messages

    def messages(self, room, tick, match_key, snap, meta, events):
        if snap is not None:
            sent[tick] = json.loads(json.dumps(snap))
        return orig(self, room, tick, match_key, snap, meta, events)
    monkeypatch.setattr(stream.Stream, "messages", messages)
    return sent


def test_v2_client_plays_bot_game_and_state_matches_server(monkeypatch):
    sent = _record_sent(monkeypatch)
    srv = make_server()
    try:
        conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        client = Proto2Client()
        got = []

        def pump():
            for msg in conn.recv():
                got.append(msg)
                client.handle(msg)
                if msg["type"] == "snap":
                    assert client.state == sent[msg["tick"]], f"такт {msg['tick']}"
            return got

        wait(srv, lambda: any(m["type"] == "hello" for m in pump()))
        conn.send(hello_msg())
        wait(srv, lambda: any(m["type"] == "hello" and m.get("proto") == 2 for m in pump()))
        assert client.hello["proto2"] == schema.PROTO2
        conn.send({"type": "lobby", "name": "v2"})
        conn.send({"type": "bot_game", "level": "normal"})
        wait(srv, lambda: pump() and client.seat is not None)
        conn.send({"type": "ready", "ready": True})
        wait(srv, lambda: pump() and client.room and client.room["phase"] == "play", timeout=10)
        snaps = sum(1 for m in got if m["type"] == "snap")
        wait(srv, lambda: (conn.send(client.command()) or pump())
             and sum(1 for m in got if m["type"] == "snap") > snaps + 150, timeout=20)
        kinds = {m["type"] for m in got}
        assert {"room_state", "static", "snap"} <= kinds and "state" not in kinds      # v1-снимков нет
        assert any(m["type"] == "snap" and not m["key"] for m in got)                  # разности идут
        for m in got:                                                                   # все — по схеме
            assert schema.validate(m, schema.S2C) == [], m["type"]
    finally:
        srv.close()


def test_v1_spectator_keeps_full_state_next_to_v2_player(monkeypatch):
    _record_sent(monkeypatch)
    srv = make_server()
    try:
        v2 = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        client = Proto2Client()
        v2.send(hello_msg())
        v2.send({"type": "lobby", "name": "v2"})
        v2.send({"type": "bot_game", "level": "normal"})
        wait(srv, lambda: [client.handle(m) for m in v2.recv()] and client.seat is not None)
        v1 = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        v1.send({"type": "join", "role": "spectator", "room": srv.room.id})
        old = []
        wait(srv, lambda: old.extend(v1.recv()) or any(m["type"] == "state" for m in old))
        state = next(m for m in old if m["type"] == "state")
        assert "players" in state["snap"] and "obstacles" in state["snap"]           # полный снимок v1
        assert not any(m["type"] in ("snap", "static", "room_state") for m in old)
        assert not client.outdated
    finally:
        srv.close()


def test_client_sees_other_major_version_as_outdated():
    c = Proto2Client()
    c.handle({"type": "hello", "proto": 2, "proto2": schema.PROTO2 + 1, "server": "s", "version": "9", "features": []})
    assert c.outdated


def test_server_serves_content_pack(tmp_path):
    import urllib.error
    import urllib.request
    srv = make_server(content_dir=tmp_path / "content")
    try:
        conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        conn.send(hello_msg())
        got = []
        wait(srv, lambda: got.extend(conn.recv()) or any(m.get("proto") == 2 for m in got))
        hello = next(m for m in got if m.get("proto") == 2)
        assert schema.validate(hello, schema.S2C) == []
        base = f"http://127.0.0.1:{hello['content_port']}/"
        manifest = json.loads(urllib.request.urlopen(base + "manifest.json", timeout=5).read())
        assert manifest["version"] == hello["content"]
        data = json.loads(urllib.request.urlopen(base + "files/content.json?x", timeout=5).read())
        assert "firering" in data["items"]
        icon = next(p for p in manifest["files"] if p.startswith("icons/"))
        assert len(urllib.request.urlopen(base + "files/" + icon, timeout=5).read()) == manifest["files"][icon]["size"]
        for bad in ("files/../manifest.json", "files/duel/net.py", "content.json/../../duel/net.py"):
            try:
                urllib.request.urlopen(base + bad, timeout=5)
                raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == 404
    finally:
        srv.close()


def test_hotseat_one_connection_holds_both_seats():
    srv = make_server()
    try:
        conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        client = Proto2Client()
        got = []

        def pump():
            for m in conn.recv():
                got.append(m)
                client.handle(m)
            return True

        conn.send(hello_msg())
        conn.send({"type": "create", "name": "двое", "seats": ["blue", "red"]})
        wait(srv, lambda: pump() and sum(m["type"] == "seat" for m in got) == 2)
        assert {m["you"] for m in got if m["type"] == "seat"} == {"blue", "red"}
        room = srv.room
        assert room.seats["blue"].conn is room.seats["red"].conn
        for seat in ("blue", "red"):
            conn.send({"type": "ready", "ready": True, "seat": seat})
        wait(srv, lambda: pump() and room.phase == "play" and room.match.match_time > 0.2, timeout=10)
        bx, rx = room.match.blue.x, room.match.red.x
        wait(srv, lambda: (conn.send({"type": "cmd", "seat": "red", "move": [-1, 0]}) or pump())
             and room.match.red.x < rx - 30, timeout=5)
        assert abs(room.match.blue.x - bx) < 1                     # синему команд не слали — стоит
        assert len(room.all_conns()) == 1
        conn.send({"type": "leave"})
        wait(srv, lambda: pump() and all(s.conn is None for s in room.seats.values()))
    finally:
        srv.close()


def _bot_replay(folder, seconds=20.0, seed=3):
    """Записать партию двух ботов, как сервер: logs/replays/<время>-net-bot-<сид>.json.gz."""
    from duel.brain import SmartBot
    from duel.commands import Command
    from duel.match import Match, STEP
    from duel.replay import Recorder
    m = Match(seed=seed, heroes={"blue": "fire", "red": "frost"})
    rec = Recorder(m, "net-bot", room=1, players={"blue": "bot", "red": "bot"})
    bots = {p.id: SmartBot(m, p.id, "hard", seed + i) for i, p in enumerate(m.players)}
    for _ in range(int(seconds / STEP)):
        cmds = {pid: Command(*b.act()) for pid, b in bots.items()}
        rec.tick(cmds)
        m.step(STEP, cmds)
        if m.winner:
            break
    return rec.save(folder, m), m


def test_replay_room_streams_pause_speed_and_seek(tmp_path):
    from duel.server.replay_room import CHECKPOINT_EVERY
    path, played = _bot_replay(tmp_path)
    srv = make_server(dump_dir=tmp_path)
    try:
        conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        client = Proto2Client()
        got = []

        def pump():
            for m in conn.recv():
                got.append(m)
                client.handle(m)
                assert schema.validate(m, schema.S2C) == [], m
            return True

        conn.send(hello_msg())
        conn.send({"type": "replay_open", "name": "nope.json.gz"})
        wait(srv, lambda: pump() and any(m["type"] == "replay_error" for m in got))
        conn.send({"type": "replay_open", "name": path.name})
        wait(srv, lambda: pump() and client.state and client.state["time"] > 1.0, timeout=10)
        room = next(iter(srv.solo_rooms.values()))
        conn.send({"type": "replay_ctl", "speed": 8})
        wait(srv, lambda: pump() and client.state["time"] > CHECKPOINT_EVERY + 3, timeout=10)
        conn.send({"type": "replay_ctl", "seek": 2.0})                     # назад — от точки перемотки
        wait(srv, lambda: pump() and client.state["time"] < 4.0, timeout=10)
        conn.send({"type": "replay_ctl", "pause": True})
        wait(srv, lambda: pump() and client.room.get("paused"))
        t = client.state["time"]
        for _ in range(20):
            srv.step()
        pump()
        assert client.state["time"] == t                                   # на паузе стоит
        conn.send({"type": "replay_ctl", "seek": 999, "pause": False})    # вперёд до конца
        wait(srv, lambda: pump() and client.room["replay"]["done"], timeout=20)
        assert client.state["winner"] == played.winner
        assert abs(client.state["time"] - round(played.match_time, 2)) < 0.05
        conn.send({"type": "leave"})
        wait(srv, lambda: pump() and not srv.solo_rooms)
        assert room.player.done and conn_in_lobby(srv, conn)
    finally:
        srv.close()


def conn_in_lobby(srv, conn):
    return any(c.addr[1] == conn.sock.getsockname()[1] for c in srv.lobby)


def test_replay_of_other_version_is_refused(tmp_path):
    from duel.server.replay_room import ReplayError, check_data
    import pytest
    with pytest.raises(ReplayError, match="version"):
        check_data({"seed": 1, "config": {"BULLET_DAMAGE": "999"}})
    check_data({"seed": 1, "config": {}})


def test_scenario_room_shooting_lesson():
    """Обучение стрельбе через сервер: подсказка, игрок сам сбивает мишени — goal_done и итоговая подсказка."""
    import math
    srv = make_server()
    try:
        conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        client = Proto2Client()
        got = []

        def pump():
            for m in conn.recv():
                got.append(m)
                client.handle(m)
                assert schema.validate(m, schema.S2C) == [], m
            return True

        conn.send(hello_msg())
        conn.send({"type": "scenario_open", "name": "../etc"})
        wait(srv, lambda: pump() and any(m["type"] == "scenario_error" for m in got))
        conn.send({"type": "scenario_open", "name": "shooting"})
        wait(srv, lambda: pump() and client.state and any(m["type"] == "hint" for m in got), timeout=10)
        assert client.room["scenario"]["you"] == "blue"
        assert [m["key"] for m in got if m["type"] == "hint"][0] == "scenario.shooting.aim"

        def shoot():                                   # целимся в ближнюю мишень и жмём выстрел
            pump()
            me = next(p for p in client.state["players"] if p["id"] == "blue")
            mobs = client.state.get("mobs") or []
            if mobs:
                t = min(mobs, key=lambda u: math.hypot(u["x"] - me["x"], u["y"] - me["y"]))
                conn.send({"type": "cmd", "aim": math.atan2(t["y"] - me["y"], t["x"] - me["x"]), "fire": True})
            return any(m["type"] == "goal_done" for m in got)

        wait(srv, shoot, timeout=30)
        wait(srv, lambda: pump() and any(m.get("key") == "scenario.shooting.done" for m in got))
        assert client.room["scenario"]["done"] == ["targets"]
        conn.send({"type": "leave"})
        wait(srv, lambda: pump() and not srv.solo_rooms)
    finally:
        srv.close()


def test_server_selftest_passes():
    from duel.server.selftest import run
    assert run(log=lambda text: None) == 0
