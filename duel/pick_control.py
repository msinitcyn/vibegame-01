"""Контроллеры выбора героев для экрана (duel/screen_pick.py): где живёт PickSession и куда идут действия.

У экрана один интерфейс: `session` (что рисовать), `actor` (от чьего имени спрашивать `actions`), `act(side, action,
hero)` и `sync()` (раз в кадр). Локально сессия своя и партия начинается, как только выбор завершён; по сети
сессию присылает сервер (`state.pick`), а действия уходят ему сообщением `draft`. Свой просмотр по сети виден
сразу, не дожидаясь ответа сервера. Экран не знает, какой контроллер у него — веток «по сети / локально» нет.
"""
import random

from .pick import ADVANCE, BACK, PREVIEW, PickSession, make_session

LOCAL_ACTOR = "local"


def neighbour(session, side, step):
    """Следующий герой пула от того, на кого смотрит сторона (по кругу)."""
    pool = session.pool
    cur = session.sides[side].preview
    i = pool.index(cur) if cur in pool else 0
    return pool[(i + step) % len(pool)]


def primary(session, actor, side):
    """Главное действие кнопки «выбрать» (клавиша/✕): пройти этап, а если нечего — снять последний."""
    acts = [a for a, _ in session.actions(actor, side)]
    return ADVANCE if ADVANCE in acts else BACK if BACK in acts else None


class LocalPick:
    """За одним компьютером: все стороны — "local"; стороны ботов — по спискам «кто играет»."""

    actor = LOCAL_ACTOR

    def __init__(self, session, bots, start):
        """bots() — стороны ботов сейчас; start(heroes) — начать партию с героями сторон."""
        self.session = session
        self.bots = bots
        self.start = start

    def sync(self):
        self.session.set_roles({side: {LOCAL_ACTOR} for side in self.session.sides}, self.bots())

    def act(self, side, action, hero=None):
        self.sync()
        ok = self.session.act(LOCAL_ACTOR, side, action, hero)
        if ok and action != PREVIEW and self.session.done():
            self.start(self.session.finish(choose=random.choice))
        return ok


class NetPick:
    """По сети: сессия — с сервера, действия — сообщением draft."""

    def __init__(self, state, me, send):
        """state() — последний state.pick от сервера (dict или None); me() — своё место; send(msg) — серверу."""
        self.state = state
        self.me = me
        self.send = send
        self.previews = {}            # свой просмотр — сразу, не дожидаясь сервера

    @property
    def actor(self):
        return self.me()

    @property
    def session(self):
        ses = PickSession.from_dict(self.state() or {"pool": make_session("net").pool, "stages": ["lock", "ready"],
                                                     "sides": {"blue": {}, "red": {}}})
        for side, hero in self.previews.items():
            s = ses.sides.get(side)
            if s is not None and ses.held(side) is None and hero in ses.pool and ses.can_act(self.actor, side):
                s.preview = hero
        return ses

    def sync(self):
        pass

    def act(self, side, action, hero=None):
        ses = self.session
        if not ses.can_act(self.actor, side):
            return False
        if action == PREVIEW:
            if hero not in ses.pool or ses.held(side):
                return False
            self.previews[side] = hero
            self.send({"type": "draft", "side": side, "action": PREVIEW, "hero": hero})
            return True
        if action not in (a for a, _ in ses.actions(self.actor, side)):
            return False
        msg = {"type": "draft", "side": side, "action": action}
        if action == ADVANCE:
            msg["hero"] = ses.sides[side].preview
        self.send(msg)
        return True
