"""Призывы: общий призыв и лесной страж (колонны арены — препятствия, duel/entities/obstacles.py)."""

import math

from .. import scaling

from ..config import (
    BODY,
    PHYSICAL,
    SENTRY_EVERY,
    SENTRY_HP,
    SENTRY_R,
    SENTRY_TIME,
    SUMMONS,
    SUMMON_HP,
    SUMMON_R,
    SUMMON_TIME,
)


from .mobs import MobShot


__all__ = [
    "Summon",
    "Sentry",
]


class Summon:
    """Общий призыв: хозяин, жизни, время жизни и поведение из набора."""
    nature = PHYSICAL | BODY          # природа тела: что его держит (duel/rules/obstacles.py)


    def __init__(self, owner, kind, x, y, behavior="chase"):
        self.id = None
        self.owner = owner
        self.kind = kind
        cfg = SUMMONS.get(kind, {})
        self.behavior = cfg.get("behavior", behavior)
        self.x, self.y = x, y
        self.radius = SUMMON_R
        self.hp = self.max_hp = cfg.get("hp", SUMMON_HP)
        self.life = self.total = cfg.get("time", SUMMON_TIME)   # total — полное время (полоска на клиенте)
        self.speed = cfg.get("speed", 0)
        self.damage = cfg.get("damage", 0)
        self.range = cfg.get("range", 0)
        self.every = cfg.get("every", 1.2)
        self.cooldown = 0.0
        self.alive = True
        self.facing = 1
        self.flash = 0.0
        self.holes = []
        self.flying = cfg.get("flying", False)   # летит над полем: пули, удары и камни его не касаются
        self.dest = None              # куда лететь (ястреб: щелчок по нему, потом — по точке)
        self.zap = None               # последний удар молнией: (возраст, x, y)               # «Стена на границе»: дырки от попаданий
        self.hits = cfg.get("hits", False)       # hp — попаданий: любое — минус одно (аватар, как трент)

    def hurt(self, n):
        self.hp -= 1 if self.hits else n
        self.flash = 0.12
        if self.hp <= 0:
            self.alive = False


class Sentry:
    """«Лесные стражи»: дерево-стрелок. Стреляет семенем в цель не дальше SENTRY_RANGE: по приказу хозяина,
    иначе — в того, кого бьёт хозяин, иначе — в ближайшего мага соперника (или его двойника, копию «Миража»);
    пули соперника его рубят."""
    nature = PHYSICAL | BODY          # природа тела: что его держит (duel/rules/obstacles.py)


    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.x, self.y = x, y
        self.radius = SENTRY_R
        self.hp = SENTRY_HP
        self.life = self.total = SENTRY_TIME
        self.shot_timer = owner.rng.uniform(0.2, SENTRY_EVERY)
        self.flash = 0.0
        self.face = 1                 # куда смотрит (1 — вправо, -1 — влево): на цель — клиент зеркалит трента
        self.armed = False            # цель на дальности — замахивается (клиент: кадр замаха перед броском)
        self.order = None             # цель по приказу хозяина (щелчок по стражу, потом по цели) или None —
                                      # сам выбирает (rules/mobs.py: sentry_target)

    def update(self, dt, target):
        """Возвращает снаряд, если выстрелил: target — точка с x, y (маг, двойник, моб, копия «Миража») или None."""
        self.life -= dt
        self.flash = max(0.0, self.flash - dt)
        self.shot_timer -= dt
        reach = scaling.of("SENTRY_RANGE", self.owner)    # по рангу
        self.armed = target is not None and math.hypot(target.x - self.x, target.y - self.y) <= reach
        if target is not None and abs(target.x - self.x) > 1:
            self.face = 1 if target.x > self.x else -1
        if not self.armed or self.shot_timer > 0:
            return None
        self.shot_timer = SENTRY_EVERY
        shot = MobShot(self.x + self.face * self.radius * 0.5, self.y - self.radius * 0.9, target, owner=self.owner,
                       reach=reach + 20)
        shot.look = "rock"            # клиент рисует камнем
        return shot

    def hurt(self, n=1):
        self.hp -= 1                  # трент держит SENTRY_HP попаданий — сила удара не важна
        self.flash = 0.12

    @property
    def alive(self):
        return self.hp > 0 and self.life > 0
