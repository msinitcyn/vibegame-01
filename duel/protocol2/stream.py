"""Поток протокола v2 для одного соединения: что слать в этот такт отправки.

Комната зовёт `Stream.messages(...)` раз в SEND_EVERY тактов со снимком глазами того, кто смотрит,
и полями комнаты (как у `state` v1). Поток помнит прошлое отправленное и шлёт:
    room_state — если поля комнаты изменились (первый раз — всегда);
    static     — в начале каждой новой партии (и после входа, переподключения) и с опорным, если статика сменилась;
    snap       — опорный раз в PROTO2_KEYFRAME секунд и в начале партии, между ними — разность.
"""
from ..config.net import PROTO2_KEYFRAME
from .delta import STATIC, diff, static_part

SENDS_PER_SECOND = 30


class Stream:
    def __init__(self):
        self.prev = None              # прошлый отправленный снимок (для разности)
        self.meta = None              # прошлые поля комнаты
        self.match_key = None         # какая партия: новая — снова static и опорный
        self.static = None            # последняя отправленная статика
        self.sends = 0

    def reset(self):
        """Переподключение или смена комнаты: всё заново."""
        self.__init__()

    def messages(self, room, tick, match_key, snap, meta, events):
        out = []
        meta = dict(meta, room=room)
        if meta != self.meta:
            out.append({"type": "room_state", **meta})
            self.meta = meta
        if snap is None:
            return out
        if match_key != self.match_key:
            self.match_key = match_key
            self.prev = None
            self.sends = 0
        every = max(1, round(PROTO2_KEYFRAME * SENDS_PER_SECOND))
        key = self.prev is None or self.sends % every == 0
        # опорный снимок статику не несёт: если она сменилась (магазины — по героям, выбранным после создания
        # партии, реванш), шлём её заново, иначе изменение, попавшее на опорный снимок, клиент не увидит
        if key and (self.prev is None or any(snap.get(k) != self.static.get(k) for k in STATIC)):
            self.static = static_part(snap)
            out.append({"type": "static", "room": room, "static": self.static})
        msg = diff(None if key else self.prev, snap)
        msg.update(type="snap", room=room, tick=tick)
        if events:
            msg["events"] = events
        out.append(msg)
        self.prev = snap
        self.sends += 1
        return out
