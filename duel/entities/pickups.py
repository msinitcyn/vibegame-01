"""Подбираемые предметы и постройки: артефакт, патроны, деньги, магазин."""

from ..config import (
    AMMO_LIFETIME,
    ARTIFACT_LIFETIME,
    MONEY_DROP,
    MONEY_LIFETIME,
    SHOP_RADIUS,
)


__all__ = [
    "Artifact",
    "AmmoPack",
    "Money",
    "Shop",
]


class Artifact:
    def __init__(self, x, kind, y):
        self.id = None
        self.x = x
        self.y = y
        self.kind = kind
        self.taken = False
        self.life = ARTIFACT_LIFETIME     # лежит столько секунд — потом пропадает


class AmmoPack:
    """Пачка на точке снабжения: патроны или мана; подбирается сразу, в инвентарь не идёт.
    team — только этой команде (пачка у фонтана), None — всем."""

    def __init__(self, x, y, kind="ammo", amount=None, team=None, life=None):
        self.id = None
        self.x, self.y = x, y
        self.kind = kind
        self.amount = amount
        self.team = team
        self.life = AMMO_LIFETIME if life is None else life


class SupplyPoint:
    """Точка снабжения: отмечена на поле, раз в every с после подбора даёт пачку kind (team — чья, None — общая)."""

    def __init__(self, kind, x, y, amount, every, first, team=None):
        self.kind, self.x, self.y = kind, x, y
        self.amount, self.every, self.team = amount, every, team
        self.timer = first            # до следующей пачки (пока пачка лежит — не идёт)
        self.pack = None


class Money:
    """Денежная награда моба на земле: подбирается касанием, лежит MONEY_LIFETIME секунд."""

    def __init__(self, x, y, amount=MONEY_DROP):
        self.id = None
        self.x, self.y = x, y
        self.amount = amount
        self.life = MONEY_LIFETIME
        self.taken = False


class Shop:
    """Постройка-магазин: герой подходит и встаёт на неё, чтобы открыть её товары."""

    def __init__(self, kind, x, y):
        self.id = None
        self.kind = kind              # blue / red / neutral_tl / neutral_br / arena
        self.x, self.y = x, y
        self.radius = SHOP_RADIUS
