"""Кто играет за одним компьютером: ряд выпадающих списков над экраном выбора героев.

1×1 — по списку над каждой половиной, 2×2 — по два (ведущий и напарник). В списке: левая раскладка с мышью
("kb:blue"), правая раскладка ("kb:red"), подключённые геймпады ("pad:N"), боты ("bot:уровень" — easy / normal /
hard и обученные сети). Устройство, взятое другим местом, переходит сюда, а там остаётся бот.

Героя стороны листает её устройство; в 2×2 — капитан, случайный из людей команды (★). Сторону ботов листает
устройство, которое не играет (или мышь). Мышь: щелчок по списку — открыть; клавиатура: Tab — к спискам, ←/→ —
между ними, Enter — открыть/выбрать, ↑/↓ — по строкам, Esc — закрыть.

В партии self.seats = {устройство: маг}, self.seat_bots = {маг: уровень}; ввод — через layout_pid / pid_layout /
pad_side (duel/client_input.py).

A11-2a: состояние мест — поля `Seats`, а не `Game`; зависимости — конструктором (геймпады, уровень бота,
UI, окно и колбэк «места сменились»).
"""
import random

import pygame

from .ai_env import bot_levels
from .config import GREY, HEIGHT, WHITE, WIDTH
from .i18n import t

POSITIONS = {"1v1": ("blue", "red"), "2v2": ("blue", "blue2", "red", "red2")}
TEAMS = ("blue", "red")
DROP_Y, DROP_H = 6, 40                    # ряд списков сверху экрана выбора


def team_of(pid):
    return "blue" if pid.startswith("blue") else "red"


class Seats:
    """Списки «кто играет»: режим, устройство каждого места, капитаны и открытый список."""

    def __init__(self, pads, bot_level, ui, app, changed=None):
        """pads — геймпады; bot_level() — уровень бота; ui — клики и наведение; app — экран и шрифты;
        changed() — места сменились (выбор героев начинается заново); пока экрана выбора не было,
        seat_captains() отдаёт прежние раскладки по умолчанию."""
        self.pads = pads
        self.bot_level = bot_level
        self.ui = ui
        self.app = app
        self.changed = changed if changed is not None else (lambda: None)
        self.mode = None                   # "1v1" / "2v2"
        self.who = {}                      # место -> устройство ("kb:blue", "pad:0", "bot:hard")
        self.open = None                   # открытый список: место; opt — строка в нём
        self.opt = 0
        self.focus = None                  # список под клавиатурой (Tab) или None
        self.captain = {"blue": None, "red": None}
        self.who_2v2 = None                # прошлый выбор 2×2 (переживает открытие экрана)

    def init_seats(self, mode, bot):
        """Кто где по умолчанию: 1×1 — как раньше (геймпады — сначала правому, два — обоим; тест — бот справа);
        2×2 — прошлый выбор или раскладки ведущими и боты напарниками."""
        n = len(self.pads.pads)
        level = self.bot_level()
        if mode == "2v2" and self.who_2v2:
            who = dict(self.who_2v2)
        elif mode == "2v2":
            who = {"blue": "kb:blue", "blue2": f"bot:{level}", "red": "kb:red", "red2": f"bot:{level}"}
        elif n >= 2:
            who = {"blue": "pad:0", "red": "pad:1"}
        elif n == 1:
            who = {"blue": "kb:blue", "red": "pad:0"}
        else:
            who = {"blue": "kb:blue", "red": "kb:red"}
        if bot and mode == "1v1":
            who["red"] = f"bot:{level}"
        opts = self.seat_options()
        for pid, w in who.items():                         # геймпад отключили — бот
            if w not in opts:
                who[pid] = f"bot:{level}"
        self.mode, self.who = mode, who
        self.open = None                                   # открытый список: место; opt — строка в нём
        self.opt = 0
        self.focus = None                                  # список под клавиатурой (Tab) или None
        self.captain = {"blue": None, "red": None}
        self.update_captains()

    def seat_options(self):
        pads = [f"pad:{i}" for i in range(len(self.pads.pads))]
        return ["kb:blue", "kb:red", *pads, *(f"bot:{lv}" for lv in bot_levels())]

    def who_name(self, who):
        if who == "kb:blue":
            return t("seats.kb_left")
        if who == "kb:red":
            return t("seats.kb_right")
        if who.startswith("pad:"):
            return t("seats.pad", n=int(who[4:]) + 1)
        lv = who[4:]
        name = t("bot_level.ai", name=lv[3:]) if lv.startswith("ai:") else t("bot_level." + lv)
        return t("seats.bot_level", level=name)

    def set_seat(self, pid, who):
        """Место pid — устройство или бот; устройство уходит отсюда с прежнего места (там — бот)."""
        if not who.startswith("bot:"):
            for other, w in self.who.items():
                if w == who and other != pid:
                    self.who[other] = f"bot:{self.bot_level()}"
        self.who[pid] = who
        self.update_captains()
        self.changed()                                     # сменились игроки — стороны выбирают заново

    def update_captains(self):
        """Капитан команды — случайный из людей команды; ушёл — капитан новый."""
        for team in TEAMS:
            humans = sorted(w for p, w in self.who.items() if team_of(p) == team and not w.startswith("bot:"))
            if self.captain.get(team) not in humans:
                self.captain[team] = random.choice(humans) if humans else None

    def seat_captains(self):
        """Капитаны сторон; мест ещё нет (сцена выбора в ролике) — как раньше: левая и правая раскладки."""
        return self.captain if self.mode else {"blue": "kb:blue", "red": "kb:red"}

    def side_is_bot(self, side):
        return self.seat_captains().get(side) is None

    def side_device(self, side):
        """Чьё устройство листает героя стороны: капитана (в 1×1 он единственный) или None — у ботов."""
        return self.seat_captains().get(side)

    def pick_side(self, dev):
        """Какую сторону листает устройство на экране выбора: свою (капитан) — или, если оно не играет,
        сторону ботов."""
        side = next((s for s in TEAMS if self.seat_captains().get(s) == dev), None)
        if side is None and dev not in (self.who or {}).values():
            side = next((s for s in TEAMS if self.side_is_bot(s)), None)
        return side

    def seat_args(self):
        """Для start(): устройства людей и уровни ботов."""
        seats = {w: p for p, w in self.who.items() if not w.startswith("bot:")}
        bots = {p: w[4:] for p, w in self.who.items() if w.startswith("bot:")}
        if self.mode == "2v2":
            self.who_2v2 = dict(self.who)
        return seats, bots

    # ------------------------------------------------------------------ клавиатура

    def seats_key(self, sc):
        """Списки под клавиатурой (Tab). True — нажатие съедено."""
        K = pygame
        order = POSITIONS[self.mode]
        ok = sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE)
        if self.open:
            opts = self.seat_options()
            if sc in (K.KSCAN_UP, K.KSCAN_W, K.KSCAN_DOWN, K.KSCAN_S):
                self.opt = (self.opt + (1 if sc in (K.KSCAN_DOWN, K.KSCAN_S) else -1)) % len(opts)
            elif ok:
                self.set_seat(self.open, opts[self.opt])
                self.open = None
            elif sc in (K.KSCAN_ESCAPE, K.KSCAN_TAB):
                self.open = None
            return True
        if sc == K.KSCAN_TAB:
            i = order.index(self.focus) + 1 if self.focus else 0
            self.focus = order[i] if i < len(order) else None
            return True
        if self.focus is None:
            return False
        if sc == K.KSCAN_ESCAPE:
            self.focus = None
        elif sc in (K.KSCAN_LEFT, K.KSCAN_A, K.KSCAN_RIGHT, K.KSCAN_D):
            step = -1 if sc in (K.KSCAN_LEFT, K.KSCAN_A) else 1
            self.focus = order[(order.index(self.focus) + step) % len(order)]
        elif ok:
            self.open_seat(self.focus)
        return True

    def open_seat(self, pid):
        opts = self.seat_options()
        self.open = pid
        self.focus = pid
        self.opt = opts.index(self.who[pid]) if self.who[pid] in opts else 0

    # ------------------------------------------------------------------ экран

    def seat_rects(self):
        """Списки в ряд сверху: над каждой половиной — её места (левую половину не заслоняет «←»)."""
        half = WIDTH // 2
        out = {}
        for col, team in enumerate(TEAMS):
            mine = [p for p in POSITIONS[self.mode] if team_of(p) == team]
            x0 = col * half + (84 if col == 0 else 12)
            w = (half - (84 if col == 0 else 12) - 12 - 8 * (len(mine) - 1)) // len(mine)
            for k, pid in enumerate(mine):
                out[pid] = pygame.Rect(x0 + k * (w + 8), DROP_Y, w, DROP_H)
        return out

    def draw_seats_row(self, colors):
        """Ряд списков; colors — цвет стороны (по выбранному герою)."""
        s = self.app.screen
        rects = self.seat_rects()
        for pid, rect in rects.items():
            team = team_of(pid)
            who = self.who[pid]
            bot = who.startswith("bot:")
            on = self.focus == pid or self.ui.hovered(rect)
            pygame.draw.rect(s, (30, 33, 45), rect, border_radius=8)
            pygame.draw.rect(s, WHITE if on else (GREY if bot else colors[team]), rect, 2, border_radius=8)
            label = self.who_name(who)
            if self.mode == "2v2" and not bot and self.captain.get(team) == who:
                label = "★ " + label
            img = self.app.small.render(label, True, GREY if bot else WHITE)
            if img.get_width() > rect.w - 36:
                img = pygame.transform.smoothscale(img, (rect.w - 36, img.get_height()))
            s.blit(img, img.get_rect(midleft=(rect.x + 10, rect.centery)))
            arrow = self.app.small.render("▼", True, GREY)
            s.blit(arrow, arrow.get_rect(midright=(rect.right - 10, rect.centery)))
            self.ui.hit(rect, lambda pid=pid: self.open_seat(pid))
        if self.open:
            self.draw_seat_dropdown(rects[self.open])

    def draw_seat_dropdown(self, under):
        """Открытый список: под местом; щелчок — выбрать, мимо — закрыть."""
        s = self.app.screen
        opts = self.seat_options()
        h = 32
        box = pygame.Rect(under.x, under.bottom + 2, max(under.w, 260), h * len(opts) + 8)
        box.right = min(box.right, WIDTH - 4)
        box.bottom = min(box.bottom, HEIGHT - 4)
        self.ui.hits = []                                 # пока открыт — щелчки только по нему
        self.ui.hit(pygame.Rect(0, 0, WIDTH, HEIGHT), lambda: setattr(self, "open", None))
        pygame.draw.rect(s, (24, 26, 36), box, border_radius=8)
        pygame.draw.rect(s, WHITE, box, 2, border_radius=8)
        taken = {w: p for p, w in self.who.items() if not w.startswith("bot:")}
        for k, who in enumerate(opts):
            r = pygame.Rect(box.x + 4, box.y + 4 + k * h, box.w - 8, h)
            if k == self.opt:
                pygame.draw.rect(s, (55, 60, 85), r, border_radius=6)
            label = self.who_name(who)
            if who in taken and taken[who] != self.open:
                label += "  ·  " + t("seats.taken")
            img = self.app.small.render(label, True, WHITE)
            s.blit(img, img.get_rect(midleft=(r.x + 10, r.centery)))

            def choose(who=who):
                self.set_seat(self.open, who)
                self.open = None
            self.ui.hit(r, choose, hover=lambda k=k: setattr(self, "opt", k))
