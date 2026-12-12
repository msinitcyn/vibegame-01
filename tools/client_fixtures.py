"""Образцы для тестов клиента на Godot (client/tests/fixtures): поток протокола v2 и настоящие снимки.

    .venv/bin/python tools/client_fixtures.py          # пересоздать stream_1v1.jsonl.gz и stream_2v2.jsonl.gz

Партия ботов идёт без сервера; на каждой отправке пишем сообщения потока (duel/protocol2/stream.py) строками
{"msg": ...}, а раз в EXPECT_EVERY отправок — {"expect": полный снимок} (статика + живая часть, после JSON).
Тест клиента применяет сообщения своим delta.gd и сверяет состояние с expect — так Python и GDScript собирают
одно и то же. Пересоздавать после изменений снимка или протокола.
"""
import gzip
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from duel.brain import SmartBot  # noqa: E402
from duel.commands import Command  # noqa: E402
from duel.match import STEP, Match  # noqa: E402
from duel.protocol2.stream import Stream  # noqa: E402
from duel.snapshot import snapshot  # noqa: E402

OUT = ROOT / "client" / "tests" / "fixtures"
SEND_EVERY = 2
EXPECT_EVERY = 7                  # не кратно опорным (30): проверяем и на разностях
META = {"game": 1, "phase": "play", "mode": "1v1"}


def record(mode, seed, seconds):
    m = Match(seed=seed, mode=mode)
    bots = {p.id: SmartBot(m, p.id, "hard", seed + i) for i, p in enumerate(m.players)}
    stream, lines, events, tick, sends = Stream(), [], [], 0, 0
    while tick * STEP < seconds and not m.winner:
        cmds = {pid: Command(*b.act()) for pid, b in bots.items()}
        events += [list(e) for e in m.step(STEP, cmds)]
        tick += 1
        if tick % SEND_EVERY:
            continue
        snap = json.loads(json.dumps(snapshot(m)))
        for msg in stream.messages(1, tick, (1, 1), snap, dict(META, mode=mode), events):
            lines.append({"msg": msg})
        events = []
        sends += 1
        if sends % EXPECT_EVERY == 0:
            lines.append({"expect": snap})
    return lines


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for mode, seed, seconds in (("1v1", 5, 40.0), ("2v2", 6, 25.0)):
        lines = record(mode, seed, seconds)
        path = OUT / f"stream_{mode}.jsonl.gz"
        with gzip.open(path, "wt", encoding="utf-8", compresslevel=9) as f:
            for x in lines:
                f.write(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n")
        print(f"{path.relative_to(ROOT)}: {len(lines)} строк, {path.stat().st_size // 1024} КБ")


if __name__ == "__main__":
    main()
