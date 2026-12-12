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
from .solo import SoloRoom

CHECKPOINT_EVERY = 10.0           # с — точка перемотки
SEEK_BUDGET = 30                  # шагов пересчёта без показа за такт сервера
SPEEDS = (0.25, 8.0)


class ReplayError(ValueError):
    pass


def check_data(data):
    """Можно ли открыть запись на этом сервере; иначе ReplayError с причиной."""
    if not isinstance(data, dict) or "seed" not in data:
        raise ReplayError("bad")
    if config_overrides(data.get("config")) or data.get("tuning"):
        raise ReplayError("version")


class ReplayRoom(SoloRoom):
    phase = "replay"

    def __init__(self, rid, data, conn, log=print):
        check_data(data)
        super().__init__(rid, conn, log)
        self.player = Player(data)
        self.length = self.player.length
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.target = None            # перемотка: к такту
        self.gen = 0                  # растёт при прыжке — клиенту новая статика и опорный снимок
        self.checkpoints = {}         # такт -> копия (match, n, ti, ai, held)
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

    def play(self, steps, show=True):
        p = self.player
        for _ in range(steps):
            if p.done:
                break
            events = p.step()
            if show:
                self.events += events
            self.mark()

    # ------------------------------------------------------------------ управление

    def handle(self, conn, msg, kind):
        if kind == "replay_ctl":
            self.control(msg)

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

    def advance(self):
        p = self.player
        if self.target is not None:
            self.play(min(SEEK_BUDGET, self.target - p.n), show=False)
            if p.n >= self.target or p.done:
                self.target = None
                self.gen += 1                 # прыжок: новый опорный снимок
        elif not self.paused:
            self.acc += self.speed
            steps = int(self.acc)
            self.acc -= steps
            self.play(steps)

    def ready_to_send(self):
        return self.target is None

    def match_key(self):
        return (self.id, self.gen)

    def tick_no(self):
        return self.player.n

    def snapshot(self):
        return snapshot(self.player.match)

    def meta(self):
        return {"phase": self.phase, "paused": self.paused, "speed": self.speed,
                "mode": self.player.data.get("team", "1v1"),
                "replay": {"length": round(self.length * STEP, 2), "done": self.player.done}}

    def close(self):
        self.player.close()
