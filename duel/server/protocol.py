"""Типы и сборка сетевых сообщений сервера.

Провод — `duel/net.py`: JSON-строки по TCP или в кадрах WebSocket. Здесь только словари сообщений
(до сериализации) и чтение `type`; команды такта разбирает `duel/wire.py`, чтобы не заводить второй
разбор. Формат сообщений и `PROTO` этим модулем не меняются.

Сообщения сервера клиенту:
    hello, rooms, lobby, lobby_chat_log, lobby_chat, challenged, challenge_over, declined,
    seat, watch, full, noroom, seat_held, seat_gone, state, room_closed, bots, bot_error, bot_uploaded, bot_deleted,
    auth, recent, recent_part, pong, chat, bye.
Сообщения клиента серверу:
    rooms, compress, crash, lobby, recent, recent_get, admin_bots, bot_upload, bot_delete,
    lobby_chat, challenge, cancel, answer, seek, unseek, team_game, bot_game, wait,
    register, login, resume, logout, create, join, leave, cmd, buy, ready, name, hero,
    seat_bot, switch, pick, bot, bot_level, net_report, ping, chat, test_mode, test, menu,
    pause, resume.
"""
SERVER_TO_CLIENT = frozenset({
    "hello", "rooms", "lobby", "lobby_chat_log", "lobby_chat", "challenged", "challenge_over",
    "declined", "seat", "seats", "watch", "full", "noroom", "seat_held", "seat_gone", "state", "room_closed", "bots", "bot_error",
    "bot_uploaded", "bot_deleted", "auth", "recent", "recent_part", "pong", "chat", "console", "bye", "z",
    "replay_error", "scenario_error", "hint", "goal_done", "level_over",
})
CLIENT_TO_SERVER = frozenset({
    "hello", "rooms", "compress", "crash", "lobby", "recent", "recent_get", "admin_bots", "bot_upload",
    "bot_delete", "lobby_chat", "challenge", "cancel", "answer", "seek", "unseek", "team_game",
    "bot_game", "wait", "register", "login", "resume", "logout", "create", "join", "leave",
    "cmd", "buy", "ready", "name", "hero", "draft", "seat_bot", "switch", "pick", "bot", "bot_level",
    "net_report", "ping", "chat", "console", "test_mode", "test", "menu", "pause", "resume",
    "replay_open", "replay_ctl", "scenario_open", "play", "room_setup", "seat_check", "seat_abandon",
    "adventure_open", "adventure_again",
})


def message(kind, **fields):
    """Сообщение с типом и полями (без None: старые сообщения не присылали лишних ключей)."""
    out = {"type": kind}
    out.update((k, v) for k, v in fields.items() if v is not None)
    return out


def kind(msg):
    """Тип сообщения; не словарь или нет типа — None (как прежний msg.get("type"))."""
    return msg.get("type") if isinstance(msg, dict) else None


def hello(proto, server, server_id, version, features, role="lobby"):
    return message("hello", proto=proto, role=role, server=server, id=server_id, version=version,
                   features=list(features))


def rooms(server, rows):
    return message("rooms", server=server, rooms=rows)


def lobby(server, you, players, games, bots, levels, admin):
    return message("lobby", server=server, you=you, players=players, games=games, bots=bots,
                   levels=levels, admin=admin)


def lobby_chat_log(lines):
    return message("lobby_chat_log", lines=lines)


def lobby_chat_line(frm, name, text):
    return message("lobby_chat", **{"from": frm, "name": name, "text": text})


def challenged(frm, name, left):
    return message("challenged", **{"from": frm, "name": name, "left": left})


def challenge_over(frm):
    return message("challenge_over", **{"from": frm})


def declined(name, why):
    return message("declined", name=name, why=why)


def seat(room, you, token):
    return {"type": "seat", "room": room, "you": you, "token": token}


def seats(room, you, tokens):
    """Все места соединения в комнате (своя комната: второй игрок за этим компьютером — второе место):
    you — список мест, tokens — {место: ключ переподключения}."""
    return {"type": "seats", "room": room, "you": list(you), "tokens": dict(tokens)}


def watch(room):
    return message("watch", room=room)


def full(why=None):
    return message("full", why=why)


def noroom():
    return message("noroom")


def hello2(server, version, features, content=None, content_url=None, content_port=None):
    """Ответ на hello клиента v2 (duel/protocol2/schema.py)."""
    from ..protocol2.schema import PROTO2
    return message("hello", proto=2, proto2=PROTO2, server=server, version=version, features=list(features),
                   content=content, content_url=content_url, content_port=content_port)


def state(room, tick, game, phase, waiting, paused, countdown, hold, menus, can_hold,
          stats, seats, spectators, mode, captains, bot_level, bots, test_mode, snap, events, pick=None, open=False,
          queue=None):
    """Снимок комнаты. Поля — как в duel/net.py; None-поля не выкидываются: клиент ждёт их явно.
    pick — выбор героев (PickSession.to_dict) в лобби комнаты, иначе None."""
    return {"type": "state", "room": room, "tick": tick, "game": game, "phase": phase,
            "waiting": waiting, "paused": paused, "countdown": countdown, "hold": hold,
            "menus": menus, "can_hold": can_hold, "stats": stats,
            "seats": seats, "spectators": spectators, "mode": mode, "captains": captains,
            "bot_level": bot_level, "bots": bots, "test_mode": test_mode, "snap": snap,
            "events": events, "pick": pick, "open": open, "queue": queue}


def seat_held(room):
    """Место игрока ждёт его в этой комнате (ответ на seat_check)."""
    return message("seat_held", room=room)


def seat_gone(why):
    """Места нет: why — почему закрыли партию, пока игрока не было ("left", "lost"), None — просто нет."""
    return message("seat_gone", why=why)


def room_closed(why):
    return message("room_closed", why=why)


def bots(items, levels):
    return message("bots", list=items, levels=levels)


def bot_error(error, name=""):
    return message("bot_error", error=error, name=name)


def bot_uploaded(name):
    return message("bot_uploaded", name=name)


def bot_deleted(name):
    return message("bot_deleted", name=name)


def auth_ok(user, token, admin=False):
    return {"type": "auth", "ok": True, "user": user, "token": token, "admin": admin}


def auth_logout():
    """Выход: прежний ответ без ключа token."""
    return {"type": "auth", "ok": True, "user": None, "admin": False}


def auth_fail(why):
    return message("auth", ok=False, why=why)


def recent(rows, more=False, reset=True):
    """Кусок списка «Повторов»: reset — начать список заново, more — следом придут ещё строки."""
    return message("recent", list=rows, more=more, reset=reset)


def recent_part(name, i=None, n=None, data=None, error=None):
    return message("recent_part", id=name, i=i, n=n, data=data, error=error)


def replay_error(error):
    """Комнату повтора не открыть: noreplay, bad, version (другие числа игры), full."""
    return message("replay_error", error=error)


def scenario_error(error):
    """Комнату-сценарий не открыть: noscenario, full."""
    return message("scenario_error", error=error)


def pong(t):
    return message("pong", t=t)


def console(lines):
    """Ответ консоли (~): строки на языке игры."""
    return message("console", lines=[str(x) for x in lines])


def chat(frm, name, text):
    return message("chat", **{"from": frm, "name": name, "text": text})


def bye():
    return message("bye")


def number(v):
    """Целый номер (участника, комнаты) из сообщения или None. Godot читает все числа JSON как дробные и
    возвращает наш номер 3 как 3.0 — это тоже номер."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v if isinstance(v, int) and not isinstance(v, bool) else None
