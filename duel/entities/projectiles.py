"""Снаряды: пуля, луч света и фабрика пуль по прицелу."""

import math

from .. import scaling

from ..config import (
    MISSILE,
    PHYSICAL,
    BEAM_LENGTH,
    BEAM_SPEED,
    BEAM_WIDTH,
    BULLET_R,
    BULLET_SPEED,
    BULLET_WALL_BOUNCE,
    TOP,
    WAVE_AMP,
    WAVE_FREQ,
)

from ..field import F

from ..effects import has_flag
from ..heroes import stat_of


__all__ = [
    "SHOT_STYLE_ARTIFACTS",
    "BULLET_STYLES",
    "Bullet",
    "Beam",
    "_Point",
    "make_bullets",
]


def staff_tip(x, y, radius, angle, mirrored=False):
    """Где навершие посоха мага в (x, y), развёрнутого по прицелу angle (кадр — ближайшее из 4 направлений).
    mirrored — правый маг: он нарисован зеркально (посох в другой руке), влево смотрит отражённый кадр «вправо»."""
    from ..config import SHOT_FROM_STAFF, STAFF_TIP
    if not SHOT_FROM_STAFF:                      # из середины мага — с края по прицелу (целиться проще)
        return x + math.cos(angle) * radius, y + math.sin(angle) * radius
    d = round(math.degrees(angle) % 360 / 90) % 4
    if mirrored:
        dx, dy = STAFF_TIP[(2, 1, 0, 3)[d]]
        dx = -dx
    else:
        dx, dy = STAFF_TIP[d]
    return x + dx * radius, y + dy * radius


# Артефакты выстрела и стили атаки (openspec hero-attack-styles): что с ними у луча и картечи.
# "each" — действует на каждую дробинку, "no" — не действует (и не ломает выстрел).
BULLET_STYLES = ("spear", "bounce", "push", "toxin")   # стили-пули: летят как пуля, разница — в попадании (combat.py)
_EACH = {"triple": "each", "wavy": "each", "explosive": "each", "vortex": "each", "ambush": "each",
         "ricochet": "each", "homing": "each"}
SHOT_STYLE_ARTIFACTS = {
    "spear": dict(_EACH), "push": dict(_EACH), "toxin": dict(_EACH),
    "bounce": dict(_EACH, ricochet="no", shards="no"),    # прыгающий: рикошет и «Осколки» не действуют
    "shotgun": {"triple": "no", "wavy": "each", "explosive": "each", "vortex": "each", "ambush": "each",
                "ricochet": "each", "homing": "each"},
    "ray": {"triple": "no", "wavy": "no", "explosive": "no", "vortex": "no", "ambush": "no",
            "ricochet": "no", "homing": "no"},
}


def pellet_offsets():
    """Смещения дробинок картечи: SHOTGUN_PELLETS равномерно по SHOTGUN_SPREAD (без случайности)."""
    from ..config import SHOTGUN_PELLETS, SHOTGUN_SPREAD
    n = SHOTGUN_PELLETS
    if n <= 1:
        return (0.0,)
    return tuple(-SHOTGUN_SPREAD / 2 + SHOTGUN_SPREAD * i / (n - 1) for i in range(n))


def make_bullets(owner, x, y, angle, radius, offsets, wavy=False, reach=None):
    """Пули из края мага в точке (x, y) по направлению angle (радианы: 0 — вправо, π — влево,
    ось Y — вниз) со смещениями offsets (веер — ±45°). Волна — поперёк направления полёта.
    reach — до прицела: боковые пули веера летят по дуге окружности и сходятся в точке прицела
    (дальше — прямо); без reach — расходятся прямо."""
    bullets = []
    style = stat_of(owner, "attack")
    shotgun = style == "shotgun"
    if shotgun:                           # картечь: свой веер вместо «Веера», прямо, без схождения к прицелу
        offsets, reach = pellet_offsets(), None
    tx, ty = staff_tip(x, y, radius, angle, owner.team == "red")      # из навершия посоха или из середины (SHOT_FROM_STAFF)
    aim_x, aim_y = (x + math.cos(angle) * reach, y + math.sin(angle) * reach) if reach else (None, None)
    for off in offsets:
        ang = angle + off
        arc = 0.0
        if off and reach:
            # дуга от навершия к прицелу: касательная в начале — хорда + off, в конце — хорда − off;
            # длина дуги — хорда · off / sin off
            chord = min(max(math.hypot(aim_x - tx, aim_y - ty), 2 * radius), stat_of(owner, "range"))
            ang = math.atan2(aim_y - ty, aim_x - tx) + off
            arc = chord * off / math.sin(off)
        cos, sin = math.cos(ang), math.sin(ang)
        b = Bullet(tx + cos * BULLET_R, ty + sin * BULLET_R, BULLET_SPEED * cos, BULLET_SPEED * sin, owner)
        if arc:
            b.turn = -2 * off * BULLET_SPEED / arc     # рад/с: за путь arc направление повернётся на −2·off
            b.turn_left = arc
        b.wave_nx, b.wave_ny = -sin, cos
        b.range, b.damage, b.splash = stat_of(owner, "range"), stat_of(owner, "damage"), stat_of(owner, "splash")
        if shotgun:
            b.splash, b.pellet = 0, True      # у дробинок сплеша нет
        elif style in BULLET_STYLES:
            b.style = style
        if has_flag(owner, "explosive"):
            from ..config import EXPLOSIVE_SPLASH
            b.splash = max(b.splash, EXPLOSIVE_SPLASH)
        if wavy:
            rng = owner.rng
            b.wave_amp = rng.uniform(*WAVE_AMP)
            b.wave_w = 2 * math.pi * rng.uniform(*WAVE_FREQ)
            b.wave_phase = rng.uniform(0, 2 * math.pi)
        bullets.append(b)
    return bullets


class Bullet:
    nature = PHYSICAL | MISSILE                 # природа тела: что его держит (duel/rules/obstacles.py)

    def __init__(self, x, y, vx, vy, owner):
        self.id = None
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.owner = owner
        self.shooter = owner          # кто выстрелил: маг или его двойник (на него злится моб)
        self.alive = True
        self.px, self.py = x, y
        self.t = 0.0
        self.wave_amp = 0.0           # 0 — летит прямо, иначе извивается
        self.wave_nx, self.wave_ny = 0.0, 1.0      # куда смещает волна (поперёк полёта)
        self.wave_w = 0.0
        self.wave_phase = 0.0
        self.bounces = 0              # сколько раз отскочила от стенок поля (колонны и зеркало — не в счёт)
        self.range = stat_of(owner, "range")      # путь пули: пролетела столько — гаснет (отскоки его тратят)
        self.damage = stat_of(owner, "damage")
        self.splash = stat_of(owner, "splash")
        self.water = False            # «Водяной залп»: в месте падения оставит лужу
        self.travelled = 0.0          # сколько пролетела (для водяного предела)
        self.water_range = None       # докуда летит водяной выстрел
        self.turn = 0.0               # веер к прицелу: поворот скорости, рад/с …
        self.turn_left = 0.0          # …пока не пролетит столько (дальше — прямо)

    def bounce(self):
        """Отскок от стенки поля (гаснет пуля по пути — range, а не по числу отскоков)."""
        self.bounces += 1
        self.turn_left = 0.0          # отскочила — дуга к прицелу кончилась

    def update(self, dt):
        self.px, self.py = self.x, self.y
        if self.turn_left > 0:                # дуга веера: поворачиваем скорость
            step = math.hypot(self.vx, self.vy) * dt
            a = self.turn * dt * min(1.0, self.turn_left / step) if step > 0 else 0.0
            c, s = math.cos(a), math.sin(a)
            self.vx, self.vy = self.vx * c - self.vy * s, self.vx * s + self.vy * c
            self.turn_left -= step
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.travelled += math.hypot(self.vx, self.vy) * dt
        if self.wave_amp:
            # добавка поперёк полёта: смещение A·sin(ωt + φ), берём его приращение
            old = math.sin(self.wave_w * self.t + self.wave_phase)
            self.t += dt
            new = math.sin(self.wave_w * self.t + self.wave_phase)
            self.x += self.wave_amp * (new - old) * self.wave_nx
            self.y += self.wave_amp * (new - old) * self.wave_ny
        if self.water:                        # вода не отскакивает: долетела до края/курсора — упала
            if (self.y - BULLET_R < TOP or self.y + BULLET_R > F().bottom
                    or self.x - BULLET_R < F().left or self.x + BULLET_R > F().right
                    or (self.water_range is not None and self.travelled >= self.water_range)):
                self.alive = False
            return
        if self.travelled >= self.range:     # путь кончился — пуля гаснет
            self.alive = False
            return
        if not BULLET_WALL_BOUNCE:            # о стенку поля пуля гаснет
            if (self.y - BULLET_R < TOP or self.y + BULLET_R > F().bottom
                    or self.x - BULLET_R < F().left or self.x + BULLET_R > F().right):
                self.alive = False
            return
        # отскок от всех четырёх стенок поля
        if self.y - BULLET_R < TOP:
            self.y = TOP + BULLET_R
            self.vy = abs(self.vy)
            self.bounce()
        elif self.y + BULLET_R > F().bottom:
            self.y = F().bottom - BULLET_R
            self.vy = -abs(self.vy)
            self.bounce()
        if self.x - BULLET_R < F().left:
            self.x = F().left + BULLET_R
            self.vx = abs(self.vx)
            self.bounce()
        elif self.x + BULLET_R > F().right:
            self.x = F().right - BULLET_R
            self.vx = -abs(self.vx)
            self.bounce()


class _Point:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.owner = None


class Beam:
    """«Луч света»: длинный снаряд по прицелу. Голова летит как пуля и отражается от верхнего
    и нижнего края; за ней — хвост длиной BEAM_LENGTH (ломаная на отскоках). Бьёт насквозь:
    каждому, кого коснулся, — BEAM_DAMAGE жизней, по разу за каждый проход (отразился и задел
    снова — снова урон). Исчезает, целиком
    вылетев за левый или правый край."""

    def __init__(self, owner):
        self.id = None
        self.owner = owner
        cos, sin = math.cos(owner.aim), math.sin(owner.aim)
        edge = owner.radius + 4
        self.hx, self.hy = owner.x + cos * edge, owner.y + sin * edge
        self.vx, self.vy = cos * BEAM_SPEED, sin * BEAM_SPEED
        self.path = [(self.hx, self.hy)]      # от хвоста к голове
        self.passes = [0]             # у каждой точки пути — номер прохода (сколько было отскоков)
        self.touching = {}            # кого луч уже ударил: цель → номера проходов
        self.bounces = 0              # рикошетов от стенок поля — не больше BEAM_BOUNCES (по рангу)
        self.max_bounces = scaling.of("BEAM_BOUNCES", owner)
        self.alive = True
        self.age = 0.0                # для анимации каста

    def update(self, dt):
        self.age += dt
        self.hx += self.vx * dt
        self.hy += self.vy * dt
        if self.bounces < self.max_bounces:       # рикошет от всех четырёх стенок; потом — улетает
            if self.hy < TOP:
                self.hy, self.vy = 2 * TOP - self.hy, abs(self.vy)
                self.bounces += 1
            elif self.hy > F().bottom:
                self.hy, self.vy = 2 * F().bottom - self.hy, -abs(self.vy)
                self.bounces += 1
            if self.hx < F().left:
                self.hx, self.vx = 2 * F().left - self.hx, abs(self.vx)
                self.bounces += 1
            elif self.hx > F().right:
                self.hx, self.vx = 2 * F().right - self.hx, -abs(self.vx)
                self.bounces += 1
        self.path.append((self.hx, self.hy))
        self.passes.append(self.bounces)
        # хвост — не длиннее BEAM_LENGTH: старые точки отрезаем, последний отрезок укорачиваем
        total, keep, kp = 0.0, [self.path[-1]], [self.passes[-1]]
        n = len(self.path)
        for i in range(n - 1, 0, -1):
            (x0, y0), (x1, y1) = self.path[i - 1], self.path[i]
            seg = math.hypot(x1 - x0, y1 - y0)
            if total + seg >= BEAM_LENGTH:
                k = (BEAM_LENGTH - total) / seg if seg else 0.0
                keep.append((x1 + (x0 - x1) * k, y1 + (y0 - y1) * k))
                kp.append(self.passes[i - 1])
                break
            total += seg
            keep.append((x0, y0))
            kp.append(self.passes[i - 1])
        self.path, self.passes = keep[::-1], kp[::-1]
        out = all(x < F().left - BEAM_WIDTH or x > F().right + BEAM_WIDTH or y < TOP - BEAM_WIDTH or y > F().bottom + BEAM_WIDTH
                  for x, y in self.path)
        if out:                                   # целиком вылетел за поле (после последнего рикошета)
            self.alive = False

    def touches(self, x, y, r):
        """Какие проходы луча касаются круга (x, y, r): множество номеров (пустое — не касается)."""
        reach = r + BEAM_WIDTH / 2
        hit = set()
        for i in range(len(self.path) - 1):
            (x0, y0), (x1, y1) = self.path[i], self.path[i + 1]
            vx, vy = x1 - x0, y1 - y0
            ll = vx * vx + vy * vy
            k = 0.0 if ll == 0 else max(0.0, min(1.0, ((x - x0) * vx + (y - y0) * vy) / ll))
            if math.hypot(x - (x0 + vx * k), y - (y0 + vy * k)) <= reach:
                hit.add(self.passes[i + 1])
        if len(self.path) == 1 and math.hypot(x - self.hx, y - self.hy) <= reach:
            hit.add(self.passes[0])
        return hit

    def head(self):
        """Голова луча — как пуля для hit_at (x, y)."""
        return _Point(self.hx, self.hy)

    def tick(self, target, touching, dt):
        """Сколько раз бить цель в этот такт: по разу за каждый новый проход луча, что её коснулся."""
        seen = self.touching.setdefault(target, set())
        new = set(touching) - seen
        seen |= new
        return len(new)
