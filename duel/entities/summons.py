"""Призывы: общий призыв, лесной страж и колонна арены."""

import math

from ..config import (
    BULLET_R,
    GUARDIAN_POST,
    GUARDIAN_RADIUS,
    SENTRY_EVERY,
    SENTRY_HP,
    SENTRY_R,
    SENTRY_RANGE,
    SENTRY_TIME,
    SUMMONS,
    SUMMON_HP,
    SUMMON_R,
    SUMMON_TIME,
)

from ..field import F

from .mobs import MobShot


__all__ = [
    "Summon",
    "Sentry",
    "Guardian",
]


class Summon:
    """Общий призыв: хозяин, жизни, время жизни и поведение из набора."""

    def __init__(self, owner, kind, x, y, behavior="chase"):
        self.id = None
        self.owner = owner
        self.kind = kind
        cfg = SUMMONS.get(kind, {})
        self.behavior = cfg.get("behavior", behavior)
        self.x, self.y = x, y
        self.radius = SUMMON_R
        self.hp = self.max_hp = cfg.get("hp", SUMMON_HP)
        self.life = cfg.get("time", SUMMON_TIME)
        self.speed = cfg.get("speed", 0)
        self.damage = cfg.get("damage", 0)
        self.range = cfg.get("range", 0)
        self.every = cfg.get("every", 1.2)
        self.cooldown = 0.0
        self.alive = True
        self.facing = 1
        self.flash = 0.0
        self.holes = []               # «Стена на границе»: дырки от попаданий

    def hurt(self, n):
        self.hp -= n
        self.flash = 0.12
        if self.hp <= 0:
            self.alive = False


class Sentry:
    """«Лесные стражи»: дерево-стрелок на земле соперника. Стреляет семенем в соперника хозяина,
    если тот не дальше SENTRY_RANGE; пули соперника его рубят."""

    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.x, self.y = x, y
        self.radius = SENTRY_R
        self.hp = SENTRY_HP
        self.life = SENTRY_TIME
        self.shot_timer = owner.rng.uniform(0.2, SENTRY_EVERY)
        self.flash = 0.0

    def update(self, dt, foe):
        """Возвращает снаряд, если выстрелил."""
        self.life -= dt
        self.flash = max(0.0, self.flash - dt)
        self.shot_timer -= dt
        if self.shot_timer > 0 or math.hypot(foe.x - self.x, foe.y - self.y) > SENTRY_RANGE:
            return None
        self.shot_timer = SENTRY_EVERY
        return MobShot(self.x, self.y - self.radius * 0.6, foe, owner=self.owner)

    def hurt(self, n=1):
        self.hp -= n
        self.flash = 0.12

    @property
    def alive(self):
        return self.hp > 0 and self.life > 0


class Guardian:
    """Колонна арены: стоит на посту, не просыпается и не нападает; пули отскакивают.
    Имя класса историческое (раньше это были стражи, которые оживали)."""

    def __init__(self, side, kind):
        self.id = None
        self.side, self.kind = side, kind
        d = F().arena_r * GUARDIAN_POST / math.sqrt(2)
        sx = -1 if side == "blue" else 1               # колонны левого игрока — в левой половине арены
        sy = -1 if kind == "ranged" else 1             # верхняя/нижняя пара
        self.post = (F().arena[0] + sx * d, F().arena[1] + sy * d)
        self.x, self.y = self.post
        self.radius = GUARDIAN_RADIUS
        self.hp = self.max_hp = 1
        self.alive = True
        self.awake = False
        self.petrify = 0.0
        self.facing = -sx
        self.flash = 0.0

    def reflect(self, b):
        """Отразить пулю от колонны (по нормали к её поверхности) и вытолкнуть её наружу."""
        nx, ny = b.x - self.x, b.y - self.y
        d = math.hypot(nx, ny) or 1.0
        nx, ny = nx / d, ny / d
        dot = b.vx * nx + b.vy * ny
        if dot < 0:
            b.vx, b.vy = b.vx - 2 * dot * nx, b.vy - 2 * dot * ny
        b.x, b.y = self.x + nx * (self.radius + BULLET_R + 1), self.y + ny * (self.radius + BULLET_R + 1)
