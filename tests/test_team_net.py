"""2×2 по сети: партия из лобби, вход в неё из списка, боты на свободные места, капитан выбирает героя."""
import pytest

from tests.test_lobby_server import Member
from tests.test_network import make_server, wait


@pytest.fixture
def server():
    srv = make_server()
    yield srv
    srv.close()


def test_team_game_from_lobby_join_bots_captain_and_play(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "team_game"})
    assert papa.got("seat")["you"] == "blue"
    room = server.room
    assert room.mode == "2v2" and set(room.seats) == {"blue", "blue2", "red", "red2"}
    wait(server, lambda: masha.poll() and any(g.get("mode") == "2v2" and g.get("open") == 3
                                               for g in (masha.last("lobby") or {}).get("games", [])))
    masha.send({"type": "join", "room": room.id, "role": "player", "name": "Маша"})
    assert masha.got("seat")["you"] == "blue2"                 # первое свободное
    masha.send({"type": "switch", "seat": "red"})              # пересела к красным
    wait(server, lambda: room.seats["red"].conn is not None)
    assert masha.last("seat")["you"] == "red" and room.captain == {"blue": "blue", "red": "red"}
    for pid in ("blue2", "red2"):
        papa.send({"type": "seat_bot", "seat": pid, "on": True})
    wait(server, lambda: set(room.bot_seats()) == {"blue2", "red2"})
    papa.send({"type": "draft", "side": "blue", "action": "advance", "hero": "dark"})   # капитан синих забил
    wait(server, lambda: room.pick.held("blue") == "dark")
    masha.send({"type": "draft", "side": "red", "action": "advance", "hero": "dark"})   # фракция занята — нельзя
    masha.send({"type": "draft", "side": "blue", "action": "back"})                      # чужая сторона — нельзя
    masha.send({"type": "hero", "hero": "light"})
    wait(server, lambda: room.pick.current("red") == "light")
    assert room.pick.held("blue") == "dark" and room.pick.held("red") is None
    for m in (papa, masha):
        m.send({"type": "ready", "ready": True})
    wait(server, lambda: room.phase == "play" and room.match.match_time > 0.5,
         clients=())
    heroes = {p.id: p.hero for p in room.match.players}
    assert heroes == {"blue": "dark", "blue2": "dark", "red": "light", "red2": "light"}
    st = papa.last("state")
    assert st["mode"] == "2v2" and len(st["snap"]["players"]) == 4 and st["snap"]["field"] == [1500, 960]


def test_non_captain_cannot_pick_and_open_seat_blocks_start(server):
    papa, masha = Member(server, "Папа"), Member(server, "Маша")
    papa.send({"type": "team_game"})
    papa.got("seat")
    room = server.room
    masha.send({"type": "join", "room": room.id, "role": "player", "name": "Маша"})
    masha.got("seat")                                          # blue2 — напарник, не капитан
    masha.send({"type": "hero", "hero": "earth"})
    for m in (papa, masha):
        m.send({"type": "ready", "ready": True})
    wait(server, lambda: all(room.seats[p].ready for p in ("blue", "blue2")))
    assert room.pick.current("blue") != "earth" and room.phase == "lobby"   # места красных открыты — ждём
    papa.send({"type": "seat_bot", "seat": "red", "on": True})
    papa.send({"type": "seat_bot", "seat": "red2", "on": True})
    for m in (papa, masha):
        m.send({"type": "ready", "ready": True})
    wait(server, lambda: room.phase in ("countdown", "play"))


def test_client_team_pick_screen_draws_and_only_captain_picks(game, tmp_path):
    import pygame

    sent = []

    class Fake:
        def send(self, msg):
            sent.append(msg)

    from duel.pick import make_session
    from duel.screen_pick import move, press

    def pick_state(captain):
        ses = make_session("net", preview={"blue": "fire", "red": "frost"})
        ses.set_roles({"blue": {captain}, "red": {captain}}, bots=("red",))
        ses.act(captain, "red", "advance")                    # за ботов уже выбрали Лёд
        return ses.to_dict()

    game.net, game.net_session.me, game.net_session.net_waiting, game.net_session.reconnect_until = Fake(), "blue2", True, None
    game.net_mode, game.net_captains = "2v2", {"blue": "blue", "red": None}
    game.net_session.net_seats = {"blue": {"who": "human", "name": "Папа"}, "blue2": {"who": "human", "name": "Маша"},
                                  "red": {"who": "bot"}, "red2": {"who": "bot"}}
    game.net_session.net_pick = pick_state("blue")
    try:
        game.hits = []
        game.draw_lobby()
        pygame.image.save(game.app.screen, str(tmp_path / "team.png"))
        ctl = game.net_pick_control()
        assert not ctl.act("blue", "preview", "dark")          # не капитан — героя не выбирает
        move(ctl, "blue", 1)
        press(ctl, "blue")
        assert not sent
        assert game.hits                                       # кнопки «+ бот», «пересесть» нажимаются
        game.net_captains = {"blue": "blue2", "red": None}
        game.net_session.net_pick = pick_state("blue2")
        assert ctl.act("blue", "preview", "frost")             # смотреть можно и занятого…
        assert not ctl.act("blue", "advance")                  # …но забить — нет: фракция у красных
        assert ctl.act("blue", "preview", "dark") and ctl.act("blue", "advance")
        assert sent[-1] == {"type": "draft", "side": "blue", "action": "advance", "hero": "dark"}
    finally:
        game.net, game.net_session.me, game.net_session.net_waiting, game.net_mode = None, None, False, "1v1"


def test_server_loop_skips_closed_sockets():
    """Закрытый сокет в списке select (fileno -1) ронял поток своего сервера: ValueError."""
    import socket

    from duel.server import open_fd
    a, b = socket.socketpair()
    a.close()
    assert not open_fd(a) and open_fd(b)
    b.close()


def test_net_2v2_all_items_on_panel_own_keys(game, monkeypatch):
    """2×2: на панели артефакты всех четверых (ведущий сверху, со ★), под магами — ничего; по сети напарник
    (blue2) выбирает свои ячейки своими клавишами."""
    from duel.match import Match
    from duel.snapshot import snapshot

    class Fake:
        def send(self, msg):
            pass

    m = Match(seed=1, mode="2v2")
    m.player("blue2").items[0] = "shield"
    m.player("blue").items[1] = "heal"
    m.player("red2").items[2] = "beam"
    game.net, game.net_session.me, game.net_session.net_waiting, game.net_session.reconnect_until = Fake(), "blue2", False, None
    game.net_mode, game.net_session.net_seats = "2v2", {}
    game.snap = snapshot(m)
    drawn = []
    monkeypatch.setattr("duel.ui.play.draw_icon", lambda s, kind, c, r, **kw: drawn.append(kind))
    try:
        assert game.own_pid() == "blue2"
        game.settings["quick_items"] = False
        game.armed = {}
        game.on_key(game.controls["blue"].items[0][0])       # своя первая ячейка — щит напарника, не ведущего
        assert game.armed.get("blue2") == (0, "shield") and "blue" not in game.armed
        game.draw_hud()
        assert {"shield", "heal", "beam"} <= set(drawn)
        drawn.clear()
        game.draw_play_field()                               # на поле значков артефактов под магами нет
        assert not {"shield", "heal", "beam"} & set(drawn)
    finally:
        game.net, game.net_session.me, game.net_mode = None, None, "1v1"
        game.settings["quick_items"] = True
        game.armed = {}


def test_sit_on_own_team_free_seat_and_on_bot_seat(server):
    papa = Member(server, "Папа")
    papa.send({"type": "team_game"})
    papa.got("seat")
    room = server.room
    papa.send({"type": "switch", "seat": "blue2"})            # второе место своей команды
    wait(server, lambda: room.seats["blue2"].conn is not None)
    assert papa.last("seat")["you"] == "blue2"
    papa.send({"type": "seat_bot", "seat": "red", "on": True})
    wait(server, lambda: room.seats["red"].bot)
    papa.send({"type": "switch", "seat": "red"})              # на место бота — бот садится на прежнее
    wait(server, lambda: room.seats["red"].conn is not None)
    assert room.seats["blue2"].bot and room.seats["blue2"].free and papa.last("seat")["you"] == "red"
