"""Препятствия: одна физика для всех (примесь Match).

Препятствие (duel/entities/obstacles.py) держит природы из своего `blocks`; тело (маг, моб, двойник, призыв,
пуля, снаряд моба) с такой природой сквозь него не проходит — какой бы команды ни были оба. Что с пулей при
ударе, прочность, материал, прозрачность — свойства вида (`config.OBSTACLES`), правила здесь по видам не
ветвятся. Урон препятствию умножается на `MATERIAL_DAMAGE[(материал, вид урона)]`.
"""
import math

from ..config import MATERIAL_DAMAGE, MOB_WALL_EVERY, PHYSICAL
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
            self.obstacles = alive
            self.obstacles_version += 1

    def holding(self, nature):
        return [o for o in self.obstacles if o.holds(nature) and o.solid]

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
        holding = self.holding(nature_of(body))
        for _ in range(PUSH_PASSES):
            moved = False
            for o in holding:
                if o.overlaps(body.x, body.y, body.radius):
                    body.x, body.y = o.push_out(body.x, body.y, body.radius)
                    hit, moved = o, True
            if not moved:
                break
        return hit

    def mob_against(self, m, o, dt):
        """Моб с целью упёрся в разрушаемое препятствие — ломает его раз в MOB_WALL_EVERY."""
        if o is None or o.hp is None or m.target is None:
            return
        m.wall_cd = getattr(m, "wall_cd", 0.0) - dt
        if m.wall_cd <= 0:
            m.wall_cd = MOB_WALL_EVERY
            self.hurt_obstacle(o, m.damage, "mob")

    # ------------------------------------------------------------------ пули и снаряды

    def shot_vs_obstacles(self, s, x0, y0, r, damage=0):
        """Пуля/снаряд s прошёл (x0, y0) → (s.x, s.y). Первое препятствие на пути, держащее его, решает:
        absorb — гаснет (препятствию урон), bounce — отражается. Не держащее, но ослабляющее — урон
        пули ×weaken (раз на препятствие). Возвращает препятствие, в которое врезался, или None."""
        nature = nature_of(s)
        first, first_t = None, None
        for o in self.obstacles:
            if not o.solid:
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
        return not any(o.opaque and o.crosses(a.x, a.y, b.x, b.y) for o in self.obstacles)

    def free_spot(self, x, y, r, nature=PHYSICAL):
        """Свободно ли место для круга (спавн мобов, места призывов)."""
        return self.blocked_at(x, y, r, nature) is None
