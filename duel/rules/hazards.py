"""Лава, ловушки и свет (openspec dungeon-look-and-hazards).

Общие правила партии — в арене списки пусты и ничего не меняется (эталон правил тот же):
    match.lava    — ручьи лавы Lava (капсулы): кто на лаве — LAVA_DPS в секунду; мобы сами не заходят
    match.traps   — ловушки Trap: шипы, огненная полоса, турель (турель — препятствие "turret" с прочностью)
    match.lights  — статичные светы (x, y, r): факелы, лава; по ним — сетка освещённости (light_grid)
    match.flashes — временные светы [x, y, r, до какого времени]: вспышки выстрелов
Фаза ловушки — по времени партии и сдвигу ловушки: повторы совпадают.
"""
import math

from ..config import (FIRE_STRIP_DPS, FIRE_STRIP_W, LAVA_DPS, LAVA_W, LIGHT_GRID, SHOT_LIGHT_R, SHOT_LIGHT_TIME,
                      SPIKES_DAMAGE, SPIKES_R, TRAP_HIT, TRAP_IDLE, TRAP_WARN, TURRET_DAMAGE, TURRET_EVERY,
                      TURRET_R, TURRET_RANGE)


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy
    t = 0.0 if ll < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ll))
    return math.hypot(px - ax - dx * t, py - ay - dy * t)


class Lava:
    """Ручей лавы: капсула от (x0, y0) до (x1, y1) шириной w. Статичен, светит."""

    def __init__(self, x0, y0, x1, y1, w=LAVA_W):
        self.id = None
        self.x0, self.y0, self.x1, self.y1, self.w = x0, y0, x1, y1, w

    def covers(self, x, y):
        return seg_dist(x, y, self.x0, self.y0, self.x1, self.y1) < self.w / 2

    def points(self, step):
        """Точки вдоль ручья через step — источники света."""
        n = max(1, int(math.hypot(self.x1 - self.x0, self.y1 - self.y0) // step))
        return [(self.x0 + (self.x1 - self.x0) * i / n, self.y0 + (self.y1 - self.y0) * i / n) for i in range(n + 1)]


class Trap:
    """Ловушка: kind — spikes (круг SPIKES_R), fire_strip (капсула до (x1, y1) шириной FIRE_STRIP_W), turret
    (препятствие obstacle с прочностью; стреляет по видимому магу). shift — сдвиг фазы, с."""

    def __init__(self, kind, x, y, shift=0.0, x1=None, y1=None, obstacle=None):
        self.id = None
        self.kind, self.x, self.y, self.shift = kind, x, y, shift
        self.x1, self.y1 = x1, y1
        self.obstacle = obstacle
        self.was = "idle"

    @property
    def alive(self):
        return self.obstacle is None or self.obstacle.alive

    def cycle(self):
        return TURRET_EVERY if self.kind == "turret" else TRAP_IDLE + TRAP_WARN + TRAP_HIT

    def phase(self, t):
        """(фаза, сколько до конца фазы): idle / warn / hit (у турели удара-фазы нет: выстрел в конце warn)."""
        cyc = self.cycle()
        k = (t + self.shift) % cyc
        idle = cyc - TRAP_WARN - (0.0 if self.kind == "turret" else TRAP_HIT)
        if k < idle:
            return "idle", idle - k
        if k < idle + TRAP_WARN:
            return "warn", idle + TRAP_WARN - k
        return "hit", cyc - k

    def covers(self, x, y, r=0.0):
        if self.kind == "spikes":
            return math.hypot(x - self.x, y - self.y) < SPIKES_R + r * 0.5
        if self.kind == "fire_strip":
            return seg_dist(x, y, self.x, self.y, self.x1, self.y1) < FIRE_STRIP_W / 2 + r * 0.5
        return False


class HazardsRules:
    """Примесь Match: лава, ловушки, вспышки света."""

    def on_lava(self, x, y):
        return any(lv.covers(x, y) for lv in self.lava)

    def hazard_hurt(self, u, amount, key):
        """Урон лавы/ловушки юниту u: дробный копится (key — своя копилка), целый — списывается; щит гасит."""
        acc = u.__dict__.setdefault("hazard_acc", {})
        acc[key] = acc.get(key, 0.0) + amount
        n = int(acc[key])
        if n <= 0:
            return
        acc[key] -= n
        if u in self.players:
            if u.dead_at is None and not u.offstage and not u.shield_absorb(n):
                self.hurt_unit(u, n, by=None)
        elif u in self.mobs:
            u.hp -= n                         # без злости и без награды
            u.flash = 0.12
            if u.hp <= 0:
                u.alive = False
        elif getattr(u, "alive", False):
            u.hurt(n)

    def hazard_units(self):
        units = [p for p in self.players if p.dead_at is None and not p.offstage]
        units += [m for m in self.mobs if m.alive]
        units += [c for c in self.clones if c.alive]
        return units

    def keep_off_lava(self, m, x0, y0):
        """Моб сам на лаву не заходит: шагнул на неё с суши — назад (отброшенный туда — ранится)."""
        if self.lava and self.on_lava(m.x, m.y) and not self.on_lava(x0, y0):
            m.x, m.y = x0, y0

    def update_hazards(self, dt):
        """Лава жжёт стоящих на ней; ловушки — по фазам; старые вспышки гаснут."""
        if self.flashes:
            self.flashes = [f for f in self.flashes if f[3] > self.match_time]
        if not self.lava and not self.traps:
            return
        units = self.hazard_units()
        for u in units:
            if self.lava and self.on_lava(u.x, u.y):
                self.hazard_hurt(u, LAVA_DPS * dt, "lava")
        for tr in self.traps:
            if not tr.alive:
                continue
            ph, _ = tr.phase(self.match_time)
            if ph != tr.was and ph == "warn":
                self.emit("trap_warn", tr.kind, tr.x, tr.y)
            if tr.kind == "spikes" and ph == "hit" and tr.was != "hit":
                self.emit("trap_hit", tr.kind, tr.x, tr.y)
                for u in units:
                    if tr.covers(u.x, u.y, u.radius):
                        self.hazard_hurt(u, SPIKES_DAMAGE, ("trap", id(tr)))
            elif tr.kind == "fire_strip" and ph == "hit":
                if tr.was != "hit":
                    self.emit("trap_hit", tr.kind, tr.x, tr.y)
                for u in units:
                    if tr.covers(u.x, u.y, u.radius):
                        self.hazard_hurt(u, FIRE_STRIP_DPS * dt, ("trap", id(tr)))
            elif tr.kind == "turret" and tr.was == "warn" and ph == "idle":
                self.turret_fire(tr)
            tr.was = ph
        self.traps = [tr for tr in self.traps if tr.alive]

    def turret_fire(self, tr):
        """Выстрел турели в ближайшего видимого мага в TURRET_RANGE (мобов не бьёт)."""
        from ..entities.mobs import MobShot
        aims = [p for p in self.players if p.dead_at is None and not p.offstage
                and math.hypot(p.x - tr.x, p.y - tr.y) <= TURRET_RANGE and self.sees(tr, p)
                and not self.mob_hidden(p)]
        if not aims:
            return
        p = min(aims, key=lambda q: math.hypot(q.x - tr.x, q.y - tr.y))
        d = math.hypot(p.x - tr.x, p.y - tr.y) or 1.0
        out = TURRET_R + 6                    # снаряд — от края турели (внутри неё он бы сразу погас)
        shot = MobShot(tr.x + (p.x - tr.x) / d * out, tr.y + (p.y - tr.y) / d * out, p, damage=TURRET_DAMAGE,
                       reach=TURRET_RANGE)
        shot.turret = True
        self.mob_shots.append(shot)
        self.emit("trap_hit", tr.kind, tr.x, tr.y)
        self.add_flash(tr.x, tr.y)

    # ------------------------------------------------------------------ свет (темнота приключения)

    def add_flash(self, x, y, r=SHOT_LIGHT_R):
        if self.sight_dark:
            self.flashes.append([x, y, r, self.match_time + SHOT_LIGHT_TIME])

    def build_light_grid(self):
        """Сетка освещённости статичными светами (self.lights): клетка LIGHT_GRID освещена, если середина — в
        радиусе света и свет её видит (стены заслоняют). Считается раз на уровень. В клетке — яркость 1..255
        (255 у самого света, к краю радиуса — 1; 0 — темно): правилам важно «не 0», клиенту — мягкий свет."""
        from ..field import F
        f = F()
        cols = int(math.ceil((f.right - f.left) / LIGHT_GRID))
        rows = int(math.ceil((f.bottom - f.top) / LIGHT_GRID))
        grid = bytearray(cols * rows)
        spot = type("Spot", (), {})
        a, b = spot(), spot()
        for x, y, r in self.lights:
            a.x, a.y = x, y
            c0, c1 = max(0, int((x - r - f.left) // LIGHT_GRID)), min(cols - 1, int((x + r - f.left) // LIGHT_GRID))
            r0, r1 = max(0, int((y - r - f.top) // LIGHT_GRID)), min(rows - 1, int((y + r - f.top) // LIGHT_GRID))
            for cr in range(r0, r1 + 1):
                for cc in range(c0, c1 + 1):
                    i = cr * cols + cc
                    b.x, b.y = f.left + (cc + 0.5) * LIGHT_GRID, f.top + (cr + 0.5) * LIGHT_GRID
                    d = math.hypot(b.x - x, b.y - y)
                    if d > r:
                        continue
                    v = max(1, round(255 * (1 - d / r)))
                    if v > grid[i] and self.sees(a, b):
                        grid[i] = v
        lv = self.__dict__.get("adventure")
        if lv is not None and lv.own:         # своя земля приключения освещена целиком (openspec adventure-own-land)
            from ..config import ADVENTURE_CELL
            for cr in range(rows):
                for cc in range(cols):
                    x, y = (cc + 0.5) * LIGHT_GRID, (cr + 0.5) * LIGHT_GRID
                    if (int(x // ADVENTURE_CELL), int(y // ADVENTURE_CELL)) in lv.own:
                        grid[cr * cols + cc] = 255
        self.light_grid = (f.left, f.top, cols, rows, grid)

    def lit(self, x, y, eyes=()):
        """Точка освещена: в своём свете кого-то из eyes (SELF_LIGHT_R), в статичном свете (сетка), во вспышке."""
        from ..config import SELF_LIGHT_R
        for e in eyes:
            if (e.x - x) ** 2 + (e.y - y) ** 2 <= SELF_LIGHT_R ** 2:
                return True
        g = self.light_grid
        if g is not None:
            left, top, cols, rows, grid = g
            cc, cr = int((x - left) // LIGHT_GRID), int((y - top) // LIGHT_GRID)
            if 0 <= cc < cols and 0 <= cr < rows and grid[cr * cols + cc]:
                return True
        for fx, fy, r, _ in self.flashes:
            if (fx - x) ** 2 + (fy - y) ** 2 <= r * r:
                return True
        return False
