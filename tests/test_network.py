"""Сеть: протокол, сервер и клиент через настоящие сокеты в одном процессе.

Сервер слушает свободный порт; тесты шагают его вручную (Server.step), без потоков.
Где нужно ждать секунды (удержание места, тишина), у сервера подменены часы."""
import socket
import time

import pygame
import pytest

from duel import i18n
from duel.config import ITEM_PRICES
from duel.net import PROTO, Conn, connect, parse_address
from duel.room import HOLD, SEND_EVERY, SILENCE
from duel.server import JOIN_WAIT, Server, start_in_thread


SHOT_EVENTS = ("shot", "pellets", "spear", "bounce", "push", "toxin")   # выстрел — событие по стилю героя


def shot_event(e):
    return isinstance(e, list) and len(e) >= 2 and e[0] in SHOT_EVENTS and e[1] == "blue"


def press_ready(game):
    from tests.test_net_menu import press_ready as press
    press(game)


def wait(srv, cond, timeout=3.0, clients=()):
    """Шагать сервер, пока cond() не станет истинным (clients при этом «живы» — шлют команды)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for c in clients:
            c.cmd()
        srv.step()
        if cond():
            return
        time.sleep(0.002)
    raise AssertionError("не дождались")


class Client:
    """Клиент-заглушка: настоящее рукопожатие, копит все пришедшие сообщения."""

    def __init__(self, srv, name="", token=None, ready=False, room=None):
        self.conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        self.msgs = []
        wait(srv, lambda: self.poll() and self.first("hello"))
        self.conn.send({"type": "join", "name": name, "token": token, "room": room})
        wait(srv, lambda: self.poll() and (self.first("seat") or self.first("full")))
        self.seat = self.first("seat") or self.first("full")
        self.you = self.seat.get("you")
        if ready:
            self.ready()

    def first(self, kind):
        return next((m for m in self.msgs if m["type"] == kind), None)

    def poll(self):
        self.msgs += self.conn.recv()
        return True

    def settle(self, srv, quiet=0.1, timeout=3.0):
        """Дочитать всё, что сервер уже отправил: сервер досылает очередь, клиент читает, пока сообщения не
        перестанут приходить. На Windows буфер сокета мал: часть снимков ждёт в очереди сервера (outbuf),
        пока клиент не прочтёт прежние, — без досылки их не будет."""
        end = time.monotonic() + timeout
        last, n = time.monotonic(), len(self.msgs)
        while time.monotonic() < end:
            for c in srv.all_conns():
                c.flush()
            self.poll()
            if len(self.msgs) != n:
                last, n = time.monotonic(), len(self.msgs)
            elif time.monotonic() - last >= quiet:
                return
            time.sleep(0.005)

    def states(self):
        self.poll()
        return [m for m in self.msgs if m["type"] == "state"]

    def last(self):
        return self.states()[-1]

    def cmd(self, move=(0, 0), fire=False, melee=False, slot=None):
        self.conn.send({"type": "cmd", "move": list(move), "fire": fire, "melee": melee, "slot": slot})

    def ready(self, ready=True):
        self.conn.send({"type": "ready", "ready": ready})


class Clock:
    """Часы сервера, которые двигает тест."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make_server(**kw):
    return Server(port=0, host="127.0.0.1", log=lambda text: None, discovery_port=None, **kw)


@pytest.fixture
def server():
    srv = make_server()
    yield srv
    srv.close()


def playing(srv, *clients):
    """Двое в лобби нажали «готов» — партия идёт."""
    for c in clients:
        c.ready()
    wait(srv, lambda: srv.room.phase in ("countdown", "play"), clients=clients)
    wait(srv, lambda: srv.room.phase == "play" and srv.room.match.match_time > 0, clients=clients)


# ------------------------------------------------------------------ протокол

def test_messages_survive_split_packets():
    a, b = socket.socketpair()
    ca, cb = Conn(a), Conn(b)
    ca.send({"type": "state", "snap": {"x": 1.5, "items": [None, "shield"]}})
    ca.send({"type": "cmd", "move": [0, -1]})
    raw = b'{"type":"cmd","fire":true}\n'
    a.sendall(raw[:7])                          # сообщение пришло кусками
    time.sleep(0.01)
    got = cb.recv()
    a.sendall(raw[7:])
    time.sleep(0.01)
    got += cb.recv()
    assert got == [{"type": "state", "snap": {"x": 1.5, "items": [None, "shield"]}},
                   {"type": "cmd", "move": [0, -1]}, {"type": "cmd", "fire": True}]
    ca.close()
    time.sleep(0.01)
    cb.recv()
    assert cb.closed


def test_parse_address():
    assert parse_address("localhost") == ("localhost", 5555)
    assert parse_address("192.168.1.5:6000") == ("192.168.1.5", 6000)
    assert parse_address(":7000") == ("localhost", 7000)


def test_handshake_seats_and_full(server):
    a = Client(server)
    hello = a.first("hello")
    assert hello["type"] == "hello" and hello["proto"] == PROTO and hello["role"] == "lobby" and hello["server"]
    assert a.seat["type"] == "seat" and a.you == "blue" and len(a.seat["token"]) == 16 and a.seat["room"] == 1
    b = Client(server)
    assert b.you == "red" and b.seat["token"] != a.seat["token"] and b.seat["room"] == 1
    c = Client(server, room=1)                   # в ту же комнату — мест нет
    assert c.seat == {"type": "full"}
    d = Client(server)                           # быстрый вход — новая комната
    assert d.you == "blue" and d.seat["room"] == 2 and len(server.rooms) == 2


def test_newcomer_without_join_is_closed():
    clock = Clock()
    srv = make_server(clock=clock)
    try:
        conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        wait(srv, lambda: srv.newcomers)
        clock.now += JOIN_WAIT + 1
        wait(srv, lambda: not srv.newcomers)
        deadline = time.monotonic() + 2
        while not conn.closed and time.monotonic() < deadline:
            conn.recv()
            time.sleep(0.01)
        assert conn.closed
    finally:
        srv.close()


def test_other_protocol_version_refused():
    srv = make_server(proto=PROTO + 1)
    import threading
    stop = threading.Event()

    def serve():
        while not stop.is_set():
            srv.step()
            time.sleep(0.002)
    th = threading.Thread(target=serve, daemon=True)
    th.start()
    try:
        with pytest.raises(ConnectionError, match="другая версия протокола"):
            connect(f"127.0.0.1:{srv.port}", timeout=2)
    finally:
        stop.set()
        th.join()
        srv.close()


# ------------------------------------------------------------------ лобби и готовность

def test_lobby_waits_for_both_ready(server):
    a, b = Client(server, "Папа"), Client(server, "Маша")
    for _ in range(60):
        a.cmd()
        b.cmd()
        server.step()
    assert server.room.phase == "lobby" and server.room.match.match_time == 0
    seats = a.last()["seats"]
    assert seats["blue"] == {"who": "human", "name": "Папа", "ready": False, "away_left": 0, "hero": "frost",
                             "level": None}
    assert a.last()["waiting"] is True
    a.ready()
    wait(server, lambda: a.last()["seats"]["blue"]["ready"], clients=(a, b))
    assert server.room.phase == "lobby"
    b.ready()
    wait(server, lambda: server.room.phase in ("countdown", "play"), clients=(a, b))
    wait(server, lambda: server.room.match.match_time > 0, clients=(a, b))
    assert a.last()["phase"] == "play" or server.room.phase == "play"


def test_ready_can_be_taken_back(server):
    a, b = Client(server), Client(server)
    a.ready()
    a.ready(False)
    b.ready()
    for _ in range(30):
        a.cmd()
        b.cmd()
        server.step()
    assert server.room.phase == "lobby"


def test_bot_counts_as_ready():
    srv = make_server(bot=True)
    try:
        a = Client(srv)
        for _ in range(30):
            a.cmd()
            srv.step()
        assert srv.room.phase == "lobby"                       # человек ещё не готов
        assert a.last()["seats"]["red"]["who"] == "bot" and a.last()["seats"]["red"]["ready"]
        a.ready()
        wait(srv, lambda: srv.room.phase in ("countdown", "play"), clients=(a,))
        wait(srv, lambda: srv.room.match.match_time > 0, clients=(a,))
    finally:
        srv.close()


def test_command_moves_and_fires(server):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    server.room.match.start()                     # мобы пришли — посохи заряжены
    blue = server.room.match.blue
    y0 = blue.y
    a.cmd(move=(0, 1), fire=True)
    wait(server, lambda: any(shot_event(e) for s in a.states() for e in s["events"]), clients=(b,))
    wait(server, lambda: blue.y > y0, clients=(b,))
    snap = a.last()["snap"]
    assert any(x["owner"] == "blue" for x in snap["bullets"])


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_shop_buy_over_network(server):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    m = server.room.match
    blue = m.blue
    m.level_gate = False
    shop = next(s for s in m.shops if s.kind == "blue")
    kind = m.shop_stock(shop)[0]
    blue.x, blue.y = shop.x, shop.y
    blue.money = 100
    wait(server, lambda: m.stats["blue"]["bought"].get(kind, 0) == 0 and a.last()["snap"]["players"][0]["in_shop"],
         clients=(b,))
    a.conn.send({"type": "buy", "kind": kind})
    wait(server, lambda: m.stats["blue"]["bought"].get(kind, 0) == 1, clients=(b,))
    assert blue.money == 100 - ITEM_PRICES[kind]


def test_bad_command_values_are_clamped(server):
    a = Client(server)
    a.cmd(move=(5, -9), slot=17)
    wait(server, lambda: server.room.pending["blue"].move == (1, -1))
    assert server.room.pending["blue"].use_slot is None


def test_rematch_needs_both(server):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    old = server.room.match
    old.red.hp = 0
    wait(server, lambda: server.room.phase == "over", clients=(a, b))
    a.ready()
    for _ in range(30):
        a.cmd()
        b.cmd()
        server.step()
    assert server.room.match is old and server.room.phase == "over"
    assert b.last()["seats"]["blue"]["ready"]            # второй видит, что первый готов
    b.ready()                                            # оба за реванш — снова выбор героя
    wait(server, lambda: server.room.match is not old and server.room.phase == "lobby", clients=(a, b))
    a.ready()
    b.ready()
    wait(server, lambda: server.room.phase in ("countdown", "play"), clients=(a, b))
    wait(server, lambda: server.room.phase == "play", clients=(a, b))


def test_bot_takes_empty_place_and_yields():
    srv = make_server(bot=True)
    try:
        human = Client(srv, ready=True)
        wait(srv, lambda: srv.room.phase in ("countdown", "play"), clients=(human,))
        red = srv.room.match.red
        start = (red.x, red.y)
        wait(srv, lambda: (red.x, red.y) != start, clients=(human,))   # красным управляет бот
        human2 = Client(srv)                                           # пришёл человек — бот уступил
        assert human2.you == "red"
        for _ in range(10):
            human.cmd()
            human2.cmd()
            srv.step()
        pos = (red.x, red.y)
        for _ in range(60):
            human.cmd()
            human2.cmd()
            srv.step()
        assert (red.x, red.y) == pos                        # человек ничего не жмёт — стоит
    finally:
        srv.close()


# ------------------------------------------------------------------ уход и обрыв

def test_leave_returns_to_lobby(server):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    old = server.room.match
    b.conn.send({"type": "leave"})
    wait(server, lambda: server.room.phase == "lobby", clients=(a,))
    assert server.room.match is not old and server.room.seats["red"].free
    wait(server, lambda: a.last()["phase"] == "lobby" and a.last()["seats"]["red"]["who"] is None,
         clients=(a,))


def test_drop_holds_seat_pauses_and_comes_back():
    clock = Clock()
    srv = make_server(clock=clock)
    try:
        a, b = Client(srv), Client(srv)
        playing(srv, a, b)
        token = b.seat["token"]
        b.conn.close()                                     # Wi-Fi пропал — без leave
        wait(srv, lambda: srv.room.seats["red"].away_until is not None, clients=(a,))
        t = srv.room.match.match_time
        for _ in range(30):
            a.cmd()
            srv.step()
        assert srv.room.match.match_time == t                   # пауза
        st = a.last()
        assert st["paused"] and st["seats"]["red"]["who"] == "away" and st["seats"]["red"]["away_left"] == HOLD
        assert Client(srv, room=1).seat == {"type": "full"}   # место держится — чужому не дают
        back = Client(srv, token=token)
        assert back.you == "red" and back.seat["token"] == token
        wait(srv, lambda: srv.room.match.match_time > t, clients=(a, back))
        assert srv.room.phase == "play"
    finally:
        srv.close()


def test_hold_expires_back_to_lobby():
    clock = Clock()
    srv = make_server(clock=clock)
    try:
        a, b = Client(srv), Client(srv)
        playing(srv, a, b)
        b.conn.close()
        wait(srv, lambda: srv.room.seats["red"].away_until is not None, clients=(a,))
        clock.now += HOLD + 1
        wait(srv, lambda: srv.room.phase == "lobby" and srv.room.seats["red"].free, clients=(a,))
        assert Client(srv, token=b.seat["token"]).you == "red"   # место свободно — новичком
    finally:
        srv.close()


def test_seat_held_same_with_bot():
    """С ботом место держится столько же, сколько с человеком: игры ничем не отличаются."""
    clock = Clock()
    srv = make_server(bot=True, clock=clock)
    try:
        a = Client(srv)
        a.ready()
        wait(srv, lambda: srv.room.phase == "play", clients=(a,))
        a.conn.close()
        for _ in range(20):
            srv.step()
        s = srv.room.seats["blue"]
        assert s.away_until is not None and abs(s.away_until - clock.now - HOLD) < 1
    finally:
        srv.close()


def test_new_start_finds_held_seat_and_abandons_it():
    """Новый запуск: по ключу сервер находит ждущее место; «Нет» — партия с ботом закрыта."""
    from tests.test_lobby_server import Member
    srv = make_server()
    try:
        papa = Member(srv, "Папа")
        papa.send({"type": "bot_game"})
        token = papa.got("seat")["token"]
        papa.send({"type": "ready", "ready": True})
        wait(srv, lambda: srv.room.phase == "play", clients=())
        papa.conn.close()
        wait(srv, lambda: srv.room.seats["blue"].away_until is not None, clients=())
        again = Member(srv, "Папа")
        again.send({"type": "seat_check", "token": token})
        assert again.got("seat_held")["room"] == srv.room.id
        again.send({"type": "seat_abandon", "token": token})
        wait(srv, lambda: not srv.rooms, clients=())
        again.send({"type": "seat_check", "token": token})
        assert again.got("seat_gone").get("why") is None
    finally:
        srv.close()


def test_away_opponent_told_the_game_was_closed():
    """Оба отошли, один отказался — второй, вернувшись, узнаёт, что соперник вышел."""
    from tests.test_lobby_server import Member
    srv = make_server()
    try:
        a, b = Client(srv), Client(srv)
        playing(srv, a, b)
        srv.room.duel = True
        ta, tb = a.seat["token"], b.seat["token"]
        a.conn.close()
        b.conn.close()
        wait(srv, lambda: all(s.away_until is not None for s in srv.room.seats.values()), clients=())
        m = Member(srv, "Аня")
        m.send({"type": "seat_abandon", "token": ta})
        wait(srv, lambda: tb in srv.gone_seats, clients=())
        m.send({"type": "seat_check", "token": tb})
        assert m.got("seat_gone")["why"] == "left"
    finally:
        srv.close()


def test_silence_counts_as_lost_connection():
    clock = Clock()
    srv = make_server(clock=clock)
    try:
        a, b = Client(srv), Client(srv)
        playing(srv, a, b)
        clock.now += SILENCE + 1                           # b молчит, a шлёт команды
        wait(srv, lambda: srv.room.seats["red"].away_until is not None, clients=(a,))
    finally:
        srv.close()


def test_drop_in_lobby_frees_at_once(server):
    a, b = Client(server), Client(server)
    b.conn.close()
    wait(server, lambda: server.room.seats["red"].free, clients=(a,))
    assert server.room.seats["red"].away_until is None


def test_bye_when_server_closes(server):
    a = Client(server)
    server.close()
    deadline = time.monotonic() + 2
    while not a.first("bye") and time.monotonic() < deadline:
        a.poll()
        time.sleep(0.01)
    assert a.first("bye")


# ------------------------------------------------------------------ частота снимков

def test_snapshots_30_per_second_and_no_lost_events(server):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    t0 = server.room.tick_no
    a.msgs.clear()
    fired = 0
    for i in range(120):                         # 2 секунды игрового времени
        if i % 3 == 0:
            a.cmd(fire=True)                     # выстрел на нечётных и чётных тактах
            fired += 1
        b.cmd()
        server.room.match.blue.cooldown = 0
        server.room.match.blue.ammo = 100
        server.step()
        time.sleep(0.001)
    for _ in range(10):
        b.cmd()
        server.step()
    a.settle(server)
    states = a.states()
    ticks = [s["tick"] for s in states]
    assert all(t % SEND_EVERY == 0 for t in ticks) and ticks == sorted(ticks)
    assert 58 <= len([t for t in ticks if t0 < t <= t0 + 120]) <= 61
    shots = sum(shot_event(e) for s in states for e in s["events"])
    assert shots == fired


def test_server_in_thread_starts_and_stops():
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=None)
    conn, seat = connect(f"127.0.0.1:{srv.port}", timeout=3)
    assert seat["you"] == "blue"
    port = srv.port
    srv.stop()
    srv.thread.join(timeout=2)
    assert not srv.thread.is_alive()
    got = []
    deadline = time.monotonic() + 2
    while not conn.closed and time.monotonic() < deadline:
        got += conn.recv()
        time.sleep(0.01)
    assert conn.closed and any(m["type"] == "bye" for m in got)
    s = socket.create_server(("0.0.0.0", port))  # порт свободен
    s.close()


def test_server_busy_port_message():
    from duel.server import main
    busy = socket.create_server(("0.0.0.0", 0))
    try:
        with pytest.raises(SystemExit, match="Порт занят"):
            main(["--port", str(busy.getsockname()[1])])
    finally:
        busy.close()


# ------------------------------------------------------------------ имена

def test_names_in_seats(server):
    a = Client(server, name="  Папа\n")
    b = Client(server, name="Маша-очень-длинное-имя")
    wait(server, lambda: a.states() and a.last()["seats"]["red"]["name"] == "Маша-очень-длинн",
         clients=(a, b))
    assert a.last()["seats"]["blue"]["name"] == "Папа"
    b.conn.send({"type": "name", "name": "Маша"})
    wait(server, lambda: a.last()["seats"]["red"]["name"] == "Маша", clients=(a, b))


def test_name_in_discovery_answer():
    from duel.discovery import Finder
    from tests.test_discovery import find, free_udp_port
    port = free_udp_port()
    srv = Server(port=0, host="127.0.0.1", log=lambda text: None, discovery_port=port, name="Дом")
    finder = Finder(port=port, targets=["127.0.0.1"])
    try:
        Client(srv, name="Папа")
        find(srv, finder, lambda g: g and g[0]["name"] == "Дом" and g[0]["rooms"] == 1 and g[0]["players"] == 1)
    finally:
        finder.close()
        srv.close()


# ------------------------------------------------------------------ клиент-приложение

def frames(game, cond, timeout=3.0):
    deadline = time.monotonic() + timeout
    while not cond():
        assert game.net_frame(1 / 60), f"сетевая игра закончилась: {game.net_session.net_end}"
        assert time.monotonic() < deadline, (
            f"не дождались: state={game.state}, phase={game.net_session.net_phase}, waiting={game.net_session.net_waiting}, "
            f"winner={game.snap.get('winner')}, menus={game.net_session.net_menus}, "
            f"bullets={len(game.snap.get('bullets', []))}")
        time.sleep(1 / 120)


def test_client_game_plays_over_network(game):
    """Лобби → Enter (готов) → партия с ботом → выстрел с клавиатуры, имена и «Бот»."""
    game.set_name("Папа")
    srv = start_in_thread(port=0, bot=True, log=lambda text: None, discovery_port=None)
    try:
        address = f"127.0.0.1:{srv.port}"
        game.enter_net(*connect(address, timeout=3, name=game.player_name()), address)
        frames(game, lambda: game.net_session.net_seats)
        assert game.net_session.net_waiting
        game.draw_lobby()
        press_ready(game)                           # «Lock in», «Ready»
        frames(game, lambda: not game.net_session.net_waiting and game.net_session.net_phase == "play")  # не отсчёт
        assert game.player_label("blue") == "Папа" and game.player_label("red") == i18n.t("name.bot")
        srv.room.match.start()                      # мобы пришли — посохи заряжены
        # любая раскладка управляет своим магом. Жмём каждый кадр: сервер за такт склеивает несколько
        # команд, и одиночное нажатие может потеряться, если следующий кадр пришлёт fire=False.
        deadline = time.monotonic() + 8            # под нагрузкой (и в -n auto) первый выстрел не сразу
        while not any(b["owner"] == "blue" for b in game.snap["bullets"]):
            game.on_key(pygame.KSCAN_RETURN)
            assert game.net_frame(1 / 60), f"сетевая игра закончилась: {game.net_session.net_end}"
            assert time.monotonic() < deadline, (
                f"не дождались выстрела: state={game.state}, phase={game.net_session.net_phase}, "
                f"bullets={len(game.snap.get('bullets', []))}")
            time.sleep(1 / 120)
        game.draw()
    finally:
        game.leave_net()
        game.set_name("")
        srv.stop()
    assert game.player_label("blue") == i18n.t("hero.frost")      # хотсит — имя героя


def test_client_reconnects_to_own_seat(game):
    """Соединение оборвалось без leave — клиент сам возвращается на своё место, партия идёт дальше."""
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=None)
    try:
        address = f"127.0.0.1:{srv.port}"
        game.enter_net(*connect(address, timeout=3), address)
        other = connect(address, timeout=3)[0]
        press_ready(game)
        other.send({"type": "ready", "ready": True})
        wait(srv, lambda: srv.room.phase in ("countdown", "play"))
        frames(game, lambda: (other.send({"type": "cmd", "move": [0, 0]}) or True) and not game.net_session.net_waiting)
        token = game.net_session.net_token
        game.net.sock.close()                       # «Wi-Fi пропал»: без leave
        frames(game, lambda: game.net_session.reconnect_until is not None or game.net.closed)
        game.draw()                                 # надпись «переподключаемся»
        frames(game, lambda: (other.send({"type": "cmd", "move": [0, 0]}) or True)
               and game.net_session.reconnect_until is None and game.net_session.net_seats.get("blue", {}).get("who") == "human",
               timeout=5)
        assert game.net_session.me == "blue" and game.net_session.net_token == token and game.state == "play"
        other.close()
    finally:
        game.leave_net()
        srv.stop()


def test_client_pause_notice(game):
    """Соперник пропал — у меня пауза и надпись «связь потеряна — ждём»."""
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=None)
    try:
        address = f"127.0.0.1:{srv.port}"
        game.enter_net(*connect(address, timeout=3), address)
        other, _ = connect(address, timeout=3, name="Маша")
        press_ready(game)
        other.send({"type": "ready", "ready": True})
        wait(srv, lambda: srv.room.phase in ("countdown", "play"))
        frames(game, lambda: (other.send({"type": "cmd", "move": [0, 0]}) or True) and not game.net_session.net_waiting)
        other.sock.close()
        frames(game, lambda: game.net_session.net_paused and game.net_session.net_seats["red"]["who"] == "away")
        assert i18n.t("net.paused", name="Маша", s=game.net_session.net_seats["red"]["away_left"])
        game.draw()
    finally:
        game.leave_net()
        srv.stop()


# ------------------------------------------------------------------ герои

def test_room_heroes_from_different_factions(server):
    a, b = Client(server), Client(server)
    a.conn.send({"type": "hero", "hero": "frost"})
    b.conn.send({"type": "hero", "hero": "water"})       # та же фракция — отказ
    b.conn.send({"type": "hero", "hero": "fire"})
    a.ready(); b.ready()
    wait(server, lambda: server.room.phase == "play", clients=(a, b))
    from duel.heroes import HERO_FACTION
    assert HERO_FACTION[server.room.match.blue.hero] != HERO_FACTION[server.room.match.red.hero]


def test_bot_gets_hero_and_plays():
    srv = make_server(bot=True)
    try:
        a = Client(srv)
        a.ready()
        wait(srv, lambda: srv.room.phase in ("countdown", "play"), clients=(a,))
        wait(srv, lambda: srv.room.phase == "play", clients=(a,))
        assert srv.room.match.red.hero and srv.room.match.blue.hero
    finally:
        srv.close()


def test_client_reaches_play_with_bot(game):
    srv = start_in_thread(port=0, bot=True, log=lambda text: None, discovery_port=None)
    try:
        address = f"127.0.0.1:{srv.port}"
        game.enter_net(*connect(address, timeout=3), address)
        press_ready(game)
        frames(game, lambda: not game.net_session.net_waiting, timeout=5)
        assert game.state == "play" and game.net_session.net_phase == "play"
    finally:
        game.leave_net()
        srv.stop()
def test_hero_artifacts_travel_and_draw(server, game):
    """Все артефакты героев на сервере → снимки по сети → экран клиента и звуки."""
    import json
    from duel.config import HERO_ONLY_ITEMS, ITEM_SOUNDS, TOP
    from duel.entities import Mob
    a, b = Client(server), Client(server)
    playing(server, a, b)
    m = server.room.match
    m.blue.hp = m.red.hp = 1000
    m.mobs += [Mob(300, TOP + 200 + i * 40, 6) for i in range(3)]
    for kind in HERO_ONLY_ITEMS:
        if kind != "immune":                     # кора заблокировала бы лассо и круг
            m.apply_item(m.blue, kind)
    m.apply_item(m.red, "immune")
    for _ in range(40):
        a.cmd(move=(1, 0))
        b.cmd()
        server.step()
    states = a.states()
    kinds = {k for s in states for k, v in s["snap"].items() if isinstance(v, list) and v}
    assert {"ice", "obstacles", "rings", "sentries", "clones", "walls", "beams"} <= kinds
    assert any(o["kind"] == "trees" for s in states for o in s["snap"]["obstacles"])
    played = []
    game.app.audio.item = played.append
    for s in states:
        snap = json.loads(json.dumps(s["snap"]))
        game.snap = snap
        game.handle_events([tuple(e) for e in s["events"]])
        game.draw()
    assert {k for k in ITEM_SOUNDS if k in HERO_ONLY_ITEMS} <= set(played)      # общие (веер) — не в этом тесте


# ------------------------------------------------------------------ зрители

def spectator(srv):
    conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
    msgs = []
    wait(srv, lambda: msgs.extend(conn.recv()) or any(m["type"] == "hello" for m in msgs))
    conn.send({"type": "join", "name": "Петя", "role": "spectator"})
    wait(srv, lambda: msgs.extend(conn.recv()) or any(m["type"] in ("watch", "full") for m in msgs))
    return conn, msgs


def test_spectator_watches_without_seat(server):
    a, b = Client(server), Client(server)
    conn, msgs = spectator(server)
    assert any(m["type"] == "watch" for m in msgs) and len(server.room.spectators) == 1
    assert server.room.seats["blue"].conn and server.room.seats["red"].conn       # места не занял
    playing(server, a, b)
    wait(server, lambda: msgs.extend(conn.recv()) or any(m["type"] == "state" and m["phase"] == "play"
                                                         for m in msgs), clients=(a, b))
    state = [m for m in msgs if m["type"] == "state"][-1]
    assert state["spectators"] == 1 and state["snap"]["players"]
    assert a.last()["spectators"] == 1                                   # игроки видят зрителя


def test_spectator_commands_ignored(server):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    conn, _ = spectator(server)
    m = server.room.match
    hp, y = m.blue.hp, m.blue.y
    for _ in range(20):
        conn.send({"type": "cmd", "move": [0, 1], "fire": True})
        conn.send({"type": "ready", "ready": False})
        a.cmd()
        b.cmd()
        server.step()
    assert m.blue.y == y and not any(x.owner is m.blue for x in m.bullets) and m.blue.hp == hp


def test_spectator_leaves_back_to_lobby(server):
    a = Client(server)
    conn, msgs = spectator(server)
    wait(server, lambda: msgs.extend(conn.recv()) or any(m["type"] == "state" for m in msgs), clients=(a,))
    conn.send({"type": "leave"})
    wait(server, lambda: not server.room.spectators and len(server.lobby) == 1, clients=(a,))
    wait(server, lambda: msgs.extend(conn.recv()) or any(m["type"] == "lobby" for m in msgs), clients=(a,))


def test_no_rooms_spectator_gets_full(server):
    _, msgs = spectator(server)
    assert any(m["type"] == "full" for m in msgs)


def test_too_many_spectators(server):
    from duel.room import MAX_SPECTATORS
    conns = [spectator(server)[0] for _ in range(MAX_SPECTATORS)]
    _, msgs = spectator(server)
    assert any(m["type"] == "full" for m in msgs)
    for c in conns:
        c.close()


# ------------------------------------------------------------------ защита сервера

BAD_LINES = [b"hello\n", b"[1,2]\n", b'{"type":"cmd","move":"ab"}\n', b'{"type":"cmd","move":[1,2,3]}\n',
             b'{"type":"cmd","move":["x","y"]}\n', b'{"type":"cmd","move":[1e999,0]}\n',
             b'{"type":"cmd","slot":true,"aim":"x"}\n', b'{"type":"hero","hero":["fire"]}\n',
             b'{"type":"name","name":{"a":1}}\n', b'"text"\n', b'\xff\xfe\n']


@pytest.mark.parametrize("line", BAD_LINES)
def test_bad_line_from_player_does_not_kill_server(server, line):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    a.conn.sock.setblocking(True)
    a.conn.sock.sendall(line)
    a.conn.sock.setblocking(False)
    for _ in range(10):
        b.cmd(move=(0, 1))
        server.step()
    seen = len(b.states())
    wait(server, lambda: len(b.states()) > seen + 2, clients=(b,))   # сервер жив и шлёт снимки
    assert server.room.seats["red"].conn and not server.room.seats["red"].conn.closed
    blue = server.room.seats["blue"]
    # кривое сообщение — как обрыв связи (место держится), неверные значения — просто пропускаются
    assert blue.conn is None and blue.away_until is not None or blue.conn and not blue.conn.closed


def test_bad_values_do_nothing(server):
    a, b = Client(server), Client(server)
    playing(server, a, b)
    blue = server.room.match.blue
    x, y = blue.x, blue.y
    for _ in range(20):
        a.conn.send({"type": "cmd", "move": [1, 2, 3], "slot": True})
        b.cmd()
        server.step()
    assert (blue.x, blue.y) == (x, y)


def test_garbage_before_join_closes_only_it(server):
    a = Client(server)
    s = socket.create_connection(("127.0.0.1", server.port))
    s.sendall(b"GET / HTTP/1.1\r\n\r\n")
    for _ in range(10):
        a.cmd()
        server.step()
        time.sleep(0.002)
    assert not server.newcomers and server.room.seats["blue"].conn
    s.close()


def test_endless_line_is_cut():
    from duel.net import MAX_LINE
    a_sock, b_sock = socket.socketpair()
    conn = Conn(b_sock)
    a_sock.setblocking(False)
    sent = 0
    try:
        while sent < MAX_LINE * 3:
            sent += a_sock.send(b"x" * 8192)
            conn.recv()
    except OSError:                      # приёмник закрылся — так и надо
        pass
    conn.recv()
    assert conn.closed and conn.violation and len(conn.inbuf) == 0
    a_sock.close()


def test_good_messages_before_bad_still_delivered():
    a_sock, b_sock = socket.socketpair()
    conn = Conn(b_sock)
    a_sock.sendall(b'{"type":"a"}\n{"type":"b"}\nnot json\n{"type":"c"}\n')
    time.sleep(0.01)
    msgs = conn.recv()
    assert [m["type"] for m in msgs] == ["a", "b"] and conn.closed
    a_sock.close()


def test_connection_flood_is_limited(server):
    from duel.server import MAX_PENDING
    a = Client(server)
    socks = [socket.create_connection(("127.0.0.1", server.port)) for _ in range(40)]
    for _ in range(20):
        a.cmd()
        server.step()
        time.sleep(0.002)
    assert len(server.newcomers) <= MAX_PENDING and server.room.seats["blue"].conn
    b = None
    for s in socks:
        s.close()
    for _ in range(10):
        server.step()
    b = Client(server)                         # после наплыва нормальный игрок входит
    assert b.you == "red"


def test_reconnect_sends_net_report_and_server_logs_reason(game):
    """Обрыв: сервер пишет причину, клиент возвращается (по шагу за кадр) и шлёт журнал связи —
    он ложится в logs/net-reports/."""
    import json
    from duel import logs
    lines = []
    srv = start_in_thread(port=0, log=lines.append, discovery_port=None)
    try:
        address = f"127.0.0.1:{srv.port}"
        game.enter_net(*connect(address, timeout=3), address)
        other = connect(address, timeout=3)[0]
        for room in srv.rooms.values():                  # куда класть отчёты (у сервера в игре — logs/)
            room.replays = logs.log_dir()
        press_ready(game)
        other.send({"type": "ready", "ready": True})
        wait(srv, lambda: srv.room.phase in ("countdown", "play"))
        frames(game, lambda: (other.send({"type": "cmd", "move": [0, 0]}) or True) and not game.net_session.net_waiting)
        game.net.sock.close()
        frames(game, lambda: (other.send({"type": "cmd", "move": [0, 0]}) or True)
               and game.net_session.reconnect_until is None and game.net_session.net_seats.get("blue", {}).get("who") == "human",
               timeout=10)
        frames(game, lambda: (other.send({"type": "cmd", "move": [0, 0]}) or True)
               and any("отчёт о разрыве" in x for x in lines), timeout=8)
        assert any("обрыв — " in x for x in lines)                         # сервер: причина и связь
        folder = logs.log_dir() / "net-reports"                           # файл пишется сразу после строки лога
        frames(game, lambda: (other.send({"type": "cmd", "move": [0, 0]}) or True) and any(folder.glob("*.json")),
               timeout=5)
        reports = sorted(folder.glob("*.json"))
        assert reports
        rep = json.loads(reports[-1].read_text(encoding="utf-8"))
        events = [row[1] for row in rep["journal"]]
        assert "связь потеряна" in events and "вернулся" in events and rep["client"] == "desktop"
        other.close()
    finally:
        game.leave_net()
        srv.stop()


pytestmark = pytest.mark.slow
