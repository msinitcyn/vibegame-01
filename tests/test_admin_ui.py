"""Админ-меню клиента: список сетей, отправка кусками и пункт только для админа."""
import base64
import json

from duel import ai_policy
from duel.ai_env import input_names
from duel.ai_policy import random_weights


class FakeConn:
    def __init__(self):
        self.sent, self.closed = [], False

    def send(self, msg):
        self.sent.append(msg)

    def flush(self):
        pass

    def close(self):
        self.closed = True


def test_admin_menu_only_for_admin(game):
    game.net_session.lobby_conn, game.account_admin = FakeConn(), False
    game.sync_menu()
    assert "admin" not in game.menu
    game.account_admin = True
    game.sync_menu()
    assert "admin" in game.menu
    game.menu_index = game.menu.index("admin")
    game.menu_select()
    assert game.state == "admin" and game.net_session.lobby_conn.sent[-1]["type"] == "admin_bots"


def test_admin_upload_sends_chunks_and_updates_list(game, tmp_path, monkeypatch):
    monkeypatch.setattr(ai_policy, "AI_DIR", tmp_path)
    data = random_weights(*input_names(), hidden=(8,), option_hidden=(4,), joint=(4,))
    raw = json.dumps(data).encode()
    (tmp_path / "net.json").write_bytes(raw)
    game.net_session.lobby_conn, game.account_admin = FakeConn(), True
    game.net_session.lobby_bots = [{"name": "net", "size": 0}]
    game.admin.build()
    assert game.admin.list[0] == {"name": "net", "local": True, "server": True, "size": 0}
    game.admin.upload()
    sent = game.net_session.lobby_conn.sent
    assert sent and all(m["type"] == "bot_upload" for m in sent)
    body = base64.b64decode("".join(m["data"] for m in sent))
    assert body == raw
    assert sent[0]["n"] == len(sent)
    game.admin.message({"type": "bot_uploaded", "name": "net"})
    assert "net" in game.admin.notice
    game.admin.message({"type": "bots", "list": [{"name": "server-net", "size": 10}],
                        "levels": ["easy", "normal", "hard", "ai:server-net"]})
    assert any(r["name"] == "server-net" and r["server"] and not r["local"] for r in game.admin.list)
