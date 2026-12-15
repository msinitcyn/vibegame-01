"""Вырезать отрезок повтора партии в готовые кадры — для боя в ролике (duel/movie_title.py, "battle": {"clip": …}).

    python tools/replay_clip.py ПОВТОР.json.gz НАЧАЛО ДЛИНА assets/movies/intro/battle-start.clip.json.gz

Повтор хранит команды игроков, а не картинку: на других правилах он расходится. Поэтому отрезок пишется
снимками поля (duel/snapshot.py) и событиями — 30 кадров в секунду; дальше правила ему не важны. Запускать
кодом той версии, на которой партию играли (папка с кодом — первой в PYTHONPATH), например:

    git archive v0.16.3 | tar -x -C /tmp/v0163
    PYTHONPATH=/tmp/v0163 .venv/bin/python tools/replay_clip.py …

Начало и длина — секунды партии. Проверка: итог прогона совпал с записанным (replay.check), иначе — отказ.
"""
import gzip
import json
import sys


def main(argv):
    if len(argv) != 4:
        print(__doc__)
        return 2
    path, start, length, out = argv[0], float(argv[1]), float(argv[2]), argv[3]
    from duel import replay
    from duel.match import STEP
    from duel.protocol2.record import _jsonable
    from duel.snapshot import snapshot
    ok, text = replay.check(path)
    if not ok:
        print("повтор на этом коде расходится:", text)
        return 1
    player = replay.Player(replay.load(path))
    fps = 30
    per = round(1 / STEP / fps)                    # тактов на кадр (60 / 30 = 2)
    first = round(start / STEP)
    last = round((start + length) / STEP)
    frames, events = [], []
    while not player.done and player.n < last:
        ev = player.step() or []
        if player.n <= first:
            continue
        events += ev
        if (player.n - first) % per == 0:
            m = player.match
            snap = snapshot(m)
            snap["heroes"] = {p.id: p.hero for p in m.players}
            frames.append({"snap": _jsonable(snap), "events": _jsonable(events)})
            events = []
    player.close()
    clip = {"fps": fps, "source": path.rsplit("/", 1)[-1], "start": start, "frames": frames}
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(clip, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{out}: кадров {len(frames)}, {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
