"""Состояние кадра партии: очередь ввода, отсчёт, попапы и часы анимаций.

Не партия (`duel/session.py`) и не окно (`duel/app.py`): это то, что принадлежит показу и вводу
одного кадра — `pending`, `countdown`, `time_acc`, `popups`, `win_time`, `go_flash`, `pick_field`,
`death_seen`. `Game` отдаёт их старыми именами через свойства-адаптеры.

Сеть и экраны — соседние шаги (`docs/arch-tasks/A5b.md`).
"""


class PlayView:
    """Очередь команд на такт, отсчёт, попапы и часы гибели — всё, что живёт в кадре партии."""

    def __init__(self):
        self.pending = {}          # команды до следующего такта: игрок -> Command
        self.countdown = 0.0       # отсчёт перед партией за этим компьютером, сек
        self.time_acc = 0.0        # накопленное время кадров для фиксированного такта
        self.popups = []           # [текст, x, y, время, цвет]
        self.win_time = 0          # когда показали победителя (мс), 0 — ещё не показывали
        self.go_flash = 0.0        # сколько ещё показывать «В бой!»
        self.pick_field = {}       # выбранная карточка героя: игрок -> номер
        self.death_seen = {}       # часы анимации гибели: игрок -> тики


def play_view_property(name):
    """Свойство `Game.<name>` → `Game.play_view.<name>` (совместимость; см. A5b/B3b)."""
    def get(self):
        return getattr(self.play_view, name)

    def set_value(self, value):
        setattr(self.play_view, name, value)

    return property(get, set_value, doc=f"Адаптер PlayView.{name} (duel/play_view.py).")
