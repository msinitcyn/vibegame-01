"""«Склянка с ядом» Тьмы — склянка в полёте."""
from .. import scaling


class Flask:
    """«Склянка с ядом» Тьмы: летит навесом FLASK_FLY от мага в точку и там разбивается (правила: update_flasks)."""

    def __init__(self, owner, x, y):
        self.id = None
        self.owner = owner
        self.x0, self.y0 = owner.x, owner.y
        self.x, self.y = x, y
        self.t = 0.0
        self.r = scaling.of("FLASK_R", owner)            # облако, удар и тик — по рангу каста
        self.hit = scaling.of("FLASK_HIT", owner)
        self.tick = scaling.of("FLASK_TICK", owner)
