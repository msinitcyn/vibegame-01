"""Экраны сети: серверы, «Как войти?», аккаунт, лобби сервера, выбор героя по сети,
окна вызова, надписи сетевой партии.

Подмешивается в ScreensMixin (duel/screens.py)."""
import pygame

from . import config
from .platform import WEB
from . import logs
from .net import version_tuple
from .heroes import HERO_FACTION
from .config import (
    AMMO_COLOR,
    BAD_TEXT,
    BG,
    BLUE,
    GREY,
    HEIGHT,
    HEROES,
    WHITE,
    WIDTH,
)
from .i18n import t as tr
from .screens_menus import PICK_TOP
from .screen_context import screen_method

LOBBY_ROWS = 6                    # строк в колонках лобби (игроки, партии) — ниже чат


class NetScreensMixin:
    @screen_method
    def draw_entry(self):
        """«Как войти?»: гостем (с именем), войти в аккаунт, создать аккаунт."""
        s = self.app.screen
        s.fill(BG)
        img = self.app.big.render(tr("entry.title"), True, WHITE)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 80)))
        img = self.app.small.render(tr("net.rooms_title", name=self.net_session.lobby_server or ""), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 130)))
        # гостем: имя и кнопка
        img = self.app.small.render(tr("entry.guest_name"), True, GREY)
        s.blit(img, img.get_rect(midleft=(WIDTH // 2 - 230, 185)))
        box = pygame.Rect(0, 0, 460, 44)
        box.center = (WIDTH // 2, 220)
        sel = self.entry_row == 0
        self.ui.hit(box, lambda: setattr(self, "entry_row", 0))
        pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), box, border_radius=10)
        pygame.draw.rect(s, BLUE if sel else GREY, box, 2, border_radius=10)
        blink = "_" if sel and pygame.time.get_ticks() // 500 % 2 else ""
        img = self.app.font.render(self.entry_name + blink, True, WHITE if sel else GREY)
        s.blit(img, img.get_rect(midleft=(box.left + 14, box.centery)))
        self.ui.button((WIDTH // 2, 285), tr("entry.guest"), lambda: self.entry_pick(1), w=460,
                    sel=self.entry_row == 1, color=(120, 220, 140) if self.entry_row == 1 else None)
        img = self.app.small.render(tr("entry.or"), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 345)))
        self.ui.button((WIDTH // 2 - 118, 400), tr("entry.login"), lambda: self.entry_pick(2), w=225,
                    sel=self.entry_row == 2)
        self.ui.button((WIDTH // 2 + 118, 400), tr("entry.register"), lambda: self.entry_pick(3), w=225,
                    sel=self.entry_row == 3)
        for i, line in enumerate(self.ui.wrap(tr("entry.note"), 640, self.app.small)):
            img = self.app.small.render(line, True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 480 + i * 22)))
        img = self.app.small.render(tr("entry.hint"), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 30)))
        self.ui.back_button()
        pygame.display.flip()

    @screen_method
    def draw_entering(self):
        """Вход по сохранённому ключу — пара мгновений, без пароля."""
        s = self.app.screen
        s.fill(BG)
        user = self.saved_account().get("user") or ""
        img = self.app.font.render(tr("entry.entering", name=user), True, WHITE)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT // 2)))
        self.ui.back_button()
        pygame.display.flip()

    @screen_method
    def draw_account(self):
        """Экран входа: имя, пароль звёздочками, «Войти», «Создать аккаунт», причина ошибки."""
        s = self.app.screen
        s.fill(BG)
        img = self.app.big.render(tr("acc.title"), True, WHITE)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 80)))
        img = self.app.small.render(tr("net.rooms_title", name=self.net_session.lobby_server or ""), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 130)))
        blink = "_" if pygame.time.get_ticks() // 500 % 2 else " "
        fields = [(tr("acc.name"), self.acc_name), (tr("acc.password"), "•" * len(self.acc_password))]
        for i, (label, value) in enumerate(fields):
            sel = self.acc_row == i
            img = self.app.small.render(label, True, GREY)
            s.blit(img, img.get_rect(midleft=(WIDTH // 2 - 230, 190 + i * 90)))
            box = pygame.Rect(0, 0, 460, 44)
            box.center = (WIDTH // 2, 225 + i * 90)
            self.ui.hit(box, lambda i=i: setattr(self, "acc_row", i))
            pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), box, border_radius=10)
            pygame.draw.rect(s, BLUE if sel else GREY, box, 2, border_radius=10)
            img = self.app.font.render(value + (blink if sel else ""), True, WHITE if sel else GREY)
            s.blit(img, img.get_rect(midleft=(box.left + 14, box.centery)))
        for i, key in enumerate(("acc.login", "acc.register")):
            sel = self.acc_row == 2 + i or self.ui.hovered((WIDTH // 2 - 118 + i * 236 - 112, 378, 225, 44))
            rect = pygame.Rect(0, 0, 225, 44)
            rect.center = (WIDTH // 2 - 118 + i * 236, 400)
            self.ui.hit(rect, lambda kind=("login", "register")[i]: self.send_auth(kind))
            pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=10)
            pygame.draw.rect(s, BLUE if sel else GREY, rect, 2, border_radius=10)
            img = self.app.font.render(tr(key), True, WHITE if sel else GREY)
            s.blit(img, img.get_rect(center=rect.center))
        if self.acc_error:
            img = self.app.font.render(self.acc_error, True, BAD_TEXT)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 470)))
        for i, line in enumerate(self.ui.wrap(tr("acc.note"), 640, self.app.small)):
            img = self.app.small.render(line, True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 530 + i * 22)))
        img = self.app.small.render(tr("acc.hint"), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 30)))
        self.ui.back_button()
        pygame.display.flip()

    JOIN_ROWS = 5                     # сколько серверов помещается на экране

    @screen_method
    def own_addresses(self):
        from .net import local_addresses
        if not hasattr(self, "_addresses"):
            self._addresses = local_addresses()
        return self._addresses

    @screen_method
    def list_row(self, y, sel, left, right="", right_color=GREY, sub=None, w=640, click=None, hover=None):
        """Строка списка (серверы, комнаты): рамка, слева имя (и мелкий текст), справа состояние.
        click / hover — что делать мышью (щелчок, наведение)."""
        s = self.app.screen
        rect = pygame.Rect(0, 0, w, 40)
        rect.center = (WIDTH // 2, y)
        if click:
            self.ui.hit(rect, click, hover)
        pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=10)
        pygame.draw.rect(s, BLUE if sel else GREY, rect, 2, border_radius=10)
        name = self.app.font.render(f"{left}  ", True, WHITE if sel else GREY)
        s.blit(name, name.get_rect(midleft=(rect.left + 16, rect.centery)))
        if sub:
            img = self.app.small.render(sub, True, GREY)
            s.blit(img, img.get_rect(midleft=(rect.left + 16 + name.get_width(), rect.centery)))
        if right:
            img = self.app.small.render(right, True, right_color)
            s.blit(img, img.get_rect(midright=(rect.right - 16, rect.centery)))

    @screen_method
    def draw_join(self):
        """Экран серверов: свой, найденные в сети, ручной ввод адреса, «Создать / остановить свой»."""
        from .net import PROTO
        s = self.app.screen
        s.fill(BG)
        img = self.app.big.render(tr("net.servers_title"), True, WHITE)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 70)))
        games = self.join_games()
        y = 140
        name, url = config.PUBLIC_SERVER               # сервер в интернете — первой строкой
        self.list_row(y, self.net_session.join_pick == "public", tr("net.public_server", name=name), tr("net.public_where"),
                      AMMO_COLOR, sub=url, click=lambda: self.join_mouse("public", True),
                      hover=lambda: self.join_mouse("public"))
        y += 50
        if self.net_session.host_server:
            srv = self.net_session.host_server
            addrs = "  ".join(f"{a}" for a in self.own_addresses()) or "127.0.0.1"
            self.list_row(y, self.net_session.join_pick == "own", tr("net.own_server", name=srv.name), addrs,
                          (120, 220, 140), sub=None, click=lambda: self.join_mouse("own", True),
                          hover=lambda: self.join_mouse("own"))
            y += 50
        img = self.app.small.render(tr("net.web_hint") if WEB else tr("net.found") if games else tr("net.searching"),
                                True, GREY)
        s.blit(img, img.get_rect(midleft=(WIDTH // 2 - 320, y)))
        y += 30
        if not games and not WEB:
            for i, line in enumerate(self.ui.wrap(tr("net.none_hint"), 640, self.app.small)):
                img = self.app.small.render(line, True, GREY)
                s.blit(img, img.get_rect(midleft=(WIDTH // 2 - 320, y + i * 22)))
        for i, g in enumerate(games[:self.JOIN_ROWS]):
            if g["proto"] != PROTO:
                status, color = tr("net.st_proto"), BAD_TEXT
            else:
                status, color = tr("net.st_server", rooms=g["rooms"], players=g["players"]), AMMO_COLOR
                theirs, mine = version_tuple(g.get("version")), version_tuple(logs.version())
                if not theirs or theirs != mine:      # другая версия игры на сервере — видно сразу
                    status += "  ·  " + (tr("net.st_ver_old", v=g.get("version") or "?") if not theirs or theirs < mine
                                         else tr("net.st_ver_new", v=g["version"]))
            self.list_row(y + 20 + i * 46, g["address"] == self.net_session.join_pick, g["name"], status, color,
                          sub=g["address"].rsplit(":", 1)[0],
                          click=lambda a=g["address"]: self.join_mouse(a, True),
                          hover=lambda a=g["address"]: self.join_mouse(a))
        y = 470
        manual_sel = self.net_session.join_pick is None
        img = self.app.small.render(tr("net.manual"), True, GREY)
        s.blit(img, img.get_rect(midleft=(WIDTH // 2 - 320, y)))
        box = pygame.Rect(0, 0, 640, 44)
        box.center = (WIDTH // 2, y + 36)
        pygame.draw.rect(s, (40, 46, 66) if manual_sel else (26, 29, 40), box, border_radius=10)
        pygame.draw.rect(s, BLUE if manual_sel else GREY, box, 2, border_radius=10)
        cursor = "_" if manual_sel and pygame.time.get_ticks() // 500 % 2 else " "
        img = self.app.font.render(self.net_session.address + cursor, True, WHITE if manual_sel else GREY)
        s.blit(img, img.get_rect(midleft=(box.left + 16, box.centery)))
        self.ui.hit(box, lambda: self.join_mouse(None))           # щелчок — строка ввода (набирать с клавиатуры)
        last = "stop" if self.net_session.host_server else "create"
        if not WEB:                               # в браузере своего сервера нет
            self.list_row(y + 90, self.net_session.join_pick == last, tr("net." + last + "_server"),
                          click=lambda: self.join_mouse(last, True), hover=lambda: self.join_mouse(last))
        self.ui.back_button()
        if self.net_session.join_error:
            img = self.app.font.render(self.net_session.join_error, True, BAD_TEXT)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 625)))
        img = self.app.small.render(tr("net.join_hint"), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 30)))
        pygame.display.flip()

    @screen_method
    def _net_pick_model(self):
        """Данные сетевого выбора в том же виде, что у локального: герой/готовность на сторону."""
        seats = self.net_session.net_seats or {}
        if not hasattr(self, "pick"):
            self.pick = {}
        if not hasattr(self, "pick_spell"):
            self.pick_spell = {}
        for team in ("blue", "red"):
            seat = seats.get(team) or {}
            hero = seat.get("hero") or (seats.get(team + "2") or {}).get("hero") or HEROES[0]
            old = self.pick.get(team) or {}
            self.pick[team] = {
                "hero": hero, "ok": bool(seat.get("ready")), "ready": bool(seat.get("ready")),
                "lineup": [hero] if seat.get("ready") else [],
                "stage": old.get("stage", 0),
                "faction": old.get("faction") or HERO_FACTION.get(hero, "fire"),
            }
            self.pick_spell.setdefault(team, None)

    @screen_method
    def _net_pick_interactive(self, pid):
        if self.watching or pid != self.net_session.me or self.net_session.net is None:
            return False
        seat = self.net_session.net_seats.get(pid) or {}
        if seat.get("who") != "human":
            return False
        if getattr(self, "net_mode", "1v1") == "2v2":
            team = "blue" if pid.startswith("blue") else "red"
            return (getattr(self, "net_captains", {}) or {}).get(team) == self.net_session.me
        return True

    @screen_method
    def _net_pick_hero(self, pid, hero, click=False):
        """Наведение только подсвечивает; выбор отправляется щелчком."""
        if click and self._net_pick_interactive(pid):
            mine = self.net_session.net_seats.get(self.net_session.me) or {}
            if mine.get("hero") != hero:          # уже выбранного не переключаем в «готов»
                self.choose_hero(hero)

    @staticmethod
    def _bot_level_name(level):
        return tr("bot_level.ai", name=level[3:]) if str(level).startswith("ai:") else tr("bot_level." + str(level))

    @screen_method
    def _net_seat_row(self, team, x, w):
        """Слоты команды над её половиной: лидер/второй, боты и свободные места."""
        s = self.app.screen
        pids = (team, team + "2") if getattr(self, "net_mode", "1v1") == "2v2" else (team,)
        n = len(pids)
        gap = 8
        sw = (w - gap * (n - 1)) // n
        caps = getattr(self, "net_captains", {}) or {}
        for k, pid in enumerate(pids):
            seat = self.net_session.net_seats.get(pid) or {}
            who = seat.get("who")
            box = pygame.Rect(x + k * (sw + gap), 6, sw, 38)
            pygame.draw.rect(s, (26, 29, 40), box, border_radius=8)
            pygame.draw.rect(s, (120, 220, 140) if who == "human" else (60, 64, 80), box, 1, border_radius=8)
            if who in ("human", "away"):
                label = ("★ " if caps.get(team) == pid else "") + (seat.get("name") or "?")
                label += "  —  " + (tr("net.away") if who == "away" else
                                    tr("pick.chosen") if seat.get("ready") else tr("pick.choosing"))
                if pid == self.net_session.me:
                    label += "   (" + tr("net.you") + ")"
            elif who == "bot":
                level = seat.get("level") or getattr(self.net_session, "net_bot_level", "normal")
                label = tr("seats.bot_level", level=self._bot_level_name(level))
            else:
                label = tr("net.free_seat")
            img = self.app.small.render(label, True, WHITE if who else GREY)
            if img.get_width() > box.w - 56:
                img = pygame.transform.smoothscale(img, (box.w - 56, img.get_height()))
            s.blit(img, img.get_rect(midleft=(box.x + 9, box.centery)))
            if self.watching:
                continue
            if who == "bot" and getattr(self, "net_mode", "1v1") != "2v2":
                # 1×1: щелчок по боту — следующий уровень/загруженная сеть
                levels = getattr(self.net_session, "net_bot_levels", []) or ["easy", "normal", "hard"]
                cur = seat.get("level") or getattr(self.net_session, "net_bot_level", "normal")
                nxt = levels[(levels.index(cur) + 1) % len(levels)] if cur in levels else levels[0]
                self.ui.hit(box, lambda nxt=nxt: self.net_send({"type": "bot_level", "level": nxt}))
            elif who in (None, "bot"):
                # пустой слот — сесть (на бота — заменить его собой)
                self.ui.hit(box, lambda pid=pid: self.net_send({"type": "switch", "seat": pid}))
                if getattr(self, "net_mode", "1v1") == "2v2":
                    bw = 62
                    btn = pygame.Rect(box.right - bw - 5, box.y + 6, bw, box.h - 12)
                    self.small_button(btn, tr("team.remove_bot") if who == "bot" else tr("team.add_bot"),
                                      lambda pid=pid, on=(who != "bot"): self.net_send({"type": "seat_bot", "seat": pid, "on": on}))

    @screen_method
    def draw_lobby(self):
        """Выбор героя по сети тем же экраном, что локально: слоты, ряд земель, большая карточка."""
        s = self.app.screen
        s.fill(BG)
        self._net_pick_model()
        self.draw_pick_backgrounds()
        half = WIDTH // 2
        for side, team in enumerate(("blue", "red")):
            x = side * half
            area = pygame.Rect(x, PICK_TOP, half, HEIGHT - PICK_TOP - 130)
            self._net_seat_row(team, x + 18, half - 36)
            st = (self.net_session.net_seats.get(team) or {})
            self.draw_pick_half(team, area, interactive=self._net_pick_interactive(team),
                                on_hero=self._net_pick_hero, label="", bot=st.get("who") == "bot")
        if self.watching:
            self.ui.button((WIDTH // 2, HEIGHT - 78), tr("net.btn_leave"), lambda: self.on_key(pygame.KSCAN_ESCAPE), w=200)
            hint = tr("net.watch_hint")
        else:
            self.draw_test_toggle(HEIGHT - 124)
            self.ui.button((WIDTH // 2 - 110, HEIGHT - 78), tr("net.btn_unready") if self.my_ready() else tr("net.btn_ready"),
                        lambda: self.send_ready(not self.my_ready()), w=200)
            self.ui.button((WIDTH // 2 + 110, HEIGHT - 78), tr("net.btn_leave"), self.quit_match, w=200)
            hint = tr("net.pick_hint", **self.hint_keys())
        img = self.app.small.render(hint, True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 34)))
        if self.net_session.net_spectators:
            img = self.app.small.render(tr("net.spectators", n=self.net_session.net_spectators), True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 14)))
        self.draw_watch_banner()
        self.draw_chat()
        self.draw_net_notice()
        pygame.display.flip()

    @screen_method
    def draw_team_lobby(self):
        """Совместимость: 2×2 использует тот же сетевой выбор."""
        self.draw_lobby()

    @screen_method
    def small_button(self, rect, label, click):
        s = self.app.screen
        self.ui.hit(rect, click)
        on = self.ui.hovered(rect)
        pygame.draw.rect(s, (55, 60, 85) if on else (36, 40, 56), rect, border_radius=6)
        pygame.draw.rect(s, BLUE if on else (80, 86, 110), rect, 1, border_radius=6)
        img = self.app.tiny_text.render(label, True, WHITE)
        s.blit(img, img.get_rect(center=rect.center))

    @screen_method
    def net_send(self, msg):
        if self.net_session.net and self.net_session.reconnect_until is None:
            self.net_session.net.send(msg)

    @screen_method
    def game_line(self, g):
        """Партия в списке: «Папа (Огонь) — Маша (Тьма)» и «идёт 2:14 · зрителей 1»; 2×2 — по двое."""
        def side(pid):
            if g.get("mode") == "2v2":
                names = []
                for p in (pid, pid + "2"):
                    x = g.get(p) or {}
                    names.append(tr("name.bot") if x.get("who") == "bot" else (x.get("name") or "·"))
                hero = (g.get(pid) or {}).get("hero")
                return ", ".join(names) + (f" ({tr('hero.' + hero)})" if hero else "")
            x = g.get(pid) or {}
            name = tr("name.bot") if x.get("who") == "bot" else (x.get("name") or "?")
            return f"{name} ({tr('hero.' + x['hero'])})" if x.get("hero") else name
        phase = g.get("phase")
        if phase == "lobby":
            status, color = tr("lobby.g.pick"), AMMO_COLOR
        elif phase == "over":
            status, color = tr("lobby.g.over"), GREY
        else:
            sec = int(g.get("time") or 0)
            status, color = tr("lobby.g.play", t=f"{sec // 60}:{sec % 60:02d}"), BLUE
        if g.get("spectators"):
            status += "  ·  " + tr("net.spectators", n=g["spectators"])
        return f"{side('blue')} — {side('red')}", status, color

    @screen_method
    def side_row(self, rect, sel, left, right="", right_color=GREY, click=None, hover=None):
        """Строка колонки лобби: имя слева, состояние справа; мышь — наведение и щелчок."""
        s = self.app.screen
        rect = pygame.Rect(rect)
        if click:
            self.ui.hit(rect, click, hover)
        on = sel or (click is not None and self.ui.hovered(rect))
        pygame.draw.rect(s, (40, 46, 66) if on else (26, 29, 40), rect, border_radius=8)
        pygame.draw.rect(s, BLUE if on else (60, 64, 80), rect, 2 if on else 1, border_radius=8)
        img = self.app.small.render(left, True, WHITE if on else (200, 205, 220))
        s.blit(img, img.get_rect(midleft=(rect.left + 12, rect.centery)))
        if right:
            img = self.app.small.render(right, True, right_color)
            s.blit(img, img.get_rect(midright=(rect.right - 12, rect.centery)))

    @screen_method
    def draw_lobby_screen(self):
        """Лобби сервера: слева — игроки в сети (щелчок — вызвать), справа — идущие партии (щелчок —
        смотреть); сверху — аккаунт; внизу — «Ищу соперника», «Играть с ботом», «Разминка»."""
        s = self.app.screen
        s.fill(BG)
        img = self.app.font.render(tr("net.rooms_title", name=self.net_session.lobby_server or ""), True, WHITE)
        s.blit(img, img.get_rect(midleft=(110, 30)))
        img = self.app.small.render(self.net_session.lobby_addr or "", True, GREY)
        s.blit(img, img.get_rect(midleft=(110 + img.get_width() * 0 + 0, 56)))
        compat = self.server_compat()                 # сервер старее или новее игры — что не будет работать
        if compat:
            for i, line in enumerate(self.ui.wrap(compat, WIDTH - 130, self.app.tiny_text)[:2]):
                warn = self.app.tiny_text.render(line, True, AMMO_COLOR)
                s.blit(warn, (110, 68 + i * 14))
        rows = self.lobby_rows()
        acc = (tr("acc.signed", name=self.account_user) + "  ·  " + tr("acc.logout") if self.account_user
               else tr("acc.guest", name=self.player_name() or "?") + "  ·  " + tr("acc.login_hint"))
        self.side_row((WIDTH - 470, 14, 450, 34), self.net_session.lobby_index == 0, acc,
                      click=lambda: self.lobby_mouse(0, True), hover=lambda: self.lobby_mouse(0))
        col_w, top = 455, 100
        others = [(i, d) for i, (k, d) in enumerate(rows) if k == "player"]
        games = [(i, d) for i, (k, d) in enumerate(rows) if k == "game"]
        me = next((p for p in self.net_session.lobby_players if p.get("id") == self.net_session.lobby_you), None)
        for col, (title, items) in enumerate(((tr("lobby.players", n=len(self.net_session.lobby_players)), others),
                                              (tr("lobby.games", n=len(games)), games))):
            x = 30 + col * (col_w + 30)
            img = self.app.font.render(title, True, (200, 205, 220))
            s.blit(img, (x, top))
            pygame.draw.line(s, GREY, (x, top + 30), (x + col_w, top + 30), 1)
            y = top + 42
            if col == 0 and me:
                st = tr("lobby.st." + str(me.get("status")))
                self.side_row((x, y, col_w, 34), False, tr("lobby.me", name=me.get("name") or "?"), st, GREY)
                y += 40
            if not items:
                img = self.app.small.render(tr("lobby.no_players" if col == 0 else "lobby.no_games"), True, GREY)
                s.blit(img, (x + 6, y + 8))
            for i, d in items[:LOBBY_ROWS]:
                if col == 0:
                    status = str(d.get("status"))
                    free = status in ("lobby", "seeking")
                    color = AMMO_COLOR if status == "seeking" else ((120, 220, 140) if free else GREY)
                    right = tr("lobby.st." + status) + (f"  ·  {tr('lobby.challenge')}" if free else "")
                    name = ("★ " if d.get("account") else "") + (d.get("name") or "?")
                    self.side_row((x, y, col_w, 34), self.net_session.lobby_index == i, name, right, color,
                                  click=lambda i=i: self.lobby_mouse(i, True), hover=lambda i=i: self.lobby_mouse(i))
                else:
                    left, status, color = self.game_line(d)
                    act = tr("lobby.join_team") if self.can_join_team(d) else tr("lobby.watch")
                    self.side_row((x, y, col_w, 34), self.net_session.lobby_index == i, left, status + "  ·  " + act,
                                  color, click=lambda i=i: self.lobby_mouse(i, True),
                                  hover=lambda i=i: self.lobby_mouse(i))
                y += 40
        self.draw_lobby_chat(pygame.Rect(30, 432, WIDTH - 60, 152))
        by = HEIGHT - 110
        buttons = [(tr("lobby.unseek") if self.net_session.seeking else tr("lobby.seek"), self.toggle_seek,
                    AMMO_COLOR if self.net_session.seeking else None),
                   (tr("lobby.bot"), lambda: self.net_session.lobby_conn.send({"type": "bot_game"}), None)]
        if self.server_can("team"):                     # 2×2: открыть партию на четверых
            buttons.insert(2, (tr("lobby.team"), lambda: self.net_session.lobby_conn.send({"type": "team_game"}), None))
        if self.server_can("recent"):                   # «Последние игры» сервера — у новых серверов
            buttons.append((tr("lobby.recent"), self.open_recent, None))
        if getattr(self, "account_admin", False):       # админ: загрузка сетей ботов
            buttons.append((tr("menu.admin"), self.open_admin, None))
        bw, gap = {5: (178, 8), 4: (200, 20)}.get(len(buttons), (220, 10))
        x0 = WIDTH // 2 - (len(buttons) - 1) * (bw + gap) // 2
        for k, (label, action, color) in enumerate(buttons):
            self.ui.button((x0 + k * (bw + gap), by), label, action, w=bw, color=color)
        if self.net_session.lobby_notice:
            img = self.app.font.render(self.net_session.lobby_notice, True, AMMO_COLOR)
            box = img.get_rect(center=(WIDTH // 2, by - 45))
            pygame.draw.rect(s, (16, 12, 20), box.inflate(20, 10), border_radius=8)
            s.blit(img, box)
        img = self.app.small.render(tr("lobby.hint"), True, GREY)
        s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 40)))
        self.ui.back_button()
        self.draw_challenge_popup()
        pygame.display.flip()

    @screen_method
    def draw_lobby_chat(self, box):
        """Чат лобби: последние сообщения (своё имя — золотом), внизу — строка ввода или подсказка.
        Щелчок по панели — написать."""
        import time
        s = self.app.screen
        can = self.server_can("lobby_chat")
        if can and not self.lobby_typing:
            self.ui.hit(box, lambda: self.open_lobby_chat())
        on = self.lobby_typing or (can and self.ui.hovered(box))
        pygame.draw.rect(s, (22, 25, 35), box, border_radius=10)
        pygame.draw.rect(s, BLUE if on else (60, 64, 80), box, 2 if self.lobby_typing else 1, border_radius=10)
        img = self.app.tiny_text.render(tr("lobby.chat_title"), True, GREY)
        s.blit(img, (box.x + 12, box.y + 6))
        line_h = 20
        field = pygame.Rect(box.x + 8, box.bottom - 34, box.w - 16, 26)
        y = field.top - 6
        for m in reversed(self.lobby_chat):
            if y - line_h < box.y + 20:
                break
            mine = m.get("from") == self.net_session.lobby_you
            who = self.app.small.render(str(m.get("name") or "?") + ": ", True, AMMO_COLOR if mine else (140, 200, 255))
            body = self.app.small.render(str(m.get("text") or "")[:config.CHAT_MAX], True, (235, 235, 240))
            s.blit(who, (box.x + 12, y - line_h))
            s.blit(body, (box.x + 12 + who.get_width(), y - line_h))
            y -= line_h
        if not self.lobby_chat:
            img = self.app.small.render(tr("lobby.chat_empty"), True, GREY)
            s.blit(img, img.get_rect(center=(box.centerx, (box.y + field.top) // 2 + 6)))
        pygame.draw.rect(s, (14, 16, 24), field, border_radius=6)
        if self.lobby_typing:
            text = tr("chat.prompt") + ": " + self.lobby_text + ("▌" if int(time.monotonic() * 2) % 2 else " ")
            img = self.app.small.render(text, True, WHITE)
            hint = self.app.tiny_text.render(tr("lobby.chat_send"), True, GREY)
            s.blit(hint, hint.get_rect(midright=(field.right - 10, field.centery)))
        else:
            img = self.app.small.render(tr("lobby.chat_hint") if can else tr("lobby.chat_old"), True, GREY)
        s.blit(img, img.get_rect(midleft=(field.x + 10, field.centery)))

    @screen_method
    def draw_challenge_popup(self):
        """Окно поверх лобби: входящий вызов (принять / отказаться, сколько осталось) или свой вызов
        (ждём ответа / отменить). Пока окно открыто, остальное лобби не нажимается."""
        import time
        if not (self.net_session.incoming or self.net_session.outgoing):
            return
        s = self.app.screen
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        s.blit(shade, (0, 0))
        self.ui.hit((0, 0, WIDTH, HEIGHT), lambda: None)    # мимо окна — ничего
        box = pygame.Rect(0, 0, 560, 200)
        box.center = (WIDTH // 2, HEIGHT // 2)
        pygame.draw.rect(s, (30, 34, 48), box, border_radius=16)
        pygame.draw.rect(s, AMMO_COLOR, box, 2, border_radius=16)
        if self.net_session.incoming:
            left = max(0, int(self.net_session.incoming["until"] - time.monotonic()) + 1)
            text = tr("lobby.challenged", name=self.net_session.incoming["name"])
            sub = tr("lobby.left", s=left)
            self.ui.button((box.centerx - 120, box.bottom - 45), tr("lobby.accept"),
                        lambda: self.answer_challenge(True), w=200, color=(120, 220, 140))
            self.ui.button((box.centerx + 120, box.bottom - 45), tr("lobby.decline"),
                        lambda: self.answer_challenge(False), w=200)
        else:
            text = tr("lobby.waiting", name=self.net_session.outgoing["name"])
            sub = tr("lobby.waiting_hint")
            self.ui.button((box.centerx, box.bottom - 45), tr("lobby.cancel"),
                        lambda: self.lobby_key(pygame.KSCAN_ESCAPE), w=200)
        img = self.app.font.render(text, True, WHITE)
        s.blit(img, img.get_rect(center=(box.centerx, box.top + 50)))
        img = self.app.small.render(sub, True, GREY)
        s.blit(img, img.get_rect(center=(box.centerx, box.top + 85)))

    @screen_method
    def draw_watch_banner(self):
        """Зрителю — надпись сверху: «Вы зритель» (и число зрителей)."""
        if not self.watching:
            return
        text = tr("net.watching") + (f"   ·   {tr('net.spectators', n=self.net_session.net_spectators)}"
                                     if self.net_session.net_spectators > 1 else "")
        img = self.app.small.render(text, True, (255, 230, 140))
        box = img.get_rect(midbottom=(WIDTH // 2, HEIGHT - 8)).inflate(20, 8)
        pygame.draw.rect(self.app.screen, (16, 12, 20), box, border_radius=8)
        self.app.screen.blit(img, img.get_rect(center=box.center))

    @screen_method
    def draw_net_notice(self):
        """Поверх экрана: «переподключаемся…» у себя или «у соперника пропала связь — пауза»."""
        import time
        lines = []
        if getattr(self.net_session, "reconnect_until", None) is not None:
            lines.append(tr("net.reconnecting", s=f"{max(0, self.net_session.reconnect_until - time.monotonic()):.0f}"))
        elif self.net_session.net and self.net_session.net_paused:
            for pid, seat in self.net_session.net_seats.items():
                if seat.get("who") == "away":
                    lines.append(tr("net.paused", name=self.player_label(pid), s=seat.get("away_left", 0)))
        if not lines:
            return
        s = self.app.screen
        shade = pygame.Surface((WIDTH, 110), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 190))
        s.blit(shade, (0, HEIGHT // 2 - 55))
        for i, text in enumerate(lines[:2]):
            img = self.app.font.render(text, True, WHITE)
            s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 12 * (len(lines) - 1) + i * 28)))
