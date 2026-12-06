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
    lane_w: float = 40                  # ширина дорожек мобов
    arena_ry: float = 0.0               # полуось по вертикали (0 — круг: как arena_r)

    @property
    def ry(self):
        return self.arena_ry or self.arena_r

    def oval(self, x, y, pad=0.0):
        """«Расстояние» точки от центра арены в долях овала, раздутого на pad (<1 — внутри)."""
        dx = (x - self.arena[0]) / max(1e-9, self.arena_r + pad)
        dy = (y - self.arena[1]) / max(1e-9, self.ry + pad)
        return math.sqrt(dx * dx + dy * dy)

    def oval_y(self, x, lower=False):
        """Край овала над (или под) точкой с этим x."""
        k = (x - self.arena[0]) / self.arena_r
        h = self.ry * math.sqrt(max(0.0, 1.0 - k * k))
        return self.arena[1] + (h if lower else -h)

    @property
    def chamfers(self):
        """Срезанные углы, где дорожка входит в овал (с внутренней стороны дорожки) — тоже арена:
        многоугольники [(x, y), …] — косая от стенки дорожки к краю овала и обратно по краю овала."""
        out = []
        cw, ch = 3 * self.lane_w / 2, self.lane_w * 1.25
        for i, (x0, y0, x1, y1) in enumerate(self.lanes):
            lower = i == 1
            edge = x1 if lower else x0                 # внутренняя стенка дорожки (к середине поля)
            far = edge + cw if lower else edge - cw    # где косая встречает овал
            a = (edge, self.oval_y(edge, lower) + (ch if lower else -ch))
            arc = [(far + (edge - far) * t / 8, self.oval_y(far + (edge - far) * t / 8, lower)) for t in range(9)]
            out.append([a] + arc)
        return out

    def in_chamfer(self, x, y):
        for poly in self.chamfers:
            inside = False
            n = len(poly)
            for k in range(n):
                (ax, ay), (bx, by) = poly[k], poly[(k + 1) % n]
                if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                    inside = not inside
            if inside:
                return True
        return False

    def _mob_point(self, x, y):
        if self.oval(x, y) <= 1.0 or self.in_chamfer(x, y):
            return True
        return any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in self.lanes)

    def mob_land_has(self, x, y, r=0.0):
        """Круг (x, y, r) целиком на территории мобов (овал, дорожка, срезанный угол): центр и 8 точек по кругу."""
        if not (self.top + r <= y <= self.bottom - r):
            return False
        if self.oval(x, y, -r) <= 1.0:
            return True
        for x0, y0, x1, y1 in self.lanes:
            if x0 + r <= x <= x1 - r and y0 <= y <= y1:
                return True
        if not self._mob_point(x, y):
            return False
        return all(self._mob_point(x + r * math.cos(k * math.pi / 4), y + r * math.sin(k * math.pi / 4))
                   for k in range(8))

    def keep_in_mob_land(self, x, y, r=0.0):
        """Ближайшее место (x, y) круга радиуса r на территории мобов: в овал — по лучу из центра, на дорожку —
        к ней вбок/вдоль."""
        if self.mob_land_has(x, y, r):
            return x, y
        k = self.oval(x, y, -r)
        cands = [(self.arena[0] + (x - self.arena[0]) / k * 0.999, self.arena[1] + (y - self.arena[1]) / k * 0.999)]
        for x0, y0, x1, y1 in self.lanes:
            cands.append((min(max(x, x0 + r), x1 - r), min(max(y, max(y0, self.top + r)), min(y1, self.bottom - r))))
        return min(cands, key=lambda c: (c[0] - x) ** 2 + (c[1] - y) ** 2)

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
        """Круг (x, y, r) задевает арену мобов (овал, дорожку или срезанный угол)."""
        return (self.oval(x, y, r) < 1.0 or self.in_lane(x, y, r) is not None
                or (self.oval(x, y, r + 3 * self.lane_w) < 1.0 and self.in_chamfer(x, y)))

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
                 blue_land=tuple(c.BLUE_LAND), red_land=tuple(c.RED_LAND), lane_w=c.LANE_W, arena_ry=c.ARENA_RY)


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
                 blue_land=(0, width / 2), red_land=(width / 2, width), lane_w=base.lane_w * k,
                 arena_ry=base.ry * k)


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
