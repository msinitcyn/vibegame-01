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
    """Пачка патронов в случайном месте земли игрока: подбирается сразу, в инвентарь не идёт."""

    def __init__(self, x, y):
        self.id = None
        self.x, self.y = x, y
        self.life = AMMO_LIFETIME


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
