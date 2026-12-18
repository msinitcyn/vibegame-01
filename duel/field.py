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
BASE_NEUTRAL_HALF = 150                 # на базовой карте земли магов — до 350 и от 650 (раскладка камней)
CELLS = config.CELL_COLS * config.CELL_ROWS      # клеток на поле
LANDS = {"B": "blue", "R": "red", ".": "neutral", "X": "mixed"}       # буквы LAND_MAP
BASE_W, BASE_H = 1000.0, 640.0          # базовая карта: в её координатах заданы куски земель, лес, лагеря, дороги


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
    arena_on: bool = True               # есть ли арена мобов (нет — zone_at никогда не "arena")
    lands: tuple = ()                   # чья каждая клетка, по номерам (config LAND_MAP); () — без клеток (арена)
    hole: float = 0.0                   # круг в центре — только для фона старого клиента (теперь общая — клетка)
    stretch: float = 0.0                # на столько нейтральная полоса раздвинута с каждой стороны (в пикс базовой карты)

    @property
    def patches(self):
        return land_patches(self) if self.lands else ()

    def cell_at(self, x, y):
        """Номер клетки (1..35) под точкой; за краем поля — ближайшая."""
        cols, rows = config.CELL_COLS, config.CELL_ROWS
        c = min(cols - 1, max(0, int((x - self.left) * cols / (self.right - self.left))))
        r = min(rows - 1, max(0, int((y - self.top) * rows / (self.bottom - self.top))))
        return r * cols + c + 1

    def cell_box(self, n):
        """Клетка n: (x0, y0, x1, y1)."""
        r, c = divmod(n - 1, config.CELL_COLS)
        w = (self.right - self.left) / config.CELL_COLS
        h = (self.bottom - self.top) / config.CELL_ROWS
        return self.left + c * w, self.top + r * h, self.left + (c + 1) * w, self.top + (r + 1) * h

    def cell_point(self, n, sub=5):
        """Середина подклетки sub (1..9, по строкам; 5 — середина клетки) клетки n."""
        x0, y0, x1, y1 = self.cell_box(n)
        r, c = divmod(sub - 1, 3)
        return x0 + (x1 - x0) * (c + 0.5) / 3, y0 + (y1 - y0) * (r + 0.5) / 3

    def place(self, u, v):
        """Точка базовой карты 1000×640 (от верха игровой части) — на этом поле. Поле — базовое в k раз больше
        (2×2), раздвинутое в нейтральной полосе на stretch с каждой стороны: у земли синих (u ≤ 350) точка на
        месте, в нейтральной полосе — сдвинута на stretch (вместе с центром), у земли красных — на 2·stretch.
        Поворот на 180° вокруг центра сохраняется: точки и их повороты ложатся в повороты."""
        k = self.height / BASE_H
        edge = BASE_W / 2 - BASE_NEUTRAL_HALF                             # край земли синих на базовой карте
        shift = 0.0 if u <= edge else self.stretch if u < BASE_W - edge else 2 * self.stretch
        return self.left + (u + shift) * k, self.top + v * k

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
        """Круг (x, y, r) задевает арену мобов (овал). Арены нет — никогда."""
        return self.arena_on and self.oval(x, y, r) < 1.0

    def zone_at(self, x, y):
        """Зона в точке: "arena" (круг мобов), "neutral" (полоса), "mixed" (круг в центре — земля
        обоих магов), "blue" / "red" (земли и их куски)."""
        if self.in_arena(x, y):
            return "arena"
        if self.lands:
            return self.lands[self.cell_at(x, y) - 1]
        if abs(x - self.arena[0]) < self.neutral_half - self.fillet_at(y):
            return "neutral"
        return "blue" if x < self.arena[0] else "red"



def land_patches(field):
    """Клетки в середине поля, у которых есть хозяин, — многоугольниками: ((хозяин, точки, рамка), …) для фона
    старого клиента. Новый клиент рисует прямо по клеткам (content_pack.py: fields_data)."""
    out = []
    for n in range(1, CELLS + 1):
        owner = field.lands[n - 1]
        if owner in ("blue", "red") and 1 < (n - 1) % config.CELL_COLS < config.CELL_COLS - 2:
            x0, y0, x1, y1 = box = field.cell_box(n)
            out.append((owner, ((x0, y0), (x1, y0), (x1, y1), (x0, y1)), box))
    return tuple(out)


def from_config():
    """Поле 1×1 из текущих констант config."""
    c = config
    return Field(width=c.FIELD_WIDTH, top=c.TOP, bottom=c.BOTTOM, arena=tuple(c.ARENA), arena_r=c.ARENA_R,
                 neutral_half=c.NEUTRAL_HALF, left=c.FIELD_LEFT, right=c.FIELD_RIGHT,
                 blue_land=tuple(c.BLUE_LAND), red_land=tuple(c.RED_LAND), arena_ry=c.ARENA_RY,
                 neutral_oval=c.NEUTRAL_OVAL, arena_on=c.ARENA_ON,
                 lands=() if c.ARENA_ON else tuple(LANDS[ch] for row in c.LAND_MAP for ch in row),
                 stretch=c.NEUTRAL_EXTRA)


_by_mode = {}


def for_mode(mode):
    """Поле режима: "2v2" — в FIELD_2V2 раз больше поля 1×1, иначе — поле 1×1. Одно и то же, пока не сменился
    config (invalidate): отрисовка берёт его каждый кадр, а кэши картинок поля сверяют его по месту."""
    base = default()
    if mode != "2v2":
        return base
    got = _by_mode.get(mode)
    if got is None or got[0] is not base:
        got = _by_mode[mode] = (base, _scaled(base))
    return got[1]


def _scaled(base):
    k = FIELD_2V2
    width = round(base.width * k)
    bottom = base.top + round((base.bottom - base.top) * k)
    return Field(width=width, top=base.top, bottom=bottom, arena=(width / 2, (base.top + bottom) / 2),
                 arena_r=base.arena_r * k, neutral_half=base.neutral_half * k, left=0, right=width,
                 blue_land=(0, width / 2), red_land=(width / 2, width), arena_ry=base.ry * k,
                 neutral_oval=base.neutral_oval * k, arena_on=base.arena_on,
                 lands=base.lands, stretch=base.stretch)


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
