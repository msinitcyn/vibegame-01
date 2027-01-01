"""Обход препятствий мобами: сетка поля и поиск пути (A*).

Клетка закрыта, если препятствие, держащее физическое тело (колонна, «Стенки»…), или старая стена ближе
радиуса моба с запасом. Сетка пересчитывается только когда препятствия поменялись (подпись) и только у
препятствий. Прямо свободно — моб идёт прямо; иначе — к самой дальней видимой точке найденного пути."""

import heapq
import math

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


class NavGrid:
    """Сетка проходимости для тела радиуса r."""

    def __init__(self, obstacles, walls, r, sig=None):
        self.sig = signature(obstacles, walls) if sig is None else sig
        self.cell = NAV_CELL
        self.x0, self.y0 = F().left, TOP
        self.cols = int(math.ceil((F().right - F().left) / self.cell))
        self.rows = int(math.ceil((F().bottom - TOP) / self.cell))
        self.blocked = set()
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
            half = getattr(w, "h", WALL_H) / 2 + WALL_W + pad                 # стена может стоять наискось — габарит с запасом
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
        blocked, cell, gx, gy = self.blocked, self.cell, self.x0, self.y0
        cmax, rmax = self.cols - 1, self.rows - 1
        dx, dy = (x1 - x0) / n, (y1 - y0) / n
        prev = start
        for k in range(1, n + 1):                     # то же, что cell_of, без вызова на каждой точке
            i = int((x0 + dx * k - gx) // cell)
            j = int((y0 + dy * k - gy) // cell)
            c = (0 if i < 0 else cmax if i > cmax else i, 0 if j < 0 else rmax if j > rmax else j)
            if c != prev:
                if c in blocked and c != start:
                    return False
                prev = c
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

    def nav_grid(self):
        """Сетка для мобов на этот такт (пересчёт — только если препятствия поменялись)."""
        from ..config import MOB_RADIUS
        cache = self.__dict__.setdefault("_nav", {})
        grid = cache.get("grid")
        if grid is not None and cache.get("t") == self.match_time:
            return grid                               # подпись уже сверена в этом такте
        # препятствия не двигаются: меняется их список (версия) и длина растущих капсул; стены — свои
        quick = (getattr(self, "obstacles_version", None), id(self.obstacles), len(self.obstacles),
                 tuple((o.length, o.start) for o in self.obstacles if o.shape != "circle"),
                 tuple((id(w), w.x, w.y1, w.y2) for w in self.walls))
        if grid is None or cache.get("quick") != quick:
            sig = signature(self.obstacles, self.walls)
            if grid is None or grid.sig != sig:
                grid = cache["grid"] = NavGrid(self.obstacles, self.walls, MOB_RADIUS, sig)
            cache["quick"] = quick
        cache["t"] = self.match_time
        return grid

    def body_free(self, m, x, y):
        """Тело моба пройдёт прямо в (x, y): ни одно препятствие на пути не держит его (точная проверка поверх
        сетки — линия может пройти мимо центров закрытых клеток, а тело — задеть колонну). Уже касается и уходит
        прочь — не мешает."""
        grid = self.nav_grid()
        if not grid.line_free(m.x, m.y, x, y):
            return False
        d = math.hypot(x - m.x, y - m.y)
        if d < 1e-9:
            return True
        ux, uy = (x - m.x) / d, (y - m.y) / d
        r = m.radius
        lx, hx = min(m.x, x) - r - 1, max(m.x, x) + r + 1    # габарит пути: дальние камни — без проверки
        ly, hy = min(m.y, y) - r - 1, max(m.y, y) + r + 1
        for o in self.obstacles:
            if o.shape == "circle":
                k = o.thick
                if o.x + k < lx or o.x - k > hx or o.y + k < ly or o.y - k > hy:
                    continue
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
        maze = getattr(self, "maze_nav", None)
        if maze is not None:                          # приключение: путь по клеткам лабиринта (duel/adventure.py)
            return maze(m, gx, gy)
        grid = self.nav_grid()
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
