"""Геометрия поля партии: размеры, арена, нейтральная полоса, земли — объект Field.

1×1 — поле из констант пакета duel/config/ (как всегда); 2×2 — то же поле в FIELD_2V2 раз больше (шире и выше; арена,
полоса и земли — тоже), а маги, пули, дальности и скорости — прежние: на экране поле 2×2 рисуется с уменьшением.

Код правил берёт размеры у текущего поля: F().width, F().arena, F().in_arena(…). Текущее поле — в ContextVar:
партия ставит своё на время шага (use(field)), и у каждого потока оно своё — свой сервер (поток) и игра (главный
поток) в одном процессе не мешают друг другу, без замков и без подмены констант в модулях. Без use — поле 1×1
из config (подмена чисел лабораторией — tuning.apply — его пересобирает).
"""
import math
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from . import config

FIELD_2V2 = 1.5                         # во сколько раз поле 2×2 больше поля 1×1


@dataclass(frozen=True)
class Field:
    width: float                        # ширина поля, пикс
    top: float                          # верх поля (под панелью)
    bottom: float                       # низ поля
    arena: tuple                        # центр арены мобов (x, y)
    arena_r: float                      # арена — овал: полуось по горизонтали
    neutral_half: float                 # нейтральная полоса: от центра арены на столько влево и вправо
    left: float                         # края, по которым ходят маги и летают пули
    right: float
    blue_land: tuple                    # (x_min, x_max) земли синих
    red_land: tuple                     # и красных
    arena_ry: float = 0.0               # полуось по вертикали (0 — круг: как arena_r)
    neutral_oval: float = 0.0           # нейтральные полуовалы: глубина от края поля (0 — прямая полоса)

    def fillet_at(self, y):
        """Насколько земля мага заходит в нейтральную полосу на высоте y: полоса — два полуовала (у верхнего
        и нижнего края поля), между ними — земли до самой арены."""
        if self.neutral_oval <= 0:
            return 0.0
        e = min(y - self.top, self.bottom - y) / self.neutral_oval
        if e >= 1:
            return self.neutral_half
        return self.neutral_half * (1 - math.sqrt(max(0.0, 1 - e * e)))

    @property
    def ry(self):
        return self.arena_ry or self.arena_r

    def oval(self, x, y, pad=0.0):
        """«Расстояние» точки от центра арены в долях овала, раздутого на pad (<1 — внутри)."""
        dx = (x - self.arena[0]) / max(1e-9, self.arena_r + pad)
        dy = (y - self.arena[1]) / max(1e-9, self.ry + pad)
        return math.sqrt(dx * dx + dy * dy)

    @property
    def height(self):
        return self.bottom - self.top

    def size(self):
        """(ширина, высота поля без панели)."""
        return self.width, self.bottom - self.top

    def in_arena(self, x, y, r=0.0):
        """Круг (x, y, r) задевает арену мобов (овал)."""
        return self.oval(x, y, r) < 1.0

    def zone_at(self, x, y):
        """Зона в точке: "arena" (круг мобов), "neutral" (полоса над и под ним), "blue" / "red" (земли)."""
        if self.in_arena(x, y):
            return "arena"
        if abs(x - self.arena[0]) < self.neutral_half - self.fillet_at(y):
            return "neutral"
        return "blue" if x < self.arena[0] else "red"



def from_config():
    """Поле 1×1 из текущих констант config."""
    c = config
    return Field(width=c.FIELD_WIDTH, top=c.TOP, bottom=c.BOTTOM, arena=tuple(c.ARENA), arena_r=c.ARENA_R,
                 neutral_half=c.NEUTRAL_HALF, left=c.FIELD_LEFT, right=c.FIELD_RIGHT,
                 blue_land=tuple(c.BLUE_LAND), red_land=tuple(c.RED_LAND), arena_ry=c.ARENA_RY,
                 neutral_oval=c.NEUTRAL_OVAL)


def for_mode(mode):
    """Поле режима: "2v2" — в FIELD_2V2 раз больше поля 1×1, иначе — поле 1×1."""
    base = default()
    if mode != "2v2":
        return base
    k = FIELD_2V2
    width = round(base.width * k)
    bottom = base.top + round((base.bottom - base.top) * k)
    return Field(width=width, top=base.top, bottom=bottom, arena=(width / 2, (base.top + bottom) / 2),
                 arena_r=base.arena_r * k, neutral_half=base.neutral_half * k, left=0, right=width,
                 blue_land=(0, width / 2), red_land=(width / 2, width), arena_ry=base.ry * k,
                 neutral_oval=base.neutral_oval * k)


_default = [None]                       # поле 1×1 из config — собирается заново после invalidate()
_current = ContextVar("duel_field", default=None)


def default():
    if _default[0] is None:
        _default[0] = from_config()
    return _default[0]


def invalidate():
    """Константы config подменили (лаборатория) — поле 1×1 соберётся заново."""
    _default[0] = None


def F():
    """Текущее поле: поставленное партией (use) в этом потоке — или поле 1×1."""
    return _current.get() or default()


@contextmanager
def use(field):
    """На время блока текущее поле этого потока — field (None — поле 1×1)."""
    token = _current.set(field)
    try:
        yield
    finally:
        _current.reset(token)
