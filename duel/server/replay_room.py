"""Комната повтора (протокол v2): сервер пересчитывает записанную партию и шлёт её потоком снимков.

Открывает клиент v2: replay_open с именем из «Последних игр» или с файлом кусками. Управление —
replay_ctl: пауза, скорость (0.25–8), перемотка на секунду. Назад — от ближайшей точки перемотки
(копия партии каждые CHECKPOINT_EVERY секунд), вперёд — пересчётом; пересчёт без показа идёт не больше
SEEK_BUDGET шагов за такт сервера, чтобы не тормозить другие комнаты.

Повтор с другими числами конфига (запись прошлой версии) не открывается: проигрыватель подменил бы
числа для всего процесса сервера, а в нём идут другие партии.
"""
import copy

from ..match import STEP
from ..replay import Player, config_overrides
from ..snapshot import snapshot
from ..protocol2.stream import Stream
from . import protocol

SEND_EVERY = 2                    # как у партий: 30 снимков в секунду
CHECKPOINT_EVERY = 10.0           # с — точка перемотки
SEEK_BUDGET = 30                  # шагов пересчёта без показа за такт сервера
SPEEDS = (0.25, 8.0)
MAX_REPLAY_ROOMS = 8


class ReplayError(ValueError):
    pass


def check_data(data):
    """Можно ли открыть запись на этом сервере; иначе ReplayError с причиной."""
    if not isinstance(data, dict) or "seed" not in data:
        raise ReplayError("bad")
    if config_overrides(data.get("config")) or data.get("tuning"):
        raise ReplayError("version")


class ReplayRoom:
    def __init__(self, rid, data, conn, log=print):
        check_data(data)
        self.id = rid
        self.log = log
        self.player = Player(data)
        self.length = self.player.length
        self.viewers = [conn]
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.target = None            # перемотка: к такту
        self.gen = 0                  # растёт при перемотке назад — клиенту новая статика и опорный
        self.checkpoints = {}         # такт -> копия (match, n, ti, ai, held)
        self.events = []
        self.ticks = 0
        self.closing = None
        self.mark()

    # ------------------------------------------------------------------ состояние

    def mark(self):
        p = self.player
        if p.n not in self.checkpoints and p.n % round(CHECKPOINT_EVERY / STEP) == 0:
            self.checkpoints[p.n] = copy.deepcopy((p.match, p.n, p.ti, p.ai, p.held))

    def restore(self, n):
        p = self.player
        best = max(k for k in self.checkpoints if k <= n)
        p.match, p.n, p.ti, p.ai, p.held = copy.deepcopy(self.checkpoints[best])

    def advance(self, steps, show=True):
        p = self.player
        for _ in range(steps):
            if p.done:
                break
            events = p.step()
            if show:
                self.events += events
            self.mark()

    @property
    def empty(self):
        return not self.viewers

    def all_conns(self):
        return list(self.viewers)

    # ------------------------------------------------------------------ сообщения

    def read(self, now):
        """Управление от зрителей; вернуть ушедших в лобби (leave)."""
        left, keep = [], []
        for conn in self.viewers:
            gone = False
            for msg in conn.recv():
                kind = protocol.kind(msg)
                if kind == "replay_ctl":
                    self.control(msg)
                elif kind == "leave":
                    gone = True
            if gone and not conn.closed:
                left.append(conn)
            elif not conn.closed:
                keep.append(conn)
        self.viewers = keep
        return left

    def control(self, msg):
        if isinstance(msg.get("pause"), bool):
            self.paused = msg["pause"]
        speed = msg.get("speed")
        if isinstance(speed, (int, float)) and not isinstance(speed, bool):
            self.speed = min(SPEEDS[1], max(SPEEDS[0], float(speed)))
        seek = msg.get("seek")
        if isinstance(seek, (int, float)) and not isinstance(seek, bool):
            n = max(0, min(self.length, int(seek / STEP)))
            if n < self.player.n:
                self.restore(n)
                self.gen += 1
            self.target = n
            self.events = []

    # ------------------------------------------------------------------ такт

    def tick(self):
        self.ticks += 1
        p = self.player
        if self.target is not None:
            self.advance(min(SEEK_BUDGET, self.target - p.n), show=False)
            if p.n >= self.target or p.done:
                self.target = None
                self.gen += 1                 # прыжок: новый опорный снимок
        elif not self.paused:
            self.acc += self.speed
            steps = int(self.acc)
            self.acc -= steps
            self.advance(steps)
        if self.ticks % SEND_EVERY == 0 and self.target is None:
            self.send()

    def meta(self):
        return {"phase": "replay", "paused": self.paused, "speed": self.speed, "mode": self.player.data.get("team", "1v1"),
                "replay": {"length": round(self.length * STEP, 2),
                           "done": self.player.done}}

    def send(self):
        snap = snapshot(self.player.match)
        meta = self.meta()
        for conn in self.viewers:
            stream = getattr(conn, "stream2", None)
            if stream is None:
                stream = conn.stream2 = Stream()
            for msg in stream.messages(self.id, self.player.n, (self.id, self.gen), snap, meta, self.events):
                conn.send(msg)
        self.events = []

    def close(self):
        self.player.close()
