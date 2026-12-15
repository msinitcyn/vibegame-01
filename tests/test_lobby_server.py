"""Лобби сервера: игроки и партии, вызов на поединок, поиск соперника, бот, уход из партии."""
import socket

import pytest

from duel.net import Conn
from duel.server import CHALLENGE_TIME
from tests.test_network import Clock, make_server, wait


class Member:
    """Игрок в лобби: рукопожатие, «lobby» с именем, копит сообщения."""

    def __init__(self, srv, name):
        self.srv = srv
        self.conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        self.msgs = []
        wait(srv, lambda: self.poll() and self.first("hello"))
        self.send({"type": "lobby", "name": name})
        wait(srv, lambda: self.poll() and self.first("lobby"))
        self.id = self.first("lobby")["you"]

    def poll(self):
        self.msgs += self.conn.recv()
        return True

    def send(self, msg):
        self.conn.send(msg)

    def first(self, kind):
        return next((m for m in self.msgs if m["type"] == kind), None)

    def last(self, kind):
        self.poll()
        return next((m for m in reversed(self.msgs) if m["type"] == kind), None)

    def got(self, kind, others=()):
        wait(self.srv, lambda: self.poll() and self.last(kind), clients=())
        return self.last(kind)

    def players(self):
        return {p["name"]: p["status"] for p in self.last("lobby")["players"]}


@pytest.fixture
def server():
    srv = make_server()
    yield srv
    srv.close()


def fresh_list(srv, m):
    n = len([x for x in m.msgs if x["type"] == "lobby"])
    wait(srv, lambda: m.poll() and len([x for x in m.msgs if x["type"] == "lobby"]) > n)
    return m.players()


def test_lobby_lists_players(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    assert papa.id != masha.id
    assert fresh_list(server, papa) == {"Папа": "lobby", "Маша": "lobby"}


def test_challenge_accept_starts_pick(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "challenge", "to": masha.id})
    ch = masha.got("challenged")
    assert ch["name"] == "Папа" and ch["from"] == papa.id and ch["left"] == CHALLENGE_TIME
    masha.send({"type": "answer", "from": papa.id, "accept": True})
    assert papa.got("seat")["you"] == "blue" and masha.got("seat")["you"] == "red"
    room = server.room
    assert room.phase == "lobby" and room.duel and room.seats["blue"].name == "Папа"
    petya = Member(server, "Петя")
    players = fresh_list(server, petya)
    assert players == {"Папа": "picking", "Маша": "picking", "Петя": "lobby"}
    game = petya.last("lobby")["games"][0]
    assert game["blue"]["name"] == "Папа" and game["red"]["name"] == "Маша" and game["phase"] == "lobby"


def test_numbers_from_godot_come_as_floats(server):
    """Клиент Godot присылает номера дробными (3.0): вызов, ответ и вход в комнату должны работать."""
    papa, masha, petya = Member(server, "Папа"), Member(server, "Маша"), Member(server, "Петя")
    papa.send({"type": "challenge", "to": float(masha.id)})
    assert masha.got("challenged")["from"] == papa.id
    masha.send({"type": "answer", "from": float(papa.id), "accept": True})
    assert papa.got("seat")["you"] == "blue" and masha.got("seat")["you"] == "red"
    petya.send({"type": "join", "room": float(server.room.id), "role": "spectator", "name": "Петя"})
    assert petya.got("watch")["room"] == server.room.id


def test_player_in_tutorial_is_not_shown_as_free(server):
    """В обучении и повторе игрок вне лобби — вызвать его нельзя, и в списке он не «в лобби»."""
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "scenario_open", "name": "shooting"})
    wait(server, lambda: papa.poll() and server.solo_rooms)
    assert fresh_list(server, masha) == {"Папа": "watching", "Маша": "lobby"}


def test_challenge_declined_busy_cancel(server):
    papa, masha, petya = Member(server, "Папа"), Member(server, "Маша"), Member(server, "Петя")
    papa.send({"type": "challenge", "to": masha.id})
    masha.got("challenged")
    petya.send({"type": "challenge", "to": masha.id})       # Машу уже вызвали — занята
    assert petya.got("declined")["why"] == "busy"
    masha.send({"type": "answer", "from": papa.id, "accept": False})
    d = papa.got("declined")
    assert d["why"] == "no" and d["name"] == "Маша"
    papa.send({"type": "challenge", "to": petya.id})
    petya.got("challenged")
    papa.send({"type": "cancel"})
    assert petya.got("challenge_over")["from"] == papa.id
    papa.send({"type": "challenge", "to": papa.id})          # себя — нельзя
    assert len([m for m in papa.msgs if m["type"] == "declined"]) >= 1


def test_challenge_timeout():
    clock = Clock()
    srv = make_server(clock=clock)
    try:
        papa, masha = Member(srv, "Папа"), Member(srv, "Маша")
        papa.send({"type": "challenge", "to": masha.id})
        masha.got("challenged")
        clock.now += CHALLENGE_TIME + 1
        assert papa.got("declined")["why"] == "timeout"
        assert masha.got("challenge_over")
        assert not srv.challenges
    finally:
        srv.close()


def test_seek_pairs_two(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "seek"})
    wait(server, lambda: server.seeking)
    assert fresh_list(server, masha)["Папа"] == "seeking"
    masha.send({"type": "seek"})
    assert papa.got("seat")["you"] == "blue" and masha.got("seat")["you"] == "red"   # раньше начал — синий
    assert not server.seeking


def test_unseek(server):
    papa = Member(server, "Папа")
    papa.send({"type": "seek"})
    wait(server, lambda: server.seeking)
    papa.send({"type": "unseek"})
    wait(server, lambda: not server.seeking)


def test_bot_game(server):
    papa = Member(server, "Папа")
    papa.send({"type": "bot_game"})
    assert papa.got("seat")["you"] == "blue"
    room = server.room
    assert room.bot_seats() == ["red"] and room.phase == "lobby"
    papa.send({"type": "ready", "ready": True})
    wait(server, lambda: room.phase in ("countdown", "play"), clients=())
    wait(server, lambda: room.phase == "play", clients=())
    assert room.seat_heroes()["red"]                         # бот с героем


def duel(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "challenge", "to": masha.id})
    masha.got("challenged")
    masha.send({"type": "answer", "from": papa.id, "accept": True})
    papa.got("seat")
    masha.got("seat")
    return papa, masha


def test_leaving_closes_game_for_both(server):
    papa, masha = duel(server)
    for m in (papa, masha):
        m.send({"type": "ready", "ready": True})
    wait(server, lambda: server.room and server.room.phase in ("countdown", "play"))
    wait(server, lambda: server.room and server.room.phase == "play")
    masha.send({"type": "leave"})
    assert papa.got("room_closed")["why"] == "left"
    wait(server, lambda: not server.rooms)
    players = fresh_list(server, papa)
    assert players == {"Папа": "lobby", "Маша": "lobby"}


def test_spectator_of_duel_returns_to_lobby(server):
    papa, masha = duel(server)
    petya = Member(server, "Петя")
    petya.send({"type": "join", "room": server.room.id, "role": "spectator"})
    petya.got("watch")
    vanya = Member(server, "Ваня")                           # список видят те, кто в лобби
    assert fresh_list(server, vanya)["Петя"] == "watching"
    assert vanya.last("lobby")["games"][0]["spectators"] == 1
    papa.send({"type": "leave"})
    assert petya.got("room_closed") and masha.got("room_closed")


def test_lobby_chat_to_everyone_and_history_for_newcomer(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "lobby_chat", "text": "кто играет?\x07"})
    got = masha.got("lobby_chat")
    assert got["name"] == "Папа" and got["text"] == "кто играет?" and got["from"] == papa.id
    assert papa.got("lobby_chat")["text"] == "кто играет?"        # и себе — видно, что ушло
    papa.send({"type": "lobby_chat", "text": "слишком быстро"})      # чаще CHAT_GAP — не уходит
    for _ in range(20):
        server.step()
    assert [m["text"] for m in masha.msgs if m["type"] == "lobby_chat"] == ["кто играет?"]
    vova = Member(server, "Вова")                                   # пришёл позже — видит историю
    log = vova.got("lobby_chat_log")
    assert [x["text"] for x in log["lines"]] == ["кто играет?"]


def test_bot_hero_is_random_not_always_fire():
    """Бот без выбора берёт героя при старте: случайного из незаблокированных (не фракцию человека)."""
    from duel.pick import ADVANCE, PREVIEW
    from duel.server.room import Room
    seen = set()
    for _ in range(30):
        room = Room(1, bot=True, clock=lambda: 0.0, log=lambda t: None)
        room.seats["blue"].conn = object()                    # человек есть — бот на свободном
        room.sync_pick()
        room.pick.act("blue", "blue", PREVIEW, "frost")
        room.pick.act("blue", "blue", ADVANCE)
        seen.add(room.pick.finish(choose=room.rng.choice)["red"])
    assert len(seen) >= 3 and "frost" not in seen


def test_human_picks_hero_for_bot_and_can_unlock():
    """По сети с ботом: за бота выбирает соперник-человек; «Забил» снимается — герой снова свободен."""
    from duel.server.room import Room
    room = Room(1, bot=True, clock=lambda: 0.0, log=lambda t: None)
    room.seats["blue"].conn = object()
    room.pick_action("blue", {"side": "red", "action": "advance", "hero": "wind"})
    assert room.pick.held("red") == "wind" and "wind" in room.pick.blocked("blue")
    room.pick_action("blue", {"side": "blue", "action": "advance", "hero": "dark"})      # забил
    assert room.pick.held("blue") == "dark" and not room.pick.done()
    room.pick_action("blue", {"side": "blue", "action": "back"})                         # снял
    assert room.pick.held("blue") is None
    room.pick_action("blue", {"side": "blue", "action": "advance", "hero": "fire"})
    room.pick_action("blue", {"side": "blue", "action": "advance"})                      # готов
    assert room.pick.done() and room.pick.finish() == {"blue": "fire", "red": "wind"}


def test_room_pool_all_heroes():
    from duel.config import HEROES
    from duel.server.room import Room
    room = Room(1, bot=True, clock=lambda: 0.0, log=lambda t: None)
    room.seats["blue"].conn = object()
    room.pick_action("blue", {"action": "pool", "pool": "all"})
    assert len(room.pick.pool) == len(HEROES)
    room.pick_action("blue", {"side": "blue", "action": "advance", "hero": HEROES[-1]})
    assert room.pick.held("blue") == HEROES[-1]


def test_aborted_match_saved_as_replay(tmp_path):
    """Игрок не вернулся — оборванная партия всё равно сохраняется повтором (разбирать разрывы)."""
    from duel.room import Room
    room = Room(1, clock=lambda: 0.0, log=lambda t: None, replays=tmp_path)
    room.phase = "play"
    room.rec()                                               # запись партии началась
    room.free_seat("blue", "не вернулся")
    import threading
    import time
    end = time.monotonic() + 5                               # пишется в фоновом потоке — не задерживая такт
    while any(t.name.startswith("replay-room") for t in threading.enumerate()) and time.monotonic() < end:
        time.sleep(0.01)
    assert list((tmp_path / "replays").glob("*.json.gz"))


pytestmark = pytest.mark.slow


def test_messages_after_leave_reach_the_lobby(server):
    """Из комнаты за одним компьютером — сразу в игру с ботом: «leave», «lobby», «bot_game» подряд, одной пачкой.
    Комната берёт только «leave»; пришедшее следом читает лобби (раньше терялось — клиент ждал по таймеру)."""
    papa = Member(server, "Папа")
    papa.send({"type": "create", "name": "Папа", "seats": ["blue", "red"]})
    assert papa.got("seat")["you"] in ("blue", "red")
    first = server.room
    papa.msgs.clear()
    for msg in ({"type": "leave"}, {"type": "lobby", "name": "Папа"}, {"type": "bot_game"}):
        papa.send(msg)
    assert papa.got("seat")["you"] == "blue"
    wait(server, lambda: server.room is not first and server.room is not None and server.room.bot_seats() == ["red"], clients=())


def test_private_server_quits_when_last_client_leaves(server):
    """--private: сервер одной партии — ушёл последний клиент, через PRIVATE_GRACE сервер выходит; пока клиент есть — нет."""
    import time
    import duel.server as srv_mod
    server.private_idle = time.monotonic()
    papa = Member(server, "Папа")
    server.check_private()
    assert server.running and server.private_seen
    papa.conn.close()
    wait(server, lambda: not any(not c.closed for c in server.all_conns()), clients=())
    server.private_idle = time.monotonic() - srv_mod.PRIVATE_GRACE - 1
    server.check_private()
    assert not server.running
