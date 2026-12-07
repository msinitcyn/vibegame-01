"""Дороги поля: брусчатка. Одна главная — слева направо, извилистая (вдоль неё поле насквозь не простреливается),
через площадь вокруг магазина арены. У левого и правого магазинов она растраивается: прямо, к верхнему и к
нижнему магазинам нейтральной полосы. Всё симметрично поворотом на 180° вокруг центра арены.

Дорога — только рисунок и место, где не растёт лес (лес растёт вдоль неё). Физики у неё нет.
Точки — в координатах базового поля 1000×640 (от верха игровой части), под текущее поле — растягиваются.
"""
import math
from functools import lru_cache

from .field import F

ROAD_W = 30                           # ширина дороги, пикс
PLAZA_R = 42                          # площадь вокруг магазина арены
ROADS_ON = False                      # дороги (брусчатка через поле) сейчас убраны: нейтральная полоса замощена целиком;
                                      # тропы к магазинам героев — остались
TRAILS_ON = False                     # тропы к магазинам героев сейчас убраны (ни рисунка, ни правил)
BASE_W, BASE_H = 1000.0, 640.0

# левая половина главной дороги (до центра) и две ветки от левой развилки; правые — их поворот на 180°
MAIN_LEFT = ((-30, 386), (60, 386), (125, 386), (210, 440), (300, 452), (380, 400), (440, 340), (500, 320))
FORK = 2                              # индекс развилки в MAIN_LEFT
BRANCH_UP = ((125, 386), (150, 300), (205, 190), (275, 95), (350, 40))       # к верхнему магазину: вливается в дорогу справа
# тропа (цвета земли, не брусчатка: чужой на ней горит) от главной дороги к магазину героя в углу; у красных — поворот
TRAIL_W = 20
TRAIL = ((70, 392), (42, 440), (88, 486), (40, 532), (78, 572), (44, 604))
BRANCH_DOWN = ((125, 386), (165, 490), (250, 570), (380, 612), (520, 622), (650, 612))  # к нижнему


def _catmull(pts, step=4.0):
    """Гладкая кривая через точки (Катмулл–Ром), точки через ~step пикс."""
    out = []
    p = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        n = max(1, int(math.dist(p1, p2) / step))
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * b + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2
                                    + (-a + 3 * b - 3 * c + d) * t3) for a, b, c, d in zip(p0, p1, p2, p3)))
    out.append(pts[-1])
    return out


def _to_field(pt):
    f = F()
    return f.left + pt[0] / BASE_W * f.width, f.top + pt[1] / BASE_H * (f.bottom - f.top)


def _rot(pt):
    cx, cy = F().arena
    return 2 * cx - pt[0], 2 * cy - pt[1]


@lru_cache(maxsize=8)
def _roads(key):
    """Средние линии дорог в координатах поля: [[(x, y), ...], ...] — левые половины и их повороты."""
    left = [_catmull([_to_field(p) for p in pts]) for pts in (MAIN_LEFT, BRANCH_UP, BRANCH_DOWN)]
    return [*left, *[[_rot(p) for p in line] for line in left]]


@lru_cache(maxsize=8)
def _trails(key):
    """Тропы к магазинам героев: [синих, красных]."""
    left = _catmull([_to_field(p) for p in TRAIL])
    return [left, [_rot(p) for p in left]]


def trails():
    if not TRAILS_ON:
        return []
    f = F()
    return _trails((f.left, f.top, f.width, f.bottom, f.arena))


def road_lines():
    """Средние линии бывших дорог — всегда (для рисунка-тропы, когда дороги выключены)."""
    f = F()
    return _roads((f.left, f.top, f.width, f.bottom, f.arena))


def roads():
    if not ROADS_ON:
        return []
    f = F()
    return _roads((f.left, f.top, f.width, f.bottom, f.arena))


CELL = 64                             # ячейка поиска отрезков рядом с точкой


@lru_cache(maxsize=16)
def _buckets(key, kind="road"):
    """Отрезки дорог (или троп) по ячейкам CELL (отрезок — во всех ячейках, которые задевает с запасом ROAD_W)."""
    out = {}
    pad = ROAD_W
    for line in (roads() if kind == "road" else trails()):
        for a, b in zip(line, line[1:]):
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            for cx in range(int((x0 - pad) // CELL), int((x1 + pad) // CELL) + 1):
                for cy in range(int((y0 - pad) // CELL), int((y1 + pad) // CELL) + 1):
                    out.setdefault((cx, cy), []).append((a, b))
    return out


def road_dist(x, y):
    """Расстояние от точки до средней линии ближайшей дороги (площадь в центре — тоже дорога). Дальше ROAD_W от
    всех дорог — не точно (большое число): важно только «рядом с дорогой или нет»."""
    f = F()
    cx, cy = f.arena
    best = math.hypot(x - cx, y - cy) - PLAZA_R + ROAD_W / 2 if ROADS_ON else 1e9
    near = _buckets((f.left, f.top, f.width, f.bottom, f.arena)).get((int(x // CELL), int(y // CELL)), ())
    for a, b in near:
        best = min(best, _seg(x, y, a, b))
    return min(best, 1e9)


def on_road(x, y, pad=0.0):
    """На брусчатке (дорога или площадь): здесь никто не горит — ни на чужой земле, ни в арене."""
    return road_dist(x, y) < ROAD_W / 2 + pad


def on_trail(x, y, pad=0.0):
    """На тропе к магазину героя (лес не растёт; гореть — горят, как на земле под ней)."""
    f = F()
    near = _buckets((f.left, f.top, f.width, f.bottom, f.arena), "trail").get((int(x // CELL), int(y // CELL)), ())
    return any(_seg(x, y, a, b) < TRAIL_W / 2 + pad for a, b in near)


def _seg(px, py, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)
