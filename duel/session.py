"""Текущая партия за этим компьютером: матч, его снимок, пауза и повтор.

`Game` владеет одним `Session` и отдаёт его поля старыми именами (`game.match`, `game.snap`, …)
через свойства-адаптеры. Так экраны, ввод и тесты продолжают работать, но менять партию можно
только в одном месте.

Сеть, окно, цикл и экраны остаются у `Game` до следующих шагов (`docs/arch-tasks/A5b.md`).
"""
from .snapshot import snapshot


class Session:
    """Партия и то, что её показывает: матч, снимок, пауза, повтор."""

    def __init__(self, match=None):
        self.match = None
        self.snap = {}
        self.paused = False
        self.replay = None
        self.replay_speed = 1.0
        self.replay_paused = False
        self.replay_acc = 0.0
        self.replay_back = None
        self.recorder = None
        self.rec_match = None
        if match is not None:
            self.attach(match)

    def attach(self, match):
        """Сделать матч текущим и сразу снять снимок — экран не увидит полупустую партию."""
        self.match = match
        self.refresh()
        return match

    def refresh(self):
        """Переснять снимок с текущего матча; без матча — пустой снимок."""
        self.snap = snapshot(self.match, getattr(self, "view_team", None)) if self.match is not None else {}
        return self.snap

    def step(self, commands, dt):
        """Один такт партии и новый снимок; события такта возвращаются вызывающему."""
        events = self.match.step(dt, commands)
        self.refresh()
        return events


def session_property(name):
    """Свойство `Game.<name>` → `Game.session.<name>` (совместимость; см. A5)."""
    def get(self):
        return getattr(self.session, name)

    def set_value(self, value):
        setattr(self.session, name, value)

    return property(get, set_value, doc=f"Адаптер Session.{name} (duel/session.py).")
