"""Поиск игр в локальной сети.

Экран «Подключиться» раз в секунду шлёт широковещательный UDP-вопрос на порт 5556:
    {"type": "who", "game": "duel"}
каждый сервер игры отвечает тому, кто спросил:
    {"type": "here", "game": "duel", "proto": 5, "port": 5555, "ws_port": 5560, "name": "Дом", "rooms": 2, "players": 3}
ws_port — порт WebSocket (Godot-клиент ходит по нему); нет — сервер без WebSocket (старый клиент — по TCP-порту).
"""
import json
import socket
import time

from .net import PROTO, local_addresses

DISCOVERY_PORT = 5556
ASK_EVERY = 0.5                   # секунд между вопросами
FRESH = 10.0                      # сервер, молчащий дольше, пропадает из списка (Wi-Fi теряет пакеты)
MAX_PACKET = 1024
GAME = "duel"


def encode(msg):
    return json.dumps(msg, separators=(",", ":")).encode()


def decode(data):
    """Пакет поиска -> словарь или None (чужой, битый, слишком большой)."""
    if len(data) > MAX_PACKET:
        return None
    try:
        msg = json.loads(data.decode())
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(msg, dict) or msg.get("game") != GAME or msg.get("type") not in ("who", "here"):
        return None
    if msg["type"] == "here":
        if not isinstance(msg.get("port"), int) or not 0 < msg["port"] < 65536:
            return None
        msg["name"] = str(msg.get("name", "?"))[:40]
        ws = msg.get("ws_port")
        msg["ws_port"] = ws if isinstance(ws, int) and not isinstance(ws, bool) and 0 < ws < 65536 else None
        for key in ("rooms", "players"):
            v = msg.get(key)
            msg[key] = v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 1000 else 0
    return msg


def question():
    return encode({"type": "who", "game": GAME})


def answer(port, name=None, rooms=0, players=0, version=None, ws_port=None):
    msg = {"type": "here", "game": GAME, "proto": PROTO, "port": port,
           "name": name or socket.gethostname(), "rooms": rooms, "players": players}
    if ws_port:
        msg["ws_port"] = ws_port
    if version:
        msg["version"] = version      # версия игры сервера: в списке видно «старее/новее»
    return encode(msg)


def is_ipv4(text):
    """Адрес-число вида 10.92.212.171 (имена не берём — их разрешение может подвесить кадр)."""
    parts = str(text).split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def broadcast_targets():
    """Куда спрашивать: вся своя сеть и, на всякий случай, широковещательные адреса /24 своих сетей."""
    out = ["255.255.255.255"]
    for a in local_addresses():
        parts = a.split(".")
        if len(parts) == 4:
            out.append(".".join(parts[:3] + ["255"]))
    return list(dict.fromkeys(out))


def listen_socket(port=DISCOVERY_PORT):
    """UDP-сокет сервера для ответов на поиск. Несколько серверов на одном компьютере могут слушать вместе."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    s.bind(("0.0.0.0", port))
    s.setblocking(False)
    return s


class Finder:
    """Клиент поиска на экране «Подключиться»: poll() раз в кадр, games() — свежий список."""

    def __init__(self, port=DISCOVERY_PORT, targets=None, known=()):
        self.port = port
        self.targets = targets
        # знакомые серверы спрашиваем напрямую: такие пакеты доходят надёжнее широковещательных
        self.known = [a for a in dict.fromkeys(known) if is_ipv4(a)]
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.sock.setblocking(False)
        self.found = {}               # (адрес, порт игры) -> (ответ, когда)
        self.last_ask = -ASK_EVERY

    def poll(self, now=None):
        now = time.monotonic() if now is None else now
        if now - self.last_ask >= ASK_EVERY:
            self.last_ask = now
            for target in (self.targets if self.targets is not None else broadcast_targets()) + self.known:
                try:
                    self.sock.sendto(question(), (target, self.port))
                except OSError:
                    pass              # сети нет или адрес недоступен — спросим в следующий раз
        while True:
            try:
                data, (addr, _) = self.sock.recvfrom(MAX_PACKET + 1)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
            msg = decode(data)
            if msg and msg["type"] == "here":
                self.found[(addr, msg["port"])] = (msg, now)

    def games(self, now=None):
        """Найденные серверы: [{"address": "host:port", "name", "rooms", "players", "proto"}], по имени."""
        now = time.monotonic() if now is None else now
        out = []
        for (addr, port), (msg, seen) in self.found.items():
            if now - seen <= FRESH:
                out.append({"address": f"{addr}:{port}", "name": msg["name"], "rooms": msg["rooms"],
                            "players": msg["players"], "proto": msg.get("proto"),
                            "version": msg["version"] if isinstance(msg.get("version"), str) else None})
        return sorted(out, key=lambda g: (g["name"], g["address"]))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
