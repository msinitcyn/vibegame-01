"""Зоны и стены: ауры, кольца, лужи, лесные стены и зеркало."""

import functools
import json
import math
from pathlib import Path

from .. import scaling

from ..config import (
    BASE_RADIUS,
    HANDS_LONG,
    HANDS_DOWN,
    HANDS_GRID,
    ACID_TICK,
    BULLET_R,
    BULLET_SPEED,
    FIRE_RING_HEAT,
    ICE_LIFE,
    MOB_SHOT_R,
    PULL_TIME,
    ROCKET_ARC,
    ROCKET_FIRE_TIME,
    ROCKET_FLIGHT,
    FIRE_TRAIL_R,
    TOP,
    TREE_W,
    WALL_OFFSET,
    WALL_W,
    WATER_R,
    WATER_TIME,
)

from ..field import F

from .projectiles import Bullet


__all__ = [
    "Zone",
    "PullZone",
    "FireRing",
    "IceTrail",
    "WaterPuddle",
    "AcidRain",
    "Wall",
]


class Zone:
    """Область-аура: живёт время, следует за хозяином или стоит на месте."""

    def __init__(self, owner, x, y, radius, life, ally=None, enemy=None, dps=0, follow=False):
        self.id = None
        self.owner = owner
        self.x, self.y = x, y
        self.radius = radius
        self.life = self.total = life
        self.ally, self.enemy, self.dps, self.follow = ally, enemy, dps, follow
        self.alive = True


class PullZone:
    """Зона притяжения/отталкивания: действует PULL_TIME секунд на врагов в радиусе."""

    def __init__(self, owner, x, y, radius, force, push=False):
        self.id = None
        self.owner = owner
        self.x, self.y = x, y
        self.radius = radius
        self.force = force
        self.push = push
        self.life = self.total = PULL_TIME
        self.alive = True


class FireRing:
    """«Огненный круг»: кольцо радиусом FIRE_RING_R вокруг точки at (см. Match.ring_spot). Стену не пересекает
    никто, кроме огненного мага; сопернику хозяина у стены больно; пули изнутри наружу гаснут."""

    def __init__(self, owner, at, players):
        self.id = None
        self.owner = owner
        self.x, self.y = at
        self.r = scaling.of("FIRE_RING_R", owner)      # с рангом круг теснее, горит дольше (CAST_RANKS)
        self.life = self.total = scaling.of("FIRE_RING_TIME", owner)
        self.inside = {p for p in players if math.hypot(p.x - self.x, p.y - self.y) < self.r}

    def keep(self, p):
        """Удержать мага по свою сторону стены. Огненный маг проходит сквозь неё свободно."""
        if getattr(p, "hero", None) == "fire":
            return
        dx, dy = p.x - self.x, p.y - self.y
        d = math.hypot(dx, dy)
        if d == 0:
            return
        r = p.radius
        lim = self.r - r if p in self.inside else self.r + r
        if (p in self.inside and d > lim) or (p not in self.inside and d < lim):
            lim = max(0.0, lim)
            p.x, p.y = self.x + dx / d * lim, self.y + dy / d * lim

    def near_wall(self, p):
        d = math.hypot(p.x - self.x, p.y - self.y)
        return abs(d - self.r) - p.radius < FIRE_RING_HEAT

    def stops(self, x0, y0, x1, y1):
        """Снаряд перелетел изнутри наружу."""
        return (math.hypot(x0 - self.x, y0 - self.y) < self.r
                <= math.hypot(x1 - self.x, y1 - self.y))


class IceTrail:
    """Кусок ледяного следа «Ледяной тропы»: земля его хозяина, тает через ICE_LIFE."""

    def __init__(self, x, y, owner):
        self.id = None
        self.r = scaling.of("ICE_R", owner)          # с рангом след шире
        self.x = max(F().left + self.r, min(F().right - self.r, x))
        self.y = y
        self.owner = owner
        self.life = ICE_LIFE

    def under(self, x, y):
        return math.hypot(x - self.x, y - self.y) < self.r


class WaterPuddle:
    """Лужа Воды: временная чужая земля для врагов хозяина. «Смена земель» может сделать её землёй Земли."""

    def __init__(self, x, y, owner):
        self.id = None
        self.owner = owner
        self.x = max(F().left + WATER_R, min(F().right - WATER_R, x))
        self.y = max(TOP + WATER_R, min(F().bottom - WATER_R, y))
        self.r = WATER_R
        self.life = WATER_TIME
        self.earth = False            # True — «Смена земель» уже превратила лужу в землю Земли

    def under(self, x, y):
        return math.hypot(x - self.x, y - self.y) < self.r


class AcidRain:
    """Кислотный дождь: область, накрытая каплями; урон наносится при касте, облако живёт для анимации."""

    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.r = scaling.of("ACID_R", owner)          # туча и время — по рангу
        self.x = max(F().left + self.r, min(F().right - self.r, x))
        self.y = max(TOP + self.r, min(F().bottom - self.r, y))
        self.life = self.total = scaling.of("ACID_TIME", owner)
        self.tick = ACID_TICK

    def under(self, x, y, r=0.0):
        return math.hypot(x - self.x, y - self.y) <= self.r + r


class Rocket:
    """«Ракета»: летит по дуге от мага к точке прицела (над всем — не сбивается), там взрывается."""

    def __init__(self, owner, x, y, tx, ty):
        self.id = None
        self.owner = owner
        self.x0, self.y0, self.tx, self.ty = x, y, tx, ty
        self.t = 0.0
        self.flight = ROCKET_FLIGHT
        self.r = scaling.of("ROCKET_R", owner)

    @property
    def share(self):
        return min(1.0, self.t / self.flight)

    def ground(self):
        """Точка на земле под ракетой (тень)."""
        k = self.share
        return self.x0 + (self.tx - self.x0) * k, self.y0 + (self.ty - self.y0) * k

    def height(self):
        k = self.share
        return 4 * k * (1 - k) * ROCKET_ARC * math.hypot(self.tx - self.x0, self.ty - self.y0)


class FireTrail:
    """Кусок горящего следа «Огненных крыльев»: жжёт врагов хозяина, гаснет через FIRE_TRAIL_LIFE."""

    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.x, self.y = x, y
        self.r = FIRE_TRAIL_R
        self.life = scaling.of("FIRE_TRAIL_LIFE", owner)      # с рангом след горит дольше

    def under(self, x, y):
        return math.hypot(x - self.x, y - self.y) <= self.r


class BlackHole:
    """«Чёрная дыра» Тьмы: тянет врагов, мобов и чужие пули к центру; в ядре горят."""

    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.x, self.y = x, y
        self.r = scaling.of("HOLE_R", owner)          # радиус и время — по рангу
        self.life = self.total = scaling.of("HOLE_TIME", owner)


SHORT_HAND, LONG_HAND = 1, 2        # виды рук: sprites/bone_hand1 (короткая, гнётся в запястье), bone_hand2 (длинная — в локте)


@functools.lru_cache(maxsize=None)
def hand_kind(kind):
    """Сустав руки от места, где она выходит из земли (dx, dy), и радиус хватания (сустав — кулак), пикс поля.
    Из листа руки (tools/hand_frames.py) в масштабе HANDS_SIZE; зеркальная рука — dx с минусом."""
    from ..config import HANDS_SIZE
    meta = json.loads((Path(__file__).resolve().parents[2] / "assets" / "sprites" / f"bone_hand{kind}.json").read_text())
    k = HANDS_SIZE / meta["size"]
    (px, py), (bx, by), (fx, fy) = meta["pivot"], meta["base"], meta["fist"]
    return (px - bx) * k, (py - by) * k, math.hypot(fx - px, fy - py) * k


class BoneHands:
    """«Костяные руки»: в круге торчат руки; рука хватает врага, коснувшегося её круга хватания (центр — сустав,
    hand_kind), — мага или моба; держит HANDS_HOLD и отпускает; ту же цель снова — через HANDS_REGRAB.
    Вид руки и зеркальность — случайно (зерно партии), клиент рисует ту же руку."""

    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.x, self.y = x, y
        self.r = R = scaling.of("HANDS_R", owner)     # поле и время — по рангу; рук — сколько влезет сеткой
        self.life = self.total = scaling.of("HANDS_TIME", owner)
        rng = owner.rng
        self.hands = []
        for jx, jy in self.joints(x, y, R, rng.random(), rng.random()):
            kind = LONG_HAND if rng.random() < HANDS_LONG else SHORT_HAND
            mirror = rng.choice((1, -1))
            dx, dy, reach = hand_kind(kind)
            self.hands.append({"x": jx - dx * mirror, "y": jy - dy, "kind": kind, "mirror": mirror, "joint": (jx, jy),
                               "reach": reach, "held": None, "until": 0.0, "used": {}, "freed": None})

    @staticmethod
    def joints(x, y, R, ox=0.0, oy=0.0):
        """Суставы рук: ряды (HANDS_GRID), сетка сдвинута на (ox, oy) доли шага — все узлы в круге R, ближние к
        центру — первыми. Круги хватания, срезанные снизу (HANDS_DOWN), перекрываются: через поле не пройти."""
        rc = hand_kind(SHORT_HAND)[2] + BASE_RADIUS
        sx, sy = HANDS_GRID[0] * rc, HANDS_GRID[1] * rc
        n = int(R // sy) + 2
        out = []
        for j in range(-n, n + 1):
            for i in range(-int(R // sx) - 2, int(R // sx) + 3):
                u, v = (i + (j % 2) * 0.5 + ox) * sx, (j + oy) * sy
                if math.hypot(u, v) <= R:
                    out.append((x + u, y + v))
        out.sort(key=lambda p: math.hypot(p[0] - x, p[1] - y))
        return out


def can_grab(hand, q):
    """Достаёт ли рука до q: центр q в круге хватания (сустав — кулак плюс радиус q) и не ниже HANDS_DOWN под
    горизонтом от сустава — вниз рука не заворачивается."""
    jx, jy = hand["joint"]
    rr = hand["reach"] + q.radius
    return math.hypot(q.x - jx, q.y - jy) <= rr and q.y - jy <= rr * math.sin(math.radians(HANDS_DOWN))


class Surge:
    """«Волна»: фронт шириной WAVE_WIDTH катится от точки каста по направлению ang; стартует через delay с."""

    def __init__(self, owner, x, y, ang, delay):
        self.id = None
        self.owner = owner
        self.x0, self.y0, self.ang = x, y, ang
        self.dx, self.dy = math.cos(ang), math.sin(ang)
        self.delay = delay
        self.dist = 0.0
        self.hit = set()
        self.alive = True

    @property
    def x(self):
        return self.x0 + self.dx * self.dist

    @property
    def y(self):
        return self.y0 + self.dy * self.dist

    def touches(self, u, r):
        """Фронт задевает точку u (радиус r): поперёк — в полуширине, вдоль — у самого фронта."""
        from ..config import WAVE_WIDTH
        rx, ry = u.x - self.x, u.y - self.y
        along = rx * self.dx + ry * self.dy
        across = -rx * self.dy + ry * self.dx
        return abs(across) <= WAVE_WIDTH / 2 + r and -14 - r <= along <= 10 + r


class Wind:
    """«Попутный ветер»: стена ветра от точки (x, y) по направлению ang. Хозяин и его команда её не замечают
    (ходят и стреляют сквозь без эффекта); остальных против ветра почти не пускает, а сносит по ветру
    (TAILWIND_CARRY по рангу: на ранге I едва продвинуться, на V — выталкивает), чужие пули разворачивает."""

    def __init__(self, owner, x, y, ang):
        from ..config import TAILWIND_WIDTH
        self.id = None
        self.owner = owner
        self.team = getattr(owner, "team", None)
        self.x, self.y, self.ang = x, y, ang
        self.dx, self.dy = math.cos(ang), math.sin(ang)
        self.length, self.width = scaling.of("TAILWIND_LENGTH", owner), TAILWIND_WIDTH
        self.carry = scaling.of("TAILWIND_CARRY", owner)
        self.life = self.total = scaling.of("TAILWIND_TIME", owner)

    def ignores(self, team):
        """Свои (хозяин, его команда, их пули) ветра не замечают."""
        return team is not None and team == self.team

    def under(self, x, y):
        along = (x - self.x) * self.dx + (y - self.y) * self.dy
        across = -(x - self.x) * self.dy + (y - self.y) * self.dx
        return 0 <= along <= self.length and abs(across) <= self.width / 2

    def bend(self, vx, vy, dt, x=None, y=None):
        """Снос пули: скорость поворачивает к ветру (модуль тот же), поперёк — сильнее всего. Пуля почти точно
        против ветра толкается ещё и вбок (в ту сторону от оси, где она летит), иначе так и ползла бы по оси к магу."""
        from ..config import TAILWIND_BEND
        speed = math.hypot(vx, vy)
        ax, ay = self.dx, self.dy
        if vx * self.dx + vy * self.dy < 0 and abs(vx * self.dy - vy * self.dx) < 0.2 * speed:
            across = 0.0 if x is None else -(x - self.x) * self.dy + (y - self.y) * self.dx
            side = 1.0 if across >= 0 else -1.0
            ax, ay = ax - self.dy * side, ay + self.dx * side
        nx, ny = vx + ax * TAILWIND_BEND * dt, vy + ay * TAILWIND_BEND * dt
        k = speed / (math.hypot(nx, ny) or 1.0)
        return nx * k, ny * k

    def factor(self, x, y, vx, vy):
        """Множитель скорости движения (vx, vy) в точке: против ветра — 1 − TAILWIND_BOOST (почти стоит),
        по ветру — 1 + TAILWIND_WITH, поперёк — 1."""
        from ..config import TAILWIND_BOOST, TAILWIND_WITH
        speed = math.hypot(vx, vy)
        if speed < 1e-6 or not self.under(x, y):
            return 1.0
        cos = (vx * self.dx + vy * self.dy) / speed
        return 1.0 + (TAILWIND_WITH if cos > 0 else TAILWIND_BOOST) * cos


class Smoke:
    """«Дым»: облако пепла — кто внутри, того не видно снаружи (как кусты)."""

    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.x, self.y, self.r = x, y, scaling.of("SMOKE_R", owner)
        self.life = self.total = scaling.of("SMOKE_TIME", owner)

    def under(self, x, y):
        return math.hypot(x - self.x, y - self.y) <= self.r


class Blast:
    """Взрыв ракеты: огонь по кругу; горит ROCKET_FIRE_TIME и всё это время жжёт врагов хозяина (burn_blasts)."""

    def __init__(self, owner, x, y, r):
        self.id = None
        self.owner = owner
        self.x, self.y, self.r = x, y, r
        self.life = self.total = ROCKET_FIRE_TIME
        self.acc = 0.0                   # накопленный урон огня (отнимается целыми)


def tree_line(owner):
    """Стена деревьев: откуда растёт (от края мага по прицелу), угол и наибольшая длина — до края поля
    (в полосы магазинов не выходит). Сама стена — препятствие "trees" (duel/rules/obstacles.py)."""
    angle = owner.aim
    gap = owner.radius + TREE_W / 2 + 4          # растёт от края мага, а не из него
    cos, sin = math.cos(angle), math.sin(angle)
    x = max(F().left + TREE_W / 2, min(F().right - TREE_W / 2, owner.x + cos * gap))
    y = max(TOP + TREE_W / 2, min(F().bottom - TREE_W / 2, owner.y + sin * gap))
    length = scaling.of("TREE_LENGTH", owner)     # по рангу
    if cos > 1e-9:
        length = min(length, (F().right - TREE_W / 2 - x) / cos)
    elif cos < -1e-9:
        length = min(length, (F().left + TREE_W / 2 - x) / cos)
    if sin > 1e-9:
        length = min(length, (F().bottom - TREE_W / 2 - y) / sin)
    elif sin < -1e-9:
        length = min(length, (TOP + TREE_W / 2 - y) / sin)
    return x, y, angle, max(0.0, length)


class Wall:
    """Стена-зеркало — заклинание на область: отрезок длиной WALL_H с центром (cx, cy), повёрнутый лицом
    от хозяина (нормаль nx, ny — от мага к месту, куда поставил). Лицевая сторона — зеркало: пули соперника,
    пересёкшие её, отражаются (угол падения — угол отражения), становятся пулями хозяина и снова могут
    отскочить от стенок поля BULLET_WALL_BOUNCES раз. Свои пули хозяина пролетают насквозь. Мобы сквозь
    стену не проходят (см. Mob). x, y1, y2 — прямоугольник вокруг (для обхода мобами и старых игр)."""

    def __init__(self, owner, at=None):
        self.id = None
        self.owner = owner
        if at is None:                            # без точки — перед магом, как раньше
            at = (owner.x + owner.dir * WALL_OFFSET, owner.y)
        dx, dy = at[0] - owner.x, at[1] - owner.y
        d = math.hypot(dx, dy)
        if d < 1e-6:
            dx, dy, d = float(owner.dir), 0.0, 1.0
        self.nx, self.ny = dx / d, dy / d          # лицо — от хозяина
        self.tx, self.ty = -self.ny, self.nx       # вдоль стены
        self.h = scaling.of("WALL_H", owner)       # длина зеркала — по рангу
        self.reflect = scaling.of("WALL_REFLECT", owner)   # ранг V: отражённая пуля бьёт сильнее
        half = self.h / 2
        ex, ey = abs(self.tx) * half, abs(self.ty) * half      # не выходить за поле
        self.cx = max(F().left + ex, min(F().right - ex, at[0]))
        self.cy = max(TOP + ey, min(F().bottom - ey, at[1]))
        self.x = self.cx
        self.y1, self.y2 = self.cy - ey - WALL_W / 2, self.cy + ey + WALL_W / 2
        self.life = self.total = scaling.of("WALL_TIME", owner)

    @property
    def angle(self):
        """Куда смотрит зеркало (радианы, нормаль от хозяина)."""
        return math.atan2(self.ny, self.nx)

    def face_dist(self, x, y):
        """Расстояние до лицевой (зеркальной) плоскости, со знаком: > 0 — со стороны соперника."""
        return (x - self.cx) * self.nx + (y - self.cy) * self.ny - WALL_W / 2

    def along(self, x, y):
        return (x - self.cx) * self.tx + (y - self.cy) * self.ty

    def crossed(self, x0, y0, x, y, r):
        """Пересёк ли за кадр зеркало с лицевой стороны (свои выстрелы — с тыла — пролетают насквозь)."""
        if abs(self.along(x, y)) > self.h / 2 + r:
            return False
        return self.face_dist(x0, y0) >= 0 > self.face_dist(x, y)

    def mirror_point(self, x, y):
        f = self.face_dist(x, y)
        return x - 2 * f * self.nx, y - 2 * f * self.ny

    def mirror_vec(self, vx, vy):
        k = vx * self.nx + vy * self.ny
        return vx - 2 * k * self.nx, vy - 2 * k * self.ny

    def hit(self, b, prev_x=None):
        """Пуля пересекла зеркало за этот кадр — отражается, теперь она хозяина, отскоки — заново."""
        if self.crossed(b.px, b.py, b.x, b.y, BULLET_R):
            b.x, b.y = self.mirror_point(b.x, b.y)
            b.vx, b.vy = self.mirror_vec(b.vx, b.vy)
            b.owner = self.owner                  # теперь это наша пуля
            b.damage *= self.reflect
            b.bounces = 0                         # зеркало — путь пули начинается заново
            b.travelled = 0.0
            return True
        return False

    def reflect_shot(self, s, prev):
        """Снаряд моба попал в зеркало — вместо него пуля хозяина стены, летящая отражённо. Bullet или None."""
        if not self.crossed(prev[0], prev[1], s.x, s.y, MOB_SHOT_R):
            return None
        s.alive = False
        x, y = self.mirror_point(s.x, s.y)
        vx, vy = self.mirror_vec(s.dx * BULLET_SPEED, s.dy * BULLET_SPEED)
        b = Bullet(x, y, vx, vy, self.owner)
        b.damage *= self.reflect
        return b

    def blocks(self, x, y, r):
        """Пересекает ли круг (x, y, r) стену — для мобов, которым сквозь неё нельзя."""
        a = max(-self.h / 2, min(self.h / 2, self.along(x, y)))
        px, py = self.cx + self.tx * a, self.cy + self.ty * a
        return math.hypot(x - px, y - py) < WALL_W / 2 + r
