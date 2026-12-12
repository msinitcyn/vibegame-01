"""Схема протокола v2: документы не устарели, команда такта — из Command, проверка ловит ошибки."""
import json
import subprocess
import sys
from pathlib import Path

from duel.commands import Command
from duel.protocol2 import schema
from duel.wire import NETWORK_FIELDS, WIRE_NAMES, encode_command

ROOT = Path(__file__).resolve().parents[1]


def test_generated_docs_are_fresh():
    r = subprocess.run([sys.executable, "tools/protocol_docs.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_cmd_fields_follow_command():
    cmd = schema.BY_KEY[(schema.C2S, "cmd")]
    names = {f.name for f in cmd.fields} - {"seat"}
    assert names == {WIRE_NAMES.get(n, n) for n in NETWORK_FIELDS}
    msg = {"type": "cmd", "seat": "red", **encode_command(Command(move=(1, 0), fire=True, aim=0.5))}
    assert schema.validate(msg, schema.C2S) == []


def test_validate_reports_missing_and_wrong_types():
    assert schema.validate({"type": "snap", "room": 1, "tick": 5, "key": False}, schema.S2C) == []
    errors = schema.validate({"type": "snap", "room": 1, "tick": "5"}, schema.S2C)
    assert any("tick" in e for e in errors) and any("key" in e for e in errors)
    assert schema.validate({"type": "snap", "room": 1, "tick": True, "key": False}, schema.S2C)   # bool — не int
    assert schema.validate({"type": "nope"}, schema.S2C)
    assert schema.validate({"type": "hello", "proto": 2, "proto2": 1, "x": 1}, schema.C2S) == []   # лишнее — можно


def test_json_schema_lists_every_message():
    data = json.loads((ROOT / "assets/protocol/schema.json").read_text(encoding="utf-8"))
    assert set(data["$defs"]) == {f"{m.direction}_{m.type}" for m in schema.MESSAGES}
    snap = data["$defs"]["s2c_snap"]
    assert set(snap["required"]) == {"type", "room", "tick", "key"}


def test_each_message_described_once_and_v1_client_messages_covered():
    from duel.server.protocol import CLIENT_TO_SERVER, SERVER_TO_CLIENT
    keys = [(m.direction, m.type) for m in schema.MESSAGES]
    assert len(keys) == len(set(keys))
    c2s = {t for d, t in keys if d == schema.C2S}
    s2c = {t for d, t in keys if d == schema.S2C}
    assert CLIENT_TO_SERVER <= c2s                               # всё, что сервер разбирает, описано
    assert SERVER_TO_CLIENT - {"state", "z"} <= s2c              # state v1 в v2 — room_state + static + snap
