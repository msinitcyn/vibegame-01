"""Комната приключения (протокол v2): уровень-лабиринт одного игрока (duel/adventure.py).

Открывается сообщением adventure_open {hero, seed?}; игрок — синий маг, шлёт обычные cmd. Клиент играет в ней как в
комнате-сценарии (фаза "scenario"): поле, панель, «Назад». Итог уровня — в meta.adventure.result ("won" / "lost")
и сообщением level_over {won}; adventure_again — тот же уровень заново (то же зерно).
"""
import random

from ..adventure import adventure_tick, level_result, make_level
from ..commands import Command
from ..adventure import center
from ..config import ADVENTURE_CELL, ADVENTURE_EXIT_R
from ..match import STEP
from ..snapshot import snapshot
from ..wire import NETWORK_FIELDS, decode_buy, decode_command
from . import protocol
from .solo import SoloRoom


class AdventureRoom(SoloRoom):
    phase = "scenario"

    def __init__(self, rid, conn, hero=None, seed=None, log=print):
        super().__init__(rid, conn, log)
        self.hero = hero if isinstance(hero, str) else None
        self.seed = seed if isinstance(seed, int) else random.randrange(2 ** 31)
        self.name = "adventure"
        self.start()

    def start(self):
        self.match = make_level(self.seed, self.hero)
        self.cmd = Command()
        self.result = None

    def handle(self, conn, msg, kind):
        if kind == "cmd":
            self.cmd = decode_command(msg, self.cmd, only=NETWORK_FIELDS)
        elif kind == "buy":                       # магазины уровня: проверяет Match.buy (ассортимент, цена, место)
            item = decode_buy(msg.get("kind"))
            if item is not None and self.result is None:
                self.cmd.buy = item
        elif kind == "adventure_again":
            self.start()
            self.log(f"приключение: заново (зерно {self.seed})")

    def advance(self):
        if self.result is not None:
            return
        self.events += [list(e) for e in self.match.step(STEP, {"blue": self.cmd})]
        adventure_tick(self.match)
        self.cmd = Command(move=self.cmd.move, aim_at=self.cmd.aim_at)    # нажатия и покупка — на один такт
        self.result = level_result(self.match)
        if self.result is not None:
            self.log(f"приключение: {'уровень пройден' if self.result == 'won' else 'провал'} "
                     f"за {self.match.match_time:.0f} с")
            for conn in self.viewers:
                conn.send(protocol.message("level_over", won=self.result == "won"))

    def tick_no(self):
        return round(self.match.match_time / STEP)

    def match_key(self):
        return (self.id, id(self.match))          # «заново» — новая партия: клиенту нужен опорный снимок

    def snapshot(self):
        snap = snapshot(self.match, self.match.blue.team)       # глазами игрока: за стенами — не видно
        snap["heroes"] = {p.id: p.hero for p in self.match.players}
        snap["geom"] = "adventure"                # фон — по геометрии уровня (content_pack fields_data)
        ex, ey = self.match.adventure.exit
        snap["exit"] = [round(ex), round(ey), ADVENTURE_EXIT_R]     # круг выхода — виден всегда
        lv = self.match.adventure
        if lv.chase_next:                          # где встанет кемп погони и через сколько — виден всегда
            cx, cy = center(*lv.chase_next)
            snap["chase_next"] = [round(cx), round(cy), ADVENTURE_CELL // 2,
                                  round(max(0.0, lv.chase_at - self.match.match_time), 1)]
        snap["players"] = [p for p in snap["players"] if p["id"] != "red"]      # второй маг — за кадром
        return snap

    def meta(self):
        return {"phase": self.phase, "mode": "1v1",
                "scenario": {"name": self.name, "you": "blue", "goals": ["exit"],
                             "done": ["exit"] if self.result == "won" else []},
                "adventure": {"seed": self.seed, "result": self.result,
                              "exit": [round(v) for v in self.match.adventure.exit]}}
