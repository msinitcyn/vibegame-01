"""Препятствие на поле: колонна, стена деревьев, стенка — одно тело, свойства — из таблицы `OBSTACLES`.

Форма — круг (центр, r) или капсула: отрезок из (x, y) по углу angle от start до length, толщиной w.
Правила (кто проходит, что с пулей, урон) — в duel/rules/obstacles.py; здесь только геометрия и время.
Проницаемость от команды не зависит: держит природу — держит всех (owner — только для цвета и счёта).
"""
import math

from .. import config


def spec_value(v):
    """Число из таблицы: строка — имя константы config (её подменяет лаборатория), иначе само значение."""
    return getattr(config, v) if isinstance(v, str) else v


def obstacle_spec(kind):
    """Свойства вида с подставленными константами."""
    raw = config.OBSTACLES[kind]
    out = dict(raw)
    for key in ("r", "w", "hp", "time", "grow", "fade", "weaken"):
        if key in out:
            out[key] = spec_value(out[key])
    return out


class Obstacle:
    def __init__(self, kind, x, y, angle=0.0, length=0.0, owner=None, side=None, look=None):
        spec = obstacle_spec(kind)
        self.id = None
        self.kind = kind
        self.owner = owner                    # кто поставил (цвет, счёт); на проницаемость не влияет
        self.side = side                      # колонны арены: чья половина (сцены оставляют колонны сторон)
        self.look = look                      # вид для экрана (колонна: статуя стрелка или бойца)
        self.x, self.y, self.angle = x, y, angle
        self.shape = spec["shape"]
        self.thick = spec["r"] if self.shape == "circle" else spec["w"] / 2
        self.max_length = max(0.0, length)
        self.grow = spec["grow"]
        self.length = self.max_length if not self.grow else 0.0
        self.fade = spec["fade"] or 0.0
        self.blocks = spec["blocks"]
        self.opaque = spec["opaque"]
        self.hidden = spec["hidden"]
        self.bullet = spec["bullet"]
        self.weaken = spec["weaken"]
        self.material = spec["material"]
        self.hp = self.max_hp = spec["hp"]
        self.life = self.time = spec["time"]
        self.flash = 0.0                      # мигание от удара (для экрана)
        self.facing = 1                       # куда смотрит картинка (колонна-статуя)

    # ------------------------------------------------------------------ время и прочность

    @property
    def alive(self):
        return (self.hp is None or self.hp > 0) and (self.life is None or self.life > 0)

    @property
    def start(self):
        """Капсула исчезает от начала к концу за последние fade секунд жизни."""
        if not self.fade or self.life is None:
            return 0.0
        return self.length * max(0.0, 1 - self.life / self.fade)

    def update(self, dt):
        if self.life is not None:
            self.life -= dt
        if self.grow:
            self.length = min(self.max_length, self.length + self.grow * dt)
        self.flash = max(0.0, self.flash - dt)

    def holds(self, nature):
        """Держит ли тело такой природы."""
        return bool(self.blocks & nature)

    # ------------------------------------------------------------------ геометрия

    def core(self, x, y):
        """Ближайшая к точке точка «сердцевины» (центр круга или точка отрезка капсулы)."""
        if self.shape == "circle":
            return self.x, self.y
        cos, sin = math.cos(self.angle), math.sin(self.angle)
        t = max(self.start, min(self.length, (x - self.x) * cos + (y - self.y) * sin))
        return self.x + cos * t, self.y + sin * t

    @property
    def solid(self):
        """Есть ли что держать (капсула ещё не выросла или уже исчезла — нет)."""
        return self.shape == "circle" or self.length > self.start

    def gap(self, x, y):
        """Расстояние от точки до поверхности (внутри — отрицательное)."""
        cx, cy = self.core(x, y)
        return math.hypot(x - cx, y - cy) - self.thick

    def overlaps(self, x, y, r):
        return self.solid and self.gap(x, y) < r

    def normal(self, x, y):
        """Нормаль поверхности у точки (наружу)."""
        cx, cy = self.core(x, y)
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy)
        if d < 1e-9:                          # точно на оси — наружу поперёк капсулы (или вверх у круга)
            if self.shape == "circle":
                return 0.0, -1.0
            return -math.sin(self.angle), math.cos(self.angle)
        return dx / d, dy / d

    def push_out(self, x, y, r):
        """Круг (x, y, r) — на поверхность, по нормали."""
        if not self.overlaps(x, y, r):
            return x, y
        cx, cy = self.core(x, y)
        nx, ny = self.normal(x, y)
        need = self.thick + r + 0.01
        return cx + nx * need, cy + ny * need

    def axis(self):
        """Ось препятствия — отрезок (x0, y0, x1, y1); у круга — точка."""
        if self.shape == "circle":
            return self.x, self.y, self.x, self.y
        cos, sin = math.cos(self.angle), math.sin(self.angle)
        return (self.x + cos * self.start, self.y + sin * self.start,
                self.x + cos * self.length, self.y + sin * self.length)

    def path_gap(self, x0, y0, x1, y1, within=0.0):
        """Наименьшее расстояние от отрезка пути до поверхности (точно, без перебора точек). Габариты дальше
        within друг от друга — сразу within (точное значение не нужно: мимо)."""
        ax, ay, bx, by = self.axis()
        pad = self.thick + within
        if (max(x0, x1) < min(ax, bx) - pad or min(x0, x1) > max(ax, bx) + pad
                or max(y0, y1) < min(ay, by) - pad or min(y0, y1) > max(ay, by) + pad):
            return within
        return _seg_seg_dist(x0, y0, x1, y1, ax, ay, bx, by) - self.thick

    def sweep(self, x0, y0, x1, y1, r):
        """Круг радиуса r идёт из (x0, y0) в (x1, y1): доля пути, где он впервые касается препятствия,
        или None. Уже касался в начале — 0. Шаг проверки не больше толщины — тонкое не проскочить."""
        if not self.solid:
            return None
        if self.path_gap(x0, y0, x1, y1, r) >= r:       # путь нигде не подходит близко — сразу мимо
            return None
        if self.gap(x0, y0) < r:
            return 0.0
        dist = math.hypot(x1 - x0, y1 - y0)
        if dist < 1e-9:
            return None
        step = max(1.0, self.thick + r)
        n = int(math.ceil(dist / step))
        prev = 0.0
        for i in range(1, n + 1):
            t = i / n
            if self.gap(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t) < r:
                lo, hi = prev, t              # уточнить точку касания
                for _ in range(10):
                    mid = (lo + hi) / 2
                    if self.gap(x0 + (x1 - x0) * mid, y0 + (y1 - y0) * mid) < r:
                        hi = mid
                    else:
                        lo = mid
                return lo
            prev = t
        return None

    def crosses(self, x0, y0, x1, y1):
        """Пересекает ли отрезок (линия взгляда) препятствие: подходит к сердцевине ближе толщины (точно, формулой —
        взгляды считаются сотнями за такт)."""
        if not self.solid:
            return False
        if self.shape == "circle":
            return _point_seg_dist(self.x, self.y, x0, y0, x1, y1) < self.thick
        c, s = math.cos(self.angle), math.sin(self.angle)
        return _seg_seg_dist(x0, y0, x1, y1, self.x + c * self.start, self.y + s * self.start,
                             self.x + c * self.length, self.y + s * self.length) < self.thick


def _point_seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy
    t = 0.0 if ll < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ll))
    return math.hypot(px - ax - dx * t, py - ay - dy * t)


def _seg_seg_dist(ax, ay, bx, by, cx, cy, dx, dy):
    """Расстояние между отрезками AB и CD (0, если пересекаются)."""
    rx, ry, sx, sy = bx - ax, by - ay, dx - cx, dy - cy
    den = rx * sy - ry * sx
    if abs(den) > 1e-12:
        t = ((cx - ax) * sy - (cy - ay) * sx) / den
        u = ((cx - ax) * ry - (cy - ay) * rx) / den
        if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
            return 0.0
    return min(_point_seg_dist(ax, ay, cx, cy, dx, dy), _point_seg_dist(bx, by, cx, cy, dx, dy),
               _point_seg_dist(cx, cy, ax, ay, bx, by), _point_seg_dist(dx, dy, ax, ay, bx, by))
