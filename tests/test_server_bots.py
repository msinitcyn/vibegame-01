"""Боты сервера: админ papanja, загрузка сетей кусками и выбор бота в комнате."""
import base64
import json
import socket

from duel.ai_env import AiBot, input_names
from duel.ai_policy import random_weights
from duel.net import Conn
from duel.server import BOT_CHUNK, ADMIN_NAME
from tests.test_network import make_server, wait


def connect(srv):
    conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
    msgs = []
    wait(srv, lambda: msgs.extend(conn.recv()) or any(m["type"] == "hello" for m in msgs))
    return conn, msgs


def auth(srv, conn, kind, **kw):
    conn.send({"type": kind, **kw})
    got = []
    wait(srv, lambda: got.extend(conn.recv()) or any(m["type"] == "auth" for m in got))
    return next(m for m in got if m["type"] == "auth")


def upload(srv, conn, name, raw):
    b64 = base64.b64encode(raw).decode()
    parts = [b64[i:i + BOT_CHUNK] for i in range(0, len(b64), BOT_CHUNK)]
    for i, part in enumerate(parts):
        conn.send({"type": "bot_upload", "name": name, "i": i, "n": len(parts), "data": part})
    got = []
    wait(srv, lambda: got.extend(conn.recv()) or
         any(m["type"] in ("bot_uploaded", "bot_error") for m in got))
    return next(m for m in got if m["type"] in ("bot_uploaded", "bot_error"))


def network(name="test-net"):
    data = random_weights(*input_names(), hidden=(8,), option_hidden=(4,), joint=(4,))
    data["name"] = name
    return json.dumps(data).encode()


def test_admin_account_created_and_auth_flag(tmp_path):
    srv = make_server(bots_dir=tmp_path / "bots", admin_password="admin123")
    try:
        assert srv.accounts.taken(ADMIN_NAME)
        conn, _ = connect(srv)
        r = auth(srv, conn, "login", name=ADMIN_NAME, password="admin123")
        assert r["ok"] and r["user"] == ADMIN_NAME and r["admin"] is True
        conn.send({"type": "lobby", "name": ADMIN_NAME})
        got = []
        wait(srv, lambda: got.extend(conn.recv()) or any(m["type"] == "lobby" for m in got))
        assert next(m for m in got if m["type"] == "lobby")["admin"] is True
    finally:
        srv.close()


def test_upload_list_and_delete_bot(tmp_path):
    srv = make_server(bots_dir=tmp_path / "bots", admin_password="admin123")
    try:
        conn, _ = connect(srv)
        assert auth(srv, conn, "login", name=ADMIN_NAME, password="admin123")["admin"]
        raw = network()
        assert upload(srv, conn, "test-net", raw)["type"] == "bot_uploaded"
        assert (tmp_path / "bots" / "test-net.json").read_bytes() == raw
        assert [b["name"] for b in srv.bots_info()] == ["test-net"]
        assert "ai:test-net" in srv.bot_levels()
        conn.send({"type": "bot_delete", "name": "test-net"})
        got = []
        wait(srv, lambda: got.extend(conn.recv()) or any(m["type"] == "bot_deleted" for m in got))
        assert not (tmp_path / "bots" / "test-net.json").exists() and srv.bots_info() == []
    finally:
        srv.close()


def test_bad_network_rejected(tmp_path):
    srv = make_server(bots_dir=tmp_path / "bots", admin_password="admin123")
    try:
        conn, _ = connect(srv)
        auth(srv, conn, "login", name=ADMIN_NAME, password="admin123")
        res = upload(srv, conn, "broken", b"{}")
        assert res["type"] == "bot_error" and res["error"] == "format"
        assert not (tmp_path / "bots" / "broken.json").exists()
    finally:
        srv.close()


def test_non_admin_cannot_upload(tmp_path):
    srv = make_server(bots_dir=tmp_path / "bots", admin_password="admin123")
    try:
        conn, _ = connect(srv)
        assert auth(srv, conn, "register", name="Маша", password="1234")["admin"] is False
        res = upload(srv, conn, "test-net", network())
        assert res["type"] == "bot_error" and res["error"] == "admin"
        assert not (tmp_path / "bots" / "test-net.json").exists()
    finally:
        srv.close()


def test_bot_game_uses_uploaded_network_and_changes_level(tmp_path):
    srv = make_server(bots_dir=tmp_path / "bots", admin_password="admin123")
    try:
        conn, _ = connect(srv)
        auth(srv, conn, "login", name=ADMIN_NAME, password="admin123")
        assert upload(srv, conn, "test-net", network())["type"] == "bot_uploaded"
        conn.send({"type": "lobby", "name": ADMIN_NAME})
        wait(srv, lambda: srv.lobby and getattr(srv.lobby[0], "member", None) is not None)
        conn.send({"type": "bot_game", "level": "ai:test-net"})
        got = []
        wait(srv, lambda: got.extend(conn.recv()) or any(m["type"] == "seat" for m in got))
        assert srv.room.bot_level == "ai:test-net"
        assert isinstance(srv.room.bots["red"], AiBot)
        conn.send({"type": "bot_level", "level": "hard"})
        wait(srv, lambda: srv.room.bot_level == "hard")
        assert not isinstance(srv.room.bots["red"], AiBot)
    finally:
        srv.close()
