"""Сетевая игра из меню: «Играть по сети» → серверы → лобби сервера (игроки, партии) → вызов,
поиск соперника или бот → выбор героя → партия; смотреть; разминка; после партии — реванш или в лобби."""
import socket
import time
import pytest

import pygame

from duel import i18n, settings
from duel.net import Conn
from duel.server import start_in_thread


def frames(game, until, timeout=3.0, keep=()):
    """Кадры клиента (как в run), пока until() не станет истинным.
    keep — соединения игроков-заглушек: шлют команды, чтобы сервер не счёл их пропавшими."""
    deadline = time.monotonic() + timeout
    while not until():
        assert time.monotonic() < deadline, "не дождались"
        for c in keep:
            c.tick()
        if game.net_session.warmup and game.net_session.lobby_conn:
            game.lobby_frame()
            if game.net_session.warmup:
                game.warm_frame(1 / 60)
        elif game.state in ("lobby", "account", "entry", "entering") and game.net_session.lobby_conn:
            game.lobby_frame()
        elif game.net and not game.net_frame(1 / 60):
            game.leave_net(i18n.t(game.net_session.net_end), voluntary=False)
        time.sleep(1 / 240)


def press_ready(game, keep=(), timeout=5.0):
    """Enter на сетевом выборе героев: «Lock in», дождаться сервера, ещё Enter — «Ready». Не капитан 2×2 — ничего."""
    def side():
        me = game.net_session.me or ""
        return ((game.net_session.net_pick or {}).get("sides") or {}).get("blue" if me.startswith("blue") else "red")

    frames(game, lambda: side() is not None, keep=keep, timeout=timeout)
    if game.net_session.me not in side().get("owners", ()):
        return
    for want in (1, 2):
        game.on_key(pygame.KSCAN_RETURN)
        frames(game, lambda: not game.net_session.net_waiting or (side() or {}).get("stage") == want,
               keep=keep, timeout=timeout)


class Bob:
    """Игрок-заглушка в лобби сервера: имя, принимает вызовы (если accept), на выборе героя «готов»."""

    def __init__(self, port, name="Маша", accept=True, ready=True):
        self.conn = Conn(socket.create_connection(("127.0.0.1", port)))
        self.name, self.accept, self.auto_ready = name, accept, ready
        self.msgs = []
        self.conn.send({"type": "lobby", "name": name})
        self.closed = False

    def tick(self):
        if self.conn.closed:
            return
        for m in self.conn.recv():
            self.msgs.append(m)
            if m["type"] == "challenged":
                self.conn.send({"type": "answer", "from": m["from"], "accept": self.accept})
            elif m["type"] == "seat":
                self.you = m.get("you")
                if self.auto_ready:
                    self.conn.send({"type": "ready", "ready": True})
        self.conn.send({"type": "cmd", "move": [0, 0]})

    def got(self, kind):
        return next((m for m in self.msgs if m["type"] == kind), None)

    def close(self):
        self.conn.close()


def open_net(game):
    game.state = "menu"
    game.on_key(getattr(pygame, f"KSCAN_{game.menu.index('net') + 1}"))
    assert game.state == "join"


def enter_guest(game, name="Тест"):
    """«Как войти?» → имя → «Играть как гость» (клавишами) → лобби."""
    assert game.state == "entry", game.state
    game.entry_name, game.entry_row = "", 0
    game.on_text(name)
    game.on_key(pygame.KSCAN_RETURN)              # имя — дальше «Играть как гость»
    game.on_key(pygame.KSCAN_RETURN)
    assert game.state == "lobby"
    frames(game, lambda: game.net_session.lobby_you)


def own_server_lobby(game):
    """«Играть по сети» → «Создать свой сервер» → «Как войти?» → гостем → лобби своего сервера."""
    open_net(game)
    game.net_session.join_touched = True
    game.net_session.join_pick = "create"
    game.on_key(pygame.KSCAN_RETURN)
    assert game.net_session.host_server and game.state == "entry", game.net_session.join_error
    game.draw_entry()
    enter_guest(game)
    return game.net_session.host_server


own_server_rooms = own_server_lobby                 # старое имя (тесты аккаунтов)


def row_of(game, kind, pred=lambda d: True):
    return next(i for i, (k, d) in enumerate(game.lobby_rows()) if k == kind and pred(d))


# ------------------------------------------------------------------ лобби, вызов, выбор героя

def test_lobby_lists_and_challenge_accepted(game):
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: any(p["name"] == "Маша" for p in game.net_session.lobby_players), keep=(masha,))
    game.draw_lobby_screen()
    game.net_session.lobby_index = row_of(game, "player", lambda d: d["name"] == "Маша")
    game.on_key(pygame.KSCAN_RETURN)              # вызвать Машу
    assert game.net_session.outgoing and game.net_session.outgoing["name"] == "Маша"
    game.draw_lobby_screen()                       # окно «Ждём ответа»
    frames(game, lambda: game.state == "play" and game.net, keep=(masha,))
    assert game.net_session.me == "blue" and game.net_session.net_waiting and game.net_session.outgoing is None
    frames(game, lambda: game.net_session.net_seats.get("red", {}).get("who") == "human", keep=(masha,))
    game.draw_lobby()                              # выбор героя по сети
    game.on_key(pygame.KSCAN_RIGHT)               # другой герой
    press_ready(game, keep=(masha,))              # «Lock in», «Ready»
    frames(game, lambda: not game.net_session.net_waiting, keep=(masha,))
    assert srv.room.started and game.player_label("red") == "Маша"
    game.draw()
    masha.close()


def test_incoming_challenge_accept_and_decline(game):
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    masha.conn.send({"type": "challenge", "to": game.net_session.lobby_you})
    frames(game, lambda: game.net_session.incoming, keep=(masha,))
    assert game.net_session.incoming["name"] == "Маша"
    game.draw_lobby_screen()                       # окно вызова
    game.on_key(pygame.KSCAN_ESCAPE)              # отказаться
    frames(game, lambda: masha.got("declined"), keep=(masha,))
    assert masha.got("declined")["why"] == "no" and game.state == "lobby"
    masha.conn.send({"type": "challenge", "to": game.net_session.lobby_you})
    frames(game, lambda: game.net_session.incoming, keep=(masha,))
    game.on_key(pygame.KSCAN_RETURN)              # принять
    frames(game, lambda: game.state == "play" and game.net, keep=(masha,))
    assert game.net_session.me == "red"                        # вызвала Маша — она синяя
    masha.close()


def test_declined_challenge_shows_notice(game):
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша", accept=False)
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    game.challenge(next(p for p in game.net_session.lobby_players if p["name"] == "Маша"))
    frames(game, lambda: game.net_session.lobby_notice, keep=(masha,))
    assert game.net_session.lobby_notice == i18n.t("lobby.declined.no", name="Маша") and game.net_session.outgoing is None
    masha.close()


def test_seek_pairs_with_other(game):
    srv = own_server_lobby(game)
    game.on_key(pygame.KSCAN_F)                   # ищу соперника
    frames(game, lambda: srv.seeking)
    assert game.net_session.seeking
    masha = Bob(srv.port, "Маша")
    masha.conn.send({"type": "seek"})
    frames(game, lambda: game.state == "play" and game.net, keep=(masha,))
    assert game.net_session.me == "blue"                       # искал раньше — синий
    masha.close()


def test_bot_game_from_lobby(game):
    srv = own_server_lobby(game)
    game.on_key(pygame.KSCAN_B)                   # играть с ботом
    frames(game, lambda: game.state == "play" and game.net and game.net_session.net_seats)
    assert game.net_session.net_waiting and game.net_session.net_seats["red"]["who"] == "bot"
    press_ready(game)                             # «Lock in», «Ready»
    frames(game, lambda: not game.net_session.net_waiting)
    assert srv.room.started


def test_bot_level_changes_in_online_room(game):
    srv = own_server_lobby(game)
    game.on_key(pygame.KSCAN_B)
    frames(game, lambda: game.state == "play" and game.net and game.net_session.net_seats)
    assert game.net_session.net_seats["red"]["who"] == "bot" and game.net_session.net_seats["red"]["level"] == "normal"
    assert "easy" in game.net_session.net_bot_levels and "hard" in game.net_session.net_bot_levels
    game.net_send({"type": "bot_level", "level": "hard"})
    frames(game, lambda: game.net_session.net_bot_level == "hard")
    assert srv.room.bot_level == "hard"
    press_ready(game)
    frames(game, lambda: not game.net_session.net_waiting)
    assert srv.room.started and srv.room.bot_level == "hard"


def test_admin_button_in_lobby_opens_admin(game):
    own_server_lobby(game)
    game.account_admin = True
    game.draw_lobby_screen()
    buttons = [h for h in game.hits if h[0].h == 40 and h[0].w == 178]   # Ищу, Бот, 2×2, Последние, Админ
    assert len(buttons) == 5
    game.on_mouse_move(buttons[-1][0].center)
    game.on_mouse_button(1, buttons[-1][0].center)
    assert game.state == "admin"
    game.on_key(pygame.KSCAN_ESCAPE)              # из админки — назад в лобби
    assert game.state == "lobby"


def test_watch_game_and_back_to_lobby(game):
    srv = own_server_lobby(game)
    papa, masha = Bob(srv.port, "Папа"), Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 3, keep=(papa, masha))
    masha_id = next(p["id"] for p in game.net_session.lobby_players if p["name"] == "Маша")
    papa.conn.send({"type": "challenge", "to": masha_id})
    frames(game, lambda: game.net_session.lobby_games, keep=(papa, masha))
    game.net_session.lobby_index = row_of(game, "game")
    game.on_key(pygame.KSCAN_RETURN)              # смотреть
    frames(game, lambda: game.state == "play" and game.net, keep=(papa, masha))
    assert game.watching
    frames(game, lambda: game.net_session.net_seats, keep=(papa, masha))
    game.draw_lobby()                              # выбор героя глазами зрителя
    game.on_key(pygame.KSCAN_ESCAPE)              # в лобби
    assert game.state == "lobby"
    frames(game, lambda: srv.room and not srv.room.spectators, keep=(papa, masha))
    papa.close()
    masha.close()


def test_opponent_leaves_back_to_lobby_with_notice(game):
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    game.challenge(next(p for p in game.net_session.lobby_players if p["name"] == "Маша"))
    frames(game, lambda: game.state == "play" and game.net, keep=(masha,))
    masha.conn.send({"type": "leave"})
    frames(game, lambda: game.state == "lobby", keep=(masha,))
    assert game.net_session.lobby_notice == i18n.t("lobby.closed.left") and game.net is None
    masha.close()


def test_rematch_and_to_lobby_buttons(game):
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    game.challenge(next(p for p in game.net_session.lobby_players if p["name"] == "Маша"))
    frames(game, lambda: game.state == "play" and game.net and game.net_session.net_seats, keep=(masha,))
    press_ready(game, keep=(masha,))              # «Lock in», «Ready»
    frames(game, lambda: not game.net_session.net_waiting, keep=(masha,))
    srv.room.match.red.hp = 0
    frames(game, lambda: game.snap["winner"], keep=(masha,))
    game.draw()
    game.play_view.death_seen = {pid: t - 10_000 for pid, t in game.play_view.death_seen.items()}   # дух улетел (не ждём вживую)
    game.hits = []
    game.draw()                                    # кнопки «Реванш» и «В лобби»
    labels = len([h for h in game.hits if h[0].h == 40])
    assert labels == 2
    game.on_key(pygame.KSCAN_R)                   # реванш (Маша тоже — она «готова» на выборе героя)
    masha.conn.send({"type": "ready", "ready": True})
    frames(game, lambda: game.net_session.net_waiting and not game.snap["winner"], keep=(masha,))   # снова выбор героя
    game.on_key(pygame.KSCAN_ESCAPE)              # в меню — место держится
    assert game.state == "menu" and game.net and game.menu[0] == "back"
    game.menu_select()                            # «Вернуться в партию»
    assert game.state == "play"
    game.quit_match()                             # «Покинуть» — в лобби, партия закрыта для обоих
    assert game.state == "lobby"
    frames(game, lambda: masha.got("room_closed"), keep=(masha,))
    masha.close()


# ------------------------------------------------------------------ разминка из лобби

def test_warmup_interrupted_by_challenge(game):
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    game.start_warmup()                           # разминка (прямой вызов: пункта в лобби больше нет)
    assert game.net_session.warmup and game.state == "play"
    game.match.start()                            # мобы пришли — посохи заряжены
    game.on_key(pygame.KSCAN_SPACE)
    frames(game, lambda: game.match.bullets, keep=(masha,))
    game.draw()
    masha.conn.send({"type": "challenge", "to": game.net_session.lobby_you})
    frames(game, lambda: game.net_session.incoming, keep=(masha,))
    assert not game.net_session.warmup and game.state == "lobby"   # вызов прервал разминку
    masha.close()


def test_warmup_esc_and_win_again(game):
    own_server_lobby(game)
    game.start_warmup()
    assert game.net_session.warmup
    game.match.red.hp = 0
    from duel.config import DEATH_TIME
    for _ in range(round(DEATH_TIME * 30) + 3):       # дух улетает — потом итог
        game.warm_frame(1 / 30)
    assert game.snap["winner"] == "blue"
    game.on_key(pygame.KSCAN_R)                   # ещё разминка
    assert game.net_session.warmup and not game.snap["winner"]
    game.on_key(pygame.KSCAN_ESCAPE)              # пауза — разминка стоит
    assert game.net_session.warmup and game.paused
    game.pause_select("quit")                     # «Закончить разминку» — назад в лобби
    assert not game.net_session.warmup and game.state == "lobby" and not game.paused


def test_mouse_buttons_in_warmup(game):
    game.settings["aim_mode"] = "move"
    own_server_lobby(game)
    game.start_warmup()
    game.countdown = 0
    game.match.start()                            # мобы пришли — посохи заряжены
    game.on_mouse_button(1)                       # левая — выстрел
    frames(game, lambda: any(b.owner is game.match.blue for b in game.match.bullets))
    game.on_mouse_button(3)                       # правая — ближний удар
    frames(game, lambda: game.match.blue.melee_cd > 0)


# ------------------------------------------------------------------ серверы: свой, найденные, адрес

def test_warmup_hotkey_removed_from_online_lobby(game):
    own_server_lobby(game)
    game.on_key(pygame.KSCAN_T)
    assert game.state == "lobby" and not game.net_session.warmup


def test_esc_steps_back_and_own_server_keeps_running(game):
    srv = own_server_lobby(game)
    game.on_key(pygame.KSCAN_ESCAPE)              # из лобби — в меню, соединение живо
    assert game.state == "menu" and game.net_session.lobby_conn
    game.menu_index = game.menu.index("disconnect")
    game.menu_select()                            # «Отключиться» — к серверам
    assert game.state == "join" and game.net_session.lobby_conn is None
    game.join_autopick()
    assert game.net_session.join_pick == "own"
    game.draw_join()
    game.on_key(pygame.KSCAN_ESCAPE)              # в меню
    assert game.state == "menu" and srv.thread.is_alive()
    open_net(game)
    game.net_session.join_touched = True
    game.net_session.join_pick = "stop"
    game.on_key(pygame.KSCAN_RETURN)              # «Остановить свой сервер»
    assert game.net_session.host_server is None and not srv.thread.is_alive()


def test_server_closed_back_to_servers(game):
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=None)
    open_net(game)
    game.net_session.join_pick = None
    game.net_session.join_touched = True
    game.net_session.address = f"127.0.0.1:{srv.port}"
    game.on_key(pygame.KSCAN_RETURN)
    enter_guest(game)
    game.on_key(pygame.KSCAN_B)                   # партия с ботом
    frames(game, lambda: game.state == "play" and game.net_session.net_seats)
    press_ready(game)
    frames(game, lambda: not game.net_session.net_waiting)
    srv.stop()                                    # сервер закрылся
    frames(game, lambda: game.state == "join")
    assert game.net_session.join_error == i18n.t("net.host_left") and game.net is None
    game.draw_join()


def test_port_busy_message(game):
    busy = socket.create_server(("0.0.0.0", 0))
    try:
        game.net_session.net_port = busy.getsockname()[1]
        open_net(game)
        game.net_session.join_touched = True
        game.net_session.join_pick = "create"
        game.on_key(pygame.KSCAN_RETURN)
        assert game.state == "join" and game.net_session.host_server is None
        assert game.net_session.join_error == i18n.t("net.port_busy", port=game.net_session.net_port)
        game.draw_join()
    finally:
        busy.close()


def type_address(game, text):
    shift = {pygame.KSCAN_LSHIFT}
    for ch in text:
        if ch == ":":
            game.held |= shift
            game.on_key(pygame.KSCAN_SEMICOLON)
            game.held -= shift
        elif ch == ".":
            game.on_key(pygame.KSCAN_PERIOD)
        elif ch == "-":
            game.on_key(pygame.KSCAN_MINUS)
        else:
            game.on_key(getattr(pygame, f"KSCAN_{ch.upper()}"))


def test_join_typed_address_and_remember(game):
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=None, name="Дом")
    try:
        open_net(game)
        for _ in range(80):
            game.on_key(pygame.KSCAN_BACKSPACE)
        type_address(game, f"127.0.0.1:{srv.port}")
        assert game.net_session.address == f"127.0.0.1:{srv.port}"
        game.draw_join()
        game.on_key(pygame.KSCAN_RETURN)
        assert game.state == "entry" and game.net_session.join_error is None
        assert game.net_session.lobby_server == "Дом"
        assert settings.load()["last_address"] == f"127.0.0.1:{srv.port}"
    finally:
        game.leave_net()
        srv.stop()
    assert game.state == "join" and game.net_session.address == f"127.0.0.1:{srv.port}"


def test_join_error_shown(game):
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()                                     # на этом порту никого нет
    open_net(game)
    game.net_session.join_pick = None
    game.net_session.join_touched = True
    game.net_session.address = f"127.0.0.1:{port}"
    game.on_key(pygame.KSCAN_RETURN)
    assert game.state == "join" and game.net_session.lobby_conn is None
    assert game.net_session.join_error == i18n.t("net.fail", err=i18n.t("net.err.refused"))
    game.draw_join()


def test_address_letters_in_any_layout(game):
    game.state = "join"
    game.net_session.address = ""
    type_address(game, "pc-1.local")
    assert game.net_session.address == "pc-1.local"


def test_join_gamepad_buttons(game):
    game.state = "join"
    from tests.conftest import FakePad
    game.pads.pads = [(100, FakePad())]
    game.on_pad(100, pygame.CONTROLLER_BUTTON_B)
    assert game.state == "menu"


# ------------------------------------------------------------------ найденные в сети серверы

def test_join_picks_found_server(game):
    from tests.test_discovery import free_udp_port
    port = free_udp_port()
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=port, name="Дом")
    try:
        game.net_session.discovery_port = port
        open_net(game)
        game.net_session.finder.targets = ["127.0.0.1"]           # спрашиваем свой компьютер напрямую
        game.net_session.address = "nowhere.invalid"
        deadline = time.monotonic() + 3
        while not game.join_games():
            assert time.monotonic() < deadline
            game.net_session.finder.poll()
            time.sleep(0.02)
        assert game.join_games()[0]["name"] == "Дом"
        game.draw_join()                              # экран со списком рисуется
        game.join_autopick()
        assert game.net_session.join_pick == "public"             # сам выбран сервер в интернете…
        game.on_key(pygame.KSCAN_DOWN)                # …ниже — найденный в сети (в интернет тест не ходит)
        assert game.net_session.join_pick == game.join_games()[0]["address"]
        game.on_key(pygame.KSCAN_RETURN)
        assert game.state == "entry" and game.net_session.finder is None
    finally:
        game.leave_net()
        srv.stop()


def fake_servers(game, rows):
    from duel.discovery import Finder
    from tests.test_discovery import free_udp_port
    from duel.net import PROTO
    game.net_session.finder = Finder(port=free_udp_port(), targets=[])
    now = time.monotonic()
    for i, (rooms, proto) in enumerate(rows):
        game.net_session.finder.found[(f"10.0.0.{i + 2}", 5555)] = (
            {"name": f"pc-{i}", "rooms": rooms, "players": rooms * 2, "proto": proto or PROTO, "port": 5555},
            now + 60)


def test_typing_selects_manual_row(game):
    open_net(game)
    game.net_session.join_pick = "10.0.0.5:5555"
    game.on_key(pygame.KSCAN_1)
    assert game.net_session.join_pick is None and game.net_session.address.endswith("1")
    fake_servers(game, [(1, None)])
    game.join_autopick()
    assert game.net_session.join_pick is None                       # игрок набирал — свою строку не перебиваем
    game.close_finder()


def test_join_screen_with_many_servers(game):
    open_net(game)
    fake_servers(game, [(1, None), (0, None), (2, 1)])
    game.join_autopick()
    assert game.net_session.join_pick == "public"                  # сам выбран сервер в интернете
    game.on_key(pygame.KSCAN_DOWN)
    assert game.net_session.join_pick == "10.0.0.2:5555"           # ниже — найденные в сети
    game.on_key(pygame.KSCAN_DOWN)
    assert game.net_session.join_pick == "10.0.0.3:5555"
    for _ in range(5):
        game.on_key(pygame.KSCAN_DOWN)
    assert game.net_session.join_pick == "create"                  # последняя строка — «Создать свой сервер»
    game.draw_join()
    assert [g["name"] for g in game.join_games()] == ["pc-0", "pc-1", "pc-2"]
    game.on_key(pygame.KSCAN_ESCAPE)
    assert game.net_session.finder is None and game.state == "menu"


def test_recent_servers_remembered_and_asked_directly(game):
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=None)
    try:
        game.settings["recent_servers"] = ["10.0.0.9:5555"]
        open_net(game)
        game.net_session.join_pick, game.net_session.join_touched = None, True
        game.net_session.address = f"localhost:{srv.port}"           # свой компьютер в «последние» не попадает
        game.on_key(pygame.KSCAN_RETURN)
        assert game.state == "entry" and settings.load()["recent_servers"] == ["10.0.0.9:5555"]
        game.leave_net()
    finally:
        srv.stop()
    for addr in ("10.92.212.171", "10.0.0.9:5555", "1.1.1.1", "2.2.2.2", "3.3.3.3", "4.4.4.4"):
        game.remember_server(addr)
    assert game.settings["recent_servers"] == ["4.4.4.4", "3.3.3.3", "2.2.2.2", "1.1.1.1", "10.0.0.9:5555"]
    game.net_session.discovery_port = 59999
    game.open_join()
    assert game.net_session.finder.known == ["4.4.4.4", "3.3.3.3", "2.2.2.2", "1.1.1.1", "10.0.0.9"]
    game.close_finder()


def test_red_uses_1234_and_sees_1234(game, monkeypatch):
    srv = start_in_thread(port=0, log=lambda text: None, discovery_port=None)
    try:
        masha = Bob(srv.port, "Маша")
        game.open_lobby(f"127.0.0.1:{srv.port}")
        enter_guest(game)
        frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
        masha.conn.send({"type": "challenge", "to": game.net_session.lobby_you})
        frames(game, lambda: game.net_session.incoming, keep=(masha,))
        game.answer_challenge(True)
        frames(game, lambda: game.state == "play" and game.net and game.net_session.net_seats, keep=(masha,))
        assert game.net_session.me == "red"
        press_ready(game, keep=(masha,))
        frames(game, lambda: not game.net_session.net_waiting, keep=(masha,))
        assert [game.slot_key("red", i) for i in range(4)] == list("1234")
        assert [game.slot_key("blue", i) for i in range(4)] == [""] * 4
        monkeypatch.setitem(game.settings, "quick_items", False)   # проверяем выбор по сети, а не быстрое применение
        red = srv.room.match.red
        red.items = ["speed", None, None, None]
        from duel.snapshot import player as snap_player
        frames(game, lambda: (snap_player(game.snap, "red") or {}).get("items", [None])[0] == "speed", keep=(masha,))
        game.on_key(pygame.KSCAN_1)                   # клавиша рядом с WASD — по сети, за красного: выбрать
        assert game.armed.get("red") == (0, "speed") and "speed" not in red.effects
        game.on_key(pygame.KSCAN_1)                   # ещё раз — применить
        frames(game, lambda: "speed" in red.effects, keep=(masha,))
        game.draw()
        masha.close()
    finally:
        game.leave_net()
        srv.stop()



def test_guest_choice_remembered_per_server(game):
    srv = own_server_lobby(game)
    assert game.settings["accounts"][srv.id] == {"guest": True} and game.player_name() == "Тест"
    game.away.disconnect()                             # к серверам — и снова на свой
    game.net_session.join_touched, game.net_session.join_pick = True, "own"
    game.on_key(pygame.KSCAN_RETURN)
    assert game.state == "lobby"                  # без «Как войти?»
    game.net_session.lobby_index = 0
    game.on_key(pygame.KSCAN_RETURN)              # надпись «Гость · войти» — снова «Как войти?»
    assert game.state == "entry" and srv.id not in game.settings["accounts"]


# ------------------------------------------------------------------ пауза

def test_pause_stops_local_match_and_settings_return(game):
    """Esc в партии за одним компьютером — пауза: матч стоит; настройки с паузы возвращают в партию."""
    game.countdown = 0
    game.on_key(pygame.KSCAN_ESCAPE)
    assert game.paused and game.in_ui() and not game.want_mouse_capture()
    game.on_key(game.controls["blue"].items[0])    # на паузе нажатия в партию не идут
    assert game.play_view.pending["blue"].use_slot is None
    game.hits = []
    game.draw()                                    # пауза рисуется
    assert len([h for h in game.hits if h[0].w == 300]) == 3      # вернуться, настройки, выйти
    game.pause_select("settings")
    assert game.state == "settings"
    game.on_key(pygame.KSCAN_ESCAPE)               # из настроек — обратно в партию, на паузу
    assert game.state == "play" and game.paused
    game.on_key(pygame.KSCAN_ESCAPE)
    assert not game.paused and game.state == "play"


def test_entry_screen_keeps_connection(game, monkeypatch):
    """«Как войти?» дольше JOIN_WAIT — сервер не рвёт связь (клиент сказал «жду»)."""
    import duel.server as server
    monkeypatch.setattr(server, "JOIN_WAIT", 0.3)
    game.open_join()
    game.net_session.join_touched = True
    game.net_session.join_pick = "create"
    game.join_game()
    assert game.state == "entry"
    t = time.monotonic()
    while time.monotonic() - t < 1.0:
        game.lobby_frame()
        time.sleep(0.02)
    assert game.state == "entry" and game.net_session.lobby_conn and not game.net_session.lobby_conn.closed


def test_public_server_first_and_picked(game, monkeypatch):
    from duel import config
    opened = []
    monkeypatch.setattr(game, "open_lobby", lambda address, remember=False: opened.append(address))
    open_net(game)
    assert game.join_rows()[0] == "public"
    game.join_autopick()
    assert game.net_session.join_pick == "public"
    game.on_key(pygame.KSCAN_RETURN)                    # один Enter — к серверу в интернете
    assert opened == [config.PUBLIC_SERVER[1]] and opened[0].startswith("wss://")
    game.draw_join()


def test_lobby_chat_typed_sent_and_shown(game):
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    game.on_key(pygame.KSCAN_C)                    # C — написать (сама «c» не печатается)
    assert game.lobby_typing
    game.on_text("c")
    game.on_text("привет")
    game.on_key(pygame.KSCAN_F)                    # пока пишем, F — не «ищу соперника»
    assert not game.net_session.seeking and game.lobby_text == "привет"
    game.on_key(pygame.KSCAN_RETURN)
    assert not game.lobby_typing
    frames(game, lambda: game.lobby_chat, keep=(masha,))
    assert game.lobby_chat[-1]["text"] == "привет"
    masha.conn.send({"type": "lobby_chat", "text": "привет, папа"})
    frames(game, lambda: len(game.lobby_chat) == 2, keep=(masha,))
    game.draw_lobby_screen()
    game.on_key(pygame.KSCAN_C)
    game.draw_lobby_screen()
    game.on_key(pygame.KSCAN_ESCAPE)               # Esc — отмена ввода, а не уход с сервера
    assert game.state == "lobby" and not game.lobby_typing
    masha.close()


def test_join_team_game_from_lobby_list(game):
    """2×2 в списке партий: щелчок — войти игроком (раньше игра падала на заголовке окна для blue2)."""
    srv = own_server_lobby(game)
    papa = Bob(srv.port, "Папа")
    papa.conn.send({"type": "team_game"})
    frames(game, lambda: any(g.get("mode") == "2v2" for g in game.net_session.lobby_games), keep=(papa,))
    game.net_session.lobby_index = row_of(game, "game")
    game.draw_lobby_screen()
    game.on_key(pygame.KSCAN_RETURN)              # join
    frames(game, lambda: game.state == "play" and game.net and game.net_session.net_seats, keep=(papa,))
    assert game.net_session.me == "blue2" and game.net_mode == "2v2" and not game.watching
    game.draw_lobby()
    game.net_send({"type": "switch", "seat": "red"})
    frames(game, lambda: game.net_session.me == "red", keep=(papa,))
    for pid in ("blue2", "red2"):
        game.net_send({"type": "seat_bot", "seat": pid, "on": True})
    frames(game, lambda: (game.net_session.net_seats.get("red2") or {}).get("who") == "bot", keep=(papa,))
    press_ready(game, keep=(papa,))               # «Lock in», «Ready» (если капитан)
    papa.conn.send({"type": "ready", "ready": True})
    frames(game, lambda: not game.net_session.net_waiting and len(game.snap["players"]) == 4, keep=(papa,), timeout=6)
    for _ in range(30):
        game.net_frame(1 / 60)
    game.draw()
    papa.close()


def menu_frames(game, until, keep=(), timeout=3.0):
    """Кадры меню (как в run): экран меню рисуется, сеть живёт в фоне."""
    deadline = time.monotonic() + timeout
    while not until():
        assert time.monotonic() < deadline, "не дождались"
        for c in keep:
            c.tick()
        game.screen_frame(1 / 60)
        time.sleep(1 / 120)


def test_menu_while_connected_toast_challenge_and_back(game):
    """Из лобби — в меню, не отключаясь: настройки открываются, вызов приходит уведомлением, принять — из него."""
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    game.on_key(pygame.KSCAN_ESCAPE)                       # в меню
    assert game.state == "menu" and game.net_session.lobby_conn and game.menu[0] == "back" and "disconnect" in game.menu
    game.menu_index = game.menu.index("settings")
    game.menu_select()
    assert game.state == "settings" and game.net_session.lobby_conn     # настройки — без отключения
    masha_id = next(p["id"] for p in game.net_session.lobby_players if p["name"] == "Маша")
    me = game.net_session.lobby_you
    masha.conn.send({"type": "challenge", "to": me})
    menu_frames(game, lambda: game.net_session.toast and game.net_session.toast.get("challenge"), keep=(masha,))
    assert game.state == "settings" and game.net_session.incoming["from"] == masha_id
    game.hits = []
    game.draw_settings()                                    # уведомление поверх настроек — с кнопками
    accept = [h for h in game.hits if h[0].w == 150][0]
    accept[1]()                                             # «Принять»
    frames(game, lambda: game.state == "play" and game.net and game.net_session.net_seats, keep=(masha,))
    game.on_key(pygame.KSCAN_ESCAPE)                        # выбор героя — в меню, место держится
    assert game.state == "menu" and game.net and game.menu[0] == "back"
    menu_frames(game, lambda: srv.room and srv.room.seats[game.net_session.me].in_menu, keep=(masha,))   # сопернику видно «в меню»
    game.menu_index = 0
    game.menu_select()                                      # «Вернуться в партию»
    assert game.state == "play" and game.net
    masha.close()


def test_leave_button_on_pick_goes_to_lobby(game):
    """«Покинуть» на выборе героя по сети — в лобби (Esc — в меню, место держится)."""
    srv = own_server_lobby(game)
    masha = Bob(srv.port, "Маша")
    frames(game, lambda: len(game.net_session.lobby_players) == 2, keep=(masha,))
    game.challenge(next(p for p in game.net_session.lobby_players if p["name"] == "Маша"))
    frames(game, lambda: game.state == "play" and game.net and game.net_session.net_seats, keep=(masha,))
    game.hits = []
    game.draw_lobby()
    from duel.config import WIDTH
    leave = next(h for h in game.hits if h[0].w == 120 and h[0].centerx == WIDTH // 2)
    leave[1]()
    assert game.state == "lobby" and game.net is None and game.net_session.lobby_conn
    masha.close()


def test_net_test_mode_from_console(game):
    """По сети тестовый режим — командой /test on (чекбокса на выборе героев нет)."""
    srv = own_server_lobby(game)
    game.on_key(pygame.KSCAN_B)                   # комната с ботом — экран выбора героев
    frames(game, lambda: game.net and game.net_session.net_seats)
    game.hits = []
    game.draw_lobby()
    assert not [h for h in game.hits if h[0].h == 14 and h[0].w >= 130]
    game.chat.command("test on")
    assert game.net_session.net_test_mode is True
    frames(game, lambda: srv.room.test_mode)



pytestmark = pytest.mark.slow


def test_lobby_shows_server_version(game):
    """В лобби рядом с адресом — версия сервера (из приветствия)."""
    from duel import logs
    from duel.i18n import t
    own_server_lobby(game)
    assert game.server_info["version"] == logs.version()
    seen = []
    real = game.app.small

    class Spy:                                    # шрифт, запоминающий надписи
        def render(self, text, *a, **k):
            seen.append(text)
            return real.render(text, *a, **k)

        def __getattr__(self, name):
            return getattr(real, name)
    game.app.small = Spy()
    try:
        game.draw_lobby_screen()
    finally:
        game.app.small = real
    assert any(t("net.server_version", v=logs.version()) in s for s in seen)
