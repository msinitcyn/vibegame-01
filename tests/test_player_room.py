"""Своя комната игрока (openspec one-room-per-player): режим и места — настройки одной комнаты, выбор героев
при смене бота/человека/режима не сбрасывается."""
import pytest

from duel.server.room import Room
from tests.test_lobby_server import Member
from tests.test_network import make_server, wait


def room_1v1():
    """Комната 1×1: человек на синем (соединение-заглушка), красное свободно."""
    room = Room(1, clock=lambda: 0.0, log=lambda t: None)
    room.seats["blue"].conn = object()
    room.sync_pick()
    return room


def lock(room, pid, side, hero):
    room.pick_action(pid, {"side": side, "action": "advance", "hero": hero})


def test_bot_on_red_keeps_blue_hero_locked():
    room = room_1v1()
    lock(room, "blue", "blue", "frost")
    assert room.pick.held("blue") == "frost"
    room.set_seat_bot("red", True)
    assert room.bot_seats() == ["red"]
    assert room.pick.held("blue") == "frost"                 # свой герой остался закреплённым
    room.set_seat_bot("red", False)
    assert room.bot_seats() == [] and room.pick.held("blue") == "frost"


def test_bot_level_change_keeps_human_hero():
    room = room_1v1()
    room.set_seat_bot("red", True)
    lock(room, "blue", "blue", "frost")
    lock(room, "blue", "red", "wind")                        # за бота выбирает человек
    assert room.pick.held("red") == "wind"
    level = next(lv for lv in room.bot_levels() if lv != room.bot_level)
    room.set_bot_level(level)
    assert room.pick.held("blue") == "frost"                 # человек — как был
    assert room.pick.held("red") is None                     # другой бот выбирает заново


# --- своя комната по сети: play, room_setup


@pytest.fixture
def server():
    srv = make_server()
    yield srv
    srv.close()


def setup(m, **kw):
    m.send(dict({"type": "room_setup"}, **kw))


def test_play_twice_is_one_room(server):
    papa = Member(server, "Папа")
    papa.send({"type": "play"})
    assert papa.got("seats")["you"] == ["blue"]
    rid = papa.last("seats")["room"]
    papa.msgs.clear()
    papa.send({"type": "play"})
    assert papa.got("seats")["room"] == rid and len(server.rooms) == 1


def test_bot_then_local_player_on_red_plays_without_bot(server):
    papa = Member(server, "Папа")
    papa.send({"type": "play"})
    papa.got("seats")
    room = server.room
    setup(papa, seat="red", who="bot")
    wait(server, lambda: room.bot_seats() == ["red"], clients=())
    papa.msgs.clear()
    setup(papa, seat="red", who="local")
    assert sorted(papa.got("seats")["you"]) == ["blue", "red"]
    assert room.bot_seats() == [] and room.seats["red"].conn is room.seats["blue"].conn
    assert len(server.rooms) == 1 and server.room is room


def test_free_on_last_own_seat_does_nothing(server):
    papa = Member(server, "Папа")
    papa.send({"type": "play"})
    papa.got("seats")
    room = server.room
    setup(papa, seat="blue", who="free")
    setup(papa, seat="red", who="bot")
    wait(server, lambda: room.bot_seats() == ["red"], clients=())
    assert room.seats["blue"].conn is not None


def test_mode_switch_keeps_room_bot_and_hero(server):
    papa = Member(server, "Папа")
    papa.send({"type": "play"})
    papa.got("seats")
    room = server.room
    setup(papa, seat="red", who="bot")
    papa.send({"type": "draft", "side": "blue", "action": "advance", "hero": "frost"})
    wait(server, lambda: room.pick.held("blue") == "frost", clients=())
    setup(papa, mode="2v2")
    wait(server, lambda: room.mode == "2v2", clients=())
    assert set(room.seats) == {"blue", "blue2", "red", "red2"} and room.seats["red"].bot
    assert room.pick.held("blue") == "frost"
    setup(papa, seat="blue2", who="local")
    wait(server, lambda: room.seats["blue2"].conn is not None, clients=())
    setup(papa, mode="1v1")
    wait(server, lambda: room.mode == "1v1", clients=())
    assert set(room.seats) == {"blue", "red"} and room.seats["red"].bot
    assert server.room is room and room.pick.held("blue") == "frost"


def test_teammate_moves_to_main_seat_and_reconnects_by_token(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "play"})
    papa.got("seats")
    room = server.room
    setup(papa, mode="2v2", open=True)
    wait(server, lambda: room.mode == "2v2" and room.open, clients=())
    masha.send({"type": "join", "room": room.id, "seat": "red2"})
    token = masha.got("seat")["token"]
    assert room.seats["red2"].conn is not None
    masha.msgs.clear()
    setup(papa, mode="1v1")
    assert masha.got("seats")["you"] == ["red"]                  # красное было свободно — пересела туда
    assert room.seats["red"].token == token


def test_room_disappears_when_its_human_leaves(server):
    papa = Member(server, "Папа")
    papa.send({"type": "play"})
    papa.got("seats")
    setup(papa, seat="red", who="bot")
    wait(server, lambda: server.room.bot_seats() == ["red"], clients=())
    papa.send({"type": "leave"})
    wait(server, lambda: not server.rooms, clients=())


def games_become(srv, m, rooms):
    """Ждать, пока в списке партий лобби у m окажутся ровно комнаты rooms."""
    def ok():
        m.poll()
        last = m.last("lobby")
        return last is not None and [g["room"] for g in last["games"]] == rooms
    wait(srv, ok, clients=())
    return True


def test_challenge_puts_both_into_callers_room(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "challenge", "to": masha.id})
    masha.got("challenged")
    masha.send({"type": "answer", "from": papa.id, "accept": True})
    seat_a, seat_b = papa.got("seat"), masha.got("seat")
    assert seat_a["room"] == seat_b["room"] and len(server.rooms) == 1
    assert (seat_a["you"], seat_b["you"]) == ("blue", "red")


def test_seek_pairs_in_room_of_earlier_seeker(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "seek"})
    wait(server, lambda: len(server.seeking) == 1, clients=())
    masha.send({"type": "seek"})
    assert papa.got("seat")["you"] == "blue" and masha.got("seat")["room"] == papa.last("seat")["room"]


def test_own_bot_game_hidden_while_picking_shown_while_playing(server):
    papa, petya = Member(server, "Папа"), Member(server, "Петя")
    papa.send({"type": "play"})
    papa.got("seats")
    room = server.room
    setup(papa, seat="red", who="bot")
    wait(server, lambda: room.bot_seats() == ["red"], clients=())
    for _ in range(100):
        server.step()
    assert games_become(server, petya, [])
    papa.send({"type": "ready", "ready": True})
    wait(server, lambda: room.phase in ("countdown", "play"), clients=())    # партия — видна, чтобы смотреть
    assert games_become(server, petya, [room.id])
    petya.send({"type": "join", "room": room.id})            # игроком в чужую свою комнату — нельзя
    assert petya.got("full")


def test_open_room_is_listed_and_joinable(server):
    papa, petya = Member(server, "Папа"), Member(server, "Петя")
    papa.send({"type": "play"})
    papa.got("seats")
    room = server.room
    setup(papa, open=True)
    wait(server, lambda: room.open, clients=())
    assert games_become(server, petya, [room.id])
    petya.send({"type": "join", "room": room.id})
    assert petya.got("seat")["you"] == "red"


def test_setup_in_same_batch_as_play_is_not_lost(server):
    papa = Member(server, "Папа")
    papa.send({"type": "play"})                          # одной пачкой: play и настройка комнаты
    papa.send({"type": "room_setup", "seat": "red", "who": "local"})
    wait(server, lambda: server.room is not None and server.room.seats["red"].conn is not None, clients=())
