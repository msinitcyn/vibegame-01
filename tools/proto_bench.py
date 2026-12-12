"""Протокол v1 против v2 на одних и тех же партиях: трафик и работа клиента.

    .venv/bin/python tools/proto_bench.py                  # 1×1 и 2×2, по 3 партии ботов по 60 с
    .venv/bin/python tools/proto_bench.py --games 5 --seconds 120 --mode 1v1

Партию играют боты (SmartBot, hard) без сервера; на каждой отправке (30 раз в секунду) строим, что ушло бы
зрителю: v1 — сообщение state со снимком целиком, v2 — поток duel/protocol2/stream.py. Байты считаем
сырыми и после zlib (как в duel/net.py: один контекст на соединение, Z_SYNC_FLUSH после сообщения).
Клиент: v1 — разбор JSON, v2 — разбор JSON и применение разности (duel/protocol2/delta.apply).
"""
import argparse
import json
import os
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from duel.brain import SmartBot  # noqa: E402
from duel.commands import Command  # noqa: E402
from duel.match import STEP, Match  # noqa: E402
from duel.protocol2.delta import apply  # noqa: E402
from duel.protocol2.stream import Stream  # noqa: E402
from duel.snapshot import snapshot  # noqa: E402

SEND_EVERY = 2
META = {"game": 1, "phase": "play", "waiting": False, "paused": False, "countdown": None, "hold": None,
        "menus": {}, "pauses": {}, "can_hold": {}, "stats": {}, "seats": [], "spectators": 0,
        "captains": {}, "bot_level": None, "bots": {}, "test_mode": False, "pick": None}


class Wire:
    """Что уходит по одному соединению: байты сырые и сжатые, плюс строки для замера клиента."""

    def __init__(self):
        self.comp = zlib.compressobj(6)
        self.raw = self.packed = 0
        self.lines = []

    def send(self, msg):
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        self.raw += len(data)
        self.packed += len(self.comp.compress(data) + self.comp.flush(zlib.Z_SYNC_FLUSH))
        self.lines.append(data)


def play(seed, mode, seconds):
    m = Match(seed=seed, mode=mode)
    bots = {p.id: SmartBot(m, p.id, "hard", seed + i) for i, p in enumerate(m.players)}
    v1, v2, stream = Wire(), Wire(), Stream()
    meta = dict(META, mode=mode)
    events, tick = [], 0
    while tick * STEP < seconds and not m.winner:
        cmds = {pid: Command(*b.act()) for pid, b in bots.items()}
        events += [list(e) for e in m.step(STEP, cmds)]
        tick += 1
        if tick % SEND_EVERY:
            continue
        snap = json.loads(json.dumps(snapshot(m)))
        v1.send(dict(type="state", room=1, tick=tick, snap=snap, events=events, **meta))
        for msg in stream.messages(1, tick, (1, 1), snap, meta, events):
            v2.send(msg)
        events = []
    return tick * STEP, v1, v2


def client_cost(v1, v2):
    t = time.perf_counter()
    for line in v1.lines:
        json.loads(line)
    t1 = time.perf_counter() - t
    t = time.perf_counter()
    state = None
    for line in v2.lines:
        msg = json.loads(line)
        if msg["type"] == "static":
            state = apply(None, {"static": msg["static"]})
        elif msg["type"] == "snap":
            state = apply(state, msg)
    return t1, time.perf_counter() - t


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--games", type=int, default=3)
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--mode", choices=["1v1", "2v2", "both"], default="both")
    args = ap.parse_args()
    modes = ["1v1", "2v2"] if args.mode == "both" else [args.mode]
    print(f"{'режим':6} {'v1 КБ/с':>9} {'сжато':>7} {'v2 КБ/с':>9} {'сжато':>7} {'выигрыш':>8} "
          f"{'клиент v1':>10} {'клиент v2':>10}")
    for mode in modes:
        total = {"t": 0, "r1": 0, "p1": 0, "r2": 0, "p2": 0, "c1": 0, "c2": 0}
        for g in range(args.games):
            secs, v1, v2 = play(11 + g, mode, args.seconds)
            c1, c2 = client_cost(v1, v2)
            for k, v in (("t", secs), ("r1", v1.raw), ("p1", v1.packed), ("r2", v2.raw), ("p2", v2.packed),
                         ("c1", c1), ("c2", c2)):
                total[k] += v
        s = total["t"]
        print(f"{mode:6} {total['r1'] / s / 1024:9.1f} {total['p1'] / s / 1024:7.1f} "
              f"{total['r2'] / s / 1024:9.1f} {total['p2'] / s / 1024:7.1f} "
              f"{total['p1'] / max(1, total['p2']):7.1f}× "
              f"{total['c1'] / s * 1000:7.2f} мс {total['c2'] / s * 1000:7.2f} мс")
    print("клиент — время Python на секунду партии (разбор v1; разбор и применение v2)")


if __name__ == "__main__":
    main()
