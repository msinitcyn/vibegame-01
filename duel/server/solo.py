"""Комната одного соединения (протокол v2): повтор и сценарий. Сама партия — у наследника.

Наследник задаёт advance() (такт), snapshot(), meta(), tick_no(), handle(conn, msg, kind) и при
необходимости match_key(); база читает сообщения, уводит ушедших (leave) и шлёт поток v2.
"""
from ..protocol2.stream import Stream
from . import protocol

SEND_EVERY = 2                    # как у партий: 30 снимков в секунду
MAX_SOLO_ROOMS = 8                # повторов и сценариев на сервере вместе


class SoloRoom:
    phase = "solo"

    def __init__(self, rid, conn, log=print):
        self.id = rid
        self.log = log
        self.viewers = [conn]
        self.events = []
        self.ticks = 0
        self.closing = None

    @property
    def empty(self):
        return not self.viewers

    def all_conns(self):
        return list(self.viewers)

    def read(self, now):
        """Сообщения зрителей; вернуть ушедших в лобби (leave)."""
        left, keep = [], []
        for conn in self.viewers:
            gone = False
            batch = conn.recv()
            for i, msg in enumerate(batch):
                kind = protocol.kind(msg)
                if kind == "leave":
                    gone = True
                    conn.unread(batch[i + 1:])    # пришедшее следом — уже лобби (например, «Повторы»)
                    break
                self.handle(conn, msg, kind)
            if gone and not conn.closed:
                left.append(conn)
            elif not conn.closed:
                keep.append(conn)
        self.viewers = keep
        return left

    def handle(self, conn, msg, kind):
        pass

    def match_key(self):
        return (self.id, 0)

    def ready_to_send(self):
        return True

    def tick(self):
        self.ticks += 1
        self.advance()
        if self.ticks % SEND_EVERY == 0 and self.ready_to_send():
            self.send()

    def send(self):
        snap = self.snapshot()
        meta = self.meta()
        for conn in self.viewers:
            stream = getattr(conn, "stream2", None)
            if stream is None:
                stream = conn.stream2 = Stream()
            for msg in stream.messages(self.id, self.tick_no(), self.match_key(), snap, meta, self.events):
                conn.send(msg)
        self.events = []

    def close(self):
        pass
