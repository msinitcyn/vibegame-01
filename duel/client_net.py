"""Сетевая партия у клиента: кадр сети, переподключение, вход в партию и выход,
выбор героя и готовность по сети.

A11-2e, часть 1: это объект `NetClient`, а не примесь `Game`. Состояние сети, переподключения и
журнала — поля объекта; зависимости — `NetContext`: стабильные объекты напрямую, чужие действия —
колбэками. `Game` держит `net_client` и пересылает прежние точки входа тонкими делегатами."""
import time

import pygame


from .logs import log
from .commands import Command
from .config import PING_EVERY
from .i18n import t
from .interp import Playback
from .match import STEP
from .net import Reconnect, error_key
from .pick import pool_of
from .pick_control import NetPick
from .platform import WEB, page_hidden
from .wire import NETWORK_FIELDS, encode_command

JOURNAL_KEEP = 60                     # событий связи в журнале (≈ последние пять минут)
JOURNAL_EVERY = 5.0                   # раз в столько секунд — пинг, снимки, FPS в журнал
FRAME_STALL = 1.0                     # кадра не было дольше — в журнал (вкладка в фоне, тормоза)
from .client_common import MAX_STEPS_PER_FRAME, GO_FLASH, SILENCE, RECONNECT_FOR, RECONNECT_EVERY, PLAYER_IDS


class NetContext:
    """Узкий API приложения для сетевого клиента (A11-2e, часть 1)."""

    def __init__(self, app, session, net_session, play_view, chat, held, screen_stack,
                 aim_for, axis, pad_held, walk_move, reach_for, player_name, restart,
                 tick_popups, handle_events, show_lobby, open_join, saved_account,
                 sync_menu, pick_pool, account_user, reset_pick_spell):
        self.app = app
        self.session = session
        self.net_session = net_session
        self.play_view = play_view
        self.chat = chat
        self.held = held
        self.screen_stack = screen_stack
        self.aim_for = aim_for
        self.axis = axis
        self.pad_held = pad_held
        self.walk_move = walk_move
        self.reach_for = reach_for
        self.player_name = player_name
        self.restart = restart
        self.tick_popups = tick_popups
        self.handle_events = handle_events
        self.show_lobby = show_lobby
        self.open_join = open_join
        self.saved_account = saved_account
        self.sync_menu = sync_menu
        self.pick_pool = pick_pool
        self.account_user = account_user
        self.reset_pick_spell = reset_pick_spell


class NetClient:
    """Сетевая партия у клиента: кадр, команды, переподключение, выбор героев и вход/выход."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.ping = None              # пинг до сервера, мс (сглаженный)
        self.arrivals = []            # когда пришли последние снимки
        self.stats = {}               # статистика связи игроков от сервера: {цвет: {...}}
        self.ping_next = 0.0
        self.captains = {}
        self.mode = "1v1"
        self.heard = time.monotonic()
        self.log = []                 # журнал связи (разрывы: что видел клиент)
        self.log_t0 = time.monotonic()
        self.log_next = 0.0
        self.lost_why = ""
        self.lost_at = time.monotonic()
        self.page_hidden = False
        self.frame_at = time.monotonic()
        self.next_try = 0.0
        self.reconnect_tries = 0
        self.reconnecting = None
        self.pick_focus = None
        self._pick_ctl = None
        self._pool_sent = False
        self.playback = None

    def frame(self, dt):
        """Сетевой клиент: команды своего мага на сервер (60 раз в секунду), снимки и события
        с сервера. Обе раскладки клавиатуры управляют своим магом.
        Обрыв — пытаемся вернуться на своё место. False — сетевая игра закончилась (причина в net_end)."""
        now = time.monotonic()
        if self.ctx.net_session.reconnect_until is not None:
            return self.try_reconnect(now, dt)
        self.send_commands(dt)
        if now >= self.ping_next:                 # пинг и своя статистика связи — серверу (раздаст обоим)
            self.ping_next = now + PING_EVERY
            self.ctx.net_session.net.send({"type": "ping", "t": now, "stats": self.my_stats(now)})
        for msg in self.ctx.net_session.net.recv():
            self.heard = now
            going_on = self.on_message(msg, now)
            if going_on is not None:
                return going_on
        self.show_playback(dt)
        self.journal_tick(now)
        if self.ctx.net_session.net.closed or now - self.heard > SILENCE:
            why = ("закрыто " + str(getattr(self.ctx.net_session.net, "close_info", "") or "сервером или сетью")) if self.ctx.net_session.net.closed \
                else f"тишина {now - self.heard:.1f} с"
            self.journal("связь потеряна", why)
            self.lost_why = why
            self.lost_at = now
            self.reconnect_tries = 0
            self.reconnecting = None
            self.ctx.net_session.net.close()
            self.ctx.net_session.reconnect_until = now + RECONNECT_FOR
            self.next_try = now
        return True

    def send_commands(self, dt):
        """Такты по 1/60 с: на каждый — команда своего мага (в меню, чате, разминке — пустая, связь жива)."""
        self.ctx.play_view.time_acc += dt
        steps = 0
        while self.ctx.play_view.time_acc >= STEP and steps < MAX_STEPS_PER_FRAME:
            self.ctx.play_view.time_acc -= STEP
            steps += 1
            if self.watching:             # зритель ничего не шлёт
                self.ctx.play_view.pending = self.pending()
                continue
            in_menu = self.ctx.session.paused or self.ctx.screen_stack.name != "play"           # пауза или ушёл в меню (настройки, справка)
            if not self.ctx.net_session.warmup and in_menu != self.ctx.net_session.menu_sent:    # открыл/закрыл меню — серверу (сопернику видно)
                self.ctx.net_session.menu_sent = in_menu
                self.ctx.net_session.net.send({"type": "menu", "open": in_menu})
            if self.ctx.net_session.warmup or in_menu or self.ctx.chat.typing:   # разминка, меню, чат: пустые команды (связь жива)
                if in_menu:
                    self.ctx.play_view.pending = self.pending()
                self.ctx.net_session.net.send({"type": "cmd", **encode_command(Command(move=(0, 0)), ("move",))})
                continue
            self.ctx.net_session.net.send(self.command_message())
        if steps == MAX_STEPS_PER_FRAME:
            self.ctx.play_view.time_acc = 0.0

    def pending(self):
        """Пустые нажатия по сети: обе раскладки (ведут своего мага) и сам свой маг (в 2×2 — может быть напарником)."""
        return {pid: Command() for pid in dict.fromkeys([*PLAYER_IDS, *([self.ctx.net_session.me] if self.ctx.net_session.me else [])])}

    def command_message(self):
        """Команда своего мага за такт: обе раскладки клавиатуры и геймпад вместе."""
        held = self.ctx.held | self.ctx.pad_held()
        dx = dy = 0
        fire = melee = burn = False
        slot = None
        for pid in self.pending():            # обе раскладки и свой маг (2×2: геймпад — у blue2/red2)
            p = self.ctx.play_view.pending.get(pid) or Command()
            ax, ay = self.ctx.axis(pid, held)
            dx, dy = dx + ax, dy + ay
            fire, melee, burn = fire or p.fire, melee or p.melee, burn or p.burn
            slot = p.use_slot if p.use_slot is not None else slot
        pick = (self.ctx.play_view.pending.get(self.ctx.net_session.me) or Command()).pick
        swap = (self.ctx.play_view.pending.get(self.ctx.net_session.me) or Command()).swap
        self.ctx.play_view.pending = self.pending()
        move = self.ctx.walk_move(self.ctx.net_session.me, (max(-1, min(1, dx)), max(-1, min(1, dy))))
        command = Command(move=move, fire=fire, melee=melee, burn=burn, use_slot=slot,
                          aim=self.ctx.aim_for(self.ctx.net_session.me, move), reach=self.ctx.reach_for(self.ctx.net_session.me),
                          pick=pick, swap=swap)
        msg = encode_command(command, NETWORK_FIELDS)
        msg["type"] = "cmd"
        return msg

    def on_message(self, msg, now):
        """Сообщение сервера. None — играем дальше; True/False — net_frame сразу возвращает это."""
        kind = msg.get("type")
        if kind == "pong":
            sent = msg.get("t")
            if isinstance(sent, (int, float)) and not isinstance(sent, bool) and sent <= now:
                rtt = (now - sent) * 1000
                self.ping = rtt if self.ping is None else self.ping * 0.7 + rtt * 0.3
        elif kind == "state":
            self.on_state(msg, now)
        elif kind == "chat":
            self.ctx.chat.received(msg)
        elif kind == "seat" and isinstance(msg.get("you"), str):   # 2×2: пересел на другое место
            self.ctx.net_session.me, self.ctx.net_session.net_token = msg["you"], msg.get("token") or self.ctx.net_session.net_token
        elif kind == "bye":
            self.ctx.net_session.net_end = "net.host_left"
            return False
        elif kind == "room_closed":       # соперник ушёл — все в лобби сервера
            conn = self.ctx.net_session.net
            self.ctx.net_session.net, self.ctx.net_session.me = None, None
            self.ctx.net_session.net_waiting = False
            self.ctx.restart()
            pygame.display.set_caption(t("title"))
            self.ctx.show_lobby(conn, self.ctx.net_session.net_addr, self.ctx.net_session.lobby_server, resume=False,
                            notice=t("lobby.closed." + str(msg.get("why"))))
            return True
        return None

    def on_state(self, msg, now):
        """Снимок сервера: места, отсчёт, пауза, меню, статистика — в поля клиента; снимок — в плавный показ."""
        self.arrivals.append(now)
        self.arrivals = self.arrivals[-90:]
        stats = msg.get("stats")
        self.stats = stats if isinstance(stats, dict) else {}
        self.ctx.net_session.net_seats = msg.get("seats") or {}
        self.ctx.net_session.net_spectators = int(msg.get("spectators") or 0)
        self.mode = "2v2" if msg.get("mode") == "2v2" else "1v1"
        self.ctx.net_session.net_test_mode = bool(msg.get("test_mode"))
        self.ctx.net_session.net_pick = msg.get("pick") if isinstance(msg.get("pick"), dict) else None
        self.sync_pool()
        self.ctx.net_session.net_bot_level = msg.get("bot_level") if isinstance(msg.get("bot_level"), str) else "normal"
        levels = [x for x in msg.get("bots") or [] if isinstance(x, str)]
        self.ctx.net_session.net_bot_levels = levels or ["easy", "normal", "hard"]
        caps = msg.get("captains")
        self.captains = caps if isinstance(caps, dict) else {}
        left = msg.get("countdown") or 0
        left = float(left) if isinstance(left, (int, float)) and not isinstance(left, bool) else 0.0
        if self.ctx.net_session.net_countdown > 0 and left <= 0:
            self.ctx.play_view.go_flash = GO_FLASH      # отсчёт сервера кончился — «В бой!»
        self.ctx.net_session.net_countdown = left
        self.ctx.net_session.net_phase = msg.get("phase", "play")
        self.ctx.net_session.net_paused = bool(msg.get("paused"))
        hold = msg.get("hold")
        self.ctx.net_session.net_hold = hold if isinstance(hold, str) and hold in self.ctx.net_session.net_seats else None
        self.ctx.net_session.net_menus = msg.get("menus") if isinstance(msg.get("menus"), dict) else {}
        self.ctx.net_session.net_pauses = msg.get("pauses") if isinstance(msg.get("pauses"), dict) else {}
        self.ctx.net_session.net_can_hold = msg.get("can_hold") if isinstance(msg.get("can_hold"), dict) else {}
        self.playback.push(msg["tick"], msg["snap"], msg["events"], msg.get("waiting", False),
                           msg.get("game", 0))

    def stats_reset(self):
        self.ping = None          # пинг до сервера, мс (сглаженный)
        self.arrivals = []        # когда пришли последние снимки
        self.stats = {}           # статистика связи игроков от сервера: {цвет: {...}}
        self.ping_next = 0.0

    def my_stats(self, now=None):
        """Своя статистика связи: пинг, снимков в секунду, джиттер (разброс прихода снимков), буфер, FPS."""
        now = time.monotonic() if now is None else now
        recent = [a for a in self.arrivals if now - a <= 2.0]
        rate = len(recent) / 2.0 if recent else 0.0
        gaps = [b - a for a, b in zip(self.arrivals[-31:], self.arrivals[-30:])]
        mean = sum(gaps) / len(gaps) if gaps else 0.0
        jitter = (sum(abs(g - mean) for g in gaps) / len(gaps) * 1000) if gaps else 0.0
        return {"ping": round(self.ping) if self.ping is not None else None, "rate": round(rate, 1),
                "jitter": round(jitter, 1), "buf": len(self.playback.buf) if self.playback else 0,
                "fps": round(self.ctx.app.clock.get_fps())}

    # ------------------------------------------------------------------ журнал связи (разрывы: что видел клиент)

    def journal(self, event, detail=""):
        """Событие связи — в журнал (последние JOURNAL_KEEP); после возврата журнал уходит серверу."""
        j = self.log
        j.append([round(time.monotonic() - self.log_t0, 1), event, str(detail)[:200]])
        del j[:-JOURNAL_KEEP]

    def journal_tick(self, now):
        """Раз в JOURNAL_EVERY с — пинг, снимков/с, джиттер, FPS; вкладка браузера ушла в фон — тоже событие
        (браузер усыпляет фоновые вкладки — частая причина разрыва)."""
        if now >= self.log_next:
            self.log_next = now + JOURNAL_EVERY
            st = self.my_stats(now)
            self.journal("связь", f"пинг {st['ping']}, снимков {st['rate']}/с, джиттер {st['jitter']}, fps {st['fps']}")
        hidden = page_hidden()
        if hidden != self.page_hidden:
            self.page_hidden = hidden
            self.journal("вкладка скрыта" if hidden else "вкладка снова видна")
        gap = now - self.frame_at
        self.frame_at = now
        if gap > FRAME_STALL:                     # игра стояла (вкладка в фоне, компьютер тормозил)
            self.journal("кадра не было", f"{gap:.1f} с")

    def send_report(self):
        """После возврата — журнал серверу (сервер кладёт в logs/net-reports/ и пишет строку в лог)."""
        if self.ctx.net_session.net is None:
            return
        from .logs import version
        self.ctx.net_session.net.send({"type": "net_report", "why": self.lost_why, "client": "web" if WEB else "desktop",
                       "version": version(), "away": round(time.monotonic() - self.lost_at, 1),
                       "tries": self.reconnect_tries, "journal": list(self.log)})

    def show_playback(self, dt):
        snap, events, waiting = self.playback.advance(dt)
        if snap is not None:
            self.ctx.net_session.net_waiting = waiting
            if not self.ctx.net_session.warmup:           # в разминке на экране — свой матч
                self.ctx.session.snap = snap
        if not self.ctx.net_session.warmup:
            self.ctx.handle_events([tuple(e) for e in events])
        self.ctx.tick_popups(dt)

    def try_reconnect(self, now, dt):
        """Связь потеряна: пробуем вернуться на своё место по ключу — по шагу за кадр (Reconnect: и в браузере,
        и без подвисаний). Сервер держит место RECONNECT_FOR секунд, партия на это время стоит на паузе."""
        self.show_playback(dt)        # картинка стоит на последнем снимке
        if now > self.ctx.net_session.reconnect_until:
            self.ctx.net_session.net_end = "net.lost"
            return False
        attempt = self.reconnecting
        if attempt is None:
            if now < self.next_try:
                return True
            self.next_try = now + RECONNECT_EVERY
            self.reconnect_tries = self.reconnect_tries + 1
            try:
                attempt = self.reconnecting = Reconnect(
                    self.ctx.net_session.net_addr, name=self.ctx.player_name(), token=self.ctx.net_session.net_token,
                    role="spectator" if self.watching else "player", room=self.ctx.net_session.net_room,
                    session=self.ctx.saved_account().get("token") if self.ctx.account_user() else None)
            except (ConnectionError, OSError) as e:
                self.journal("попытка не вышла", error_key(e) or str(e))
                return True
        try:
            done = attempt.step()
        except (ConnectionError, OSError) as e:
            self.reconnecting = None
            key = error_key(e)
            self.journal("попытка не вышла", key or str(e))
            if key in ("full", "proto", "noroom"):    # место или комнату уже отдали
                self.ctx.net_session.net_end = "net.lost"
                return False
            return True
        if done is None:
            return True
        conn, seat = done
        self.reconnecting = None
        self.ctx.net_session.net, self.ctx.net_session.me, self.ctx.net_session.net_token = conn, seat["you"], seat["token"]
        self.playback = Playback()
        self.heard = time.monotonic()
        self.journal("вернулся", f"попыток {self.reconnect_tries}, через {now - self.lost_at:.1f} с")
        self.send_report()
        self.ctx.net_session.reconnect_until = None
        return True

    @property
    def watching(self):
        """Сетевая игра без своего места — зритель."""
        return self.ctx.net_session.net is not None and self.ctx.net_session.me is None

    def pick_control(self):
        """Контроллер сетевого выбора героев (duel/pick_control.py): сессия — из state.pick сервера."""
        ctl = self._pick_ctl
        if ctl is None:
            ctl = self._pick_ctl = NetPick(lambda: self.ctx.net_session.net_pick, lambda: self.ctx.net_session.me,
                                               self.pick_send)
        return ctl

    def pick_send(self, msg):
        if self.ctx.net_session.net and self.ctx.net_session.reconnect_until is None and not self.watching:
            self.ctx.net_session.net.send(msg)

    def pick_side(self):
        """Сторона, за которую игрок действует клавишами: своя, а после Tab (□ на геймпаде) — бота, за которого
        он вправе выбирать (ещё раз Tab — снова своя)."""
        ses = self.pick_control().session
        me = self.ctx.net_session.me
        own = "blue" if (me or "").startswith("blue") else "red"
        focus = self.pick_focus
        if focus in ses.sides and focus != own and ses.sides[focus].bot and ses.can_act(me, focus):
            return focus
        return own

    def sync_pool(self):
        """Пул героев комнаты — по своей настройке (основные 6 или все 24): один раз за вход в комнату, если
        у комнаты другой. Разные настройки у игроков — побеждает последний вошедший."""
        pick = self.ctx.net_session.net_pick
        if not pick or self._pool_sent or self.watching or not self.ctx.net_session.me:
            return
        self._pool_sent = True
        want = self.ctx.pick_pool()
        if list(pick.get("pool") or ()) != list(pool_of(want)):
            self.pick_send({"type": "draft", "action": "pool", "pool": want})

    def pick_switch(self):
        """Tab: клавиши — то своей стороне, то стороне бота (если за него можно выбирать)."""
        ses = self.pick_control().session
        me = self.ctx.net_session.me
        cur = self.pick_side()
        bot = next((x for x in ses.sides if x != cur and ses.sides[x].bot and ses.can_act(me, x)), None)
        own = "blue" if (me or "").startswith("blue") else "red"
        self.pick_focus = bot if cur == own and bot else own

    def ready(self):
        return bool(self.ctx.net_session.net_seats.get(self.ctx.net_session.me, {}).get("ready"))

    def send_ready(self, ready):
        if self.ctx.net_session.net and self.ctx.net_session.reconnect_until is None and not self.watching:
            self.ctx.net_session.net.send({"type": "ready", "ready": ready})

    def enter(self, conn, seat, address=None):
        """Войти в комнату: соединение с сервером и место (seat: комната, цвет и ключ для возврата)."""
        log.info("сеть: вошёл в комнату %s как %s", seat.get("room") if isinstance(seat, dict) else seat,
                 seat.get("you") if isinstance(seat, dict) else "")
        self.ctx.restart()
        self.ctx.net_session.warmup, self.ctx.net_session.lobby_notice = False, None
        self.ctx.net_session.net_countdown = 0.0
        self.ctx.net_session.net, self.ctx.net_session.me = conn, seat["you"]
        self.ctx.net_session.net_addr, self.ctx.net_session.net_token, self.ctx.net_session.net_room = address, seat.get("token"), seat.get("room")
        self.ctx.net_session.net_seats, self.ctx.net_session.net_phase, self.ctx.net_session.net_paused = {}, "lobby", False
        self.ctx.net_session.net_test_mode = False
        self.ctx.reset_pick_spell()
        self.ctx.net_session.net_pick, self._pick_ctl, self.pick_focus = None, None, None
        self._pool_sent = False
        self.ctx.net_session.net_bot_level, self.ctx.net_session.net_bot_levels = "normal", ["easy", "normal", "hard"]
        self.ctx.net_session.net_hold, self.ctx.net_session.net_menus, self.ctx.net_session.net_pauses, self.ctx.net_session.net_can_hold = None, {}, {}, {}
        self.ctx.net_session.menu_sent = False
        self.ctx.chat.reset()
        self.stats_reset()
        self.ctx.net_session.net_spectators = 0
        self.ctx.net_session.reconnect_until = None
        self.heard = time.monotonic()
        self.log, self.log_t0, self.log_next = [], time.monotonic(), 0.0
        self.journal("вошёл", f"комната {seat.get('room')}, {'браузер' if WEB else 'настольная'}")
        self.playback = Playback()
        self.ctx.net_session.net_waiting = True
        self.ctx.screen_stack.replace("play")
        self.ctx.held.clear()
        who = t("net.spectator") if self.ctx.net_session.me is None else t("name." + self.ctx.net_session.me)
        pygame.display.set_caption(f"{t('title')} — {t('net.title_suffix', name=who)}")

    def leave_room(self):
        """Esc в комнате: выйти из неё и остаться на сервере — снова список комнат."""
        conn = self.ctx.net_session.net
        if conn is None or conn.closed or self.ctx.net_session.reconnect_until is not None:
            self.leave()              # связи нет — назад к серверам
            return
        conn.send({"type": "leave"})
        self.ctx.net_session.net, self.ctx.net_session.me = None, None
        self.ctx.net_session.net_waiting = False
        self.ctx.restart()
        pygame.display.set_caption(t("title"))
        self.ctx.show_lobby(conn, self.ctx.net_session.net_addr, self.ctx.net_session.lobby_server, resume=False)

    def leave(self, message=None, voluntary=True):
        """Уйти с сервера (или связь кончилась): закрыть соединение — экран серверов с причиной.
        Свой сервер продолжает работать."""
        if self.ctx.net_session.net or self.ctx.net_session.lobby_conn:
            log.info("сеть: вышел (%s)%s", message or "сам", "" if voluntary else ", обрыв")
        for conn in (self.ctx.net_session.net, self.ctx.net_session.lobby_conn):
            if conn:
                if voluntary and not conn.closed:
                    conn.send({"type": "leave"})
                    conn.flush()
                conn.close()
        self.ctx.net_session.net, self.ctx.net_session.lobby_conn, self.ctx.net_session.me = None, None, None
        self.ctx.net_session.warmup, self.ctx.net_session.lobby_notice = False, None
        self.ctx.net_session.incoming = self.ctx.net_session.outgoing = None
        self.ctx.net_session.seeking = False
        self.ctx.net_session.reconnect_until = None
        self.ctx.net_session.net_waiting = False
        self.ctx.net_session.toast = None
        pygame.display.set_caption(t("title"))
        self.ctx.restart()
        self.ctx.sync_menu()                      # в меню снова «Играть по сети» вместо «Вернуться» / «Отключиться»
        self.ctx.open_join(message)
