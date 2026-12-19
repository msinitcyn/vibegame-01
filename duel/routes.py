"""Маршруты по тайлам: как дойти до цели и чего это будет стоить — для ботов (маги) и, позже, мобов.

Поле делится на тайлы: клетки CELL_COLS×CELL_ROWS (см. docs/map/cells.svg), каждая — 3×3 тайла (на поле 1×1 это
21×15). Тайлы — узлы графа; соседние (по сторонам и углам) связаны, если между центрами свободно (сетка
обхода препятствий rules/nav.py). Мелкий обход камней между центрами тайлов делает уже движение (nav_point).

Шаг стоит времени и урона, и это зависит от того, КТО идёт (Walker):
  * время — расстояние / скорость; на чужой земле маг идёт медленнее (land_slow, с поправкой на уровень);
  * неизбежный урон — земля мобов (для мага) и «Жжение» соперника, которое уже горит, — на оставшееся время;
  * худший урон — соперник включает «Жжение» в самый неудобный момент (с учётом его перезарядки) и, если маршрут
    заходит в его досягаемость, бросает весь готовый бёрст (передаётся снаружи: duel/damage.py);
  * сагренные мобы — спокойные мобы, мимо которых маршрут проходит ближе их обзора.
Моб землю мобов проходит даром и чужой земли не боится.

Маршрутов до цели — несколько и разных: сначала с разными весами «время против урона» (ROUTE_WEIGHTS: быстрый,
безопасный и между), потом — со штрафом на тайлы уже найденных (ROUTE_PENALTY), пока не наберётся ROUTE_COUNT
или не кончится время (ROUTE_BUDGET_MS). «Другой» маршрут — общих тайлов с найденными не больше ROUTE_OVERLAP.

    from duel import routes
    w = routes.Walker.of_player(match, me)
    for r in routes.find(match, w, (me.x, me.y), (x, y), n=5):
        r.time, r.dmg_now, r.dmg_worst, r.foe_land_s, r.reach_s, r.mobs, r.points
"""
import heapq
import math
import time as _time

from . import config
from .config import (BULLET_RANGE, CELL_COLS, CELL_ROWS, FOE_LAND_DPS, LAND_BURN_COOLDOWN, LAND_BURN_TIME,
                     LAND_DAMAGE, ROUTE_BUDGET_MS, ROUTE_COUNT, ROUTE_MOB_DAMAGE, ROUTE_OVERLAP, ROUTE_PENALTY,
                     ROUTE_RISK, ROUTE_WEIGHTS)
from .entities import zone_at
from .entities.mobs import mob_behavior
from .field import F

SUB = 3                                   # тайлов на сторону клетки
_SQ2 = math.sqrt(2)


class TileMap:
    """Граф тайлов поля: центры, открытые тайлы, соседи с расстояниями. Строится по сетке обхода (nav_grid)."""

    def __init__(self, match):
        f = F()
        self.cols, self.rows = CELL_COLS * SUB, CELL_ROWS * SUB
        self.x0, self.y0 = f.left, f.top
        self.w = (f.right - f.left) / self.cols
        self.h = (f.bottom - f.top) / self.rows
        n = self.cols * self.rows
        self.centers = [(self.x0 + (i % self.cols + 0.5) * self.w, self.y0 + (i // self.cols + 0.5) * self.h)
                        for i in range(n)]
        grid = match.nav_grid() if hasattr(match, "nav_grid") else None
        self.open = [grid is None or grid.cell_of(*c) not in grid.blocked for c in self.centers]
        self.nbrs = [[] for _ in range(n)]
        for i in range(n):
            if not self.open[i]:
                continue
            ci, cj = i % self.cols, i // self.cols
            for di, dj in ((1, 0), (0, 1), (1, 1), (1, -1)):       # каждое ребро — один раз, в обе стороны
                ni, nj = ci + di, cj + dj
                if not (0 <= ni < self.cols and 0 <= nj < self.rows):
                    continue
                j = nj * self.cols + ni
                if not self.open[j]:
                    continue
                if grid is not None and not grid.line_free(*self.centers[i], *self.centers[j]):
                    continue
                d = math.hypot(self.w * di, self.h * dj)
                self.nbrs[i].append((j, d))
                self.nbrs[j].append((i, d))
        self.sig = getattr(grid, "sig", None)

    def tile_of(self, x, y):
        """Тайл под точкой (за краем поля — ближайший)."""
        i = min(self.cols - 1, max(0, int((x - self.x0) / self.w)))
        j = min(self.rows - 1, max(0, int((y - self.y0) / self.h)))
        return j * self.cols + i

    def open_tile(self, x, y):
        """Ближайший открытый тайл к точке (точка у колонны — тайл рядом)."""
        t = self.tile_of(x, y)
        if self.open[t] and self.nbrs[t]:
            return t
        best = min((i for i in range(len(self.open)) if self.open[i] and self.nbrs[i]),
                   key=lambda i: (self.centers[i][0] - x) ** 2 + (self.centers[i][1] - y) ** 2, default=t)
        return best

    def name(self, t):
        """Имя тайла языком карты: «клетка-подклетка», например «18-5» (docs/map/cells.svg)."""
        ci, cj = t % self.cols, t // self.cols
        cell = (cj // SUB) * CELL_COLS + ci // SUB + 1
        sub = (cj % SUB) * SUB + ci % SUB + 1
        return f"{cell:02d}-{sub}"


def tile_map(match):
    """Граф тайлов партии (пересчёт — только если поменялись препятствия: подпись сетки обхода)."""
    cache = match.__dict__.setdefault("_tiles", {})
    grid = match.nav_grid() if hasattr(match, "nav_grid") else None
    sig = (getattr(grid, "sig", None), F().right, F().bottom)
    tm = cache.get("map")
    if tm is None or cache.get("sig") != sig:
        tm = cache["map"] = TileMap(match)
        cache["sig"] = sig
    return tm


TILE_ZONES_TTL = 1.0                     # зоны тайлов пересчитываются не чаще, с игрового времени (земля мобов ползёт медленно)


def tile_zones(match):
    """Зона центра каждого тайла (match.zone_of) и её хозяева (match.land_owners) — кеш на TILE_ZONES_TTL."""
    tm = tile_map(match)
    cache = match.__dict__.setdefault("_tile_zones", {})
    t = match.match_time
    if cache.get("map") is tm and 0 <= t - cache.get("t", -1e9) < TILE_ZONES_TTL:
        return cache["v"]
    out = []
    for (x, y) in tm.centers:
        zone = match.zone_of(x, y)
        out.append((zone, match.land_owners(zone if zone != "mobs" else zone_at(x, y))))
    cache.update(map=tm, t=t, v=out)
    return out


class Walker:
    """Кто идёт: от этого зависит цена шага."""

    def __init__(self, team=None, speed=120.0, max_hp=1.0, land_factor=1.0, slow=1.0, mob=False, ident=None):
        self.team, self.speed, self.max_hp = team, max(1.0, speed), max_hp
        self.land_factor, self.slow, self.mob, self.ident = land_factor, slow, mob, ident

    @classmethod
    def of_player(cls, match, p):
        factor = match.land_factor(p) if hasattr(match, "land_factor") else 1.0
        slow = match.land_slow(p) if hasattr(match, "land_slow") else 1.0
        # скорость без замедления чужой земли: его маршрут учитывает по тайлам сам
        speed = p.speed / slow if match.zone_of(p.x, p.y) == match.foe_zone_of(p) and slow > 0 else p.speed
        return cls(p.team, speed, p.max_hp, factor, slow, False, p)

    @classmethod
    def of_mob(cls, mob):
        return cls(None, getattr(mob, "speed", config.MOB_SPEED), getattr(mob, "max_hp", 1), 0.0, 1.0, True, mob)


class Route:
    """Найденный маршрут: тайлы, точки (центры тайлов, последняя — сама цель) и его оценка."""

    __slots__ = ("tiles", "points", "length", "time", "dmg_now", "dmg_worst", "foe_land_s", "reach_s", "mobs",
                 "weight")

    def __init__(self, tiles, points):
        self.tiles, self.points = tiles, points
        self.length = self.time = self.dmg_now = self.dmg_worst = self.foe_land_s = self.reach_s = 0.0
        self.mobs = ()                    # спокойные мобы, которых маршрут сагрит
        self.weight = 0.0                 # с каким весом «время против урона» найден

    def __repr__(self):
        return (f"Route({len(self.tiles)} тайлов, {self.time:.1f} с, урон {self.dmg_now:.0f}..{self.dmg_worst:.0f}, "
                f"чужая земля {self.foe_land_s:.1f} с, мобов {len(self.mobs)})")


class Costs:
    """Цены тайлов для ходока на этот момент партии: время на пиксель, урон в секунду, чужая ли земля,
    досягаемость соперника, мобы, которых тайл агрит. Считается один раз на решение и годится для всех целей."""

    def __init__(self, match, walker, foe=None, foe_burst=0.0):
        tm = tile_map(match)
        self.tm, self.walker, self.foe_burst = tm, walker, foe_burst
        n = len(tm.centers)
        team = walker.team
        self.foe = foe
        if foe is None and team is not None and not walker.mob:
            foes = [q for q in match.players if q.team != team and q.dead_at is None]
            self.foe = foes[0] if foes else None
        foe = self.foe
        # «Жжение» соперника: горит ли сейчас, сколько осталось, через сколько сможет включить
        self.burn_left = max((q.land_burn for q in match.players if foe is not None and q.team == foe.team), default=0.0)
        self.burn_ready = 0.0 if self.burn_left > 0 else min(
            (q.land_burn_cd for q in match.players if foe is not None and q.team == foe.team), default=1e9)
        self.burn_dps = 0.0 if walker.mob else FOE_LAND_DPS * LAND_DAMAGE * walker.land_factor
        mob_rate = 0.0 if walker.mob else match.mob_land_rate() * walker.max_hp
        self.t_px = [0.0] * n                  # секунд на пиксель
        self.mobland = [0.0] * n               # урон земли мобов, жизней в секунду
        self.foe_land = [False] * n
        self.reach = [False] * n
        self.aggro = [()] * n
        calm = []
        if not walker.mob:
            for x in match.mobs:
                if x.alive and x.zombie_of is None and x.target is None:
                    b = mob_behavior(x.behavior)
                    calm.append((x, (b["sight_ranged"] if x.ranged else b["sight"]) + getattr(x, "radius", 10)))
        zones = tile_zones(match) if not walker.mob and team is not None else None
        for i, (cx, cy) in enumerate(tm.centers):
            if not tm.open[i]:
                continue
            slow = 1.0
            if zones is not None:
                zone, owners = zones[i]
                if owners and team not in owners:
                    self.foe_land[i] = True
                    slow = walker.slow
                elif zone == "mixed":
                    self.foe_land[i] = True          # центр — земля обоих: жжёт, но не замедляет
                if zone == "mobs":
                    self.mobland[i] = mob_rate
            self.t_px[i] = 1.0 / (walker.speed * max(0.05, slow))
            if foe is not None and math.hypot(cx - foe.x, cy - foe.y) <= BULLET_RANGE:
                self.reach[i] = True
            if calm:
                self.aggro[i] = tuple(x.id for x, r in calm if math.hypot(cx - x.x, cy - x.y) <= r)
        burn_soon = self.burn_left > 0 or self.burn_ready < LAND_BURN_TIME * 2
        risk = self.burn_dps * ROUTE_RISK if burn_soon else 0.0
        now = self.burn_dps if self.burn_left > 0 else 0.0
        # урон в секунду на тайле для поиска (точная оценка — в evaluate, по времени маршрута)
        self.rate = [self.mobland[i] + ((now + risk) if self.foe_land[i] else 0.0) for i in range(n)]

    # ------------------------------------------------------------------ поиск

    def search(self, src, weight, penalty=None, goal=None):
        """Дейкстра от тайла src: (стоимость, родитель) по всем тайлам (или до goal). weight — секунд за жизнь;
        penalty — {тайл: множитель цены} (тайлы уже найденных маршрутов)."""
        tm = self.tm
        n = len(tm.centers)
        dist = [math.inf] * n
        parent = [-1] * n
        dist[src] = 0.0
        heap = [(0.0, src)]
        t_px, rate, aggro, nbrs = self.t_px, self.rate, self.aggro, tm.nbrs
        mob_w = weight * ROUTE_MOB_DAMAGE
        while heap:
            d, a = heapq.heappop(heap)
            if d > dist[a]:
                continue
            if a == goal:
                break
            for b, length in nbrs[a]:
                t = length * (t_px[a] + t_px[b]) * 0.5
                c = t * (1.0 + weight * (rate[a] + rate[b]) * 0.5) + (mob_w * len(aggro[b]) if aggro[b] else 0.0)
                if penalty is not None and b in penalty:
                    c *= penalty[b]               # тайл найденных маршрутов: штраф за каждый, где он был
                nd = d + c
                if nd < dist[b]:
                    dist[b] = nd
                    parent[b] = a
                    heapq.heappush(heap, (nd, b))
        return dist, parent

    @staticmethod
    def path(parent, src, dst):
        if dst != src and parent[dst] < 0:
            return None
        out = [dst]
        while out[-1] != src:
            out.append(parent[out[-1]])
        out.reverse()
        return out

    # ------------------------------------------------------------------ оценка

    def evaluate(self, tiles, start, end, weight=0.0):
        """Маршрут по тайлам от точки start до end с оценкой (время, урон, чужая земля, досягаемость, мобы)."""
        tm = self.tm
        pts = [start] + [tm.centers[t] for t in tiles[1:-1]] + [end]
        r = Route(tiles, pts[1:])
        r.weight = weight
        t_now, on_foe, mobs = 0.0, [], set()
        reach_s = foe_s = mob_dmg = length = 0.0
        for k in range(len(pts) - 1):
            (ax, ay), (bx, by) = pts[k], pts[k + 1]
            seg = math.hypot(bx - ax, by - ay)
            ta, tb = tiles[min(k, len(tiles) - 1)], tiles[min(k + 1, len(tiles) - 1)]
            dt_a = seg * 0.5 * self.t_px[ta]
            dt_b = seg * 0.5 * self.t_px[tb]
            for tile, dt in ((ta, dt_a), (tb, dt_b)):
                if self.foe_land[tile]:
                    on_foe.append((t_now, t_now + dt))
                    foe_s += dt
                if self.reach[tile]:
                    reach_s += dt
                mob_dmg += self.mobland[tile] * dt
                mobs.update(self.aggro[tile])
                t_now += dt
            length += seg
        r.length, r.time, r.foe_land_s, r.reach_s, r.mobs = length, t_now, foe_s, reach_s, tuple(sorted(mobs))
        burn_now = self.burn_dps * _overlap(on_foe, 0.0, self.burn_left) if self.burn_left > 0 else 0.0
        r.dmg_now = mob_dmg + burn_now
        r.dmg_worst = mob_dmg + self.burn_dps * self.worst_burn(on_foe) + (self.foe_burst if reach_s > 0 else 0.0)
        return r

    def worst_burn(self, on_foe):
        """Секунды под «Жжением», если соперник включит его в самый неудобный момент (с учётом перезарядки)."""
        if not on_foe or self.burn_dps <= 0:
            return 0.0
        windows = []
        if self.burn_left > 0:
            windows.append((0.0, self.burn_left))
            first = self.burn_left + LAND_BURN_COOLDOWN       # следующее — только после перезарядки
        else:
            first = self.burn_ready
        starts = [first] + [a for a, _ in on_foe if a > first]
        best = max(_overlap(on_foe, s, s + LAND_BURN_TIME) for s in starts)
        return max(_overlap(on_foe, a, b) for a, b in windows) + best if windows else best


def _overlap(intervals, a, b):
    """Сколько секунд из [a, b] приходится на интервалы."""
    if b <= a:
        return 0.0
    return sum(max(0.0, min(b, y) - max(a, x)) for x, y in intervals)


def _distinct(tiles, found):
    """Маршрут заметно другой: общих тайлов с каждым найденным не больше ROUTE_OVERLAP (от короткого)."""
    s = set(tiles)
    for r in found:
        common = len(s.intersection(r.tiles))
        if common > ROUTE_OVERLAP * min(len(s), len(r.tiles)):
            return False
    return True


def find(match, walker, start, end, n=ROUTE_COUNT, costs=None, deadline=None):
    """До n разных маршрутов от точки start до end, от быстрого к безопасному. Всегда хотя бы один (если цель
    достижима); время — не больше ROUTE_BUDGET_MS (или до deadline — perf_counter)."""
    return find_many(match, walker, start, [end], n, costs, deadline)[0]


def find_many(match, walker, start, ends, n=ROUTE_COUNT, costs=None, deadline=None):
    """Маршруты к нескольким целям за одно решение: [список маршрутов для каждой цели]. Поиски с весами
    ROUTE_WEIGHTS — общие на все цели (одна Дейкстра на вес), «другие» маршруты со штрафом — пока есть время."""
    if deadline is None:
        deadline = _time.perf_counter() + ROUTE_BUDGET_MS / 1000.0
    costs = costs or Costs(match, walker)
    tm = costs.tm
    src = tm.open_tile(*start)
    dsts = [tm.open_tile(*e) for e in ends]
    found = [[] for _ in ends]
    for w in ROUTE_WEIGHTS:
        _, parent = costs.search(src, w)
        for k, dst in enumerate(dsts):
            if len(found[k]) >= n:
                continue
            tiles = Costs.path(parent, src, dst)
            if tiles is not None and _distinct(tiles, found[k]):
                found[k].append(costs.evaluate(tiles, start, ends[k], w))
        if _time.perf_counter() > deadline and all(found):
            return [_sorted(f) for f in found]
    mid = ROUTE_WEIGHTS[len(ROUTE_WEIGHTS) // 2]
    for k, dst in enumerate(dsts):
        tries = 0
        while len(found[k]) < n and tries < n * 2 and _time.perf_counter() < deadline:
            tries += 1
            penalty = {}
            for r in found[k]:
                for t in r.tiles:
                    penalty[t] = penalty.get(t, 1.0) * ROUTE_PENALTY
            _, parent = costs.search(src, mid, penalty, goal=dst)
            tiles = Costs.path(parent, src, dst)
            if tiles is None:
                break
            if _distinct(tiles, found[k]):
                found[k].append(costs.evaluate(tiles, start, ends[k], mid))
    return [_sorted(f) for f in found]


def _sorted(routes):
    return sorted(routes, key=lambda r: r.time)
