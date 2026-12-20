"""Пакет сервера: старые импорты, протокол и контракт сообщений.

Проверяем не поведение комнат (его покрывают сетевые тесты), а разрез кода: имена `duel.server`/
`duel.room` не пропали, `Room` не кодирует JSON, транспорт не знает правил, а сообщения старого
клиента разбираются теми же функциями, что и до A9.
"""
import inspect
from pathlib import Path

import pytest

import duel.room as room
import duel.server as server
from duel.commands import Command
from duel.server import Server, protocol, runner, transport
from duel.server.room import Room, Seat
from duel.wire import decode_buy, decode_command


def test_old_imports_are_same_objects():
    assert server.Server is Server
    assert server.Room is Room and server.Seat is Seat
    assert room.Room is Room and room.Seat is Seat
    assert room.Room.__mro__[1] is runner.RunnerMixin
    assert server.Server.__mro__[1] is server.lobby.LobbyMixin
    assert server.open_fd is transport.open_fd


def test_package_layout_and_launch(tmp_path):
    assert (Path(server.__file__).parent / "protocol.py").is_file()
    assert (Path(server.__file__).parent / "transport.py").is_file()
    assert not (Path(server.__file__).parent.parent / "server.py").exists()
    with pytest.raises(SystemExit) as exit_code:
        server.main(["--help"])
    assert exit_code.value.code == 0


def test_room_does_not_encode_json():
    source = inspect.getsource(Room)
    assert "Conn.encode" not in source
    assert '"type": "state"' not in source
    source = inspect.getsource(transport)
    assert "from ..match" not in source and "from .room" not in source


def test_protocol_message_sets():
    assert {"hello", "rooms", "lobby", "seat", "watch", "state", "chat", "pong", "bye",
            "room_closed", "z"} <= protocol.SERVER_TO_CLIENT
    assert {"cmd", "buy", "join", "create", "ready", "name", "hero", "seat_bot", "switch",
            "pick", "leave", "pause", "resume", "menu", "ping", "chat", "test", "test_mode",
            "net_report", "compress"} <= protocol.CLIENT_TO_SERVER
    assert protocol.kind({"type": "state"}) == "state"
    assert protocol.kind({}) is None and protocol.kind(None) is None


def test_state_has_all_wire_fields():
    msg = protocol.state(
        room=3, tick=10, game=1, phase="play", waiting=False, paused=False, countdown=0,
        hold=None, menus={"blue": False}, pauses={"blue": 2}, can_hold={"blue": True},
        stats={}, seats={}, spectators=0, mode="1v1", captains={"blue": None}, bot_level="normal",
        bots=["easy"], test_mode=False, snap={}, events=[])
    assert list(msg) == ["type", "room", "tick", "game", "phase", "waiting", "paused",
                         "countdown", "hold", "menus", "pauses", "can_hold", "stats", "seats",
                         "spectators", "mode", "captains", "bot_level", "bots", "test_mode",
                         "snap", "events", "pick", "open", "queue"]


def test_protocol_builders_keep_old_shape():
    assert protocol.hello(19, "Дом", "id", "0.8.1", ("chat",)) == {
        "type": "hello", "proto": 19, "role": "lobby", "server": "Дом", "id": "id",
        "version": "0.8.1", "features": ["chat"]}
    assert protocol.seat(3, "blue", "tok") == {"type": "seat", "room": 3, "you": "blue", "token": "tok"}
    assert protocol.watch(3) == {"type": "watch", "room": 3}
    assert protocol.full() == {"type": "full"}
    assert protocol.full("rooms") == {"type": "full", "why": "rooms"}
    assert protocol.pong(1.5) == {"type": "pong", "t": 1.5}
    assert protocol.chat("blue", "Маша", "привет") == {
        "type": "chat", "from": "blue", "name": "Маша", "text": "привет"}
    assert protocol.auth_logout() == {"type": "auth", "ok": True, "user": None, "admin": False}
    assert protocol.room_closed("left") == {"type": "room_closed", "why": "left"}


def test_old_client_messages_decode_as_before():
    """Запись старого клиента: формат cmd/buy не менялся, кодек отдаёт те же поля."""
    msg = {"type": "cmd", "move": [1, -1], "fire": True, "melee": False, "slot": 2,
           "aim": 1.5, "reach": 120, "pick": "fire", "swap": [0, 1]}
    cmd = decode_command(msg, Command())
    assert isinstance(cmd, Command)
    assert cmd.move == (1, -1) and cmd.fire and not cmd.melee
    assert cmd.use_slot == 2 and cmd.aim == 1.5 and cmd.reach == 120
    assert cmd.pick == "fire" and cmd.swap == (0, 1)
    assert decode_buy("shield") == "shield"
    assert decode_buy(5) is None
    for kind in ("join", "seat_bot", "switch", "ready", "pause", "resume", "name", "hero",
                 "hero", "menu", "ping", "chat", "test_mode", "test", "net_report", "leave"):
        assert protocol.kind({"type": kind}) == kind


def test_old_module_constant_patch_reaches_new_module(monkeypatch):
    monkeypatch.setattr(room, "STATS_LOG_EVERY", 1)
    assert runner.STATS_LOG_EVERY == 1
    monkeypatch.setattr(server, "MAX_REGS", 1)
    assert server.lobby.MAX_REGS == 1
    monkeypatch.setattr(server, "JOIN_WAIT", 0.3)
    assert Server.read_lobby.__globals__["JOIN_WAIT"] == 0.3
