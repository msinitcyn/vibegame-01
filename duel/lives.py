"""Правила продолжения партии после гибели.

Матч не решает сам, «есть ли ещё жизнь»: он спрашивает провайдера.
Провайдер может вернуть None (партия для этого мага окончена) или LifeGrant
с допустимыми героями. Сейчас это обычные N жизней, позже сюда можно добавить
раннер, выбор того же героя, случайный герой, скины и т.п.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class LifeGrant:
    """Разрешение на следующую жизнь и герои, которых можно выбрать."""
    options: tuple


class LifeProvider:
    """Провайдер жизней: по умолчанию N жизней и выбор любого допустимого героя."""

    def __init__(self, hero_pool, lives=1):
        self.hero_pool = tuple(hero_pool)
        self.lives = max(0, int(lives))

    def initial_lives(self, mode="1v1"):
        return self.lives if mode == "1v1" else 1

    def options(self, p, match):
        from .heroes import HERO_FACTION
        foe = match.other(p)
        killed = getattr(p, "last_killed_hero", None)
        foe_faction = HERO_FACTION.get(foe.hero)
        return tuple(h for h in self.hero_pool
                     if h != killed and HERO_FACTION.get(h) != foe_faction)

    def grant(self, p, match):
        """Спросить жизнь после смерти. None — жизней больше нет."""
        if p.lives <= 0:
            return None
        options = self.options(p, match)
        return LifeGrant(options) if options else None

    def accepts(self, p, hero, match):
        return hero in self.options(p, match)
