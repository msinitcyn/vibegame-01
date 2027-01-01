"""Подземелье уровня приключения (openspec dungeon-look-and-hazards): залы и коридоры, виды стен, лава, ловушки,
факелы. Граф клеток лабиринта (Level.passages) остаётся — по нему ходят мобы и погоня; здесь — как он выглядит
и чем опасен. Всё случайное — из rng партии: то же зерно — тот же уровень.

Порядок (duel/adventure.py _fill): pick_halls → (граф готов) → build_walls → narrow_passages → … размещение
кемпов, пачек, магазинов, босса … → place_lava → place_traps → add_corridors → place_torches → свет.
"""
import math

from . import config
from .config import (ADVENTURE_BRICK, ADVENTURE_CELL, ADVENTURE_CORRIDOR_TILT, ADVENTURE_CORRIDORS, ADVENTURE_CRACKED,
                     ADVENTURE_CRACKED_SAVE, ADVENTURE_GRATES, ADVENTURE_HALL_JAG, ADVENTURE_HALLS, ADVENTURE_LAVA,
                     ADVENTURE_MIN_GAP, ADVENTURE_NARROW, ADVENTURE_NARROW_GAP, ADVENTURE_TORCH_CORRIDOR,
                     ADVENTURE_TORCH_EVERY, ADVENTURE_TRAP_KINDS, ADVENTURE_TRAPS, ADVENTURE_WALL_W, LAVA_LIGHT_R,
                     LAVA_W, SPIKES_R, TORCH_LIGHT_R, TRAP_HIT, TRAP_IDLE, TRAP_WARN, TURRET_R)
from .rules.hazards import Lava, Trap


def edge(a, b):
    return (a, b) if a < b else (b, a)


def add_seg(m, kind, ax, ay, bx, by):
    """Стена-капсула от (ax, ay) до (bx, by)."""
    return m.add_obstacle(kind, ax, ay, math.atan2(by - ay, bx - ax), math.hypot(bx - ax, by - ay))


def side_of(a, b, cell=ADVENTURE_CELL):
    """Общая сторона соседних клеток a, b: концы отрезка (пикс)."""
    (c, r), (c2, r2) = sorted((a, b))
    top = config.TOP
    if c2 != c:                                           # b справа: вертикальная сторона x = (c + 1) * cell
        x = (c + 1) * cell
        return (x, top + r * cell), (x, top + (r + 1) * cell)
    y = top + (r + 1) * cell                              # b снизу: горизонтальная сторона
    return (c * cell, y), ((c + 1) * cell, y)


# ------------------------------------------------------------------ залы

def pick_halls(rng, level, keep=()):
    """Залы 2×2: блоки клеток без входа, выхода и keep, не пересекаются; внутренние стены зала снимаются
    (проходы добавляются в граф). Возвращает список блоков (левая верхняя клетка)."""
    blocks = [(c, r) for r in range(level.rows - 1) for c in range(level.cols - 1)]
    rng.shuffle(blocks)
    used, halls = set(), []
    for c, r in blocks:
        cells = {(c, r), (c + 1, r), (c, r + 1), (c + 1, r + 1)}
        if cells & used or cells & set(keep) or level.start in cells or level.finish in cells:
            continue
        halls.append((c, r))
        used |= cells
        for a, b in (((c, r), (c + 1, r)), ((c, r + 1), (c + 1, r + 1)), ((c, r), (c, r + 1)),
                     ((c + 1, r), (c + 1, r + 1))):
            level.passages.add(edge(a, b))
        if len(halls) >= ADVENTURE_HALLS:
            break
    level.halls = halls
    level.hall_of = {cell: i for i, (c, r) in enumerate(halls)
                     for cell in ((c, r), (c + 1, r), (c, r + 1), (c + 1, r + 1))}
    return halls


# ------------------------------------------------------------------ стены

def build_walls(m, level, dist):
    """Стены между соседними клетками без прохода. Вид: треснувшая (слом срезает путь хотя бы на
    ADVENTURE_CRACKED_SAVE шагов; доля ADVENTURE_CRACKED), решётка (ADVENTURE_GRATES), кирпич (ADVENTURE_BRICK),
    иначе камень. Стены на краю зала — ломаные (излом ADVENTURE_HALL_JAG)."""
    rng = m.rng
    closed = sorted(edge((c, r), n) for c in range(level.cols) for r in range(level.rows)
                    for n in ((c + 1, r), (c, r + 1)) if n[0] < level.cols and n[1] < level.rows
                    and edge((c, r), n) not in level.passages)
    cand = [e for e in closed if abs(dist.get(e[0], 0) - dist.get(e[1], 0)) >= ADVENTURE_CRACKED_SAVE]
    cracked = set(rng.sample(cand, min(len(cand), round(len(closed) * ADVENTURE_CRACKED))))
    rest = [e for e in closed if e not in cracked]
    grates = set(rng.sample(rest, min(len(rest), round(len(closed) * ADVENTURE_GRATES))))
    level.cracked, level.walls = {}, []
    for e in closed:
        (ax, ay), (bx, by) = side_of(*e)
        if e in cracked:
            o = add_seg(m, "maze_cracked", ax, ay, bx, by)
            level.cracked[o] = e
            level.walls.append((o, e))
            continue
        if e in grates:
            level.walls.append((add_seg(m, "maze_grate", ax, ay, bx, by), e))
            continue
        kind = "maze_brick" if rng.random() < ADVENTURE_BRICK else "maze_wall"
        hall_edge = (e[0] in level.hall_of) != (e[1] in level.hall_of) or \
            (e[0] in level.hall_of and level.hall_of[e[0]] != level.hall_of.get(e[1]))
        if hall_edge:                                     # край зала — ломаный: излом посередине
            j = rng.uniform(-ADVENTURE_HALL_JAG, ADVENTURE_HALL_JAG)
            mx, my = (ax + bx) / 2, (ay + by) / 2
            nx, ny = (1.0, 0.0) if ax == bx else (0.0, 1.0)
            mx, my = mx + nx * j, my + ny * j
            level.walls.append((add_seg(m, kind, ax, ay, mx, my), e))
            level.walls.append((add_seg(m, kind, mx, my, bx, by), e))
        else:
            level.walls.append((add_seg(m, kind, ax, ay, bx, by), e))


def narrow_passages(m, level, cell=ADVENTURE_CELL):
    """Часть проходов (ADVENTURE_NARROW, кроме внутренних в залах) сужена выступами стен с обоих краёв: чистая щель
    посередине — ADVENTURE_NARROW_GAP (с учётом толщины стен; не уже ADVENTURE_MIN_GAP)."""
    gap = max(ADVENTURE_NARROW_GAP, ADVENTURE_MIN_GAP)
    stub = (cell - gap) / 2 - ADVENTURE_WALL_W / 2
    edges = sorted(e for e in level.passages
                   if not (e[0] in level.hall_of and level.hall_of[e[0]] == level.hall_of.get(e[1])))
    level.narrow = m.rng.sample(edges, round(len(edges) * ADVENTURE_NARROW))
    for e in level.narrow:
        (ax, ay), (bx, by) = side_of(*e)
        ux, uy = (bx - ax) / cell, (by - ay) / cell
        level.walls.append((add_seg(m, "maze_wall", ax, ay, ax + ux * stub, ay + uy * stub), e))
        level.walls.append((add_seg(m, "maze_wall", bx - ux * stub, by - uy * stub, bx, by), e))


def open_wall(level, o):
    """Сломана треснувшая стена o: в графе — новый проход (и для мобов)."""
    e = level.cracked.pop(o, None)
    if e is None:
        return False
    level.passages.add(e)
    return True


# ------------------------------------------------------------------ коридоры

def add_corridors(m, level, taken, cell=ADVENTURE_CELL):
    """Прямые клетки-коридоры (два прохода напротив, не зал, не занятые) — часть (ADVENTURE_CORRIDORS) получает
    стены вдоль, под небольшим углом (концы сдвинуты на ±ADVENTURE_CORRIDOR_TILT): чистая ширина — не меньше
    ADVENTURE_MIN_GAP."""
    rng = m.rng
    nb = {}
    for a, b in level.passages:
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    cells = []
    for c in range(level.cols):
        for r in range(level.rows):
            x = (c, r)
            if x in level.hall_of or x in taken or x in (level.start, level.finish):
                continue
            ns = sorted(nb.get(x, []))
            if len(ns) == 2 and (ns[0][0] == ns[1][0] or ns[0][1] == ns[1][1]) and ns[0] != ns[1]:
                cells.append(x)
    level.corridors = rng.sample(cells, round(len(cells) * ADVENTURE_CORRIDORS))
    base = ADVENTURE_MIN_GAP / 2 + ADVENTURE_WALL_W / 2 + 4
    for c, r in level.corridors:
        x0, y0 = c * cell, config.TOP + r * cell
        horizontal = (c - 1, r) in nb.get((c, r), []) or (c + 1, r) in nb.get((c, r), [])
        for sign in (-1, 1):
            o1 = base + rng.uniform(0, ADVENTURE_CORRIDOR_TILT)
            o2 = base + rng.uniform(0, ADVENTURE_CORRIDOR_TILT)
            kind = "maze_brick" if rng.random() < ADVENTURE_BRICK else "maze_wall"
            if horizontal:
                cy = y0 + cell / 2
                o = add_seg(m, kind, x0 + 6, cy + sign * o1, x0 + cell - 6, cy + sign * o2)
            else:
                cx = x0 + cell / 2
                o = add_seg(m, kind, cx + sign * o1, y0 + 6, cx + sign * o2, y0 + cell - 6)
            level.walls.append((o, None))


# ------------------------------------------------------------------ лава

def place_lava(m, level, path_fn):
    """ADVENTURE_LAVA ручьёв поперёк проходов (не у входа, не у выхода, не внутри залов): от входа к выходу всегда
    есть путь без лавы. Возвращает проходы с лавой (мобы их обходят)."""
    rng = m.rng
    edges = sorted(e for e in level.passages
                   if level.start not in e and level.finish not in e
                   and not (e[0] in level.hall_of and level.hall_of[e[0]] == level.hall_of.get(e[1])))
    rng.shuffle(edges)
    lava_edges = []
    for e in edges:
        if len(lava_edges) >= ADVENTURE_LAVA:
            break
        if path_fn(level.passages - set(lava_edges) - {e}, level.start, level.finish):
            lava_edges.append(e)
    level.lava_edges = lava_edges
    for e in lava_edges:
        (ax, ay), (bx, by) = side_of(*e)
        m.lava.append(Lava(ax, ay, bx, by, LAVA_W))
    return lava_edges


# ------------------------------------------------------------------ ловушки

def place_traps(m, level, cells, cell=ADVENTURE_CELL):
    """ADVENTURE_TRAPS ловушек в клетках cells (уже без входа, выхода, кемпов, магазинов и кратчайшего пути):
    вид по весам ADVENTURE_TRAP_KINDS; фаза — сдвиг по номеру. Турель — на стене клетки (препятствие "turret")."""
    rng = m.rng
    kinds = sorted(ADVENTURE_TRAP_KINDS)
    spots = rng.sample(cells, min(ADVENTURE_TRAPS, len(cells)))
    cyc = TRAP_IDLE + TRAP_WARN + TRAP_HIT
    level.traps = []
    for i, (c, r) in enumerate(spots):
        kind = rng.choices(kinds, weights=[ADVENTURE_TRAP_KINDS[k] for k in kinds])[0]
        cx, cy = (c + 0.5) * cell, config.TOP + (r + 0.5) * cell
        sides = [d for d in ((1, 0), (-1, 0), (0, 1), (0, -1))
                 if 0 <= c + d[0] < level.cols and 0 <= r + d[1] < level.rows
                 and edge((c, r), (c + d[0], r + d[1])) not in level.passages]
        if kind == "turret" and not sides:
            kind = "spikes"                           # глухой стены нет — турель некуда повесить
        shift = cyc * i / max(1, len(spots))
        if kind == "spikes":
            tr = Trap("spikes", cx + rng.uniform(-30, 30), cy + rng.uniform(-30, 30), shift)
        elif kind == "fire_strip":
            half = cell / 2 - ADVENTURE_WALL_W
            if rng.random() < 0.5:
                tr = Trap("fire_strip", cx - half, cy, shift, cx + half, cy)
            else:
                tr = Trap("fire_strip", cx, cy - half, shift, cx, cy + half)
        else:                                             # турель — у глухой стены клетки
            dx, dy = rng.choice(sides)
            off = cell / 2 - ADVENTURE_WALL_W / 2 - TURRET_R - 2
            x, y = cx + dx * off, cy + dy * off
            o = m.add_obstacle("turret", x, y)
            tr = Trap("turret", x, y, shift, obstacle=o)
        m.traps.append(tr)
        level.traps.append((c, r))


# ------------------------------------------------------------------ факелы

def place_torches(m, level):
    """Факелы на стенах: в залах — на каждые ADVENTURE_TORCH_EVERY пикс стены, в прочих клетках — в
    ADVENTURE_TORCH_CORRIDOR раз реже; не на решётках и не на треснувших. Факел — на той стороне стены, что к
    залу (или к случайной из двух клеток). Возвращает [(x, y)]."""
    rng = m.rng
    torches = []
    carry = {}                                            # зал (или None — прочие) -> пройдено стены с прошлого факела
    for o, e in level.walls:
        if o.kind in ("maze_grate", "maze_cracked"):
            continue
        cells = [x for x in (e or ()) if x in level.hall_of]
        key = level.hall_of[cells[0]] if cells else None
        step = ADVENTURE_TORCH_EVERY if cells else ADVENTURE_TORCH_EVERY * ADVENTURE_TORCH_CORRIDOR
        length = o.length
        ux, uy = math.cos(o.angle), math.sin(o.angle)
        nx, ny = -uy, ux
        if cells:
            hc, hr = level.halls[key]
            hx, hy = (hc + 1) * ADVENTURE_CELL, config.TOP + (hr + 1) * ADVENTURE_CELL     # середина зала 2×2
            mx, my = o.x + ux * length / 2, o.y + uy * length / 2
            sign = 1 if (hx - mx) * nx + (hy - my) * ny > 0 else -1
        else:
            sign = rng.choice((-1, 1))
        run = carry.get(key, step / 2)                    # первый факел — на полшага от начала
        t = step - run
        while t <= length:
            d = ADVENTURE_WALL_W / 2 + 6
            torches.append((round(o.x + ux * t + nx * d * sign, 1), round(o.y + uy * t + ny * d * sign, 1)))
            t += step
        carry[key] = length - (t - step)
    level.torches = torches
    return torches


def static_lights(m, level):
    """Статичные светы уровня: факелы (TORCH_LIGHT_R) и лава (LAVA_LIGHT_R по точкам ручья)."""
    lights = [(x, y, TORCH_LIGHT_R) for x, y in level.torches]
    for lv in m.lava:
        lights += [(x, y, LAVA_LIGHT_R) for x, y in lv.points(LAVA_LIGHT_R)]
    return lights


__all__ = ["pick_halls", "build_walls", "narrow_passages", "open_wall", "add_corridors", "place_lava",
           "place_traps", "place_torches", "static_lights", "SPIKES_R"]
