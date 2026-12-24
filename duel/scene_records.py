"""Записи сценок «Обучения» и роликов для клиента (assets/records/{demos,movies}/*.rec.gz, duel/protocol2/record.py).

Клиент показывает сценки не живой игрой, а готовыми записями — их пишут те же правила, что и в партии. Чтобы правка
правил, снимка или сценария сразу доходила и до сценок, записи обновляются сами: fresh() сравнивает отпечаток
исходников (весь код duel/ и сценарии assets/demos, assets/movies) с тем, с которым записаны (assets/records/stamp),
и при расхождении перезаписывает всё (параллельно на всех ядрах, кроме одного). Зовёт сервер при запуске — в фоне,
не задерживая старт (Server.refresh_records: потом пересобирает пакет содержимого); вручную — tools/record_scene.py.
Только при разработке (репозиторий с исходниками): в собранной игре записи готовые. Пишет отдельный процесс: конфиг
там нетронутый (тесты, например, правят его под себя — выключают лес, отсчёт).
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from .config import ASSETS
from .protocol2.record import FPS, record_stages, write

ROOT = Path(__file__).resolve().parents[1]
OUT = ASSETS / "records"
STAMP = OUT / "stamp"


def demo_names():
    from .demos import DEMO_DIR
    return sorted(p.stem for p in DEMO_DIR.glob("*.json"))


def movie_names():
    from .movie import MOVIE_DIR
    return sorted(p.name for p in MOVIE_DIR.iterdir() if (p / "movie.json").exists())


def demo_record(kind):
    """(заголовок, кадры) сценки kind — без записи в файл."""
    from .demos import DEMO_ASPECT, DEMO_DIR
    from .scene import Scene
    data = json.loads((DEMO_DIR / f"{kind}.json").read_text(encoding="utf-8"))
    stage = Scene(data, DEMO_ASPECT)
    header = {"kind": "demo", "name": kind, "fps": FPS, "aspect": DEMO_ASPECT,
              "stages": [{"length": stage.length, "data": data, "lands": list(stage.lands_pair())}]}
    return header, record_stages([(stage, stage.length)])


def movie_record(name):
    """(заголовок, кадры) ролика name — без записи в файл."""
    from .movie import ASPECT, load, make_stage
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
    return header, record_stages(stages)


def record_demo(kind, out=OUT):
    path = out / "demos" / f"{kind}.rec.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, *demo_record(kind))
    return path


def record_movie(name, out=OUT):
    path = out / "movies" / f"{name}.rec.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, *movie_record(name))
    return path


def stamp():
    """Отпечаток всего, от чего зависят записи: код duel/ и сценарии сценок и роликов."""
    h = hashlib.sha256()
    files = sorted((ROOT / "duel").rglob("*.py")) + sorted((ASSETS / "demos").glob("*.json")) \
        + sorted((ASSETS / "movies").rglob("*.json"))
    for f in files:
        h.update(str(f.relative_to(ROOT)).encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _record_one(job):
    what, name = job
    p = record_demo(name) if what == "demo" else record_movie(name)
    return f"{'сценка' if what == 'demo' else 'ролик'} {name}: {p.stat().st_size // 1024} КБ"


def record_all(log=print):
    import os
    from concurrent.futures import ProcessPoolExecutor
    jobs = [("demo", k) for k in demo_names()] + [("movie", n) for n in movie_names()]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for line in pool.map(_record_one, jobs):
            log(line)
    STAMP.write_text(stamp() + "\n", encoding="utf-8")


def dev():
    """Разработка: исходники репозитория рядом (в собранной игре записи не пересобираются)."""
    return not getattr(sys, "frozen", False) and (ROOT / ".git").exists()


def outdated():
    return dev() and not (STAMP.exists() and STAMP.read_text(encoding="utf-8").strip() == stamp())


def fresh(log=print):
    """Записи под нынешние правила: отпечаток не совпал — перезаписать все. True — перезаписывал."""
    if not outdated():
        return False
    log("правила или сценарии поменялись — перезаписываю сценки «Обучения» и ролики…")
    subprocess.run([sys.executable, "-m", "duel.scene_records", "write"], cwd=ROOT, check=True)
    log("сценки перезаписаны")
    return True


def stale():
    """Имена записей, что разошлись с тем, что пишут нынешние правила (сверка целиком, ~40 с)."""
    from .protocol2.record import read
    out = []
    for name, folder, make in [(k, "demos", demo_record) for k in demo_names()] \
            + [(n, "movies", movie_record) for n in movie_names()]:
        path = OUT / folder / f"{name}.rec.gz"
        if not path.exists():
            out.append(name)
            continue
        head, frames = read(path)
        new_head, new_frames = json.loads(json.dumps(make(name), ensure_ascii=False))
        if frames != new_frames or any(head.get(k) != v for k, v in new_head.items()):
            out.append(name)
    return out


if __name__ == "__main__":                        # python -m duel.scene_records write | check
    import os
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    if sys.argv[1:] == ["write"]:
        record_all()
    else:
        bad = stale()
        print(json.dumps(bad, ensure_ascii=False))
        sys.exit(1 if bad else 0)
