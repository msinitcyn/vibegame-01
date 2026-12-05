"""Сетевая партия у клиента: кадр сети, переподключение, вход в партию и выход,
выбор героя и готовность по сети.

Подмешивается в Game (duel/game.py); состояние — поля Game."""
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


class NetClientMixin:
    def net_frame(self, dt):
        """Сетевой клиент: команды своего мага на сервер (60 раз в секунду), снимки и события
        с сервера. Обе раскладки клавиатуры управляют своим магом.
        Обрыв — пытаемся вернуться на своё место. False — сетевая игра закончилась (причина в net_end)."""
        now = time.monotonic()
        if self.net_session.reconnect_until is not None:
            return self.try_reconnect(now, dt)
        self.send_commands(dt)
        if now >= self.ping_next:                 # пинг и своя статистика связи — серверу (раздаст обоим)
            self.ping_next = now + PING_EVERY
            self.net_session.net.send({"type": "ping", "t": now, "stats": self.my_net_stats(now)})
        for msg in self.net_session.net.recv():
            self.net_heard = now
            going_on = self.on_net_message(msg, now)
            if going_on is not None:
                return going_on
        self.show_playback(dt)
        self.net_journal_tick(now)
        if self.net_session.net.closed or now - self.net_heard > SILENCE:
            why = ("закрыто " + str(getattr(self.net_session.net, "close_info", "") or "сервером или сетью")) if self.net_session.net.closed \
                else f"тишина {now - self.net_heard:.1f} с"
            self.net_journal("связь потеряна", why)
            self.net_lost_why = why
            self.lost_at = now
            self.reconnect_tries = 0
            self.reconnecting = None
            self.net_session.net.close()
            self.net_session.reconnect_until = now + RECONNECT_FOR
            self.next_try = now
        return True

    def send_commands(self, dt):
        """Такты по 1/60 с: на каждый — команда своего мага (в меню, чате, разминке — пустая, связь жива)."""
        self.play_view.time_acc += dt
        steps = 0
        while self.play_view.time_acc >= STEP and steps < MAX_STEPS_PER_FRAME:
            self.play_view.time_acc -= STEP
            steps += 1
            if self.watching:             # зритель ничего не шлёт
                self.play_view.pending = self.net_pending()
                continue
            in_menu = self.session.paused or self.state != "play"           # пауза или ушёл в меню (настройки, справка)
            if not self.net_session.warmup and in_menu != self.net_session.menu_sent:    # открыл/закрыл меню — серверу (сопернику видно)
                self.net_session.menu_sent = in_menu
                self.net_session.net.send({"type": "menu", "open": in_menu})
            if self.net_session.warmup or in_menu or self.chat_typing:   # разминка, меню, чат: пустые команды (связь жива)
                if in_menu:
                    self.play_view.pending = self.net_pending()
                self.net_session.net.send({"type": "cmd", **encode_command(Command(move=(0, 0)), ("move",))})
                continue
            self.net_session.net.send(self.command_message())
        if steps == MAX_STEPS_PER_FRAME:
            self.play_view.time_acc = 0.0

    def net_pending(self):
        """Пустые нажатия по сети: обе раскладки (ведут своего мага) и сам свой маг (в 2×2 — может быть напарником)."""
        return {pid: Command() for pid in dict.fromkeys([*PLAYER_IDS, *([self.net_session.me] if self.net_session.me else [])])}

    def command_message(self):
        """Команда своего мага за такт: обе раскладки клавиатуры и геймпад вместе."""
        held = self.held | self.pad_held()
        dx = dy = 0
        fire = melee = False
        slot = None
        for pid in self.net_pending():            # обе раскладки и свой маг (2×2: геймпад — у blue2/red2)
            p = self.play_view.pending.get(pid) or Command()
            ax, ay = self.axis(pid, held)
            dx, dy = dx + ax, dy + ay
            fire, melee = fire or p.fire, melee or p.melee
            slot = p.use_slot if p.use_slot is not None else slot
        pick = (self.play_view.pending.get(self.net_session.me) or Command()).pick
        swap = (self.play_view.pending.get(self.net_session.me) or Command()).swap
        self.play_view.pending = self.net_pending()
        move = self.walk_move(self.net_session.me, (max(-1, min(1, dx)), max(-1, min(1, dy))))
        command = Command(move=move, fire=fire, melee=melee, use_slot=slot,
                          aim=self.aim_for(self.net_session.me, move), reach=self.reach_for(self.net_session.me),
                          pick=pick, swap=swap)
        msg = encode_command(command, NETWORK_FIELDS)
        msg["type"] = "cmd"
        return msg

    def on_net_message(self, msg, now):
        """Сообщение сервера. None — играем дальше; True/False — net_frame сразу возвращает это."""
        kind = msg.get("type")
        if kind == "pong":
            sent = msg.get("t")
            if isinstance(sent, (int, float)) and not isinstance(sent, bool) and sent <= now:
                rtt = (now - sent) * 1000
                self.net_ping = rtt if self.net_ping is None else self.net_ping * 0.7 + rtt * 0.3
        elif kind == "state":
            self.on_state(msg, now)
        elif kind == "chat":
            self.chat_received(msg)
        elif kind == "seat" and isinstance(msg.get("you"), str):   # 2×2: пересел на другое место
            self.net_session.me, self.net_session.net_token = msg["you"], msg.get("token") or self.net_session.net_token
        elif kind == "bye":
            self.net_session.net_end = "net.host_left"
            return False
        elif kind == "room_closed":       # соперник ушёл — все в лобби сервера
            conn = self.net_session.net
            self.net_session.net, self.net_session.me = None, None
            self.net_session.net_waiting = False
            self.restart()
            pygame.display.set_caption(t("title"))
            self.show_lobby(conn, self.net_session.net_addr, self.net_session.lobby_server, resume=False,
                            notice=t("lobby.closed." + str(msg.get("why"))))
            return True
        return None

    def on_state(self, msg, now):
        """Снимок сервера: места, отсчёт, пауза, меню, статистика — в поля клиента; снимок — в плавный показ."""
        self.net_arrivals.append(now)
        self.net_arrivals = self.net_arrivals[-90:]
        stats = msg.get("stats")
        self.net_stats = stats if isinstance(stats, dict) else {}
        self.net_session.net_seats = msg.get("seats") or {}
        self.net_session.net_spectators = int(msg.get("spectators") or 0)
        self.net_mode = "2v2" if msg.get("mode") == "2v2" else "1v1"
        self.net_session.net_test_mode = bool(msg.get("test_mode"))
        self.net_session.net_pick = msg.get("pick") if isinstance(msg.get("pick"), dict) else None
        self.net_pick_pool()
        self.net_session.net_bot_level = msg.get("bot_level") if isinstance(msg.get("bot_level"), str) else "normal"
        levels = [x for x in msg.get("bots") or [] if isinstance(x, str)]
        self.net_session.net_bot_levels = levels or ["easy", "normal", "hard"]
        caps = msg.get("captains")
        self.net_captains = caps if isinstance(caps, dict) else {}
        left = msg.get("countdown") or 0
        left = float(left) if isinstance(left, (int, float)) and not isinstance(left, bool) else 0.0
        if self.net_session.net_countdown > 0 and left <= 0:
            self.play_view.go_flash = GO_FLASH      # отсчёт сервера кончился — «В бой!»
        self.net_session.net_countdown = left
        self.net_session.net_phase = msg.get("phase", "play")
        self.net_session.net_paused = bool(msg.get("paused"))
        hold = msg.get("hold")
        self.net_session.net_hold = hold if isinstance(hold, str) and hold in self.net_session.net_seats else None
        self.net_session.net_menus = msg.get("menus") if isinstance(msg.get("menus"), dict) else {}
        self.net_session.net_pauses = msg.get("pauses") if isinstance(msg.get("pauses"), dict) else {}
        self.net_session.net_can_hold = msg.get("can_hold") if isinstance(msg.get("can_hold"), dict) else {}
        self.playback.push(msg["tick"], msg["snap"], msg["events"], msg.get("waiting", False),
                           msg.get("game", 0))

    def net_stats_reset(self):
        self.net_ping = None          # пинг до сервера, мс (сглаженный)
        self.net_arrivals = []        # когда пришли последние снимки
        self.net_stats = {}           # статистика связи игроков от сервера: {цвет: {...}}
        self.ping_next = 0.0

    def my_net_stats(self, now=None):
        """Своя статистика связи: пинг, снимков в секунду, джиттер (разброс прихода снимков), буфер, FPS."""
        now = time.monotonic() if now is None else now
        recent = [a for a in self.net_arrivals if now - a <= 2.0]
        rate = len(recent) / 2.0 if recent else 0.0
        gaps = [b - a for a, b in zip(self.net_arrivals[-31:], self.net_arrivals[-30:])]
        mean = sum(gaps) / len(gaps) if gaps else 0.0
        jitter = (sum(abs(g - mean) for g in gaps) / len(gaps) * 1000) if gaps else 0.0
        return {"ping": round(self.net_ping) if self.net_ping is not None else None, "rate": round(rate, 1),
                "jitter": round(jitter, 1), "buf": len(self.playback.buf) if getattr(self, "playback", None) else 0,
                "fps": round(self.app.clock.get_fps())}

    # ------------------------------------------------------------------ журнал связи (разрывы: что видел клиент)

    def net_journal(self, event, detail=""):
        """Событие связи — в журнал (последние JOURNAL_KEEP); после возврата журнал уходит серверу."""
        j = self.__dict__.setdefault("net_log", [])
        j.append([round(time.monotonic() - self.net_log_t0, 1), event, str(detail)[:200]])
        del j[:-JOURNAL_KEEP]

    def net_journal_tick(self, now):
        """Раз в JOURNAL_EVERY с — пинг, снимков/с, джиттер, FPS; вкладка браузера ушла в фон — тоже событие
        (браузер усыпляет фоновые вкладки — частая причина разрыва)."""
        if now >= getattr(self, "net_log_next", 0.0):
            self.net_log_next = now + JOURNAL_EVERY
            st = self.my_net_stats(now)
            self.net_journal("связь", f"пинг {st['ping']}, снимков {st['rate']}/с, джиттер {st['jitter']}, fps {st['fps']}")
        hidden = page_hidden()
        if hidden != getattr(self, "net_page_hidden", False):
            self.net_page_hidden = hidden
            self.net_journal("вкладка скрыта" if hidden else "вкладка снова видна")
        gap = now - getattr(self, "net_frame_at", now)
        self.net_frame_at = now
        if gap > FRAME_STALL:                     # игра стояла (вкладка в фоне, компьютер тормозил)
            self.net_journal("кадра не было", f"{gap:.1f} с")

    def send_net_report(self):
        """После возврата — журнал серверу (сервер кладёт в logs/net-reports/ и пишет строку в лог)."""
        if self.net_session.net is None:
            return
        from .logs import version
        self.net_session.net.send({"type": "net_report", "why": getattr(self, "net_lost_why", ""), "client": "web" if WEB else "desktop",
                       "version": version(), "away": round(time.monotonic() - getattr(self, "lost_at", time.monotonic()), 1),
                       "tries": getattr(self, "reconnect_tries", 0), "journal": list(self.__dict__.get("net_log", []))})

    def show_playback(self, dt):
        snap, events, waiting = self.playback.advance(dt)
        if snap is not None:
            self.net_session.net_waiting = waiting
            if not self.net_session.warmup:           # в разминке на экране — свой матч
                self.session.snap = snap
        if not self.net_session.warmup:
            self.handle_events([tuple(e) for e in events])
        self.tick_popups(dt)

    def try_reconnect(self, now, dt):
        """Связь потеряна: пробуем вернуться на своё место по ключу — по шагу за кадр (Reconnect: и в браузере,
        и без подвисаний). Сервер держит место RECONNECT_FOR секунд, партия на это время стоит на паузе."""
        self.show_playback(dt)        # картинка стоит на последнем снимке
        if now > self.net_session.reconnect_until:
            self.net_session.net_end = "net.lost"
            return False
        attempt = getattr(self, "reconnecting", None)
        if attempt is None:
            if now < self.next_try:
                return True
            self.next_try = now + RECONNECT_EVERY
            self.reconnect_tries = getattr(self, "reconnect_tries", 0) + 1
            try:
                attempt = self.reconnecting = Reconnect(
                    self.net_session.net_addr, name=self.player_name(), token=self.net_session.net_token,
                    role="spectator" if self.watching else "player", room=self.net_session.net_room,
                    session=self.saved_account().get("token") if self.account_user else None)
            except (ConnectionError, OSError) as e:
                self.net_journal("попытка не вышла", error_key(e) or str(e))
                return True
        try:
            done = attempt.step()
        except (ConnectionError, OSError) as e:
            self.reconnecting = None
            key = error_key(e)
            self.net_journal("попытка не вышла", key or str(e))
            if key in ("full", "proto", "noroom"):    # место или комнату уже отдали
                self.net_session.net_end = "net.lost"
                return False
            return True
        if done is None:
            return True
        conn, seat = done
        self.reconnecting = None
        self.net_session.net, self.net_session.me, self.net_session.net_token = conn, seat["you"], seat["token"]
        self.playback = Playback()
        self.net_heard = time.monotonic()
        self.net_journal("вернулся", f"попыток {self.reconnect_tries}, через {now - self.lost_at:.1f} с")
        self.send_net_report()
        self.net_session.reconnect_until = None
        return True

    @property
    def watching(self):
        """Сетевая игра без своего места — зритель."""
        return self.net_session.net is not None and self.net_session.me is None

    def net_pick_control(self):
        """Контроллер сетевого выбора героев (duel/pick_control.py): сессия — из state.pick сервера."""
        ctl = getattr(self, "_net_pick_ctl", None)
        if ctl is None:
            ctl = self._net_pick_ctl = NetPick(lambda: self.net_session.net_pick, lambda: self.net_session.me,
                                               self.net_pick_send)
        return ctl

    def net_pick_send(self, msg):
        if self.net_session.net and self.net_session.reconnect_until is None and not self.watching:
            self.net_session.net.send(msg)

    def net_pick_side(self):
        """Сторона, за которую игрок действует клавишами: своя, а после Tab (□ на геймпаде) — бота, за которого
        он вправе выбирать (ещё раз Tab — снова своя)."""
        ses = self.net_pick_control().session
        me = self.net_session.me
        own = "blue" if (me or "").startswith("blue") else "red"
        focus = getattr(self, "net_pick_focus", None)
        if focus in ses.sides and focus != own and ses.sides[focus].bot and ses.can_act(me, focus):
            return focus
        return own

    def net_pick_pool(self):
        """Пул героев комнаты — по своей настройке (основные 6 или все 24): один раз за вход в комнату, если
        у комнаты другой. Разные настройки у игроков — побеждает последний вошедший."""
        pick = self.net_session.net_pick
        if not pick or getattr(self, "_net_pool_sent", False) or self.watching or not self.net_session.me:
            return
        self._net_pool_sent = True
        want = self.pick_pool()
        if list(pick.get("pool") or ()) != list(pool_of(want)):
            self.net_pick_send({"type": "draft", "action": "pool", "pool": want})

    def net_pick_switch(self):
        """Tab: клавиши — то своей стороне, то стороне бота (если за него можно выбирать)."""
        ses = self.net_pick_control().session
        me = self.net_session.me
        cur = self.net_pick_side()
        bot = next((x for x in ses.sides if x != cur and ses.sides[x].bot and ses.can_act(me, x)), None)
        own = "blue" if (me or "").startswith("blue") else "red"
        self.net_pick_focus = bot if cur == own and bot else own

    def my_ready(self):
        return bool(self.net_session.net_seats.get(self.net_session.me, {}).get("ready"))

    def send_ready(self, ready):
        if self.net_session.net and self.net_session.reconnect_until is None and not self.watching:
            self.net_session.net.send({"type": "ready", "ready": ready})

    def enter_net(self, conn, seat, address=None):
        """Войти в комнату: соединение с сервером и место (seat: комната, цвет и ключ для возврата)."""
        log.info("сеть: вошёл в комнату %s как %s", seat.get("room") if isinstance(seat, dict) else seat,
                 seat.get("you") if isinstance(seat, dict) else "")
        self.restart()
        self.net_session.warmup, self.net_session.lobby_notice = False, None
        self.net_session.net_countdown = 0.0
        self.net_session.net, self.net_session.me = conn, seat["you"]
        self.net_session.net_addr, self.net_session.net_token, self.net_session.net_room = address, seat.get("token"), seat.get("room")
        self.net_session.net_seats, self.net_session.net_phase, self.net_session.net_paused = {}, "lobby", False
        self.net_session.net_test_mode = False
        self.pick_spell = {}
        self.net_session.net_pick, self._net_pick_ctl, self.net_pick_focus = None, None, None
        self._net_pool_sent = False
        self.net_session.net_bot_level, self.net_session.net_bot_levels = "normal", ["easy", "normal", "hard"]
        self.net_session.net_hold, self.net_session.net_menus, self.net_session.net_pauses, self.net_session.net_can_hold = None, {}, {}, {}
        self.net_session.menu_sent = False
        self.chat_reset()
        self.net_stats_reset()
        self.net_session.net_spectators = 0
        self.net_session.reconnect_until = None
        self.net_heard = time.monotonic()
        self.net_log, self.net_log_t0, self.net_log_next = [], time.monotonic(), 0.0
        self.net_journal("вошёл", f"комната {seat.get('room')}, {'браузер' if WEB else 'настольная'}")
        self.playback = Playback()
        self.net_session.net_waiting = True
        self.state = "play"
        self.held.clear()
        who = t("net.spectator") if self.net_session.me is None else t("name." + self.net_session.me)
        pygame.display.set_caption(f"{t('title')} — {t('net.title_suffix', name=who)}")

    def leave_room(self):
        """Esc в комнате: выйти из неё и остаться на сервере — снова список комнат."""
        conn = self.net_session.net
        if conn is None or conn.closed or self.net_session.reconnect_until is not None:
            self.leave_net()              # связи нет — назад к серверам
            return
        conn.send({"type": "leave"})
        self.net_session.net, self.net_session.me = None, None
        self.net_session.net_waiting = False
        self.restart()
        pygame.display.set_caption(t("title"))
        self.show_lobby(conn, self.net_session.net_addr, self.net_session.lobby_server, resume=False)

    def leave_net(self, message=None, voluntary=True):
        """Уйти с сервера (или связь кончилась): закрыть соединение — экран серверов с причиной.
        Свой сервер продолжает работать."""
        if self.net_session.net or self.net_session.lobby_conn:
            log.info("сеть: вышел (%s)%s", message or "сам", "" if voluntary else ", обрыв")
        for conn in (self.net_session.net, self.net_session.lobby_conn):
            if conn:
                if voluntary and not conn.closed:
                    conn.send({"type": "leave"})
                    conn.flush()
                conn.close()
        self.net_session.net, self.net_session.lobby_conn, self.net_session.me = None, None, None
        self.net_session.warmup, self.net_session.lobby_notice = False, None
        self.net_session.incoming = self.net_session.outgoing = None
        self.net_session.seeking = False
        self.net_session.reconnect_until = None
        self.net_session.net_waiting = False
        self.net_session.toast = None
        pygame.display.set_caption(t("title"))
        self.restart()
        self.sync_menu()                      # в меню снова «Играть по сети» вместо «Вернуться» / «Отключиться»
        self.open_join(message)
