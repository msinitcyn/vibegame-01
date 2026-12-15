"""Сеть: сообщения JSON по TCP, по одному в строке.

Протокол 8 — сервер с лобби (игроки, партии, вызовы), комнатами и аккаунтами:
    сервер -> {"type": "hello", "proto": 7, "role": "lobby", "server": "Дом", "id": "номер сервера",
               "version": "0.7.5", "features": ["chat", "pause", "stats", "test", "replay"]}
Лобби игроков (подробно — duel/server.py и openspec/changes/archive/*lobby-duels/design.md):
    {"type": "lobby", "name"} -> {"type": "lobby", "you", "players": [...], "games": [...],
                                   "bots": [...], "levels": [...], "admin": bool} раз в 0,5 с
    {"type": "challenge", "to"} / {"type": "cancel"} / {"type": "answer", "from", "accept"}
        -> {"type": "challenged", "from", "name", "left"} / {"type": "challenge_over"} / {"type": "declined", "why"}
    {"type": "seek"} / {"type": "unseek"} / {"type": "bot_game", "level"} -> {"type": "seat", ...} — партия создана
    {"type": "bot_upload", "name", "i", "n", "data"} / {"type": "bot_delete", "name"} / {"type": "admin_bots"}
        -> {"type": "bots", "list", "levels"} / {"type": "bot_uploaded"|"bot_deleted", "name"} / {"type": "bot_error", "error"}
    в партии: {"type": "room_closed", "why"} — соперник ушёл, снова в лобби
В лобби клиент -> сервер (аккаунт — по желанию, без него играют гостем):
    {"type": "register" | "login", "name", "password"}   {"type": "resume", "token"}   {"type": "logout"}
    сервер -> {"type": "auth", "ok": true, "user": "Папа", "token": "…"} | {"type": "auth", "ok": false, "why"}
    {"type": "rooms"}                                    список комнат (сейчас и раз в секунду)
    {"type": "create", "name": "Маша"}                   новая комната, сам — синий
    {"type": "join", "room": 3 | null, "role": "player" | "spectator", "name", "token"}
                                                         room null — первая подходящая (или новая)
    сервер -> {"type": "rooms", "server": "Дом", "rooms": [{"id", "name", "phase", "seats", "spectators"}]}
              {"type": "seat", "room": 3, "you": "red", "token": "…"}   {"type": "watch", "room": 3}
              {"type": "full"}   {"type": "noroom"}
В комнате, сервер -> клиент, 30 раз в секунду:
    {"type": "state", "room": 3, "tick": N, "game": K, "phase": "lobby" | "play" | "over", "waiting": bool,
     "paused": bool, "seats": {"blue": {"who": "human"|"bot"|"away"|null, "name", "ready", "hero", "away_left"}},
     "spectators": N, "snap": {...}, "events": [[...], ...],
     "countdown": сек (перед партией или после снятия паузы), "hold": "blue"|"red"|null (кто поставил паузу),
     "menus": {"blue": bool}, "pauses": {"blue": осталось}, "can_hold": {"blue": bool},
     "bot_level": "normal", "bots": ["easy", "normal", "hard", "ai:имя"], "test_mode": bool}
    {"type": "bye"}                                      сервер закрывается
В комнате, клиент -> сервер:
    {"type": "cmd", "move": [dx, dy], "fire": bool, "melee": bool, "slot": int|null, "aim": float, "reach": float}
                                                         reach — до курсора, пикс (огненный круг — там)
    {"type": "buy", "kind": "shield"}                     купить товар в магазине под своим магом (решает сервер)
    {"type": "ready", "ready": bool}   {"type": "name", "name"}   {"type": "hero", "hero"}
    {"type": "bot"}                                      бот на свободное место (в лобби комнаты)
    {"type": "bot_level", "level": "easy"|"normal"|"hard"|"ai:имя"}   бот комнаты до готовности
    {"type": "leave"}                                    вышел из комнаты — снова в лобби сервера
    {"type": "menu", "open": bool}                       открыл/закрыл меню (игра идёт, сопернику видно)
    {"type": "pause"}   {"type": "resume"}               общая пауза; снять может любой — потом отсчёт 3-2-1
    {"type": "test_mode", "on": bool}                     чекбокс «Тестовый режим» на комнату
    {"type": "test", "do": "give"|"bot", "targets": [...], ...}   тестовая команда (см. testcmd.py)
    {"type": "chat", "text": "…"}                        чат; сервер всем в комнате -> {"type": "chat", "from", "name", "text"}
В лобби сервера: {"type": "lobby_chat", "text"} -> всем в лобби {"type": "lobby_chat", "from": номер, "name", "text"};
    войдя в лобби, клиент получает {"type": "lobby_chat_log", "lines": [{"from", "name", "text"}, ...]}
    {"type": "ping", "t": время, "stats": {ping, rate, jitter, buf, fps}}
                                                         пинг -> {"type": "pong", "t"}; статистика — в state "stats": {цвет: {...}}
"""
import json
import zlib
import socket

# Что умеет сервер сверх протокола (сервер шлёт в hello). Протокол тот же, но старый сервер чего-то
# из этого не знает — клиент подключается и честно говорит, что не будет работать.
FEATURES = ("chat", "pause", "stats", "test", "replay", "crash", "lobby_chat", "recent", "team", "shop",
            "bots", "admin", "room_setup", "console")
BASELINE_FEATURES = ("chat", "pause", "stats")     # у серверов 0.7.4, которые ещё не присылали features


def version_tuple(v):
    """'0.7.4' или 'v0.7.4' -> (0, 7, 4); непонятное -> None."""
    try:
        return tuple(int(x) for x in str(v).lstrip("v").split(".")[:3])
    except (TypeError, ValueError):
        return None


def server_features(hello):
    f = hello.get("features")
    return set(f) if isinstance(f, list) else set(BASELINE_FEATURES)


PROTO = 21                         # 21: препятствия — один список obstacles в снимке (колонны, деревья, «Стенки»), guardians/trees убраны; 20: выбор героев — PickSession (draft, state.pick; «Забил»/«Готов», за бота, пул); 19: каст и кулдауны артефактов в снимке мага; 18: в снимке мага mx/my — куда идёт; 17: снимок без драфта (lives_total вместо factions); 16: выбор героя после гибели без драфта; 15: миражи/эффекты артефактов; 14: сетевой драфт и выбор после гибели; 13: жизни на фракциях; 12: артефакты фракций и стенки; 11: призывы и новые артефакты; 10: 24 героя; 9: магазины, деньги, новые снимки стражей и волн (0.11); 8: герой Земля; 7: лобби игроков (вызов, поиск, бот); 6: аккаунты; 5: лобби с комнатами; 4: зрители; 3: лобби, готовность
PORT = 5555
MAX_OUT = 1024 * 1024              # клиент не читает (~7 с снимков) — отключаем, а не копим
MAX_LINE = 64 * 1024               # сообщение длиннее — нарушение протокола (снимок ~6 КБ)


class Conn:
    """Неблокирующее соединение: send() копит и отправляет, recv() отдаёт пришедшие сообщения."""

    def __init__(self, sock):
        self.sock = sock
        sock.setblocking(False)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # без задержки мелких пакетов
        except OSError:
            pass                      # не TCP (например, пара сокетов в тестах)
        self.init_stream()

    def init_stream(self):
        """Состояние потока — общее для всех соединений (и для браузерного, у которого нет сокета)."""
        self.inbuf = b""
        self.outbuf = bytearray()      # дописывается без копирования всего буфера
        self.closed = False
        self.violation = None          # почему закрыли: кривое или слишком длинное сообщение
        # сжатие потока сервер -> игра (zlib, один контекст на всё соединение — соседние снимки почти
        # одинаковы, сжимаются ~в 30 раз). Игра просит {"type": "compress"}, сервер отвечает {"type": "z"}
        # и дальше шлёт сжатое. Распаковывает только игра (accept_z) — сервер чужое сжатие не принимает.
        self.comp = None               # zlib-компрессор исходящего (на сервере, после start_compress)
        self.dec = None                # zlib-декомпрессор входящего (в игре, после маркера z)
        self.accept_z = False          # эта сторона согласна на сжатый входящий поток (игра)
        self.sent_bytes = 0            # сколько байт ушло в сокет (для статистики и тестов)
        self.rate = None               # сервер: (запас, сообщений в секунду) — не больше; None — без лимита
        self.tokens, self.tokens_at = 0.0, 0.0

    def fileno(self):
        return self.sock.fileno()

    def send(self, msg):
        if self.closed:
            return
        self.send_line((json.dumps(msg, separators=(",", ":")) + "\n").encode())

    @staticmethod
    def encode(msg):
        """Сообщение одной строкой — чтобы разослать одно и то же многим (send_line), сериализуя один раз."""
        return (json.dumps(msg, separators=(",", ":")) + "\n").encode()

    def send_line(self, data):
        """Уже готовая строка (Conn.encode): сжатие — своё у каждого соединения."""
        if self.closed:
            return
        if self.comp is not None:
            data = self.comp.compress(data) + self.comp.flush(zlib.Z_SYNC_FLUSH)
        self.outbuf += data
        if len(self.outbuf) > MAX_OUT:
            self.close()
            return
        self.flush()

    # сырой ввод-вывод: TCP-сокет как есть; WebSocket (duel/ws.py) заворачивает байты в кадры
    def raw_send(self, data):
        """Отправить сколько получится из data; вернуть число ушедших байт (BlockingIOError — сокет занят)."""
        return self.sock.send(data)

    def raw_recv(self):
        """Прочитать пришедшие байты; b"" — соединение закрыто, BlockingIOError — пока ничего нет."""
        return self.sock.recv(65536)

    def flush(self):
        while self.outbuf and not self.closed:
            try:
                n = self.raw_send(self.outbuf)
            except BlockingIOError:
                return
            except OSError:
                self.close()
                return
            del self.outbuf[:n]
            self.sent_bytes += n

    def start_compress(self):
        """Сервер: игра попросила сжатие — маркер (ещё несжатый) и дальше всё сжатое."""
        if self.comp is None and not self.closed:
            self.send({"type": "z"})
            self.comp = zlib.compressobj(6)     # 6: уровень 1 быстрее, но трафик вдвое больше (дальним игрокам — хуже)

    def unread(self, msgs):
        """Вернуть сообщения непрочитанными: следующий recv() отдаст их первыми. Комната, встретив «leave»,
        отдаёт так то, что пришло следом в той же пачке, — это читает уже лобби (например, «игра с ботом»)."""
        if msgs:
            self.pending_in = list(msgs) + list(getattr(self, "pending_in", []))

    def recv(self):
        out = list(getattr(self, "pending_in", []))
        self.pending_in = []
        if self.outbuf:                    # досылаем застрявшее: сокет мог взять не всё (на Windows буфер мал)
            self.flush()
        while not self.closed:
            try:
                data = self.raw_recv()
            except BlockingIOError:
                break
            except OSError:
                self.close()
                break
            if data is None:
                continue                              # служебный кадр без данных (WebSocket)
            if not data:
                self.close()
                break
            self.inbuf += self.dec.decompress(data) if self.dec is not None else data
        while b"\n" in self.inbuf and not self.violation:
            line, self.inbuf = self.inbuf.split(b"\n", 1)
            if not line.strip():
                continue
            if len(line) > MAX_LINE:
                self.reject("слишком длинное сообщение")
                break
            try:
                msg = json.loads(line)
            except (ValueError, UnicodeDecodeError):
                self.reject("не JSON")
                break
            if not isinstance(msg, dict):
                self.reject("не объект JSON")
                break
            if self.rate and not self.take_token():
                self.reject("слишком много сообщений")
                break
            if msg.get("type") == "z" and self.accept_z and self.dec is None:
                self.dec = zlib.decompressobj()            # дальше поток сжат — и то, что уже пришло следом
                try:
                    self.inbuf = self.dec.decompress(self.inbuf)
                except zlib.error:
                    self.reject("испорченный сжатый поток")
                    break
                continue
            out.append(msg)
        if len(self.inbuf) > MAX_LINE:
            self.reject("слишком длинное сообщение")
        return out

    def limit_rate(self, burst, per_second):
        """Сервер: не больше per_second сообщений в секунду (с запасом burst) — иначе соединение закрывается."""
        import time
        self.rate = (burst, per_second)
        self.tokens, self.tokens_at = float(burst), time.monotonic()

    def take_token(self):
        import time
        burst, per_second = self.rate
        now = time.monotonic()
        self.tokens = min(burst, self.tokens + (now - self.tokens_at) * per_second)
        self.tokens_at = now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True

    def reject(self, why):
        """Нарушение протокола: запомнить причину и закрыть соединение."""
        self.violation = why
        self.inbuf = b""
        self.close()

    def close(self):
        self.closed = True
        try:
            self.sock.close()
        except OSError:
            pass


def parse_address(text, default_port=PORT):
    """"host" или "host:port" -> (host, port)."""
    host, _, port = text.rpartition(":") if ":" in text else (text, "", "")
    return host or "localhost", int(port) if port else default_port


class NetError(ConnectionError):
    """Ошибка подключения с ключом причины (full, proto, timeout, refused, badhost) для перевода."""

    def __init__(self, key, text):
        super().__init__(text)
        self.key = key


def error_key(e):
    """Ключ причины для любой ошибки подключения (None — показать текст как есть)."""
    if isinstance(e, NetError):
        return e.key
    if isinstance(e, ConnectionRefusedError):
        return "refused"
    if isinstance(e, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(e, socket.gaierror):
        return "badhost"
    return None


def wait_for(conn, kinds, timeout):
    """Ждать сообщения одного из видов kinds. Остальные (снимки, списки) пропускаем.
    «bye» и закрытие — ошибка; не дождались — тоже."""
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for msg in conn.recv():
            kind = msg.get("type")
            if kind in kinds:
                return msg
            if kind == "bye":
                conn.close()
                raise NetError("bye", "сервер закрывается")
        if conn.closed:
            break
        time.sleep(0.01)
    raise NetError("timeout", "сервер не ответил")


def open_server(address, timeout=5.0):
    """Подключиться к серверу и проверить версию. Возвращает (Conn, hello).
    Адрес "host" или "host:port" — TCP; "ws://…" или "wss://…" — WebSocket (duel/ws.py); в браузере —
    всегда WebSocket браузера (duel/webconn.py)."""
    conn = transport(address, timeout)
    try:
        hello = wait_for(conn, ("hello",), timeout)
    except NetError:
        conn.close()
        raise
    if hello.get("proto") != PROTO:
        conn.close()
        raise NetError("proto", f"другая версия протокола: {hello.get('proto')} (у нас {PROTO})")
    conn.accept_z = True               # попросить сжатый поток (старый сервер просьбу пропустит)
    conn.send({"type": "compress"})
    return conn, hello


def is_ws(address):
    return str(address).startswith(("ws://", "wss://"))


def transport(address, timeout=5.0):
    """Соединение по адресу: TCP, WebSocket или (в браузере) WebSocket браузера."""
    from .platform import WEB
    if WEB:
        from .webconn import browser_connect
        return browser_connect(address, timeout)
    if is_ws(address):
        from .ws import ws_connect
        return ws_connect(address, timeout)
    return Conn(socket.create_connection(parse_address(address), timeout=timeout))


def enter_room(conn, timeout=5.0, name="", token=None, role="player", room=None, create=False):
    """На уже открытом соединении с сервером: создать комнату или войти в неё.
    Возвращает seat: {"room", "you": цвет, "token"}; зрителю — {"room", "you": None, "watch": True}."""
    if create:
        conn.send({"type": "create", "name": name})
    else:
        conn.send({"type": "join", "room": room, "role": role, "name": name, "token": token})
    msg = wait_for(conn, ("seat", "watch", "full", "noroom"), timeout)
    kind = msg["type"]
    if kind == "seat":
        return msg
    if kind == "watch":
        return {"room": msg.get("room"), "you": None, "token": None, "watch": True}
    if kind == "noroom":
        raise NetError("noroom", "такой комнаты уже нет")
    raise NetError("full", "мест нет" if msg.get("why") != "rooms" else "на сервере нет мест для комнат")


def connect(address, timeout=5.0, name="", token=None, role="player", room=None, create=False, session=None):
    """Подключиться к серверу и сразу в комнату (переподключение, тесты, --connect).
    room=None — первая подходящая комната (или новая); session — ключ входа в аккаунт.
    Возвращает (Conn, seat)."""
    conn, _ = open_server(address, timeout)
    try:
        if session:
            conn.send({"type": "resume", "token": session})
            wait_for(conn, ("auth",), timeout)
        return conn, enter_room(conn, timeout, name, token, role, room, create)
    except NetError:
        conn.close()
        raise


def local_addresses():
    """Адреса этого компьютера в локальной сети (без 127.*) — их вводит второй игрок."""
    found = []
    try:
        # «подключение» UDP-сокета ничего не отправляет, но выбирает исходящий интерфейс
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            found.append(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    out = []
    for a in found:
        if not a.startswith("127.") and a != "0.0.0.0" and a not in out:
            out.append(a)
    return out


class Reconnect:
    """Вернуться на своё место без ожидания на месте — шаг за кадром (в браузере ждать, блокируясь, нельзя:
    пока Python ждёт, сокет не откроется). step() -> None (ещё идёт), (conn, seat) — вернулись, или бросает
    NetError: «full»/«noroom»/«proto» — место или комнату уже отдали (дальше пробовать незачем), остальное —
    эта попытка не вышла (игра начнёт новую через RECONNECT_EVERY)."""

    def __init__(self, address, name="", token=None, role="player", room=None, session=None, timeout=4.0):
        import time
        self.args = dict(name=name, token=token, role=role, room=room)
        self.session = session
        self.deadline = time.monotonic() + timeout
        self.conn = transport(address, timeout)
        self.stage = "open"

    def fail(self, key, text):
        self.conn.close()
        raise NetError(key, text)

    def step(self):
        import time
        if time.monotonic() > self.deadline:
            self.fail("timeout", "сервер не ответил")
        if getattr(self.conn, "failed", False) and not getattr(self.conn, "opened", True):
            self.fail("refused", "не подключиться")
        if self.stage == "open":
            if not getattr(self.conn, "opened", True):
                return None
            self.stage = "hello"
        for msg in self.conn.recv():
            kind = msg.get("type")
            if kind == "bye":
                self.fail("bye", "сервер закрывается")
            if self.stage == "hello" and kind == "hello":
                if msg.get("proto") != PROTO:
                    self.fail("proto", f"другая версия протокола: {msg.get('proto')} (у нас {PROTO})")
                self.conn.accept_z = True
                self.conn.send({"type": "compress"})
                if self.session:
                    self.conn.send({"type": "resume", "token": self.session})
                    self.stage = "auth"
                else:
                    self.join()
            elif self.stage == "auth" and kind == "auth":
                self.join()
            elif self.stage == "seat" and kind in ("seat", "watch", "full", "noroom"):
                if kind == "seat":
                    return self.conn, msg
                if kind == "watch":
                    return self.conn, {"room": msg.get("room"), "you": None, "token": None, "watch": True}
                self.fail(kind, "места или комнаты уже нет")
        if self.conn.closed:
            self.fail("closed", "соединение закрылось")
        return None

    def join(self):
        a = self.args
        self.conn.send({"type": "join", "room": a["room"], "role": a["role"], "name": a["name"], "token": a["token"]})
        self.stage = "seat"
