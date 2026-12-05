"""Модель выбора героев перед партией — одна для игры за одним компьютером и для сервера (без pygame).

Сторона (blue / red) выбирает одного героя; в 2×2 — за команду, выбирает капитан. Кто вправе действовать за
сторону, модель не решает: это множество «актёров» (owners), которое даёт вызывающий (локально — "local", по
сети — места игроков). Формат (duel/pick/formats.py) — данные: этапы подтверждения, правило исключения.

Этапы стороны людей: 0 — выбирает (смотрит героев), дальше по одному этапу формата. Первый пройденный этап
закрепляет героя: соперник его (по правилу исключения) взять не может. `back` снимает последний этап.

Сторона бота готова всегда. Пока за неё никто не выбрал, героя у неё нет и она никому ничего не блокирует;
при старте (`finish`) берёт свободного героя сама. Хозяин бота может выбрать за него (`advance`) и снять (`back`).

Экран не знает, что такое «Забил» или «Готов»: он рисует `actions(actor, side)` — пары (действие, подпись).
"""
from dataclasses import dataclass, field

from ..heroes import HERO_FACTION

ADVANCE, BACK, PREVIEW = "advance", "back", "preview"


@dataclass(frozen=True)
class Stage:
    name: str                       # ключи подписей: pick.do.<name> — пройти, pick.undo.<name> — снять


@dataclass
class Side:
    preview: str                    # на кого сторона смотрит (у каждой своё)
    hero: str = None                # закреплённый герой (у бота — выбранный за него)
    stage: int = 0                  # сколько этапов пройдено
    bot: bool = False
    owners: frozenset = field(default_factory=frozenset)


def exclusion_faction(hero, other):
    return HERO_FACTION.get(hero) == HERO_FACTION.get(other)


def exclusion_hero(hero, other):
    return hero == other


EXCLUSIONS = {"faction": exclusion_faction, "hero": exclusion_hero}


class PickSession:
    def __init__(self, pool, stages, exclusion="faction", sides=("blue", "red"), preview=None):
        """pool — герои на выбор; stages — этапы людей (кортеж Stage); preview — {сторона: герой} с прошлого раза."""
        self.pool = tuple(pool)
        self.stages = tuple(stages)
        self.exclusion = exclusion
        preview = preview or {}
        self.sides = {s: Side(preview.get(s) if preview.get(s) in self.pool else self.pool[0]) for s in sides}

    # ------------------------------------------------------------------ кто где

    def set_roles(self, owners, bots=()):
        """owners — {сторона: актёры}; bots — стороны ботов. Сменились хозяева стороны или бот/человек — сторона
        выбирает заново (просмотр остаётся)."""
        for name, side in self.sides.items():
            bot = name in bots
            who = frozenset(owners.get(name, ()))
            if bot != side.bot or (who != side.owners and side.owners):    # за сторону теперь другие
                if side.hero and not side.bot:
                    side.preview = side.hero
                side.bot, side.hero = bot, None
                side.stage = len(self.stages) if bot else 0
            side.owners = who

    def can_act(self, actor, side):
        return actor in self.sides[side].owners

    # ------------------------------------------------------------------ правила

    def held(self, side):
        """Герой, которого сторона держит (блокирует сопернику), или None."""
        s = self.sides[side]
        if s.bot:
            return s.hero
        return s.hero if s.stage > 0 else None

    def blocked(self, side):
        """Герои, которых стороне взять нельзя: по правилу исключения от героев других сторон."""
        same = EXCLUSIONS[self.exclusion]
        others = [h for n in self.sides if n != side for h in [self.held(n)] if h]
        return {h for h in self.pool if any(same(h, o) for o in others)}

    def current(self, side):
        """Кто на карточке стороны: закреплённый или просматриваемый."""
        s = self.sides[side]
        return self.held(side) or s.preview

    def actions(self, actor, side):
        """Что actor может сделать со стороной сейчас: [(действие, ключ подписи)] — для кнопок."""
        if not self.can_act(actor, side):
            return []
        s = self.sides[side]
        out = []
        if s.bot:
            if s.hero is None:
                if s.preview not in self.blocked(side):
                    out.append((ADVANCE, "pick.do.bot"))
            else:
                out.append((BACK, "pick.undo.bot"))
            return out
        if s.stage < len(self.stages) and (s.stage > 0 or s.preview not in self.blocked(side)):
            out.append((ADVANCE, "pick.do." + self.stages[s.stage].name))
        if s.stage > 0:
            out.append((BACK, "pick.undo." + self.stages[s.stage - 1].name))
        return out

    def act(self, actor, side, action, hero=None):
        """Действие actor за сторону. True — применено."""
        if side not in self.sides or not self.can_act(actor, side):
            return False
        s = self.sides[side]
        if action == PREVIEW:
            if hero not in self.pool or self.held(side):
                return False
            s.preview = hero
            return True
        if action not in (a for a, _ in self.actions(actor, side)):
            return False
        if action == ADVANCE:
            if s.bot:
                s.hero = s.preview
            else:
                if s.stage == 0:
                    s.hero = s.preview
                s.stage += 1
        else:
            if s.bot:
                s.hero = None
            else:
                s.stage -= 1
                if s.stage == 0:
                    s.preview, s.hero = s.hero, None
        return True

    def reset(self, side):
        """Снять все этапы стороны (ушёл игрок, сменили бота…)."""
        s = self.sides[side]
        if s.bot:
            s.hero = None
        else:
            if s.hero:
                s.preview = s.hero
            s.hero, s.stage = None, 0

    def done(self):
        """Все люди прошли все этапы (боты готовы всегда)."""
        return all(s.bot or s.stage == len(self.stages) for s in self.sides.values())

    def finish(self, choose=None):
        """Герои партии: {сторона: герой}. Боту без выбора — свободный герой (choose(свободные) или первый)."""
        out = {}
        for name, s in self.sides.items():
            if s.bot and s.hero is None:
                free = [h for h in self.pool if h not in self.blocked(name) and h not in out.values()
                        and not any(EXCLUSIONS[self.exclusion](h, o) for o in out.values())]
                s.hero = (choose(free) if choose else None) or (free[0] if free else self.pool[0])
            out[name] = s.hero
        return out

    # ------------------------------------------------------------------ сеть

    def to_dict(self):
        return {"pool": list(self.pool), "stages": [st.name for st in self.stages], "exclusion": self.exclusion,
                "sides": {n: {"preview": s.preview, "hero": s.hero, "stage": s.stage, "bot": s.bot,
                              "owners": sorted(s.owners)} for n, s in self.sides.items()}}

    @classmethod
    def from_dict(cls, d):
        sides = d.get("sides") or {}
        ses = cls(d.get("pool") or (), tuple(Stage(n) for n in d.get("stages") or ()), d.get("exclusion", "faction"),
                  tuple(sides))
        for name, x in sides.items():
            s = ses.sides[name]
            s.preview, s.hero = x.get("preview") or s.preview, x.get("hero")
            s.stage, s.bot, s.owners = int(x.get("stage") or 0), bool(x.get("bot")), frozenset(x.get("owners") or ())
        return ses
