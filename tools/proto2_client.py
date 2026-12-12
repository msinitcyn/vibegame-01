"""Тестовый клиент протокола v2 без экрана: входит, играет с ботом сервера, собирает состояние из потока.

    python tools/proto2_client.py [адрес[:порт]] [--level hard] [--seconds 60]

Правил игры не знает: состояние — только из static и snap (duel/protocol2/delta.py), команды —
простые: идёт к сопернику и стреляет в него. В конце печатает трафик и число сообщений.
"""
import argparse
import math
import os
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from duel.protocol2.delta import apply  # noqa: E402
from duel.protocol2.schema import PROTO2  # noqa: E402


class Proto2Client:
    """Состояние клиента v2 по сообщениям сервера (сеть — снаружи: handle(msg) на каждое)."""

    def __init__(self):
        self.hello = None
        self.outdated = False         # сервер другой основной версии v2 — «обновите игру»
        self.room = None
        self.seat = None
        self.state = None             # собранный снимок (статика + изменяемое)
        self.tick = None
        self.events = []
        self.counts = {}

    def handle(self, msg):
        t = msg.get("type")
        self.counts[t] = self.counts.get(t, 0) + 1
        if t == "hello":
            self.hello = msg
            if msg.get("proto") == 2:
                self.outdated = msg.get("proto2") != PROTO2
        elif t == "seat":
            self.seat = msg.get("you")
        elif t == "room_state":
            self.room = msg
        elif t == "static":
            self.state = apply(self.state, msg)
        elif t == "snap":
            self.state = apply(self.state, msg)
            self.tick = msg["tick"]
            self.events += msg.get("events", [])

    def command(self):
        """Идти к сопернику, целиться и стрелять (без правил — только по снимку)."""
        if not self.state or not self.seat:
            return {"type": "cmd", "move": [0, 0]}
        players = {p["id"]: p for p in self.state.get("players", [])}
        me = players.get(self.seat)
        foes = [p for pid, p in players.items() if pid != self.seat and p.get("dead") is None]
        if me is None or not foes:
            return {"type": "cmd", "move": [0, 0]}
        foe = min(foes, key=lambda p: math.hypot(p["x"] - me["x"], p["y"] - me["y"]))
        dx, dy = foe["x"] - me["x"], foe["y"] - me["y"]
        far = math.hypot(dx, dy) > 250
        return {"type": "cmd", "seat": self.seat, "aim": math.atan2(dy, dx), "fire": True,
                "move": [(dx > 0) - (dx < 0), (dy > 0) - (dy < 0)] if far else [0, 0]}


def hello_msg():
    return {"type": "hello", "proto": 2, "proto2": PROTO2, "client": "proto2_client"}


def main():
    from duel.net import Conn, PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("addr", nargs="?", default=f"127.0.0.1:{PORT}")
    ap.add_argument("--level", default="hard")
    ap.add_argument("--seconds", type=float, default=60)
    a = ap.parse_args()
    host, _, port = a.addr.partition(":")
    conn = Conn(socket.create_connection((host, int(port or PORT))))
    conn.send(hello_msg())
    conn.send({"type": "compress"})
    conn.send({"type": "lobby", "name": "proto2"})
    conn.send({"type": "bot_game", "level": a.level})
    client = Proto2Client()
    start = time.monotonic()
    while time.monotonic() - start < a.seconds:
        for msg in conn.recv():
            client.handle(msg)
            if msg.get("type") == "room_state" and msg.get("phase") == "lobby" and client.seat:
                conn.send({"type": "ready", "ready": True})
        if client.room and client.room.get("phase") == "play":
            conn.send(client.command())
        if client.state and client.state.get("winner"):
            break
        time.sleep(1 / 30)
    took = time.monotonic() - start
    got = getattr(conn, "bytes_in", None)
    print(f"{took:.0f} с, сообщения: {client.counts}, победитель: {(client.state or {}).get('winner')}"
          + (f", трафик {got / took / 1024:.1f} КБ/с" if got else ""))
    conn.close()


if __name__ == "__main__":
    main()
