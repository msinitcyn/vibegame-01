"""Транспорт сервера: TCP и WebSocket, приём соединений и рассылка готовой строки.

Модуль знает про сокеты, `Conn`/`WSConn` и приветствие `hello`, но не импортирует правила партии,
комнату или снимок: `broadcast` отправляет уже собранное сообщение, а какой в нём смысл — дело
`room.py` и `lobby.py`.
"""
import socket
from typing import Iterable

from ..net import FEATURES, Conn
from ..protocols import NetTransport
from ..ws import WSConn
from . import protocol

MAX_PENDING = 16                  # подключений, ещё ничего не попросивших
MAX_CONNS = 128                   # соединений всего (в лобби, в комнатах, новички)


def open_fd(sock):
    """Сокет (или соединение) ещё открыт: select с закрытым (fileno -1) падает ValueError и роняет поток сервера."""
    try:
        return sock.fileno() >= 0
    except (OSError, ValueError, AttributeError):
        return False


def create_listeners(host, port, ws_port=None):
    """Открыть TCP-порт (и WebSocket, если задан). Возвращает (listener, port, ws_listener, ws_port)."""
    listener = socket.create_server((host, port))
    listener.setblocking(False)
    port = listener.getsockname()[1]
    ws_listener = None
    if ws_port is not None:
        ws_listener = socket.create_server((host, ws_port))
        ws_listener.setblocking(False)
        ws_port = ws_listener.getsockname()[1]
    else:
        ws_port = None
    return listener, port, ws_listener, ws_port


def broadcast(conns: Iterable[NetTransport], message: dict):
    """Одно сообщение многим: JSON один раз на всю комнату; WebSocket шлёт готовую строку.

    Тестовые соединения без `send_line` получают словарь — как раньше.
    """
    line = Conn.encode(message)
    for conn in conns:
        if hasattr(conn, "send_line"):
            conn.send_line(line)
        else:
            conn.send(message)


class TransportMixin:
    """Приём соединений для `Server`: свои поля — только сокеты и счётчики подключений."""

    def accept(self):
        for listener, kind in ((self.listener, Conn), (self.ws_listener, WSConn)):
            if listener is not None:
                self.accept_from(listener, kind)

    def accept_from(self, listener, kind):
        while True:
            try:
                sock, addr = listener.accept()
            except (BlockingIOError, OSError):
                return
            if len(self.newcomers) >= MAX_PENDING or len(self.all_conns()) >= MAX_CONNS:
                sock.close()              # наплыв подключений — лишние сразу закрываем
                continue
            conn = kind(sock)
            conn.addr = addr              # у WebSocket за прокси — уточнится после рукопожатия
            if self.msg_rate:
                conn.limit_rate(*self.msg_rate)
            conn.user = None              # вошёл в аккаунт — имя аккаунта, иначе гость
            conn.send(protocol.hello(self.proto, self.name, self.id, self.version, FEATURES))
            self.newcomers.append((conn, self.clock()))
