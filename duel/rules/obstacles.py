"""Препятствия: одна физика для всех (примесь Match).

Препятствие (duel/entities/obstacles.py) держит природы из своего `blocks`; тело (маг, моб, двойник, призыв,
пуля, снаряд моба) с такой природой сквозь него не проходит — какой бы команды ни были оба. Что с пулей при
ударе, прочность, материал, прозрачность — свойства вида (`config.OBSTACLES`), правила здесь по видам не
ветвятся. Урон препятствию умножается на `MATERIAL_DAMAGE[(материал, вид урона)]`.
"""
import math

from ..config import MATERIAL_DAMAGE, MOB_HIT_COOLDOWN, MOB_SWING_TIME, MOB_WINDUP, PHYSICAL
from ..entities.obstacles import Obstacle

PUSH_PASSES = 3                       # проходов выталкивания: тело в стыке двух препятствий не застревает


def nature_of(body):
    return getattr(body, "nature", PHYSICAL)


class ObstaclesRules:
    # ------------------------------------------------------------------ список

    def add_obstacle(self, kind, x, y, angle=0.0, length=0.0, owner=None, side=None, look=None):
        o = Obstacle(kind, x, y, angle, length, owner, side, look)
        self.obstacles.append(o)
        self.obstacles_version += 1
        return o

    def age_obstacles(self, dt):
        """Время, рост; сломанные и истёкшие — убрать."""
        for o in self.obstacles:
            o.update(dt)
        alive = [o for o in self.obstacles if o.alive]
        if len(alive) != len(self.obstacles):
            gone = [o for o in self.obstacles if not o.alive]
            self.obstacles = alive
            hook = getattr(self, "on_obstacle_gone", None)
            if hook is not None:
                for o in gone:
                    hook(o)
            self.obstacles_version += 1

    def holding(self, nature):
        """Препятствия, держащие тело такой природы (список — общий на такт: не менять)."""
        key = (getattr(self, "match_time", None), getattr(self, "obstacles_version", None), id(self.obstacles),
               len(self.obstacles))
        cache = self.__dict__.get("_holding")
        if cache is None or cache[0] != key:
            cache = self._holding = (key, {})
        out = cache[1].get(nature)
        if out is None:
            out = cache[1][nature] = [o for o in self.obstacles if o.holds(nature) and o.solid]
        return out

    def _rows(self, name, pick):
        """Препятствия pick с габаритами (o, minx, miny, maxx, maxy) — общий на такт список (как holding)."""
        self.holding(PHYSICAL)                # тот же ключ такта
        cache = self._holding[1]
        rows = cache.get(name)
        if rows is None:
            rows = cache[name] = [(o,) + _box(o) for o in self.obstacles if pick(o)]
        return rows

    # ------------------------------------------------------------------ урон

    def hurt_obstacle(self, o, damage, kind):
        """Урон препятствию видом kind (bullet / melee / mob) с поправкой на материал."""
        if o.hp is None or damage <= 0:
            return
        o.hp -= damage * MATERIAL_DAMAGE.get((o.material, kind), 1.0)
        o.flash = 0.12
        if o.hp <= 0:
            self.emit("obstacle_broken", o.kind, o.x, o.y)

    # ------------------------------------------------------------------ тела

    def blocked_at(self, x, y, r, nature=PHYSICAL):
        """Препятствие, которое держит круг (x, y, r) такой природы, или None."""
        return next((o for o in self.holding(nature) if o.overlaps(x, y, r)), None)

    def push_body(self, body):
        """Тело — из всех препятствий, держащих его природу. Возвращает препятствие, которое толкнуло
        (последнее), или None."""
        hit = None
        nature = nature_of(body)
        holding = self.holding(nature)
        grid = self._holding[1].get(("grid", nature))     # (препятствие, круг?, x, y, толщина, габарит) по корзинам
        if grid is None:
            grid = self._holding[1][("grid", nature)] = _bucket(
                [(n, o, o.shape == "circle", o.x, o.y, o.thick) + _box(o) for n, o in enumerate(holding)])
        r = body.radius                       # свойство (эффекты размера) — считается раз
        rows = _near_rows(grid, body.x, body.y, r + PUSH_BUCKET_PAD)
        for _ in range(PUSH_PASSES):
            moved = False
            for _n, o, circle, ox, oy, thick, x0, y0, x1, y1 in rows:
                x, y = body.x, body.y
                if x + r <= x0 or x - r >= x1 or y + r <= y0 or y - r >= y1:
                    continue                      # дальнее препятствие (за габаритом) — без точной проверки
                if circle:                        # дальний камень — без точной проверки
                    k = thick + r
                    dx, dy = x - ox, y - oy
                    if dx >= k or dx <= -k or dy >= k or dy <= -k or dx * dx + dy * dy >= k * k:
                        continue
                if o.overlaps(x, y, r):
                    body.x, body.y = o.push_out(x, y, r)
                    hit, moved = o, True
            if not moved:
                break
        return hit

    def mob_bash(self, m, o, dt):
        """Моб видит цель, но упёрся в разрушаемое препятствие o — бьёт его своим ударом, как мага: замах MOB_WINDUP,
        удар (дуга и звук), перезарядка MOB_HIT_COOLDOWN. Цель не видна (за стеной) — стену не бьёт: незачем.
        Касание само по себе препятствие не ранит."""
        if m.bash_t > 0:
            m.bash_t = max(0.0, m.bash_t - dt)
            if m.bash_t > 0:
                return
            wall, m.bash = m.bash, None
            m.hit_cd = MOB_HIT_COOLDOWN
            m.swing = MOB_SWING_TIME
            cx, cy = wall.core(m.x, m.y)
            m.swing_dir = math.atan2(cy - m.y, cx - m.x)
            m.swing_hit = wall in self.obstacles
            if m.swing_hit:
                self.hurt_obstacle(wall, m.damage, "mob")
            return
        if o is not None and o.hp is not None and m.target is not None and not m.blind \
                and m.hit_cd == 0 and m.windup == 0:
            m.bash, m.bash_t = o, MOB_WINDUP

    # ------------------------------------------------------------------ пули и снаряды

    def shot_vs_obstacles(self, s, x0, y0, r, damage=0):
        """Пуля/снаряд s прошёл (x0, y0) → (s.x, s.y). Первое препятствие на пути, держащее его, решает:
        absorb — гаснет (препятствию урон), bounce — отражается. Не держащее, но ослабляющее — урон
        пули ×weaken (раз на препятствие). Возвращает препятствие, в которое врезался, или None."""
        nature = nature_of(s)
        first, first_t = None, None
        lx, hx = min(x0, s.x) - r, max(x0, s.x) + r          # габарит пути: дальние камни — без проверки
        ly, hy = min(y0, s.y) - r, max(y0, s.y) + r
        for o in self.obstacles:
            if o.shape == "circle":
                k = o.thick
                if o.x + k < lx or o.x - k > hx or o.y + k < ly or o.y - k > hy:
                    continue
            elif not o.solid:
                continue
            t = o.sweep(x0, y0, s.x, s.y, r)
            if t is None:
                continue
            if o.holds(nature):
                if first_t is None or t < first_t:
                    first, first_t = o, t
            elif o.weaken != 1.0 and hasattr(s, "damage"):
                seen = s.__dict__.setdefault("weakened", set())
                if id(o) not in seen:
                    seen.add(id(o))
                    s.damage *= o.weaken
        if first is None:
            return None
        hx, hy = x0 + (s.x - x0) * first_t, y0 + (s.y - y0) * first_t
        if first.bullet == "bounce" and hasattr(s, "vx"):
            nx, ny = first.normal(hx, hy)
            dot = s.vx * nx + s.vy * ny
            if dot < 0:
                s.vx, s.vy = s.vx - 2 * dot * nx, s.vy - 2 * dot * ny
            s.x, s.y = first.push_out(hx, hy, r + 1)
        else:
            s.x, s.y = hx, hy
            s.alive = False
            self.hurt_obstacle(first, damage, "bullet")
        return first

    def arena_columns(self):
        """Колонны арены: четыре по диагоналям (левые — в левой половине, верхние — статуи стрелков)."""
        from ..config import GUARDIAN_POST
        from ..field import F
        d = F().arena_r * GUARDIAN_POST / math.sqrt(2)
        for side in ("blue", "red"):
            sx = -1 if side == "blue" else 1
            for look in ("ranged", "melee"):
                sy = -1 if look == "ranged" else 1
                o = self.add_obstacle("column", F().arena[0] + sx * d, F().arena[1] + sy * d, side=side, look=look)
                o.facing = -sx                # статуя смотрит в середину арены

    # ------------------------------------------------------------------ ближний удар

    def melee_obstacles(self, p, reach, damage):
        """Ближний удар задевает разрушаемые препятствия в досягаемости."""
        for o in self.obstacles:
            if o.hp is not None and o.holds(PHYSICAL) and o.overlaps(p.x, p.y, p.radius + reach):
                self.hurt_obstacle(o, damage, "melee")

    # ------------------------------------------------------------------ видимость

    def sees(self, a, b):
        """a видит b: прямая между ними не пересекает непрозрачное препятствие. Невидимость — отдельно
        (`mob_hidden`): видеть сквозь препятствие и видеть невидимку — разные вещи."""
        x0, y0, x1, y1 = a.x, a.y, b.x, b.y
        lx, hx = (x0, x1) if x0 < x1 else (x1, x0)          # габарит взгляда: дальние препятствия — без проверки
        ly, hy = (y0, y1) if y0 < y1 else (y1, y0)
        for o, bx0, by0, bx1, by1 in self._rows("sight", lambda o: o.opaque):
            if bx1 < lx or bx0 > hx or by1 < ly or by0 > hy:
                continue
            if o.crosses(x0, y0, x1, y1):
                return False
        return True

    def free_spot(self, x, y, r, nature=PHYSICAL):
        """Свободно ли место для круга (спавн мобов, места призывов)."""
        return self.blocked_at(x, y, r, nature) is None


PUSH_BUCKET = 128                     # корзины препятствий для push_body, пикс (много стен — смотрим только соседние)
PUSH_BUCKET_PAD = 24                  # запас к радиусу тела: за проходы толчка оно сдвигается не дальше


def _bucket(rows):
    """Строки препятствий (номер, …, x0, y0, x1, y1) по корзинам PUSH_BUCKET: {(i, j): [строки]}."""
    grid = {}
    for row in rows:
        x0, y0, x1, y1 = row[-4:]
        for i in range(int(x0 // PUSH_BUCKET), int(x1 // PUSH_BUCKET) + 1):
            for j in range(int(y0 // PUSH_BUCKET), int(y1 // PUSH_BUCKET) + 1):
                grid.setdefault((i, j), []).append(row)
    return grid


def _near_rows(grid, x, y, r):
    """Строки препятствий из корзин, которые задевает квадрат (x ± r, y ± r), без повторов, в порядке списка."""
    i0, i1 = int((x - r) // PUSH_BUCKET), int((x + r) // PUSH_BUCKET)
    j0, j1 = int((y - r) // PUSH_BUCKET), int((y + r) // PUSH_BUCKET)
    if i0 == i1 and j0 == j1:
        return grid.get((i0, j0), ())
    out = {}
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            for row in grid.get((i, j), ()):
                out[row[0]] = row
    return [out[n] for n in sorted(out)]       # порядок — как в списке препятствий (толчок от порядка зависит)


def _box(o):
    """Габарит препятствия с запасом в пиксель: (minx, miny, maxx, maxy)."""
    k = o.thick + 1.0
    if o.shape == "circle":
        return o.x - k, o.y - k, o.x + k, o.y + k
    c, s = math.cos(o.angle), math.sin(o.angle)
    ax, ay = o.x + c * o.start, o.y + s * o.start
    bx, by = o.x + c * o.length, o.y + s * o.length
    return min(ax, bx) - k, min(ay, by) - k, max(ax, bx) + k, max(ay, by) + k

