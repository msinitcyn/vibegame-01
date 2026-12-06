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
    arena_r: float                      # радиус арены
    neutral_half: float                 # нейтральная полоса: от центра арены на столько влево и вправо
    left: float                         # края, по которым ходят маги и летают пули
    right: float
    blue_land: tuple                    # (x_min, x_max) земли синих
    red_land: tuple                     # и красных
    lane_w: float = 34                  # ширина дорожек мобов

    @property
    def lanes(self):
        """Дорожки мобов — прямоугольники (x0, y0, x1, y1), тоже арена: верхняя прижата к земле правого,
        нижняя — к земле левого; обе от края поля до центра арены."""
        ax, ay = self.arena
        right = ax + self.neutral_half
        left = ax - self.neutral_half
        return ((right - self.lane_w, self.top, right, ay), (left, ay, left + self.lane_w, self.bottom))

    def in_lane(self, x, y, r=0.0):
        """Круг (x, y, r) задевает дорожку мобов: номер (0 — верхняя, 1 — нижняя) или None."""
        for i, (x0, y0, x1, y1) in enumerate(self.lanes):
            dx = max(x0 - x, 0.0, x - x1)
            dy = max(y0 - y, 0.0, y - y1)
            if dx * dx + dy * dy < r * r or (dx == 0 and dy == 0):
                return i
        return None

    @property
    def height(self):
        return self.bottom - self.top

    def size(self):
        """(ширина, высота поля без панели)."""
        return self.width, self.bottom - self.top

    def in_arena(self, x, y, r=0.0):
        """Круг (x, y, r) задевает арену мобов (круг или дорожку)."""
        return math.hypot(x - self.arena[0], y - self.arena[1]) < self.arena_r + r or self.in_lane(x, y, r) is not None

    def zone_at(self, x, y):
        """Зона в точке: "arena" (круг мобов), "neutral" (полоса над и под ним), "blue" / "red" (земли)."""
        if self.in_arena(x, y):
            return "arena"
        if abs(x - self.arena[0]) < self.neutral_half:
            return "neutral"
        return "blue" if x < self.arena[0] else "red"


def from_config():
    """Поле 1×1 из текущих констант config."""
    c = config
    return Field(width=c.FIELD_WIDTH, top=c.TOP, bottom=c.BOTTOM, arena=tuple(c.ARENA), arena_r=c.ARENA_R,
                 neutral_half=c.NEUTRAL_HALF, left=c.FIELD_LEFT, right=c.FIELD_RIGHT,
                 blue_land=tuple(c.BLUE_LAND), red_land=tuple(c.RED_LAND), lane_w=c.LANE_W)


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
                 blue_land=(0, width / 2), red_land=(width / 2, width), lane_w=base.lane_w * k)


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
