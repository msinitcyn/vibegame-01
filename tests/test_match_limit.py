"""Предел партий разом и выключенный чат лобби. Предел (--max-matches): лишние комнаты ждут в очереди по порядку и начинают сами, когда место
освободилось; клиенту — room_state.queue (место в очереди и предел)."""
from tests.test_lobby_server import Member
from tests.test_network import make_server, wait


def test_second_game_waits_for_a_slot():
    srv = make_server()
    try:
        srv.max_matches = 1
        papa, masha = Member(srv, "Папа"), Member(srv, "Маша")
        papa.send({"type": "bot_game"})
        papa.got("seat")
        first = srv.room
        papa.send({"type": "ready", "ready": True})
        wait(srv, lambda: first.phase in ("countdown", "play"), clients=())
        masha.send({"type": "bot_game"})
        masha.got("seat")
        second = next(r for r in srv.rooms.values() if r is not first)
        masha.send({"type": "ready", "ready": True})
        wait(srv, lambda: second.queue is not None, clients=())
        assert second.phase == "lobby" and second.queue == {"pos": 1, "limit": 1}
        for _ in range(30):                           # ждёт, пока первая идёт
            srv.tick()
        assert second.phase == "lobby"
        first.phase = "over"                          # первая кончилась — вторая начинает сама
        wait(srv, lambda: second.phase in ("countdown", "play"), clients=())
        assert second.queue is None
    finally:
        srv.close()


def test_no_limit_by_default():
    srv = make_server()
    try:
        assert srv.match_slot(object()) == (True, 0, 0)
    finally:
        srv.close()


def test_lobby_chat_off():
    """Чат лобби выключен (так по умолчанию из командной строки): нет в features, строки не принимаются."""
    from tests.test_lobby_server import Member
    srv = make_server()
    try:
        srv.lobby_chat_on = False
        assert "lobby_chat" not in srv.features()
        papa = Member(srv, "Папа")
        papa.send({"type": "lobby_chat", "text": "привет"})
        for _ in range(10):
            srv.tick()
        assert srv.lobby_chat_log == []
    finally:
        srv.close()


def test_public_server_without_dev_tools():
    """Сервер в интернете (без --dev-tools): только 1×1, в консоли — /help и /items, в features нет «team»."""
    from duel.server import console
    srv = make_server()
    try:
        srv.dev_tools = False
        assert "team" not in srv.features()
        room = srv.create_room("x")
        assert room.dev_tools is False
        room.set_mode("2v2")
        assert room.mode == "1v1"
        assert "isn't available" in console.run(room, "blue", "/give lasso")[0]
        assert console.run(room, "blue", "/items")
    finally:
        srv.close()
