"""Записать сценки «Обучения» и ролики для тонких клиентов (duel/protocol2/record.py).

    python tools/record_scene.py                 # все: assets/records/demos/*.rec.gz, assets/records/movies/*.rec.gz
    python tools/record_scene.py lasso intro     # только эти сценки/ролики
Записи входят в пакет содержимого. После правки сценария или правил — перезаписать.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from duel.protocol2.record import FPS, record_stages, write  # noqa: E402

OUT = ROOT / "assets" / "records"


def record_demo(kind, out=OUT):
    from duel.demos import DEMO_ASPECT, DEMO_DIR
    from duel.scene import Scene
    data = json.loads((DEMO_DIR / f"{kind}.json").read_text(encoding="utf-8"))
    stage = Scene(data, DEMO_ASPECT)
    header = {"kind": "demo", "name": kind, "fps": FPS, "aspect": DEMO_ASPECT,
              "stages": [{"length": stage.length, "data": data, "lands": list(stage.lands_pair())}]}
    path = out / "demos" / f"{kind}.rec.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, header, record_stages([(stage, stage.length)]))
    return path


def record_movie(name, out=OUT):
    from duel.movie import ASPECT, load, make_stage
    movie = load(name)
    stages, heads = [], []
    for sc in movie["scenes"]:
        stage = make_stage(sc)
        length = float(sc.get("length", 4.0))
        stages.append((stage, length))
        lands = stage.lands_pair()
        heads.append({"length": length, "data": sc, "lands": list(lands) if lands else None})
    header = {"kind": "movie", "name": name, "fps": FPS, "aspect": ASPECT, "stages": heads,
              "music": movie.get("music"), "transition": movie.get("transition")}
    path = out / "movies" / f"{name}.rec.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, header, record_stages(stages))
    return path


def main(names):
    from duel.demos import DEMO_DIR
    from duel.movie import MOVIE_DIR
    pygame.init()
    pygame.display.set_mode((1, 1))
    demos = sorted(p.stem for p in DEMO_DIR.glob("*.json"))
    movies = sorted(p.name for p in MOVIE_DIR.iterdir() if (p / "movie.json").exists())
    for kind in demos:
        if not names or kind in names:
            p = record_demo(kind)
            print(f"сценка {kind}: {p.stat().st_size // 1024} КБ")
    for name in movies:
        if not names or name in names:
            p = record_movie(name)
            print(f"ролик {name}: {p.stat().st_size // 1024} КБ")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
