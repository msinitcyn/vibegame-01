"""Обход препятствий мобами: сетка поля и поиск пути (A*).

Клетка закрыта, если препятствие, держащее физическое тело (колонна, «Стенки»…), или старая стена ближе
радиуса моба с запасом. Сетка пересчитывается только когда препятствия поменялись (подпись) и только у
препятствий. Прямо свободно — моб идёт прямо; иначе — к самой дальней видимой точке найденного пути."""

import heapq
import math
from functools import lru_cache

from ..config import NAV_CELL, NAV_REPATH, PHYSICAL, TOP, WALL_H, WALL_W
from ..field import F

LOOKAHEAD = 8                  # сколько точек пути вперёд проверять для сглаживания
MAX_EXPAND = 6000              # предел раскрытых клеток A* (поле ~4–5 тыс. клеток)
_SQ2 = math.sqrt(2)
_STEPS = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
          (1, 1, _SQ2), (1, -1, _SQ2), (-1, 1, _SQ2), (-1, -1, _SQ2))


def signature(obstacles, walls):
    """Подпись препятствий: поменялась — сетку пересчитать."""
    return (tuple((o.kind, round(o.x), round(o.y), round(o.angle, 3), round(o.length), round(o.start))
                  for o in obstacles if o.holds(PHYSICAL) and o.solid)
            + tuple((id(w), round(w.x), round(w.y1), round(w.y2)) for w in walls))


@lru_cache(maxsize=8)
def outside_mob_land(field, r, cell):
    """Клетки, где тело радиуса r не помещается на территории мобов (овал и дорожки) — для мобов волны закрыты.
    Поле постоянное — считается раз на поле."""
    cols = int(math.ceil((field.right - field.left) / cell))
    rows = int(math.ceil((field.bottom - TOP) / cell))
    out = set()
    for i in range(cols):
        for j in range(rows):
            if not field.mob_land_has(field.left + (i + 0.5) * cell, TOP + (j + 0.5) * cell, r):
                out.add((i, j))
    return frozenset(out)


class NavGrid:
    """Сетка проходимости для тела радиуса r; confine — только по территории мобов (мобы волны)."""

    def __init__(self, obstacles, walls, r, sig=None, confine=False):
        self.sig = signature(obstacles, walls) if sig is None else sig
        self.cell = NAV_CELL
        self.x0, self.y0 = F().left, TOP
        self.cols = int(math.ceil((F().right - F().left) / self.cell))
        self.rows = int(math.ceil((F().bottom - TOP) / self.cell))
        self.blocked = set(outside_mob_land(F(), r, self.cell)) if confine else set()
        pad = r + self.cell * 0.35                 # запас: центр клетки свободен — и края почти тоже
        for o in obstacles:
            if not (o.holds(PHYSICAL) and o.solid):
                continue
            ax, ay, bx, by = o.axis()
            reach = o.thick + pad
            for i, j in self._cells_in(min(ax, bx) - reach, min(ay, by) - reach,
                                       max(ax, bx) + reach, max(ay, by) + reach):
                cx, cy = self.center(i, j)
                if o.gap(cx, cy) < pad:
                    self.blocked.add((i, j))
        for w in walls:
            half = WALL_H / 2 + WALL_W + pad                 # стена может стоять наискось — габарит с запасом
            for i, j in self._cells_in(w.cx - half, w.cy - half, w.cx + half, w.cy + half):
                cx, cy = self.center(i, j)
                if w.blocks(cx, cy, pad):
                    self.blocked.add((i, j))

    def _cells_in(self, x0, y0, x1, y1):
        i0, j0 = self.cell_of(x0, y0)
        i1, j1 = self.cell_of(x1, y1)
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                yield i, j

    def cell_of(self, x, y):
        i = int((x - self.x0) // self.cell)
        j = int((y - self.y0) // self.cell)
        return max(0, min(self.cols - 1, i)), max(0, min(self.rows - 1, j))

    def center(self, i, j):
        return self.x0 + (i + 0.5) * self.cell, self.y0 + (j + 0.5) * self.cell

    def line_free(self, x0, y0, x1, y1):
        """Прямой путь не задевает закрытых клеток (проверка с шагом в полклетки)."""
        if not self.blocked:
            return True
        d = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(d / (self.cell * 0.5)))
        start = self.cell_of(x0, y0)
        for k in range(1, n + 1):
            c = self.cell_of(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n)
            if c in self.blocked and c != start:
                return False
        return True

    def find(self, start, goal):
        """A* от клетки start до goal: список клеток (без start) или None. Закрытые старт и цель — проходимы
        (моба прижало к стенке; цель стоит вплотную к колонне)."""
        if start == goal:
            return []
        blocked = self.blocked
        gi, gj = goal
        openh = [(0.0, 0.0, start)]
        came = {start: None}
        cost = {start: 0.0}
        expanded = 0
        while openh:
            _, g, cur = heapq.heappop(openh)
            if cur == goal:
                path = []
                while cur != start:
                    path.append(cur)
                    cur = came[cur]
                return path[::-1]
            if g > cost.get(cur, math.inf):
                continue
            expanded += 1
            if expanded > MAX_EXPAND:
                return None
            ci, cj = cur
            for di, dj, w in _STEPS:
                ni, nj = ci + di, cj + dj
                if not (0 <= ni < self.cols and 0 <= nj < self.rows):
                    continue
                nxt = (ni, nj)
                if nxt in blocked and nxt != goal:
                    continue
                if di and dj and ((ci + di, cj) in blocked or (ci, cj + dj) in blocked):
                    continue                         # по диагонали — не срезая угол
                ng = g + w
                if ng < cost.get(nxt, math.inf):
                    cost[nxt] = ng
                    came[nxt] = cur
                    dx, dy = abs(ni - gi), abs(nj - gj)
                    h = max(dx, dy) + (_SQ2 - 1) * min(dx, dy)
                    heapq.heappush(openh, (ng + h, ng, nxt))
        return None


class NavMixin:
    """Правила матча: следующая точка пути моба к цели."""

    def nav_grid(self, confine=False):
        """Сетка для мобов на этот такт (пересчёт — только если препятствия поменялись); confine — для мобов
        волны: вне территории мобов клетки закрыты."""
        from ..config import MOB_RADIUS
        cache = self.__dict__.setdefault("_nav", {})
        grid = cache.get(confine)
        if grid is not None and cache.get(("t", confine)) == self.match_time:
            return grid                               # подпись уже сверена в этом такте
        sig = signature(self.obstacles, self.walls)
        if grid is None or grid.sig != sig:
            grid = cache[confine] = NavGrid(self.obstacles, self.walls, MOB_RADIUS, sig, confine)
        cache[("t", confine)] = self.match_time
        return grid

    @staticmethod
    def mob_confined(m):
        """Моб волны держится территории мобов (овал и дорожки); натравленные Тьмой и зомби — нет."""
        return m.home is not None and not m.unleashed and m.zombie_of is None

    def body_free(self, m, x, y):
        """Тело моба пройдёт прямо в (x, y): ни одно препятствие на пути не держит его (точная проверка поверх
        сетки — линия может пройти мимо центров закрытых клеток, а тело — задеть колонну). Уже касается и уходит
        прочь — не мешает."""
        grid = self.nav_grid(self.mob_confined(m))
        if not grid.line_free(m.x, m.y, x, y):
            return False
        d = math.hypot(x - m.x, y - m.y)
        if d < 1e-9:
            return True
        ux, uy = (x - m.x) / d, (y - m.y) / d
        r = m.radius
        for o in self.obstacles:
            if not (o.holds(PHYSICAL) and o.solid):
                continue
            g = o.gap(m.x, m.y)
            if g < r + 0.5:                           # касается: мешает, только если шаг ведёт глубже
                if o.gap(m.x + ux, m.y + uy) < g:
                    return False
                continue
            if o.sweep(m.x, m.y, x, y, r) is not None:
                return False
        return True

    def nav_point(self, m, gx, gy):
        """Куда шагать мобу m, чтобы дойти до (gx, gy): прямо свободно — сама цель; иначе — самая дальняя видимая
        из ближайших точек пути. Пути нет — цель (идёт прямо и упирается)."""
        confined = self.mob_confined(m)
        if confined:                                  # цель вне территории — идёт к ближнему её краю
            gx, gy = F().keep_in_mob_land(gx, gy, m.radius)
        grid = self.nav_grid(confined)
        if self.body_free(m, gx, gy):
            m.nav_path = None
            return gx, gy
        goal = grid.cell_of(gx, gy)
        now = self.match_time
        stale = (m.nav_path is None or m.nav_sig != grid.sig
                 or (m.nav_goal != goal and now - m.nav_at >= NAV_REPATH))
        if stale:
            m.nav_path = grid.find(grid.cell_of(m.x, m.y), goal) or []
            m.nav_goal, m.nav_sig, m.nav_at = goal, grid.sig, now
        path = m.nav_path
        here = grid.cell_of(m.x, m.y)
        if here in path:                              # дошёл до точки пути — она и всё до неё позади
            del path[:path.index(here) + 1]
        if not path:
            return gx, gy
        best = grid.center(*path[0])
        for c in path[1:LOOKAHEAD]:
            px, py = grid.center(*c)
            if not self.body_free(m, px, py):
                break
            best = (px, py)
        return best
