"""Записать сценки «Обучения» и ролики для тонких клиентов (duel/scene_records.py).

    python tools/record_scene.py                 # все: assets/records/demos/*.rec.gz, assets/records/movies/*.rec.gz
    python tools/record_scene.py lasso intro     # только эти сценки/ролики
Обычно не нужно: сервер при запуске сам перезаписывает все, если поменялись правила или сценарии.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from duel import scene_records as rec  # noqa: E402


def main(names):
    if not names:
        rec.record_all()
        return
    for kind in rec.demo_names():
        if kind in names:
            print(f"сценка {kind}: {rec.record_demo(kind).stat().st_size // 1024} КБ")
    for name in rec.movie_names():
        if name in names:
            print(f"ролик {name}: {rec.record_movie(name).stat().st_size // 1024} КБ")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
