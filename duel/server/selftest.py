"""Самопроверка сервера без pygame: `python -m duel.server --selftest` (и сборки: `spellgunners-server --selftest`).

Поднимает сервер на свободном порту, собирает и раздаёт пакет содержимого, подключается клиентом
протокола v2, проходит обучение стрельбе (комната-сценарий) и проверяет, что pygame не загружен.
Код выхода 0 — всё работает.
"""
import json
import math
import socket
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from ..net import Conn
from ..protocol2.delta import apply
from ..protocol2.schema import PROTO2


def run(log=print, timeout=30.0):
    from . import Server
    had_pygame = "pygame" in sys.modules         # из тестов pygame уже загружен — тогда не проверяем
    with tempfile.TemporaryDirectory() as tmp:
        srv = Server(port=0, host="127.0.0.1", log=lambda text: None, discovery_port=None,
                     content_dir=Path(tmp) / "content", content_port=0)
        try:
            return _check(srv, log, timeout, had_pygame)
        finally:
            srv.close()


def _check(srv, log, timeout, had_pygame=False):
    conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
    got, state = [], {}
    end = time.monotonic() + timeout

    def pump(cond):
        while time.monotonic() < end:
            srv.step()
            for m in conn.recv():
                got.append(m)
                if m["type"] == "static":
                    state["s"] = apply(None, {"static": m["static"]})
                elif m["type"] == "snap":
                    state["s"] = apply(state.get("s"), m)
            if cond():
                return True
            time.sleep(0.002)
        return False

    conn.send({"type": "hello", "proto": 2, "proto2": PROTO2, "client": "selftest"})
    if not pump(lambda: any(m["type"] == "hello" and m.get("content") for m in got)):
        log("selftest: нет приветствия v2 с пакетом содержимого")
        return 1
    hello = next(m for m in got if m["type"] == "hello" and m.get("content"))
    url = f"http://127.0.0.1:{hello['content_port']}/manifest.json"
    manifest = json.loads(urllib.request.urlopen(url, timeout=5).read())
    if manifest.get("version") != hello["content"]:
        log("selftest: версия пакета в приветствии и в манифесте разные")
        return 1
    log(f"selftest: пакет содержимого {hello['content']}, файлов {len(manifest['files'])}")

    conn.send({"type": "scenario_open", "name": "shooting"})
    if not pump(lambda: state.get("s") and state["s"].get("players")):
        log("selftest: комната-сценарий не прислала снимков")
        return 1

    def shoot():
        s = state["s"]
        me = next((p for p in s["players"] if p["id"] == "blue"), None)
        mobs = s.get("mobs") or []
        if me and mobs:
            t = min(mobs, key=lambda u: math.hypot(u["x"] - me["x"], u["y"] - me["y"]))
            conn.send({"type": "cmd", "aim": math.atan2(t["y"] - me["y"], t["x"] - me["x"]), "fire": True})
        return any(m["type"] == "goal_done" for m in got)

    if not pump(shoot):
        log("selftest: задание обучения не выполнено")
        return 1
    log("selftest: обучение стрельбе пройдено через сервер")
    if "pygame" in sys.modules and not had_pygame:
        log("selftest: сервер загрузил pygame")
        return 1
    log("selftest: ок")
    return 0
