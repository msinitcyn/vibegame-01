"""Подключён к серверу, а на экране — меню (настройки, справка, повторы…): соединение живёт дальше.

Лобби и комната (выбор героя, партия на паузе) обрабатываются каждый кадр в фоне (background_net); всё, что
случилось там, — уведомлением поверх меню (toast): вызов на поединок (принять / отказаться прямо в нём),
«соперник найден», «партия начинается», «пауза снята», чат, «соперник ушёл». Щелчок по уведомлению — туда
(в лобби или в партию), чтобы другие не ждали. В меню первым пунктом — «Вернуться в лобби» / «В партию»,
последним — «Отключиться».

Уведомление рисуется поверх любого экрана меню перед показом кадра (show_frame вместо pygame.display.flip).

A11-2a: это объект, а не примесь `Game`. Зависимости — конструктором: `net_session` (уведомление и
соединения), `app` (экран и шрифты), `ui` (клики), `screen_stack` (где мы) и пять действий экранов,
которые пока живут в `Game`: `net_frame`, `leave_net`, `lobby_frame`, `poll_connecting`,
`answer_challenge`; `connecting()` — идёт ли подключение к серверу (браузер).
"""
import time

import pygame

from .client_common import LOBBY_STATES
from .config import AMMO_COLOR, GREY, WHITE, WIDTH
from .i18n import t

_real_flip = pygame.display.flip   # настоящий показ кадра (игра подменяет pygame.display.flip на show_frame)
TOAST_TIME = 6.0                  # сколько видно уведомление (вызов — пока не истёк)


class Away:
    """Уход в меню при живом соединении: фоновая сеть и уведомления поверх экрана."""

    def __init__(self, net_session, app, ui, screen_stack, net_frame, leave_net,
                 lobby_frame, poll_connecting, answer_challenge, connecting):
        self.net_session = net_session
        self.app = app
        self.ui = ui
        self.screen_stack = screen_stack
        self.net_frame = net_frame
        self.leave_net = leave_net
        self.lobby_frame = lobby_frame
        self.poll_connecting = poll_connecting
        self.answer_challenge = answer_challenge
        self.connecting = connecting

    # ------------------------------------------------------------------ где сейчас игрок

    def connected(self):
        """Подключён к серверу (лобби или комната), не разминка."""
        return bool(getattr(self.net_session, "lobby_conn", None) or getattr(self.net_session, "net", None)) and not getattr(self.net_session, "warmup", False)

    def is_away(self):
        """Подключён, а на экране — меню (не лобби и не партия)."""
        return self.connected() and self.screen_stack.name not in LOBBY_STATES + ("play",)

    def back_to_server(self):
        """Из меню — туда, где ждут: в комнату (партия, выбор героя) или в лобби."""
        self.net_session.toast = None
        if getattr(self.net_session, "net", None):
            self.screen_stack.replace("play")
        elif getattr(self.net_session, "lobby_conn", None):
            self.screen_stack.replace("lobby")

    def disconnect(self):
        self.net_session.toast = None
        self.leave_net()

    # ------------------------------------------------------------------ фон

    def background_net(self, dt):
        """Меню при подключении: лобби и комната живут дальше. Если там что-то изменилось (нашли соперника,
        закрыли комнату), экран остаётся меню, а игроку — уведомление."""
        if not self.is_away():
            if self.connecting():                         # браузер: подключение к серверу идёт без ожидания
                self.poll_connecting()
            return
        state = self.screen_stack.name
        hold, phase = getattr(self.net_session, "net_hold", None), getattr(self.net_session, "net_phase", None)
        lobby_before = getattr(self.net_session, "lobby_conn", None)
        if getattr(self.net_session, "net", None):
            if not self.net_frame(dt):
                self.leave_net(t(self.net_session.net_end), voluntary=False)
                self.screen_stack.replace(state if state not in ("join",) else "menu")
                self.show_toast(t(self.net_session.net_end))
                return
            if hold and not getattr(self.net_session, "net_hold", None):
                self.show_toast(t("away.unhold"), go=True)
            if phase != "countdown" and getattr(self.net_session, "net_phase", None) == "countdown":
                self.show_toast(t("away.starting"), go=True)
            if getattr(self.net_session, "lobby_conn", None) and not lobby_before:     # комнату закрыли — снова лобби
                self.show_toast(t("away.room_closed"), go=True)
        elif getattr(self.net_session, "lobby_conn", None):
            self.lobby_frame()
            if getattr(self.net_session, "net", None):              # нашёлся соперник / вошли в партию
                self.show_toast(t("away.found"), go=True)
            elif getattr(self.net_session, "incoming", None) and not (self.net_session.toast or {}).get("challenge"):
                self.show_toast(t("lobby.challenged", name=self.net_session.incoming["name"]), challenge=True,
                                until=self.net_session.incoming["until"])
        if self.screen_stack.name != state:               # переход случился в фоне — экран прежний
            if self.screen_stack.name in LOBBY_STATES + ("play", "join"):
                self.screen_stack.replace(state)

    def show_toast(self, text, go=False, challenge=False, until=None):
        self.net_session.toast = {"text": text, "go": go, "challenge": challenge,
                      "until": until or time.monotonic() + TOAST_TIME}

    def chat_toast(self, name, text):
        """Сообщение в чате, пока игрок в меню."""
        if self.is_away():
            self.show_toast(f"{name}: {text}", go=True)

    # ------------------------------------------------------------------ рисование

    def show_frame(self):
        """Показать кадр: поверх меню — уведомление и строка «на сервере», потом flip."""
        if self.is_away():
            self.draw_away_overlay()
        _real_flip()

    def draw_away_overlay(self):
        s = self.app.screen
        line = t("away.online", server=getattr(self.net_session, "lobby_server", None) or getattr(self.net_session, "net_addr", "") or "?")
        img = self.app.tiny_text.render(line, True, (120, 220, 140))
        s.blit(img, img.get_rect(topright=(WIDTH - 10, 8)))
        toast = getattr(self.net_session, "toast", None)
        if toast and time.monotonic() > toast["until"]:
            self.net_session.toast = toast = None
        if toast and toast.get("challenge") and not getattr(self.net_session, "incoming", None):
            self.net_session.toast = toast = None                     # вызов отменили или он истёк
        if not toast:
            return
        box = pygame.Rect(0, 0, 560, 74 if toast.get("challenge") else 48)
        box.midtop = (WIDTH // 2, 10)
        pygame.draw.rect(s, (30, 34, 48), box, border_radius=12)
        pygame.draw.rect(s, AMMO_COLOR, box, 2, border_radius=12)
        img = self.app.font.render(toast["text"], True, WHITE)
        if img.get_width() > box.w - 24:
            img = pygame.transform.smoothscale(img, (box.w - 24, img.get_height()))
        s.blit(img, img.get_rect(center=(box.centerx, box.y + 24)))
        if toast.get("challenge"):
            for k, (label, accept) in enumerate(((t("lobby.accept"), True), (t("lobby.decline"), False))):
                r = pygame.Rect(0, 0, 150, 26)
                r.center = (box.centerx + (k * 2 - 1) * 90, box.bottom - 18)
                pygame.draw.rect(s, (55, 60, 85) if self.ui.hovered(r) else (40, 44, 62), r, border_radius=6)
                pygame.draw.rect(s, GREY, r, 1, border_radius=6)
                lab = self.app.small.render(label, True, WHITE)
                s.blit(lab, lab.get_rect(center=r.center))
                self.ui.hit(r, lambda accept=accept: self.toast_answer(accept))
        else:
            self.ui.hit(box, self.toast_click)

    def toast_click(self):
        go = (self.net_session.toast or {}).get("go")
        self.net_session.toast = None
        if go:
            self.back_to_server()

    def toast_answer(self, accept):
        self.net_session.toast = None
        self.answer_challenge(accept)
        if accept:
            self.screen_stack.replace("lobby")      # соперник ждёт: сразу туда (партию откроет лобби)
