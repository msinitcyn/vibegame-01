"""Записи сценок и роликов для тонких клиентов: поток снимков протокола v2 в файле.

Сценки «Обучения» и ролики — партии по сценарию (duel/scene.py, duel/movie.py). Тонкий клиент их не
считает: tools/record_scene.py прогоняет сценарий на Python и пишет запись, клиент её проигрывает.

Файл .rec.gz — строки JSON (gzip):
    1-я строка — заголовок: {"format", "proto2", "kind": "demo"|"movie", "name", "fps", "aspect",
                             "stages": [{"length", "data": сценарий сцены, "lands": [земля, земля]}], ...}
    дальше — кадры: {"s": номер сцены, "t": время сцены, с,
                     "static": {...}       — в начале сцены (статика поля),
                     "snap": {...}         — опорный снимок или разность (duel/protocol2/delta.py),
                     "events": [...],      — события партии с прошлого кадра (звуки, вспышки)
                     "cam": [x, y, w, h],  — участок поля в кадре,
                     "shake": [dx, dy]}    — тряска камеры
Надписи («title») и экран выбора героя («pick») клиент рисует сам по данным сцены из заголовка.
"""
import gzip
import json

from .delta import apply, diff, static_part
from .schema import PROTO2

FORMAT = 1
FPS = 30
KEY_EVERY = 30                    # опорный снимок раз в столько кадров


def _jsonable(x):
    return json.loads(json.dumps(x))


def record_stages(stages, fps=FPS):
    """Кадры записи: stages — [(сцена с update/snapshot/take_events, длина, с)]."""
    frames = []
    dt = 1.0 / fps
    for si, (stage, length) in enumerate(stages):
        prev = None
        n = int(round(length * fps))
        for k in range(n + 1):
            if k:
                stage.update(dt)
            frame = {"s": si, "t": round(k * dt, 4)}
            snap = stage.snapshot()
            if snap and snap.get("players") is not None:
                snap = _jsonable(snap)
                if prev is None:
                    frame["static"] = static_part(snap)
                frame["snap"] = diff(None if prev is None or k % KEY_EVERY == 0 else prev, snap)
                prev = snap
            events = stage.take_events()
            if events:
                frame["events"] = _jsonable(events)
            cam = getattr(stage, "cam", None)
            if cam is not None:
                frame["cam"] = [round(v, 1) for v in cam]
            shake = stage.shake_offset() if hasattr(stage, "shake_offset") else None
            if shake and any(shake):
                frame["shake"] = [round(v, 1) for v in shake]
            frames.append(frame)
    return frames


def write(path, header, frames):
    head = dict(header, format=FORMAT, proto2=PROTO2)
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=9) as f:
        f.write(json.dumps(head, ensure_ascii=False, separators=(",", ":")) + "\n")
        for fr in frames:
            f.write(json.dumps(fr, ensure_ascii=False, separators=(",", ":")) + "\n")


def read(path):
    """(заголовок, кадры)."""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        lines = f.read().splitlines()
    return json.loads(lines[0]), [json.loads(x) for x in lines[1:] if x]


class RecordPlayer:
    """Проигрывание записи: frames по порядку; state — снимок текущей сцены (static + разности)."""

    def __init__(self, header, frames):
        self.header = header
        self.frames = frames
        self.i = 0
        self.state = None
        self.stage = None

    @property
    def done(self):
        return self.i >= len(self.frames)

    def next(self):
        """Следующий кадр: применить и вернуть его (с полями cam, shake, events)."""
        fr = self.frames[self.i]
        self.i += 1
        if fr["s"] != self.stage:
            self.stage, self.state = fr["s"], None
        if "static" in fr:
            self.state = apply(None, {"static": fr["static"]})
        if "snap" in fr:
            self.state = apply(self.state, fr["snap"])
        return fr
