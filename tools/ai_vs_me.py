"""Статистика твоих партий против ИИ (повторы игры пересчитываются заново).

    .venv/bin/python tools/ai_vs_me.py                 # все партии против любой сети ИИ
    .venv/bin/python tools/ai_vs_me.py --net fire-1    # только против этой сети
    .venv/bin/python tools/ai_vs_me.py --since 18:30   # с этого времени сегодня (и старые записи без отметки)
    .venv/bin/python tools/ai_vs_me.py --last 5
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from duel import ai_runs  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net")
    ap.add_argument("--since")
    ap.add_argument("--last", type=int)
    a = ap.parse_args()
    print("\n".join(ai_runs.human_report(ai_runs.human_games(a.net, a.since, a.last))))


if __name__ == "__main__":
    main()
