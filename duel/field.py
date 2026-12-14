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
SCENE_NEUTRAL_HALF = 200                # поле сценок и роликов: нейтральная полоса — от центра на столько
BASE_NEUTRAL_HALF = 150                 # на базовой карте земли магов — до 350 и от 650 (раскладка камней)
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
    patches: tuple = ()                 # куски земель поверх полос: ((хозяин, точки многоугольника, рамка), …)
    hole: float = 0.0                   # смешанный круг в центре — земля обоих (радиус; поверх кусков)
    stretch: float = 0.0                # на столько нейтральная полоса раздвинута с каждой стороны (в пикс базовой карты)

    def place(self, u, v):
        """Точка базовой карты 1000×640 (от верха игровой части) — на этом поле. Поле — базовое в k раз больше
        (2×2), раздвинутое в нейтральной полосе на stretch с каждой стороны: у земли синих (u ≤ 350) точка на
        месте, в нейтральной полосе — сдвинута на stretch (вместе с центром), у земли красных — на 2·stretch.
        Поворот на 180° вокруг центра сохраняется: точки и их повороты ложатся в повороты."""
        k = self.height / BASE_H
        edge = BASE_W / 2 - BASE_NEUTRAL_HALF                             # край земли синих на базовой карте
        shift = 0.0 if u <= edge else self.stretch if u < BASE_W - edge else 2 * self.stretch
        return self.left + (u + shift) * k, self.top + v * k

    def place_mid(self, u, v):
        """Точка базовой карты — вместе с центром (сдвиг на stretch, где бы она ни была): так стоит «крест»
        кусков земель с лагерями на нём — он не растягивается, а между ним и землями магов — новая нейтральная."""
        k = self.height / BASE_H
        return self.left + (u + self.stretch) * k, self.top + v * k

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
        if self.hole and (x - self.arena[0]) ** 2 + (y - self.arena[1]) ** 2 < self.hole * self.hole:
            return "mixed"
        for owner, pts, (x0, y0, x1, y1) in self.patches:
            if x0 <= x <= x1 and y0 <= y <= y1 and _inside(pts, x, y):
                return owner
        if abs(x - self.arena[0]) < self.neutral_half - self.fillet_at(y):
            return "neutral"
        return "blue" if x < self.arena[0] else "red"



def _inside(pts, x, y):
    """Точка внутри многоугольника (чётность пересечений)."""
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < xi + (y - yi) * (xj - xi) / (yj - yi):
            inside = not inside
        j = i
    return inside


def _clip_x(pts, cx, keep_left):
    """Выпуклый многоугольник, обрезанный вертикалью x = cx: оставить левую (keep_left) или правую часть."""
    inside = (lambda q: q[0] <= cx + 1e-9) if keep_left else (lambda q: q[0] >= cx - 1e-9)
    out = []
    for i, cur in enumerate(pts):
        prev = pts[i - 1]
        if inside(cur):
            if not inside(prev):
                t = (cx - prev[0]) / (cur[0] - prev[0])
                out.append((cx, prev[1] + t * (cur[1] - prev[1])))
            out.append(cur)
        elif inside(prev):
            t = (cx - prev[0]) / (cur[0] - prev[0])
            out.append((cx, prev[1] + t * (cur[1] - prev[1])))
    return out


def land_patches(top, k=1.0, stretch=0.0):
    """Куски земель карты «звезда» на поле с верхом top в k раз больше базового, раздвинутом на stretch с каждой
    стороны: ((хозяин, точки, рамка), …). Звезда — у центра поля (config/field.py: LAND_BAND_W).

    Считаем в повёрнутых на 45° осях: s1 — вдоль диагонали «вверх-влево → вниз-вправо», s2 — вдоль
    «вниз-влево → вверх-вправо»; прямоугольник в этих осях — на поле ромб или полоса под 45°."""
    c = config
    cx, cy = BASE_W / 2 + stretch, BASE_H / 2
    w = c.LAND_BAND_W
    a = w / 2
    length = a + 2 * w                         # острия полос — на том же расстоянии от центра, что и острия углов
    r2 = math.sqrt(2)

    def rect(s1a, s1b, s2a, s2b):
        """Прямоугольник в повёрнутых осях → точки на поле (x = (s1 + s2)/√2, y = (s1 − s2)/√2)."""
        return [(cx + (u + v) / r2, cy + (u - v) / r2) for u, v in ((s1a, s2a), (s1b, s2a), (s1b, s2b), (s1a, s2b))]

    red = [
        _clip_x(rect(-length, a, -a, a), cx, True),        # полоса вверх-влево (левая половина — красная)
        _clip_x(rect(-a, a, -length, a), cx, True),        # полоса вниз-влево
        rect(-a - w, -a, -a - w, -a),                      # угол слева
        rect(-a - w, -a, a, a + w),                        # угол сверху
    ]
    out = []
    for owner, polys in (("red", red), ("blue", [[(2 * cx - x, 2 * cy - y) for x, y in p] for p in red])):
        for p in polys:
            pts = tuple((x * k, top + y * k) for x, y in p)
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            out.append((owner, pts, (min(xs), min(ys), max(xs), max(ys))))
    return tuple(out)


def from_config():
    """Поле 1×1 из текущих констант config."""
    c = config
    return Field(width=c.FIELD_WIDTH, top=c.TOP, bottom=c.BOTTOM, arena=tuple(c.ARENA), arena_r=c.ARENA_R,
                 neutral_half=c.NEUTRAL_HALF, left=c.FIELD_LEFT, right=c.FIELD_RIGHT,
                 blue_land=tuple(c.BLUE_LAND), red_land=tuple(c.RED_LAND), arena_ry=c.ARENA_RY,
                 neutral_oval=c.NEUTRAL_OVAL, arena_on=c.ARENA_ON,
                 patches=() if c.ARENA_ON else land_patches(c.TOP, 1.0, c.NEUTRAL_EXTRA),
                 hole=0.0 if c.ARENA_ON else c.CENTER_HOLE, stretch=c.NEUTRAL_EXTRA)


def scene_field():
    """Поле сценок «Обучения» и роликов: базовое 1000×640 — земли магов до 300 и от 700, между ними нейтральная
    полоса, смешанный круг в центре, без «звезды». Сценки расставлены по нему (assets/demos, movies), а звезда —
    про карту партии, не про артефакт."""
    c = config
    w = BASE_W
    return Field(width=w, top=c.TOP, bottom=c.BOTTOM, arena=(w / 2, (c.TOP + c.BOTTOM) / 2), arena_r=c.ARENA_R,
                 neutral_half=SCENE_NEUTRAL_HALF, left=0, right=w, blue_land=(0, w / 2), red_land=(w / 2, w),
                 arena_ry=c.ARENA_RY, neutral_oval=c.NEUTRAL_OVAL, arena_on=c.ARENA_ON,
                 hole=0.0 if c.ARENA_ON else c.CENTER_HOLE)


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
                 patches=land_patches(base.top, k, base.stretch) if base.patches else (), hole=base.hole * k,
                 stretch=base.stretch)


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
