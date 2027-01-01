"""Приключение: одиночный уровень-лабиринт (openspec adventure).

Уровень — партия Match на своём поле: клетки ADVENTURE_CELLS по ADVENTURE_CELL пикс, всё поле нейтральное, без
колонн, леса, магазинов, точек снабжения и волн. Лабиринт — остовное дерево обходом в глубину по match.rng плюс
ADVENTURE_LOOPS лишних проходов (и ещё, пока от входа до выхода путь один). Стены —
препятствия «maze_wall». Вход — левая верхняя клетка, выход — правая нижняя (круг ADVENTURE_EXIT_R).
В клетках — кемпы мобов с растущей землёй мобов (не ближе ADVENTURE_SAFE шагов от входа) и пачки патронов.

Второй маг партии («red») — за кадром: не виден, пули сквозь него, мобы его не видят; стоит в правой верхней
клетке, где ничего нет. Всё случайное — из match.rng: то же зерно — тот же уровень.

    m = make_level(seed, "fire")
    m.adventure.exit          # (x, y) выхода
    level_result(m)           # None — идёт, "won" — дошёл до выхода, "lost" — погиб
"""
import math
from collections import deque
from dataclasses import dataclass, field as dc_field

from . import config, field
from .config import (ADVENTURE_AMMO, ADVENTURE_CAMPS, ADVENTURE_CELL, ADVENTURE_CELLS, ADVENTURE_CHASE_EVERY,
                     ADVENTURE_CHASE_GROW, ADVENTURE_CHASE_POWER, ADVENTURE_CHASE_START, ADVENTURE_CHASE_TIER,
                     ADVENTURE_CHASE_WARN, ADVENTURE_CHASE_LAND, ADVENTURE_CHASE_LAND_GROW, ADVENTURE_CHASE_LAND_MAX,
                     ADVENTURE_BIG_LAND, ADVENTURE_BIG_LAND_R, ADVENTURE_NARROW, ADVENTURE_NARROW_GAP, ADVENTURE_EXIT_R, ADVENTURE_LOOPS, ADVENTURE_PACKS,
                     ADVENTURE_SAFE, ADVENTURE_TIERS, MOB_BLOB_R, MOB_TIERS)
from .entities import AmmoPack, Shop
from .match import Match

STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))
CAMP_KEY = 1000                   # метки кемпов приключения (не клетки поля 1..35)
CHASE_KEY = 2000                  # метки кемпов погони: CHASE_KEY + шаг


@dataclass
class Level:
    cols: int
    rows: int
    passages: set                             # открытые проходы: пары соседних клеток ((c, r), (c2, r2)), меньшая первой
    start: tuple = (0, 0)
    finish: tuple = (0, 0)
    exit: tuple = (0.0, 0.0)                  # середина клетки выхода, пикс
    camps: list = dc_field(default_factory=list)      # клетки кемпов
    packs: list = dc_field(default_factory=list)      # клетки пачек
    narrow: list = dc_field(default_factory=list)     # суженные проходы
    hops: dict = dc_field(default_factory=dict)       # (клетка, цель) -> следующая клетка пути (hop_table)
    dist: dict = dc_field(default_factory=dict)       # клетка -> шагов от входа по проходам
    chase_step: int = 0                       # погоня дошла до стольких шагов от входа
    chase_at: float = ADVENTURE_CHASE_START   # когда следующий кемп погони (секунды партии)
    chase_next: tuple = None                  # клетка следующего кемпа погони (выбрана за ADVENTURE_CHASE_WARN)
    shops: list = dc_field(default_factory=list)      # клетки магазинов (тупики)


def level_field(cols=None, rows=None, cell=ADVENTURE_CELL):
    """Поле уровня: cols × rows клеток лабиринта; всё нейтральное, арены нет."""
    if cols is None:
        cols, rows = ADVENTURE_CELLS
    width = cols * cell
    top = config.TOP
    bottom = top + rows * cell
    return field.Field(width=width, top=top, bottom=bottom, arena=(width / 2, (top + bottom) / 2), arena_r=1.0,
                       neutral_half=width, left=0, right=width, blue_land=(0, width), red_land=(width, width),
                       arena_on=False, lands=tuple("neutral" for _ in range(field.CELLS)))


def center(c, r, cell=ADVENTURE_CELL):
    return (c + 0.5) * cell, config.TOP + (r + 0.5) * cell


def edge(a, b):
    return (a, b) if a < b else (b, a)


def neighbours(cols, rows, c, r):
    return [(c + dc, r + dr) for dc, dr in STEPS if 0 <= c + dc < cols and 0 <= r + dr < rows]


def maze(rng, cols, rows, loops, start=(0, 0), finish=None):
    """Открытые проходы: остовное дерево (один путь между любыми клетками) и loops лишних проходов; если от start
    до finish путь всё ещё один — добавлять по одному, пока не станет несколько."""
    finish = finish or (cols - 1, rows - 1)
    passages, seen, stack = set(), {start}, [start]
    while stack:
        c, r = stack[-1]
        free = [n for n in neighbours(cols, rows, c, r) if n not in seen]
        if not free:
            stack.pop()
            continue
        n = rng.choice(free)
        seen.add(n)
        passages.add(edge((c, r), n))
        stack.append(n)
    closed = sorted({edge((c, r), n) for c in range(cols) for r in range(rows)
                     for n in neighbours(cols, rows, c, r)} - passages)
    extra = rng.sample(closed, min(loops, len(closed)))
    passages.update(extra)
    closed = [e for e in closed if e not in passages]
    while not several_paths(passages, start, finish) and closed:
        passages.add(closed.pop(rng.randrange(len(closed))))
    return passages


def path(passages, start, finish):
    """Проходы одного кратчайшего пути от start до finish (пусто — не дойти)."""
    adj = {}
    for a, b in passages:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    prev, q = {start: None}, deque([start])
    while q and finish not in prev:
        u = q.popleft()
        for v in sorted(adj.get(u, ())):
            if v not in prev:
                prev[v] = u
                q.append(v)
    if finish not in prev:
        return []
    out, v = [], finish
    while prev[v] is not None:
        out.append(edge(prev[v], v))
        v = prev[v]
    return out


def several_paths(passages, start, finish):
    """От start до finish больше одного пути: какой-то проход кратчайшего пути можно закрыть — и дойти всё равно."""
    return any(path(passages - {e}, start, finish) for e in path(passages, start, finish))


def steps_from(passages, start):
    """Шагов по проходам от start до каждой клетки."""
    adj = {}
    for a, b in passages:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    dist, q = {start: 0}, deque([start])
    while q:
        u = q.popleft()
        for v in adj.get(u, ()):
            if v not in dist:
                dist[v] = dist[u] + 1
                q.append(v)
    return dist


def build_walls(m, level, cell=ADVENTURE_CELL):
    """Стены между соседними клетками без прохода (края поля держит само поле)."""
    top = config.TOP
    for c in range(level.cols):
        for r in range(level.rows):
            if c + 1 < level.cols and edge((c, r), (c + 1, r)) not in level.passages:
                m.add_obstacle("maze_wall", (c + 1) * cell, top + r * cell, math.pi / 2, cell)
            if r + 1 < level.rows and edge((c, r), (c, r + 1)) not in level.passages:
                m.add_obstacle("maze_wall", c * cell, top + (r + 1) * cell, 0.0, cell)


def narrow_passages(m, level, cell=ADVENTURE_CELL):
    """Часть проходов (ADVENTURE_NARROW) сужена выступами стен с обоих краёв: посередине щель ADVENTURE_NARROW_GAP."""
    top = config.TOP
    stub = (cell - ADVENTURE_NARROW_GAP) / 2
    edges = sorted(level.passages)
    level.narrow = m.rng.sample(edges, round(len(edges) * ADVENTURE_NARROW))
    for (c, r), (c2, r2) in level.narrow:
        if c2 != c:                           # проход вправо: стена на x = (c + 1) * cell, вертикальная
            x, y = (c + 1) * cell, top + r * cell
            m.add_obstacle("maze_wall", x, y, math.pi / 2, stub)
            m.add_obstacle("maze_wall", x, y + cell - stub, math.pi / 2, stub)
        else:                                 # проход вниз: горизонтальная на y = top + (r + 1) * cell
            x, y = c * cell, top + (r + 1) * cell
            m.add_obstacle("maze_wall", x, y, 0.0, stub)
            m.add_obstacle("maze_wall", x + cell - stub, y, 0.0, stub)


def make_level(seed=None, hero=None):
    """Партия-уровень: лабиринт, кемпы, пачки патронов; маг у входа с ADVENTURE_AMMO патронами."""
    cols, rows = ADVENTURE_CELLS
    m = Match(seed=seed, heroes={"blue": hero} if hero else None, field_=level_field(cols, rows))
    with field.use(m.field):
        _fill(m, cols, rows)
    m.number_new()
    return m


def _fill(m, cols, rows):
    rng = m.rng
    m.obstacles, m.stumps, m.shops, m.supply = [], [], [], []
    m.mobs, m.artifacts, m.ammo_packs = [], [], []
    m.ammo_timer = {p: math.inf for p in m.players}
    m.sight_walls = True                      # за стенами не видно (duel/snapshot.py _sight)
    m.sight_explore = True                    # земля мобов и пачки — какими маг их видел последний раз
    m.next_wave = math.inf                    # волн нет: кемпы ставит уровень
    m.started = True                          # старт партии (заряды героя) не нужен: патроны — уровня
    level = Level(cols, rows, maze(rng, cols, rows, ADVENTURE_LOOPS), start=(0, 0), finish=(cols - 1, rows - 1))
    level.exit = center(*level.finish)
    build_walls(m, level)
    narrow_passages(m, level)
    hideout = (cols - 1, 0)                   # здесь стоит «за кадром» второй маг: кемпов и пачек нет
    dist = steps_from(level.passages, level.start)
    free = [(c, r) for r in range(rows) for c in range(cols)
            if (c, r) not in (level.start, level.finish, hideout)]
    ends = [x for x in free if sum(1 for e in level.passages if x in e) == 1]   # тупики — для магазинов
    level.shops = rng.sample(ends, min(2, len(ends)))
    free = [x for x in free if x not in level.shops]
    spots = [x for x in free if dist.get(x, 0) >= ADVENTURE_SAFE]
    level.camps = rng.sample(spots, min(ADVENTURE_CAMPS, len(spots)))
    rest = [x for x in free if x not in level.camps]
    level.packs = rng.sample(rest, min(ADVENTURE_PACKS, len(rest)))
    tiers = sorted(ADVENTURE_TIERS)
    level.dist = dist
    level.hops = hop_table(level)
    m.maze_nav = lambda mob, gx, gy: maze_nav(m, mob, gx, gy)   # мобы ходят по проходам, не по сетке поля
    big = set(rng.sample(range(len(level.camps)), round(len(level.camps) * ADVENTURE_BIG_LAND)))
    for i, (c, r) in enumerate(level.camps):
        tier = rng.choices(tiers, weights=[ADVENTURE_TIERS[t] for t in tiers])[0]
        _camp(m, CAMP_KEY + i, c, r, tier)
        if i in big:                          # большая земля: мимо не пройти, не разозлив
            m.mob_blobs[CAMP_KEY + i].r = ADVENTURE_BIG_LAND_R
    for c, r in level.packs:
        m.ammo_packs.append(AmmoPack(*center(c, r), life=1e9))
    for kind, (c, r) in zip(rng.sample(["blue", "arena"], 2), level.shops):   # свой и нейтральный — где какой, не
        m.shops.append(Shop(kind, *center(c, r)))                          # знаешь, пока не дойдёшь
    me, ghost = m.blue, m.red
    me.x, me.y = center(*level.start)
    me.ammo = ADVENTURE_AMMO
    ghost.offstage = True
    ghost.x, ghost.y = center(*hideout)
    m.adventure = level


def _camp(m, key, c, r, tier, power=1.0):
    """Кемп tier в клетке (c, r): пятно земли мобов с меткой key и мобы внутри клетки; power — множитель жизней и
    урона."""
    x, y = center(c, r)
    m.grow_mob_blob(key, at=(x, y))
    m.mob_blobs[key].r = max(m.mob_blobs[key].r, MOB_BLOB_R)
    half = ADVENTURE_CELL / 2 - 30
    data = dict(MOB_TIERS[tier])
    data["hp"], data["damage"] = round(data["hp"] * power), round(data["damage"] * power)
    m.spawn_camp(key, x, y, tier, data,
                 inside=lambda q: abs(q[0] - x) < half and abs(q[1] - y) < half)


def adventure_tick(m):
    """Погоня (как флот в FTL): с ADVENTURE_CHASE_START каждые ADVENTURE_CHASE_EVERY с — кемп сильных мобов в
    случайной клетке на шаг дальше от входа, чем прошлый. Позади мага лабиринт зарастает — медлить нельзя."""
    lv = m.adventure
    if lv.chase_next is None and m.match_time >= lv.chase_at - ADVENTURE_CHASE_WARN:
        ring = sorted(x for x, d in lv.dist.items() if d == lv.chase_step + 1 and x != lv.finish)
        lv.chase_next = m.rng.choice(ring) if ring else ()       # () — дальше шагать некуда
    if m.match_time < lv.chase_at:
        return
    lv.chase_at += ADVENTURE_CHASE_EVERY
    lv.chase_step += 1
    cell, lv.chase_next = lv.chase_next, None
    if cell:
        key = CHASE_KEY + lv.chase_step
        _camp(m, key, *cell, ADVENTURE_CHASE_TIER,
              ADVENTURE_CHASE_POWER * (1 + ADVENTURE_CHASE_GROW * (lv.chase_step - 1)))
        blob = m.mob_blobs[key]
        blob.r, blob.grow, blob.max = ADVENTURE_CHASE_LAND, ADVENTURE_CHASE_LAND_GROW, ADVENTURE_CHASE_LAND_MAX


def hop_table(level):
    """Следующая клетка пути по проходам: {(откуда, куда): соседняя клетка} (обход в ширину от каждой клетки)."""
    nb = {}
    for a, b in level.passages:
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    hops = {}
    for goal in nb:                           # от цели — кто к ней на шаг ближе
        seen, q = {goal}, deque([goal])
        while q:
            cur = q.popleft()
            for n in sorted(nb[cur]):
                if n not in seen:
                    seen.add(n)
                    hops[(n, goal)] = cur
                    q.append(n)
    return hops


def maze_nav(m, mob, gx, gy, cell=ADVENTURE_CELL):
    """Куда шагать мобу к (gx, gy) на уровне: в той же клетке — прямо; иначе — к середине прохода в следующую
    клетку пути, у самого прохода — сквозь него, на полклетки дальше."""
    lv = m.adventure
    here, goal = cell_of(mob.x, mob.y, lv), cell_of(gx, gy, lv)
    if here == goal:
        return gx, gy
    nxt = lv.hops.get((here, goal))
    if nxt is None:
        return gx, gy
    (ax, ay), (bx, by) = center(*here), center(*nxt)
    dx, dy = (bx - ax) / 2, (by - ay) / 2
    door = ax + dx, ay + dy
    if math.hypot(mob.x - door[0], mob.y - door[1]) < mob.radius + 10:
        return door[0] + dx * 0.5, door[1] + dy * 0.5
    return door


def cell_of(x, y, level, cell=ADVENTURE_CELL):
    c = min(level.cols - 1, max(0, int(x // cell)))
    r = min(level.rows - 1, max(0, int((y - config.TOP) // cell)))
    return c, r


def level_result(m):
    """None — уровень идёт; "won" — маг в круге выхода; "lost" — погиб."""
    me = m.blue
    if m.winner is not None and m.winner is not me:
        return "lost"
    if me.dead_at is None and math.hypot(me.x - m.adventure.exit[0], me.y - m.adventure.exit[1]) <= ADVENTURE_EXIT_R:
        return "won"
    return None
