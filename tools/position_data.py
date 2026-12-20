"""Сбор данных для оценщика положения: партии бот против бота, снимки положения с итогом партии.

    .venv/bin/python tools/position_data.py --name v1 --games 4000            # ночью: все ядра, кроме одного
    .venv/bin/python tools/position_data.py --name v1 --games 100 --workers 2 # пробно

Партии — боты на правилах (duel/brain.py) друг против друга: уровни, стратегии и герои — вперемешку, стороны —
случайно. Раз в EVAL_SNAPSHOT_EVERY секунд партии — снимок: входы оценщика глазами синего и глазами красного
(duel/position.py, pair_inputs). Когда партия кончилась, всем её снимкам ставится метка: выиграл ли синий.

Пишет ai_runs/position/<name>/data-<время>-<n>.npz (a, b — входы, float16; y — победа синего; t — время партии;
game — номер партии; heroes — «синий-красный») и names.json — имена входов. Повторный запуск с тем же --name
дописывает новые файлы (данные копятся). Ctrl+C — сохраняет уже сыгранное и выходит.
--minutes — квант (сервис обучения, tools/ai_service.py): по истечении — сохраняет сыгранное и выходит
(начатые партии теряются).
"""
import argparse
import json
import os
import random
import signal
import sys
import time
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from duel.config import AI_MAX_TIME, EVAL_SNAPSHOT_EVERY, LEVELS, STRATEGIES  # noqa: E402
from duel.heroes import PLAYABLE_HEROES  # noqa: E402

OUT = ROOT / "ai_runs" / "position"
CHUNK = 50                                   # партий в одном файле


def play(job):
    """Одна партия: [(вход глазами синего, глазами красного, t)], выиграл ли синий, длина."""
    from duel.ai_env import outcome
    from duel.brain import SmartBot
    from duel.commands import Command
    from duel.match import STEP, Match
    from duel.position import MageView, SharedView, pair_inputs
    rng = random.Random(job["seed"])
    heroes = {"blue": rng.choice(job["heroes"]), "red": rng.choice(job["heroes"])}
    m = Match(seed=job["seed"], heroes=heroes)
    bots = {pid: SmartBot(m, pid, rng.choice(job["levels"]), job["seed"] * 7 + k, strategy=rng.choice(job["strategies"]))
            for k, pid in enumerate(("blue", "red"))}
    snaps, next_at = [], 0.0
    for _ in range(int(job["max_time"] / STEP)):
        if m.match_time >= next_at:
            next_at += job["every"]
            a, b = pair_inputs(MageView.of(m, m.blue), MageView.of(m, m.red), SharedView.of(m))
            snaps.append((a, b, m.match_time))
        m.step(STEP, {pid: Command(*bot.act()) for pid, bot in bots.items()})
        if m.winner:
            break
    return snaps, outcome(m, "blue") == "win", m.match_time, f"{heroes['blue']}-{heroes['red']}"


def _init():
    signal.signal(signal.SIGINT, signal.SIG_IGN)   # Ctrl+C — главному: он сохранит сыгранное
    try:
        os.nice(10)
    except (AttributeError, OSError):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default="v1", help="папка данных: ai_runs/position/<name>")
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--levels", default=",".join(LEVELS), help="уровни ботов через запятую (вперемешку)")
    ap.add_argument("--strategies", default=",".join(STRATEGIES), help="стратегии через запятую (вперемешку)")
    ap.add_argument("--heroes", default=",".join(PLAYABLE_HEROES))
    ap.add_argument("--every", type=float, default=EVAL_SNAPSHOT_EVERY, help="снимок раз в столько секунд партии")
    ap.add_argument("--max-time", type=float, default=AI_MAX_TIME)
    ap.add_argument("--seed", type=int, default=None, help="начальное зерно (по умолчанию — от времени)")
    ap.add_argument("--minutes", type=float, default=0, help="не дольше стольких минут (0 — пока не сыграно --games)")
    a = ap.parse_args()

    from duel.position import input_names
    out = OUT / a.name
    out.mkdir(parents=True, exist_ok=True)
    names = input_names()
    names_file = out / "names.json"
    if names_file.exists() and json.loads(names_file.read_text(encoding="utf-8")) != names:
        sys.exit(f"{out}: входы оценщика изменились с прошлого сбора — новое --name (или удалите папку)")
    names_file.write_text(json.dumps(names), encoding="utf-8")
    seed0 = a.seed if a.seed is not None else int(time.time()) % 1_000_000 * 1000
    jobs = [{"seed": seed0 + i, "levels": a.levels.split(","), "strategies": a.strategies.split(","),
             "heroes": a.heroes.split(","), "every": a.every, "max_time": a.max_time} for i in range(a.games)]
    print(f"сбор {a.name}: {a.games} партий, {a.workers} процессов, снимок раз в {a.every:g} с; входов {len(names)}",
          flush=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    buf, saved, games, snaps, wins, t0 = [], 0, 0, 0, 0, time.time()

    def flush():
        nonlocal buf, saved
        if not buf:
            return
        A = np.array([s[0] for g in buf for s in g[0]], dtype=np.float16)
        B = np.array([s[1] for g in buf for s in g[0]], dtype=np.float16)
        y = np.array([g[1] for g in buf for _ in g[0]], dtype=np.int8)
        t = np.array([s[2] for g in buf for s in g[0]], dtype=np.float32)
        game = np.array([g[4] for g in buf for _ in g[0]], dtype=np.int64)
        heroes = np.array([g[3] for g in buf for _ in g[0]])
        np.savez_compressed(out / f"data-{stamp}-{saved:03d}.npz", a=A, b=B, y=y, t=t, game=game, heroes=heroes)
        saved += 1
        buf = []

    deadline = time.time() + a.minutes * 60 if a.minutes > 0 else None
    pool = Pool(a.workers, initializer=_init)
    try:
        for i, (s, blue_won, length, heroes) in enumerate(pool.imap_unordered(play, jobs)):
            buf.append((s, blue_won, length, heroes, seed0 + i))
            games += 1
            snaps += len(s)
            wins += blue_won
            if len(buf) >= CHUNK:
                flush()
            if games % 10 == 0 or games == a.games:
                el = time.time() - t0
                print(f"  {games}/{a.games} партий, {snaps} снимков, синий выиграл {wins / games:.0%}, "
                      f"{el / 60:.1f} мин (осталось ~{el / games * (a.games - games) / 60:.0f} мин)", flush=True)
            if deadline is not None and time.time() >= deadline:
                print(f"время вышло ({a.minutes:g} мин) — сохраняю сыгранное", flush=True)
                break
    except KeyboardInterrupt:
        print("\nостановлено — сохраняю сыгранное", flush=True)
        pool.terminate()
    else:
        pool.terminate() if deadline is not None and games < a.games else pool.close()
    pool.join()
    flush()
    print(f"готово: {games} партий, {snaps} снимков → {out}", flush=True)


if __name__ == "__main__":
    main()
