"""Комната-сценарий (протокол v2): обучение и сценки, где игрок сам управляет магом.

Сервер ставит сцену (duel/scene.py) по сценарию assets/scenarios/<имя>.json, маг игрока слушает его
команды, остальное делает сценарий. Подсказки — сообщения hint (ключ текста из пакета содержимого),
выполненное задание — goal_done. Клиент играет в комнате как в обычной партии на одном месте.

Сценарий — сценарий сцены (поля и API — duel/scene.py) и ещё:

    {
      "player": "blue",                                   // кем играет игрок
      "goals": [{"id": "targets", "kind": "clear"},       // clear — мобов не осталось
                {"id": "spot", "kind": "reach", "x": 500, "y": 300, "r": 40}],   // reach — дойти до точки
      "hints": [{"t": 0.5, "key": "scenario.shooting.aim"},        // по времени сцены
                {"goal": "targets", "key": "scenario.shooting.done"}]   // когда задание выполнено
    }
Сцена идёт, пока игрок не уйдёт (leave); длины у неё нет.
"""
import json
import math

from ..commands import Command
from ..config import ASSETS
from ..match import STEP
from ..scene import Scene
from ..wire import NETWORK_FIELDS, decode_command
from . import protocol
from .solo import SoloRoom

SCENARIO_DIR = ASSETS / "scenarios"
GOAL_KINDS = ("clear", "reach")


class ScenarioError(ValueError):
    pass


def load(name):
    if not isinstance(name, str) or not name.isidentifier():
        raise ScenarioError("noscenario")
    path = SCENARIO_DIR / f"{name}.json"
    if not path.is_file():
        raise ScenarioError("noscenario")
    return json.loads(path.read_text(encoding="utf-8"))


def names():
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.json"))


class ScenarioRoom(SoloRoom):
    phase = "scenario"

    def __init__(self, rid, name, conn, log=print):
        super().__init__(rid, conn, log)
        self.name = name
        self.data = load(name)
        self.scene = Scene(self.data)
        self.you = self.data.get("player", "blue")
        self.cmd = Command()
        self.scene.control[self.you] = self.cmd
        self.goals = [g for g in self.data.get("goals") or [] if g.get("kind") in GOAL_KINDS]
        self.done_goals = []
        self.hints_sent = set()
        self.acc = 0.0

    def handle(self, conn, msg, kind):
        if kind == "cmd":
            self.cmd = decode_command(msg, self.cmd, only=NETWORK_FIELDS)

    # ------------------------------------------------------------------ задания и подсказки

    def goal_met(self, g):
        m = self.scene.match
        if g["kind"] == "clear":
            return not m.mobs
        p = self.scene.player(self.you)
        return math.hypot(p.x - g.get("x", 0), p.y - g.get("y", 0)) <= g.get("r", 40)

    def check(self):
        out = []
        for g in self.goals:
            if g["id"] not in self.done_goals and self.goal_met(g):
                self.done_goals.append(g["id"])
                out.append(protocol.message("goal_done", goal=g["id"]))
        for i, h in enumerate(self.data.get("hints") or []):
            if i in self.hints_sent or not isinstance(h.get("key"), str):
                continue
            due = h["goal"] in self.done_goals if "goal" in h else self.scene.t >= float(h.get("t", 0))
            if due:
                self.hints_sent.add(i)
                out.append(protocol.message("hint", key=h["key"], **({"args": h["args"]} if "args" in h else {})))
        return out

    # ------------------------------------------------------------------ такт

    def advance(self):
        self.acc += self.scene.rate
        while self.acc >= 1.0:
            self.acc -= 1.0
            self.scene.control[self.you] = self.cmd
            self.scene.step()
            self.cmd = Command(move=self.cmd.move)       # нажатия — на один такт, движение держится
            self.events += [list(e) for e in self.scene.take_events()]
        for msg in self.check():
            for conn in self.viewers:
                conn.send(msg)

    def tick_no(self):
        return round(self.scene.t / STEP)

    def snapshot(self):
        return self.scene.snapshot()

    def meta(self):
        return {"phase": self.phase, "mode": "1v1",
                "scenario": {"name": self.name, "you": self.you, "goals": [g["id"] for g in self.goals],
                             "done": list(self.done_goals)}}
