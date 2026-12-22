"""Полоса воды «Волны»."""

import math


class WaterLane:
    """«Волна»: полоса воды от точки каста по прицелу — сначала простилается (WAVE_LANE_SPEED), потом по ней катятся
    волны. Чужие в воде медленнее (WAVE_SLOW); хозяин и его команда ходят свободно."""

    def __init__(self, owner, x, y, ang, life):
        from ..config import WAVE_LENGTH, WAVE_WIDTH
        self.id = None
        self.owner = owner
        self.team = getattr(owner, "team", None)
        self.x, self.y, self.ang = x, y, ang
        self.dx, self.dy = math.cos(ang), math.sin(ang)
        self.full, self.width = WAVE_LENGTH, WAVE_WIDTH
        self.length = 0.0                 # сколько уже простелилось
        self.life = self.total = life

    def grow(self, dt):
        from ..config import WAVE_LANE_SPEED
        self.length = min(self.full, self.length + WAVE_LANE_SPEED * dt)
        self.life -= dt

    def under(self, x, y, r=0.0):
        along = (x - self.x) * self.dx + (y - self.y) * self.dy
        across = -(x - self.x) * self.dy + (y - self.y) * self.dx
        return -r <= along <= self.length + r and abs(across) <= self.width / 2 + r
