"""Лобби сервера: участники, вызовы, поиск соперника, комнаты и запросы вне комнаты.

`LobbyMixin` — примесь `Server` без собственного состояния. Сообщения собирает `protocol.py`,
комнату создаёт `room.Room`; сокеты и такт остаются в `transport.py` и `__init__.py`.
"""
from ..accounts import AuthError
from ..config import CHAT_GAP, CHAT_MAX, LOBBY_CHAT_KEEP
from ..net import FEATURES, version_tuple
from . import protocol
from .room import Room, clean_name

CHALLENGE_TIME = 20.0             # секунд на ответ на вызов
MAX_FAILS = 10                    # неудачных входов с одного адреса …
FAIL_WINDOW = 300.0               # … за столько секунд — дальше вход с адреса отклоняется
MAX_ROOMS = 48                    # комнат на сервере
MAX_REGS = 3                      # новых аккаунтов с одного адреса …
REG_WINDOW = 3600.0               # … за столько секунд


class LobbyMixin:
    # Чат лобби: модерировать пока некому — на сервере из командной строки он выключен (--lobby-chat включает).
    # Выключен — сообщения чата не принимаются, журнал не шлётся, в features нет «lobby_chat» (клиент прячет чат).
    lobby_chat_on = True
    # Полная консоль (выдать артефакт, деньги, уровень…): у своего сервера игры и игры для сети — да;
    # на сервере в интернете — нет (там в консоли — /help и /items). Из командной строки — выкл. 2×2 — везде.
    dev_tools = True

    def features(self):
        return FEATURES if self.lobby_chat_on else tuple(f for f in FEATURES if f != "lobby_chat")

    def send_rooms(self, conns=None):
        msg = protocol.rooms(self.name, self.rooms_info())
        for conn in (self.lobby if conns is None else conns):
            conn.send(msg)

    def ensure_member(self, conn, name=None):
        """Соединение — участник лобби (номер, имя для списка игроков)."""
        if getattr(conn, "member", None) is None:
            conn.member = self.next_member
            self.next_member += 1
        if name is not None:
            conn.wanted_name = name
        return conn.member

    def member_conns(self):
        return [c for c in self.all_conns() if getattr(c, "member", None) is not None and not c.closed]

    def find_member(self, mid):
        return next((c for c in self.member_conns() if c.member == mid), None)

    def room_of(self, conn):
        """(комната, роль) соединения: игрок или зритель; вне комнат — (None, None)."""
        for r in self.rooms.values():
            if conn in r.conns.values():
                return r, "player"
            if conn in r.spectators:
                return r, "spectator"
        return None, None

    def status(self, conn):
        room, role = self.room_of(conn)
        if room is None and getattr(conn, "in_room", False):     # повтор или обучение (solo_rooms): вызвать нельзя
            return "watching"
        if room is None:
            return "seeking" if conn in self.seeking else "lobby"
        if role == "spectator":
            return "watching"
        return "picking" if room.phase == "lobby" else "playing"

    def lobby_info(self, conn):
        players = [{"id": c.member, "name": self.player_name(c, getattr(c, "wanted_name", "")) or "?",
                    "status": self.status(c), "account": bool(c.user)} for c in self.member_conns()]
        games = [r.game_info() for r in sorted(self.rooms.values(), key=lambda r: r.id) if r.conns and r.listed()]
        return protocol.lobby(self.name, getattr(conn, "member", None), players, games,
                              self.bots_info(), self.bot_levels(), self.is_admin_conn(conn))

    def lobby_chat(self, conn, text, now):
        """Сообщение в чат лобби: только печатные знаки, не длиннее CHAT_MAX, не чаще CHAT_GAP — всем в лобби."""
        if not isinstance(text, str) or now - getattr(conn, "last_lobby_chat", -1e9) < CHAT_GAP:
            return
        text = "".join(ch for ch in text if ch.isprintable()).strip()[:CHAT_MAX]
        if not text:
            return
        conn.last_lobby_chat = now
        line = {"from": conn.member, "name": self.player_name(conn, getattr(conn, "wanted_name", "")) or "?",
                "text": text}
        self.lobby_chat_log = (self.lobby_chat_log + [line])[-LOBBY_CHAT_KEEP:]
        for c in self.lobby:
            if getattr(c, "member", None) is not None and not c.closed:
                c.send(protocol.lobby_chat_line(line["from"], line["name"], line["text"]))
        self.log(f"чат лобби {line['name']}: {text}")

    def push_lobby(self, conns=None):
        for conn in (self.lobby if conns is None else conns):
            if getattr(conn, "member", None) is not None and not conn.closed:
                conn.send(self.lobby_info(conn))

    # ------------------------------------------------------------------ вызовы, поиск, бот

    def drop_challenges(self, mid, why="cancel"):
        """Участник ушёл из лобби — его вызовы (и вызовы ему) снимаются."""
        for frm, ch in list(self.challenges.items()):
            if frm == mid or ch["to"] == mid:
                del self.challenges[frm]
                a, b = self.find_member(frm), self.find_member(ch["to"])
                if b and b.member != mid:
                    b.send(protocol.challenge_over(frm))
                if a and a.member != mid:
                    a.send(protocol.declined(self.member_name(b), "busy"))

    def member_name(self, conn):
        return self.player_name(conn, getattr(conn, "wanted_name", "")) if conn else "?"

    def challenge(self, conn, to):
        to = protocol.number(to)
        target = self.find_member(to) if to is not None else None
        mid = self.ensure_member(conn)
        busy = (target is None or target is conn or target not in self.lobby
                or any(ch["to"] == to for ch in self.challenges.values())
                or to in self.challenges)
        if busy:
            conn.send(protocol.declined(self.member_name(target), "busy"))
            return
        self.cancel_challenge(conn)
        self.challenges[mid] = {"to": to, "until": self.clock() + CHALLENGE_TIME}
        target.send(protocol.challenged(mid, self.member_name(conn), CHALLENGE_TIME))
        self.log(f"«{self.member_name(conn)}» вызывает «{self.member_name(target)}»")

    def cancel_challenge(self, conn):
        ch = self.challenges.pop(getattr(conn, "member", None), None)
        if ch:
            target = self.find_member(ch["to"])
            if target:
                target.send(protocol.challenge_over(conn.member))

    def answer(self, conn, frm, accept, now):
        ch = self.challenges.get(frm)
        if not ch or ch["to"] != getattr(conn, "member", None):
            return
        del self.challenges[frm]
        challenger = self.find_member(frm)
        if challenger is None or challenger not in self.lobby:
            return
        if not accept:
            challenger.send(protocol.declined(self.member_name(conn), "no"))
            return
        self.start_duel(challenger, conn, now)

    def seek(self, conn, now, on=True):
        if conn in self.seeking:
            self.seeking.remove(conn)
        if not on:
            return
        other = next((c for c in self.seeking if not c.closed and c in self.lobby), None)
        if other:
            self.seeking.remove(other)
            self.start_duel(other, conn, now)       # кто раньше начал искать — синий
        else:
            self.seeking.append(conn)

    def start_duel(self, a, b, now):
        """Партия двоих из лобби: комната, a — синий, b — красный, фаза выбора героя."""
        room = self.create_room(self.member_name(a))
        if room is None:
            for c in (a, b):
                c.send(protocol.full("rooms"))
            return
        room.duel = True
        for c in (a, b):
            self.leave_lobby(c)
            room.seat(c, {"role": "player", "name": self.member_name(c)}, now)
        self.log(f"партия: «{self.member_name(a)}» против «{self.member_name(b)}» (комната {room.id})")
        self.push_lobby()

    def team_game(self, conn, now):
        """2×2 из лобби: комната на четверых, создатель — синий ведущий. Остальные входят из списка партий,
        на пустые места игроки комнаты ставят ботов."""
        room = self.create_room(self.member_name(conn), mode="2v2")
        if room is None:
            conn.send(protocol.full("rooms"))
            return
        self.leave_lobby(conn)
        room.seat(conn, {"role": "player", "name": self.member_name(conn)}, now)
        self.log(f"«{self.member_name(conn)}» открыл партию 2×2 (комната {room.id})")
        self.push_lobby()

    def play_room(self, conn, now, mode="1v1"):
        """Своя комната игрока (openspec one-room-per-player): создать (1×1, игрок на синем) и посадить.
        Комната — внутреннее понятие: режим и места дальше меняет room_setup. None — комнат нет (full)."""
        room = self.create_room(self.member_name(conn), mode=mode)
        if room is None:
            conn.send(protocol.full("rooms"))
            return None
        room.open = False                     # своя: в списке партий — только идущая партия
        self.leave_lobby(conn)
        room.seat(conn, {"role": "player", "name": self.member_name(conn)}, now)
        room.send_seats(conn)
        self.push_lobby()
        return room

    def bot_game(self, conn, now, level=None):
        room = self.create_room(self.member_name(conn), bot_level=self.normalize_bot_level(level))
        if room is None:
            conn.send(protocol.full("rooms"))
            return
        room.duel = True
        room.open = False                     # своя игра с ботом: чужие не входят
        self.leave_lobby(conn)
        room.seat(conn, {"role": "player", "name": self.member_name(conn)}, now)
        for x in room.seats.values():         # соперник — бот на свободном месте
            if x.free:
                x.bot = True
        self.push_lobby()

    def leave_lobby(self, conn):
        """Соединение уходит из лобби в комнату: снять поиск и вызовы."""
        if conn in self.seeking:
            self.seeking.remove(conn)
        mid = getattr(conn, "member", None)
        if mid is not None:
            self.drop_challenges(mid)
        if conn in self.lobby:
            self.lobby.remove(conn)
        conn.in_room = True

    def create_room(self, name="", mode="1v1", bot_level="normal"):
        if len(self.rooms) >= MAX_ROOMS:
            return None
        room = Room(self.next_room, name=name, bot=self.bot, clock=self.clock, log=self.log,
                    record=self.record_match if self.records else None, replays=self.dump_dir, mode=mode,
                    bot_level=self.normalize_bot_level(bot_level), bot_levels=self.bot_levels,      # список — живой: новые сети видны и в уже открытых комнатах
                    bots_dir=self.bots_dir)
        room.slot = self.match_slot           # предел партий разом (--max-matches); 0 — без предела
        room.dev_tools = self.dev_tools       # полная консоль
        room.open = True                      # старые пути (join, create, вызов) — открытая, как раньше;
        self.rooms[room.id] = room            # своя комната (play) и игра с ботом закрывают её сами
        self.next_room += 1
        self.log(f"комната {room.id} создана")
        return room

    def quick_room(self, role):
        """Комната для join без номера: игроку — первая со свободным местом (иначе новая),
        зрителю — первая с игроками."""
        rooms = sorted(self.rooms.values(), key=lambda r: r.id)
        if role == "spectator":
            return next(iter(rooms), None)
        free = [r for r in rooms if r.open_seat() and r.listed()]     # чужая своя комната — только открытая
        # сначала — комнаты в лобби (там ждут), потом — где можно сменить бота
        return next((r for r in free if r.phase == "lobby"), None) or next(iter(free), None) \
            or self.create_room()

    # ------------------------------------------------------------------ запросы вне комнат

    def to_room(self, conn, msgs, i):
        """Соединение ушло в комнату на сообщении i: остальное из той же пачки (например, room_setup сразу за
        play) читает уже комната."""
        conn.unread(msgs[i + 1:])
        return "room"

    def handle(self, conn, now):
        """Запросы соединения вне комнат. Возвращает: "room" — ушло в комнату, "lobby" — в лобби
        (смотрит список), None — ещё ничего не решено."""
        where = None
        msgs = conn.recv()
        for i, msg in enumerate(msgs):
            kind = protocol.kind(msg)
            if kind == "hello":                   # клиент просит протокол v2 (тонкий клиент)
                if msg.get("proto") == 2:
                    conn.proto2 = True
                    conn.send(protocol.hello2(self.name, self.version, self.features(), self.content,
                                              self.content_url, self.content_port))
            elif kind == "replay_open":           # протокол v2: смотреть повтор комнатой повтора
                if self.open_replay(conn, msg):
                    return self.to_room(conn, msgs, i)
                where = where or "lobby"
            elif kind == "adventure_open":        # приключение: уровень одного игрока (duel/adventure.py)
                if self.open_adventure(conn, msg):
                    return self.to_room(conn, msgs, i)
                where = where or "lobby"
            elif kind == "scenario_open":         # протокол v2: обучение комнатой-сценарием
                if self.open_scenario(conn, msg):
                    return self.to_room(conn, msgs, i)
                where = where or "lobby"
            elif kind == "rooms":
                where = "lobby"
                self.send_rooms([conn])
            elif kind == "compress":              # игра просит сжатый поток (снимки ~в 30 раз меньше)
                conn.start_compress()
            elif kind == "crash":                 # отчёт о падении игры (игрок разрешил отправлять)
                self.save_crash_report(conn, msg)
            elif kind == "lobby":
                where = "lobby"
                v = msg.get("version")
                if isinstance(v, str) and getattr(conn, "version", None) is None:
                    conn.version = v[:20]
                    newer = version_tuple(v) and version_tuple(self.version) and version_tuple(v) > version_tuple(self.version)
                    self.log(f"{conn.addr[0]}: игра v{conn.version}" + (" — новее сервера, обновите сервер" if newer else ""))
                name = msg.get("name")
                self.ensure_member(conn, name if isinstance(name, str) else "")
                if conn not in self.lobby:        # сразу участник лобби: следом могут прийти seek, challenge
                    self.lobby.append(conn)
                self.push_lobby([conn])
                if self.lobby_chat_on:
                    conn.send(protocol.lobby_chat_log(self.lobby_chat_log))
            elif kind == "ping":                  # пинг и в лобби: клиент без ответа 3 с считает связь оборванной
                if isinstance(msg.get("t"), (int, float)):
                    conn.send(protocol.pong(msg["t"]))
            elif kind == "recent" and getattr(conn, "member", None) is not None:
                where = where or "lobby"      # «Последние игры»: список сетевых партий сервера
                self.in_background(conn, self.recent_messages)   # читает диск — не здесь; частями
            elif kind == "recent_get" and getattr(conn, "member", None) is not None:
                where = where or "lobby"
                name = msg.get("id")
                self.in_background(conn, lambda: self.recent_game_parts(name))
            elif kind == "admin_bots" and getattr(conn, "member", None) is not None:
                where = where or "lobby"
                if self.is_admin_conn(conn):
                    self.send_bots(conn)
                else:
                    self.bot_error(conn, "admin")
            elif kind == "bot_upload":
                where = where or "lobby"
                self.bot_upload(conn, msg)
            elif kind == "bot_delete":
                where = where or "lobby"
                self.bot_delete(conn, msg)
            elif kind == "lobby_chat" and getattr(conn, "member", None) is not None:
                where = where or "lobby"
                if conn in self.lobby and self.lobby_chat_on:
                    self.lobby_chat(conn, msg.get("text"), now)
            elif kind == "challenge" and getattr(conn, "member", None) is not None:
                where = where or "lobby"
                if conn in self.lobby:
                    self.challenge(conn, msg.get("to"))
            elif kind == "cancel":
                where = where or "lobby"
                self.cancel_challenge(conn)
            elif kind == "answer":
                where = where or "lobby"
                if conn in self.lobby:
                    self.answer(conn, protocol.number(msg.get("from")), bool(msg.get("accept")), now)
                    if getattr(conn, "in_room", False):
                        return self.to_room(conn, msgs, i)
            elif kind in ("seek", "unseek") and getattr(conn, "member", None) is not None:
                where = where or "lobby"
                if conn in self.lobby:
                    self.seek(conn, now, kind == "seek")
                    if getattr(conn, "in_room", False):
                        return self.to_room(conn, msgs, i)
            elif kind == "team_game" and getattr(conn, "member", None) is not None:
                where = where or "lobby"
                if conn in self.lobby:
                    self.team_game(conn, now)
                    return self.to_room(conn, msgs, i)
            elif kind == "play" and getattr(conn, "member", None) is not None:
                where = where or "lobby"          # «Играть»: своя комната (1×1, игрок на синем), см. play_room
                if conn in self.lobby and self.play_room(conn, now) is not None:
                    return self.to_room(conn, msgs, i)
            elif kind == "bot_game" and getattr(conn, "member", None) is not None:
                where = where or "lobby"
                if conn in self.lobby:
                    self.bot_game(conn, now, msg.get("level"))
                    return self.to_room(conn, msgs, i)
            elif kind == "wait":              # «Как войти?»: человек выбирает — не закрывать по JOIN_WAIT
                where = where or "lobby"
            elif kind in ("register", "login", "resume", "logout"):
                where = where or "lobby"
                self.auth(conn, kind, msg)
            elif kind == "create":
                self.ensure_member(conn, msg.get("name") if isinstance(msg.get("name"), str) and msg.get("name") else None)
                msg["name"] = self.player_name(conn, msg.get("name"))
                room = self.create_room(msg["name"])
                if room is None:
                    conn.send(protocol.full("rooms"))
                    where = "lobby"
                    continue
                room.seat(conn, {"role": "player", "name": msg.get("name"), "seats": msg.get("seats")}, now)
                self.leave_lobby(conn)
                return self.to_room(conn, msgs, i)
            elif kind == "join":
                self.ensure_member(conn, msg.get("name") if isinstance(msg.get("name"), str) and msg.get("name") else None)
                msg["name"] = self.player_name(conn, msg.get("name") or getattr(conn, "wanted_name", ""))
                role = "spectator" if msg.get("role") == "spectator" else "player"
                rid = msg.get("room")
                token = msg.get("token")
                mine = next((r for r in self.rooms.values()
                             if token and any(s.token == token for s in r.seats.values())), None)
                if rid is None and mine is not None:
                    room = mine               # возврат на своё место по ключу
                elif rid is None:
                    room = self.quick_room(role)
                else:
                    room = self.rooms.get(protocol.number(rid))
                if room is None:
                    conn.send(protocol.noroom() if rid is not None else protocol.full())
                    where = "lobby"
                    continue
                if role == "player" and room is not mine and not room.open:
                    conn.send(protocol.full())    # чужая своя комната закрыта: только зрителем (в партии)
                    where = "lobby"
                    continue
                if room.seat(conn, msg, now):
                    self.leave_lobby(conn)
                    return self.to_room(conn, msgs, i)
                where = "lobby"       # мест нет — остаётся в лобби, может войти зрителем
            elif kind == "seat_check":        # новый запуск: есть ли незаконченная партия на этом ключе
                where = where or "lobby"
                self.seat_check(conn, msg.get("token"))
            elif kind == "seat_abandon":      # «Продолжить?» — «Нет»: место освободить, партию — закрыть
                where = where or "lobby"
                self.seat_abandon(msg.get("token"))
            elif kind == "leave":
                conn.close()
                return None
        return where

    def held_room(self, token):
        """(комната, место), где место с ключом token ждёт отошедшего игрока, или (None, None)."""
        if not isinstance(token, str) or not token:
            return None, None
        for room in self.rooms.values():
            pid = room.held_seat(token)
            if pid is not None:
                return room, pid
        return None, None

    def seat_check(self, conn, token):
        room, _ = self.held_room(token)
        if room is not None:
            conn.send(protocol.seat_held(room.id))
            return
        why = self.gone_seats.pop(token, (None,))[0] if isinstance(token, str) else None
        conn.send(protocol.seat_gone(why))

    def seat_abandon(self, token):
        room, pid = self.held_room(token)
        if room is not None:
            room.free_seat(pid, "вышел")

    # ------------------------------------------------------------------ имена и аккаунты

    def player_name(self, conn, name):
        """Имя в комнате: у вошедшего — имя аккаунта; у гостя — своё, а если оно занято аккаунтом —
        с пометкой «(гость)»."""
        if conn.user:
            return conn.user
        name = clean_name(name)
        if name and self.accounts.taken(name):
            return (name[:8] + " (гость)").strip()
        return name

    def auth(self, conn, kind, msg):
        """Вход, регистрация, вход по ключу, выход. Ответ — {"type": "auth", …}."""
        if kind == "logout":
            if isinstance(msg.get("token"), str):
                self.accounts.logout(msg["token"])
            conn.user = None
            conn.send(protocol.auth_logout())
            return
        ip = conn.addr[0]
        now = self.clock()
        fails = [t for t in self.fails.get(ip, []) if now - t < FAIL_WINDOW]
        self.fails[ip] = fails
        if kind != "resume" and len(fails) >= MAX_FAILS:
            conn.send(protocol.auth_fail("wait"))
            return
        if kind == "register":                # новые аккаунты с одного адреса — не чаще MAX_REGS в час
            regs = [t for t in self.regs.get(ip, []) if now - t < REG_WINDOW]
            self.regs[ip] = regs
            if len(regs) >= MAX_REGS:
                conn.send(protocol.auth_fail("wait"))
                self.log(f"{ip}: слишком много новых аккаунтов — отказ")
                return
        try:
            if kind == "resume":
                user = self.accounts.resume(msg.get("token"))
                if user is None:
                    raise AuthError("expired")
                token = msg["token"]
            else:
                name, password = msg.get("name"), msg.get("password")
                if not isinstance(name, str) or not isinstance(password, str) or len(password) > 200:
                    raise AuthError("bad")
                token = (self.accounts.register if kind == "register" else self.accounts.login)(name, password)
                user = self.accounts.resume(token)
        except AuthError as e:
            if kind == "login" and e.why == "bad":
                fails.append(now)
            conn.send(protocol.auth_fail(e.why))
            return
        conn.user = user
        if kind == "register":
            self.regs.setdefault(ip, []).append(now)
        conn.send(protocol.auth_ok(user, token, self.accounts.is_admin(user)))
        self.log(f"{ip}: вошёл «{user}»" + (" (новый аккаунт)" if kind == "register" else ""))
