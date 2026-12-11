"""Ввод: клавиатура (по физическим клавишам), геймпады, мышь (в партии и в меню), прицел.

A11-2g: это объект `Input`, а не примесь `Game`. Поведение и зависимости — в объекте; состояние
ввода пока остаётся в `Game` (один источник) и читается через `InputContext` с живым доступом.
`Game` держит `input` и пересылает прежние точки входа тонкими делегатами."""
import math

import pygame

from .commands import Command, REACH_FAR
from .i18n import t
from .items import item_name, ring_color
from .platform import WEB
from . import keys
from . import screen_pick
from .snapshot import player as snap_player
from .ui.pointer import Pointer
from . import config
from . import settings
from .config import CHARGE_ITEMS, HEIGHT, TOP, WIDTH
from .gamepad import (
    PAD_AIM_RESET,
    PAD_DOWN,
    PAD_FIRE,
    PAD_ITEM_BUTTONS,
    PAD_LEFT,
    PAD_MELEE,
    PAD_RIGHT,
    PAD_UP,
)
from .match import STEP
from .render import DIR
from .sprites import reload_all
from .client_common import PLAYER_IDS, MENU_STATES
from .screen_table import pad_layouts


class InputContext:
    """Узкий API приложения для ввода (A11-2g).

    Объекты и действия — напрямую; состояние ввода — живой доступ к полям `Game`.
    """

    STATE_FIELDS = frozenset("""_field_bg aim_reset aim_source armed common_keys controls drag_item
        entry_name entry_row focused held hits hover_from keys_net menu_index mouse_captured mouse_pos
        lobby_typing mouse_quiet movie movie_back pad_index pause_index pick_ctl picked_match seats stick_aim
        state test_bot ui_mouse walk_code walk_hold walk_pid walk_to watching""".split())

    def __init__(self, app, session, net_session, play_view, screen_stack, chat, settings_view,
                 keys_view, pads, seat_ctl, addon_screens, context,
                 account_text, leave_room, end_movie, net_pick_control, net_pick_side,
                 net_pick_switch, send_ready, set_name, set_replay_dir, start_movie,
                 start_warmup, stop_warmup, sync_menu, restart, replay_key, repick,
                 pick_field_click, pick_field_key, popup, item_at, burn_at, shop_at, shop_cursor,
                 shops_visible, human_pids, keys_key, lobby_chat_type, pop_memo, net_keys_mode,
                 screen_key, get_state, set_state):
        object.__setattr__(self, "_state_fields", self.STATE_FIELDS)
        object.__setattr__(self, "get_state", get_state)
        object.__setattr__(self, "set_state", set_state)
        self.app = app
        self.session = session
        self.net_session = net_session
        self.play_view = play_view
        self.screen_stack = screen_stack
        self.chat = chat
        self.settings_view = settings_view
        self.keys_view = keys_view
        self.pads = pads
        self.seat_ctl = seat_ctl
        self.addon_screens = addon_screens
        self.context = context
        self.account_text = account_text
        self.leave_room = leave_room
        self.end_movie = end_movie
        self.net_pick_control = net_pick_control
        self.repick = repick
        self.net_pick_side = net_pick_side
        self.net_pick_switch = net_pick_switch
        self.send_ready = send_ready
        self.set_name = set_name
        self.set_replay_dir = set_replay_dir
        self.start_movie = start_movie
        self.start_warmup = start_warmup
        self.stop_warmup = stop_warmup
        self.sync_menu = sync_menu
        self.restart = restart
        self.replay_key = replay_key
        self.pick_field_click = pick_field_click
        self.pick_field_key = pick_field_key
        self.popup = popup
        self.item_at = item_at
        self.burn_at = burn_at
        self.shop_at = shop_at
        self.shop_cursor = shop_cursor
        self.shops_visible = shops_visible
        self.human_pids = human_pids
        self.keys_key = keys_key
        self.lobby_chat_type = lobby_chat_type
        self.pop_memo = pop_memo
        self.net_keys_mode = net_keys_mode
        self.screen_key = screen_key

    def __getattr__(self, name):
        if name in self.__dict__.get("_state_fields", ()):
            return self.__dict__["get_state"](name)
        raise AttributeError(name)

    def __setattr__(self, name, value):
        if name in self.__dict__.get("_state_fields", ()):
            self.__dict__["set_state"](name, value)
        else:
            object.__setattr__(self, name, value)


class Input:
    """Клавиатура, мышь, геймпады, прицел, пауза, ходьба и покупки."""

    def __init__(self, ctx):
        self.ctx = ctx

    def on_key(self, sc):
        """Нажатие клавиши (физической или «виртуальной» от геймпада)."""
        if sc == pygame.KSCAN_F5:
            # перечитать картинки с диска — удобно, пока рисуешь в редакторе
            reload_all()
            self.ctx._field_bg = None         # фон поля перерисуется из новых картинок
            from . import demos, fx       # и сценки справки, и числа эффектов — из файлов
            demos.reload_all()
            fx.reload_all()
            self.ctx.pop_memo("_demos")
            self.ctx.pop_memo("_demo_bg")
        if sc == pygame.KSCAN_F11:
            self.ctx.app.toggle_fullscreen()
            self.ctx.held.clear()
        if self.ctx.state == "movie":                 # ролик: Esc — пропустить; F5 — перечитать и сначала
            if sc == pygame.KSCAN_ESCAPE:
                self.ctx.end_movie()
            elif sc == pygame.KSCAN_F5 and self.ctx.movie:
                from . import movie
                movie.reload_all()
                self.ctx.start_movie(self.ctx.movie.name, self.ctx.movie_back)
            return
        if getattr(self.ctx.session, "replay", None):         # повтор партии: только просмотр
            self.ctx.replay_key(sc)
            return
        screen = self.ctx.screen_stack.current()      # экраны вне партии — по таблице (duel/screen_table.py)
        if screen is not None and screen.key and self.ctx.chat.menu_key(sc):   # ~ — консоль и вне партии
            return
        if screen is not None and screen.key:
            self.ctx.screen_key(screen.key, sc)
            return
        if self.ctx.chat.key(sc):                 # чат по сети: T — написать; пока пишешь, клавиши — в чат
            return
        if sc in self.ctx.common_keys["pause"]:   # P (переназначается) — пауза: по сети — для всех (снова — снять), иначе — своя
            self.pause_key_p()
            return
        if sc == pygame.KSCAN_ESCAPE:
            if self.ctx.net_session.net and self.ctx.net_session.net_waiting and not self.ctx.net_session.warmup and not self.ctx.watching and not self.ctx.session.snap["winner"]:
                self.ctx.state = "menu"       # выбор героя по сети: в меню, место держится (выйти — «Покинуть»)
                self.ctx.sync_menu()
                self.ctx.menu_index = 0
            elif self.ctx.session.snap["winner"] or self.ctx.watching:
                self.quit_match()         # партия кончилась, зритель — выходим, как раньше
            else:
                self.ctx.session.paused = not self.ctx.session.paused     # в партии Esc — пауза, а не выход
                self.ctx.pause_index = 0
                self.ctx.held.clear()
            return
        if self.ctx.session.paused:
            self.pause_key(sc)
            return
        if self.ctx.watching:                 # зритель: только Esc (выше)
            return
        if self.ctx.pick_field_key and self.ctx.pick_field_key(sc):
            return
        if self.ctx.net_session.net and self.ctx.net_session.net_waiting:          # лобби по сети: готовность и герой
            ctl, side = self.ctx.net_pick_control(), self.ctx.net_pick_side()
            if sc in (pygame.KSCAN_RETURN, pygame.KSCAN_KP_ENTER, pygame.KSCAN_SPACE):
                screen_pick.press(ctl, side)
            elif sc in (pygame.KSCAN_BACKSPACE, pygame.KSCAN_DELETE):
                screen_pick.release(ctl, side)
            elif sc == pygame.KSCAN_TAB:
                self.ctx.net_pick_switch()
            elif sc in (pygame.KSCAN_LEFT, pygame.KSCAN_A, pygame.KSCAN_RIGHT, pygame.KSCAN_D):
                screen_pick.move(ctl, side, -1 if sc in (pygame.KSCAN_LEFT, pygame.KSCAN_A) else 1)
            elif sc in (pygame.KSCAN_UP, pygame.KSCAN_W, pygame.KSCAN_DOWN, pygame.KSCAN_S):
                screen_pick.spell_step(self.ctx.context, ctl, side, -1 if sc in (pygame.KSCAN_UP, pygame.KSCAN_W) else 1)
            return
        if self.ctx.session.snap["winner"] and sc == pygame.KSCAN_R:
            if self.ctx.net_session.warmup:
                self.ctx.start_warmup()       # разминка — ещё раз
            elif self.ctx.net_session.net:
                self.ctx.send_ready(True)     # реванш — когда готовы оба
            elif self.ctx.picked_match:
                self.ctx.repick()             # партия с экрана выбора — снова выбор игроков и героев
            else:
                self.ctx.restart()
                self.ctx.play_view.countdown = float(config.COUNTDOWN)
        if not self.ctx.session.snap["winner"]:
            # нажатия копятся в команду и применяются в ближайшем такте матча. В «Одном игроке» (сеть, разминка,
            # бот) — своему магу, и одно нажатие — одно действие (набор клавиш там один на оба места: иначе
            # двойное нажатие ячейки сработало бы за одно)
            own = self.own_pid() if self.ctx.net_keys_mode() else None
            actions = []
            for layout, c in self.ctx.controls.items():
                pid = who = own or self.layout_pid(layout)
                if who is None:                   # 2×2: раскладка никому не досталась
                    continue
                if sc in c.fire:
                    actions.append((who, "fire", None))
                if sc in c.melee:
                    actions.append((who, "melee", None))
                if sc in c.burn:
                    actions.append((who, "burn", None))
                for i, ks in enumerate(c.items):
                    if sc in ks:
                        actions.append((who, "slot", i))
                if sc in c.aim:
                    self.reset_aim(pid)
                if sc in c.walk:
                    self.start_walk(pid, sc)
            for a in dict.fromkeys(actions):      # без повторов, по порядку
                self.press(*a)

    def quit_match(self):
        """Выйти из партии: разминка — в лобби, по сети — из комнаты, за одним компьютером — в меню."""
        self.ctx.session.paused = False
        if self.ctx.net_session.warmup:
            self.ctx.stop_warmup()
        elif self.ctx.net_session.net:
            self.ctx.leave_room()
        else:
            self.ctx.state = "menu"

    PAUSE_ROWS = ("resume", "settings", "quit")
    NET_PAUSE_ROWS = ("resume", "hold", "settings", "quit")

    def net_match(self):
        """Партия по сети за игрока (не разминка, не зритель) — есть общая пауза."""
        return bool(self.ctx.net_session.net) and not self.ctx.net_session.warmup and not self.ctx.watching

    def pause_rows(self):
        return self.NET_PAUSE_ROWS if self.net_match() else self.PAUSE_ROWS

    def pause_key(self, sc):
        """Пауза: ↑/↓ — строка, Enter — выбрать (Esc — продолжить, см. on_key)."""
        K = pygame
        if sc in (K.KSCAN_W, K.KSCAN_UP):
            self.ctx.pause_index = (self.ctx.pause_index - 1) % len(self.pause_rows())
        elif sc in (K.KSCAN_S, K.KSCAN_DOWN):
            self.ctx.pause_index = (self.ctx.pause_index + 1) % len(self.pause_rows())
        elif sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE):
            self.pause_select(self.pause_rows()[self.ctx.pause_index])

    def pause_key_p(self):
        """P: за одним компьютером и в разминке — пауза / продолжить; по сети — «Пауза для всех» или
        «Снять паузу» (как в меню), меню при этом не открывается."""
        if self.ctx.session.snap.get("winner") or self.ctx.watching or (self.ctx.net_session.net and self.ctx.net_session.net_waiting and not self.ctx.net_session.warmup):
            return
        if self.net_match():
            self.pause_select("hold")
            return
        self.ctx.session.paused = not self.ctx.session.paused
        self.ctx.pause_index = 0
        self.ctx.held.clear()

    def pause_select(self, row):
        if row == "hold":                 # по сети: общая пауза / снять её (снять может любой)
            if self.ctx.net_session.net_hold:
                self.ctx.net_session.net.send({"type": "resume"})
            elif self.ctx.net_session.net_can_hold.get(self.ctx.net_session.me):
                self.ctx.net_session.net.send({"type": "pause"})
        elif row == "resume":
            self.ctx.session.paused = False
            self.ctx.held.clear()
        elif row == "settings":
            self.ctx.settings_view.back = "play"
            self.ctx.settings_view.page = "main"
            self.ctx.settings_view.index = 0
            self.ctx.state = "settings"
        else:
            self.quit_match()

    def on_text(self, text):
        """Набранный текст (по раскладке, любой язык) — в имя игрока, если выбрана строка «Имя»;
        на экране входа — в имя или пароль."""
        if self.ctx.state == "account":
            self.ctx.account_text(text)
            return
        if self.ctx.chat.typing:
            self.ctx.chat.typed(text)
            return
        if self.ctx.state == "lobby" and getattr(self.ctx, "lobby_typing", False):
            self.ctx.lobby_chat_type(text)
            return
        if self.ctx.state == "entry" and self.ctx.entry_row == 0:
            chars = "".join(ch for ch in text if ch.isprintable())
            self.ctx.entry_name = (self.ctx.entry_name + chars)[:settings.NAME_MAX]
            return
        if self.ctx.state == "settings" and self.ctx.settings_view.rows and \
                self.ctx.settings_view.rows[min(self.ctx.settings_view.index, len(self.ctx.settings_view.rows) - 1)] == "name":
            chars = "".join(ch for ch in text if ch.isprintable())
            self.ctx.set_name((self.ctx.app.settings["name"] + chars)[:settings.NAME_MAX])
        elif self.ctx.state == "addon":
            self.ctx.addon_screens.text(text)
        elif self.ctx.state == "settings" and self.ctx.settings_view.rows and \
                self.ctx.settings_view.rows[min(self.ctx.settings_view.index, len(self.ctx.settings_view.rows) - 1)] == "replay_dir":
            self.ctx.set_replay_dir(self.ctx.app.settings.get("replay_dir", "") + "".join(ch for ch in text if ch.isprintable()))

    def pad_keys(self):
        """Кнопки геймпада в меню-экранах -> клавиши (None — экран не меню, см. on_pad)."""
        layouts = pad_layouts()
        screen = self.ctx.screen_stack.current()
        if screen is not None:                     # экраны вне партии — раскладка из таблицы (pick — своя, on_pad)
            return layouts.get(screen.pad) if screen.pad else None
        B = pygame
        back = layouts["back"]
        ok = {B.CONTROLLER_BUTTON_A: B.KSCAN_RETURN}
        if self.ctx.watching:                          # зритель: только выход
            return back
        if self.ctx.net_session.net and self.ctx.net_session.net_waiting:          # выбор героя по сети: ←/→ — герой (on_pad)
            return {**ok, **back}
        if self.ctx.session.paused:                            # пауза: крестовина, ✕ — выбрать, Start/○ — продолжить
            return layouts["pause"]
        return None

    def pick_pad(self, ctl, side, btn, menu=True):
        """Геймпад на выборе героев: крестовина ←/→ — герои, ↑/↓ — артефакты, ✕ — «выбрать» (ещё раз — снять),
        ○/□ — снять (снимать нечего — в меню, если menu). True — кнопка съедена."""
        B = pygame
        if btn in (B.CONTROLLER_BUTTON_DPAD_LEFT, PAD_LEFT, B.CONTROLLER_BUTTON_DPAD_RIGHT, PAD_RIGHT):
            screen_pick.move(ctl, side, -1 if btn in (B.CONTROLLER_BUTTON_DPAD_LEFT, PAD_LEFT) else 1)
        elif btn in (B.CONTROLLER_BUTTON_DPAD_UP, PAD_UP, B.CONTROLLER_BUTTON_DPAD_DOWN, PAD_DOWN):
            screen_pick.spell_step(self.ctx.context, ctl, side, -1 if btn in (B.CONTROLLER_BUTTON_DPAD_UP, PAD_UP) else 1)
        elif btn in (B.CONTROLLER_BUTTON_A, B.CONTROLLER_BUTTON_START):
            screen_pick.press(ctl, side)
        elif btn == B.CONTROLLER_BUTTON_Y and not menu:      # по сети: своя сторона / сторона бота
            self.ctx.net_pick_switch()
        elif btn in (B.CONTROLLER_BUTTON_X, B.CONTROLLER_BUTTON_B):
            if not screen_pick.release(ctl, side):
                if not menu:
                    return False
                self.ctx.state = "menu"
        else:
            return False
        return True

    def on_pad(self, iid, btn):
        """Кнопка геймпада -> соответствующая клавиша его игрока."""
        i = self.ctx.pads.index(iid)
        if i is None:
            return
        pid = self.pad_side(i)        # чей это геймпад (в меню — неважно)
        B = pygame
        if self.ctx.state == "pick":          # геймпад игрока — его сторона выбора (или сторона ботов)
            side = self.ctx.seat_ctl.pick_side(f"pad:{i}")
            if side is None:
                return
            self.pick_pad(self.ctx.pick_ctl, side, btn)
            return
        if self.ctx.state == "play" and self.ctx.net_session.net and self.ctx.net_session.net_waiting and not self.ctx.watching:
            if self.pick_pad(self.ctx.net_pick_control(), self.ctx.net_pick_side(), btn, menu=False):
                return
        keys = self.pad_keys()
        if keys is not None:
            if btn in keys:
                self.on_key(keys[btn])
            return
        if pid is None:                   # лишний геймпад — в партии не участвует
            return
        if btn == B.CONTROLLER_BUTTON_START:
            self.on_key(B.KSCAN_ESCAPE)
        elif self.ctx.session.snap["winner"]:
            # пауза после победы, чтобы случайное нажатие ✕ не перезапустило игру
            if btn == B.CONTROLLER_BUTTON_A and pygame.time.get_ticks() - self.ctx.play_view.win_time > 1000:
                self.on_key(B.KSCAN_R)
        elif btn in (B.CONTROLLER_BUTTON_RIGHTSHOULDER, PAD_FIRE):
            self.press(pid, "fire")
        elif btn == PAD_AIM_RESET:            # R2 — прицел прямо на соперника
            self.reset_aim(pid)
        elif btn in (B.CONTROLLER_BUTTON_LEFTSHOULDER, PAD_MELEE):
            self.press(pid, "melee")
        elif btn in PAD_ITEM_BUTTONS:
            self.press(pid, "slot", PAD_ITEM_BUTTONS.index(btn))

    def pad_side(self, i):
        """Чей геймпад номер i: по сети — только свой; за одним компьютером при одном геймпаде
        он у правого игрока (левый — клавиатура и мышь), при двух — первый у левого, второй у правого."""
        if self.ctx.net_session.net:
            return self.ctx.net_session.me if i == self.ctx.pad_index else None
        if self.local_seats() is not None:
            return self.ctx.seats.get(f"pad:{i}")
        n = len(self.ctx.pads.pads)
        if n >= 2:
            return PLAYER_IDS[i] if i < len(PLAYER_IDS) else None
        return "red" if i == 0 else None

    def pad_of(self, pid):
        """Номер геймпада игрока pid или None."""
        for i in range(len(self.ctx.pads.pads)):
            if self.pad_side(i) == pid:
                return i
        return None

    def pad_held(self):
        """Направления с геймпадов в виде «зажатых» меток ("pad", игрок, направление) —
        не зависят от того, какие клавиши назначены (их можно и снять)."""
        out = set()
        for i in range(len(self.ctx.pads.pads)):
            pid = self.pad_side(i)
            if pid is None:
                continue
            dx, dy = self.ctx.pads.direction(i)
            if dy < 0:
                out.add(("pad", pid, "up"))
            elif dy > 0:
                out.add(("pad", pid, "down"))
            if dx < 0:
                out.add(("pad", pid, "left"))
            elif dx > 0:
                out.add(("pad", pid, "right"))
        return out

    def local_seats(self):
        """Места «2 vs 2» за этим компьютером ({устройство: маг}) или None."""
        seats = getattr(self.ctx, "seats", None)
        return seats if seats is not None and not self.ctx.net_session.net and self.ctx.state != "pick" else None

    def layout_pid(self, layout):
        """Каким магом управляет раскладка клавиатуры ("blue" — левая с мышью, "red" — правая)."""
        seats = self.local_seats()
        return seats.get("kb:" + layout) if seats is not None else layout

    def pid_layout(self, pid):
        """Чья раскладка у мага pid (None — у него только геймпад или он бот)."""
        seats = self.local_seats()
        if seats is None:
            return pid if pid in self.ctx.controls else None
        return next((d[3:] for d, p in seats.items() if p == pid and d.startswith("kb:")), None)

    def axis(self, pid, held):
        """Куда тянут зажатые клавиши (и геймпад) игрока pid: (dx, dy), каждое -1, 0 или 1."""
        layout = self.pid_layout(pid)
        c = self.ctx.controls[layout] if layout else None

        def on(direction):
            return (c is not None and any(k in held for k in getattr(c, direction))) or ("pad", pid, direction) in held
        return on("right") - on("left"), on("down") - on("up")

    def press(self, pid, action, slot=None):
        """Нажатие действия игрока pid (с клавиатуры, мыши или геймпада) — в команду ближайшего такта."""
        if self.ctx.session.snap["winner"]:
            return
        cmd = self.ctx.play_view.pending.setdefault(pid, Command())
        if action == "fire":
            armed = self.armed_slot(pid)
            p = snap_player(self.ctx.session.snap, pid) or {}
            charges = (p.get("items") or [None] * (armed + 1))[armed] if armed is not None else None
            if armed is not None and (not self.ctx.app.settings.get("quick_items", True) or charges == "watertrio"):
                cmd.use_slot = armed          # медленный режим/зарядный артефакт — по кнопке атаки
                if charges != "watertrio":
                    self.ctx.armed.pop(pid, None)  # у Водяного залпа ещё есть заряды — оставляем выбранным
                return
            cmd.fire = True
        elif action == "melee":
            cmd.melee = True
        elif action == "burn":
            cmd.burn = True
        elif action == "slot":
            self.slot_press(pid, slot)

    def own_pid(self):
        """Свой маг в «Одном игроке»: по сети и в разминке — своё место (в 2×2 и напарник), с ботом — синий."""
        me = getattr(self.ctx.net_session, "me", None)
        return me if me in ("blue", "red", "blue2", "red2") else "blue"

    # ------------------------------------------------------------------ артефакты: выбрать, потом применить

    def slot_press(self, pid, slot):
        """Ячейка артефакта: первое нажатие — выбрать (видно только тебе: подсветка ячейки, куда встанет
        заклинание), второе той же ячейки — применить; другая ячейка — выбрать её."""
        p = snap_player(self.ctx.session.snap, pid)
        items = p.get("items", []) if p else []
        kind = items[slot] if 0 <= slot < len(items) else None
        if kind is None:
            self.ctx.armed.pop(pid, None)
            return
        if kind in CHARGE_ITEMS:          # зарядный артефакт: выбрать, потом ЛКМ на каждый заряд
            self.ctx.armed[pid] = (slot, kind)
            self.ctx.popup(t("popup.armed", item=item_name(kind)), pid, ring_color(kind))
            return
        if self.ctx.app.settings.get("quick_items", True):
            self.ctx.play_view.pending[pid].use_slot = slot     # быстро: сразу применить
            self.ctx.armed.pop(pid, None)
            return
        if self.ctx.armed.get(pid) == (slot, kind):
            self.ctx.play_view.pending[pid].use_slot = slot     # второе нажатие — применить
            self.ctx.armed.pop(pid, None)
            return
        self.ctx.armed[pid] = (slot, kind)
        self.ctx.popup(t("popup.armed", item=item_name(kind)), pid, ring_color(kind))

    def armed_slot(self, pid):
        """Выбранная ячейка игрока pid или None (артефакт в ней сменился или пропал — выбор снимается)."""
        a = self.ctx.armed.get(pid)
        if a is None:
            return None
        p = snap_player(self.ctx.session.snap, pid)
        items = p.get("items", []) if p else []
        slot, kind = a
        if slot >= len(items) or items[slot] != kind or self.ctx.session.snap.get("winner"):
            self.ctx.armed.pop(pid, None)
            return None
        return slot

    def pointer(self):
        """Преобразование экран ↔ поле для текущей партии (снимок знает размер поля)."""
        size = (getattr(self.ctx.session, "snap", None) or {}).get("field")
        return Pointer((WIDTH, HEIGHT), tuple(size) if size else None)

    def field_scale(self):
        """Во сколько раз поле партии больше окна: 1×1 — 1, 2×2 — FIELD_2V2 (снимок знает размер поля)."""
        return self.pointer().scale

    def my_pids(self):
        """Чьи выборы артефактов видны на этом экране: по сети — только свой маг, за одним компьютером — оба."""
        if getattr(self.ctx, "watching", False):
            return []
        if self.ctx.net_session.net or getattr(self.ctx.net_session, "warmup", False):
            return [self.own_pid()]
        if self.local_seats() is not None:
            return self.ctx.human_pids()
        return ["blue", "red"]

    def aim_by_move(self, pid=None):
        """Прицел «по движению» (стик и мышь не целятся) — только у двоих за одним компьютером и только если
        выбран в настройках. По сети, в разминке, в тесте с ботом, в браузере — всегда стик и мышь."""
        if self.ctx.app.settings.get("aim_mode", "move") == "move" and not (
                self.ctx.net_session.net or self.ctx.net_session.warmup or getattr(self.ctx.net_session, "lobby_conn", None) or getattr(self.ctx, "test_bot", None)
                or getattr(self.ctx.session, "replay", None) or WEB):
            return True
        seats = self.local_seats()                # места: у правой раскладки нет ни мыши, ни стика — по движению
        return bool(seats and pid is not None and seats.get("kb:red") == pid)

    def mouse_side(self):
        """Кто целится мышью: по сети — свой маг; за одним компьютером — левый, если геймпадов меньше двух.
        В режиме прицела «по движению» мышь не используется."""
        if self.aim_by_move():
            return None
        if self.ctx.net_session.net:
            return self.ctx.net_session.me
        if self.local_seats() is not None:                    # 2×2: мышь — у левой раскладки
            return self.layout_pid("blue")
        return "blue" if len(self.ctx.pads.pads) < 2 else None

    def mouse_factor(self):
        """Скорость перекрестия: уровень 1 → 0,2, 5 → 1, 10 → 2."""
        return self.ctx.app.settings.get("aim_mouse", 5) / 5

    def hawk_click(self, side):
        """Ястреб: щелчок по своему — выбрать; следующий щелчок по полю — послать туда (выбор снимается).
        True — щелчок ушёл на ястреба."""
        pos = self.ctx.mouse_pos
        snap = self.ctx.session.snap
        hawks = [s for s in snap.get("summons", []) if s.get("kind") == "hawk" and s["owner"] == side]
        zombies = [m for m in snap.get("mobs", []) if m.get("zombie") == side]
        sel = getattr(self.ctx, "hawk_sel", None)
        if sel == "zombies" and not zombies or sel not in (None, "zombies") and not any(s["id"] == sel for s in hawks):
            sel = self.ctx.hawk_sel = None            # улетел / зомби кончились — выбор снимается
        if pos is None or not (hawks or zombies):
            return False
        if sel is not None:
            cmd = self.ctx.play_view.pending.setdefault(side, Command())
            cmd.summon_to = (round(pos[0], 1), round(pos[1], 1)) + ((1,) if sel == "zombies" else ())
            self.ctx.hawk_sel = None
            return True
        if any(math.hypot(m["x"] - pos[0], m["y"] - pos[1]) <= m["r"] + 8 for m in zombies):
            self.ctx.hawk_sel = "zombies"             # щелчок по своему зомби — выбраны все зомби
            self.ctx.hawk_side = side
            return True
        from .fx.windkit import EAGLE_ORBIT, EAGLE_SIZE         # орёл кружит — щёлкнуть можно по кругу парения
        hit = next((s for s in hawks if math.hypot(s["x"] - pos[0], s["y"] - pos[1]) <= EAGLE_ORBIT + EAGLE_SIZE // 2),
                   None)
        if hit is None:
            return False
        self.ctx.hawk_sel = hit["id"]
        return True

    def mouse_button_side(self):
        """Чей маг слушается кнопок мыши — при любом режиме прицела: по сети (и в разминке) — свой,
        за одним компьютером — левый, если геймпадов меньше двух."""
        if self.ctx.net_session.net:
            return self.ctx.net_session.me
        if self.local_seats() is not None:
            return self.layout_pid("blue")
        return "blue" if len(self.ctx.pads.pads) < 2 else None

    def in_ui(self):
        """Сейчас на экране меню (мышь — наведение и щелчки), а не партия."""
        if self.ctx.state in MENU_STATES or self.ctx.state == "update":
            return True
        return self.ctx.state == "play" and (self.ctx.session.paused or bool(self.ctx.session.snap.get("winner")) or
                                          bool(self.ctx.net_session.net and self.ctx.net_session.net_waiting and not self.ctx.net_session.warmup))

    def ui_hit(self, pos):
        """Что под курсором: последнее отмеченное (сверху) из self.ctx.hits."""
        if pos is None:
            return None
        return next((h for h in reversed(self.ctx.hits) if h[0].collidepoint(pos)), None)

    def on_mouse_move(self, pos, rel=None):
        """Курсор захвачен (партия) — перекрестие сдвигается на rel·скорость в пределах поля;
        иначе — стоит там, где курсор. В меню — наведение выбирает пункт, как стрелки."""
        self.ctx.ui_mouse = pos                    # HUD/статус-бар видит мышь и при захваченном курсоре
        if not self.ctx.mouse_captured:
            # наведение срабатывает, только когда мышь правда сдвинулась (а не дрогнула на месте):
            # иначе на выборе героев дрожание мыши перебивало бы выбор с клавиатуры
            last = getattr(self.ctx, "hover_from", None)
            moved = last is None or abs(pos[0] - last[0]) + abs(pos[1] - last[1]) >= 4
            if moved:
                self.ctx.hover_from = pos
                self.ctx.mouse_quiet = False
            if self.ctx.state == "addon" and self.ctx.addon_screens.drag and pygame.mouse.get_pressed()[0]:
                self.ctx.addon_screens.text_drag(pos)
            if self.in_ui() and not getattr(self.ctx, "mouse_quiet", False):
                hit = self.ui_hit(pos)
                if hit and hit[2]:
                    hit[2]()
        # перекрестие — в координатах поля (2×2: поле больше окна, рисуется с уменьшением — field_scale)
        fk = self.field_scale()
        fw, fh = WIDTH * fk, (HEIGHT - TOP) * fk
        if self.ctx.mouse_captured and rel is not None and self.ctx.mouse_pos is not None:
            k = self.mouse_factor() * fk
            x = max(0.0, min(fw - 1.0, self.ctx.mouse_pos[0] + rel[0] * k))
            y = max(0.0, min(TOP + fh - 1.0, self.ctx.mouse_pos[1] + rel[1] * k))
            self.ctx.mouse_pos = (x, y)
        else:
            self.ctx.mouse_pos = self.pointer().screen_to_field(pos)
        side = self.mouse_side()
        if side:
            self.ctx.aim_source[side] = "mouse"
            self.ctx.stick_aim.pop(side, None)

    def want_mouse_capture(self):
        return (self.ctx.state == "play" and self.ctx.focused and not self.ctx.session.paused and self.mouse_side() is not None
                and not self.ctx.session.snap.get("winner") and not (self.ctx.net_session.net and self.ctx.net_session.net_waiting and not self.ctx.net_session.warmup))

    def sync_mouse_capture(self):
        """В партии курсор прячется и не уходит из окна (мышь двигает своё перекрестие),
        вне партии — обычный курсор."""
        want = self.want_mouse_capture()
        if want == self.ctx.mouse_captured:
            return
        self.ctx.mouse_captured = want
        try:
            pygame.mouse.set_visible(not want)
            pygame.event.set_grab(want)
        except pygame.error:
            pass
        side = self.mouse_side()
        if want and side:                 # перекрестие — перед своим магом
            p = next((p for p in self.ctx.session.snap.get("players", []) if p["id"] == side), None)
            if p:
                self.ctx.mouse_pos = (p["x"] + DIR[side] * 150, p["y"])

    # ------------------------------------------------------------------ «идти к курсору»

    WALK_ARRIVE = 8                   # ближе стольких пикселей к цели — пришёл
    _DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

    def start_walk(self, pid, code):
        """Нажата клавиша (или кнопка мыши) «идти к курсору»: цель — под курсором; пока зажата — за курсором.
        В «Одном игроке» набор клавиш один на оба места — цель всегда своему магу (а не последнему из двух)."""
        if self.ctx.keys_net:
            pid = getattr(self.ctx.net_session, "me", None) or self.mouse_button_side() or pid
        if self.ctx.mouse_pos is not None:
            self.ctx.walk_to, self.ctx.walk_pid, self.ctx.walk_code = self.ctx.mouse_pos, pid, code
            self.ctx.walk_hold = True

    def walk_move(self, pid, move):
        """Направление мага pid на этот такт: клавиши движения важнее (и отменяют цель); иначе — к цели
        (одно из 8 направлений), пока не дошёл."""
        if getattr(self.ctx, "walk_to", None) is None or pid != getattr(self.ctx, "walk_pid", None):
            return move
        if move != (0, 0):
            self.ctx.walk_to = None
            return move
        if self.ctx.walk_hold:
            if self.ctx.walk_code in self.ctx.held and self.ctx.mouse_pos is not None:
                self.ctx.walk_to = self.ctx.mouse_pos         # держишь — цель едет за курсором
            else:
                self.ctx.walk_hold = False
        p = snap_player(self.ctx.session.snap, pid)
        if not p:
            return move
        dx, dy = self.ctx.walk_to[0] - p["x"], self.ctx.walk_to[1] - p["y"]
        if math.hypot(dx, dy) <= self.WALK_ARRIVE:
            if not self.ctx.walk_hold:
                self.ctx.walk_to = None
            return (0, 0)
        return self._DIRS[round(math.atan2(dy, dx) / (math.pi / 4)) % 8]

    def buy_item(self, side, kind):
        """Купить артефакт для стороны магазина. По сети решает сервер; локально — Match.buy."""
        if not self.ctx.shops_visible() or not isinstance(kind, str):
            return False
        if self.ctx.net_session.net and not self.ctx.net_session.warmup:
            self.ctx.net_session.net.send({"type": "buy", "kind": kind})
            return True
        if self.ctx.session.match is None or side not in self.ctx.play_view.pending:
            return False
        self.ctx.play_view.pending[side].buy = kind          # в ближайшем такте (и в повтор партии)
        return True
        return False

    def on_mouse_up(self, button):
        """Кнопка мыши отпущена — «клавиша» отпущена; закончить перенос артефакта."""
        if getattr(self.ctx, "drag_item", None) and button == self.ctx.drag_item.get("button", 1):
            src = self.ctx.drag_item
            pos = self.ctx.mouse_pos if getattr(self.ctx, "mouse_captured", False) else getattr(self.ctx, "ui_mouse", None)
            dst = self.ctx.item_at(pos)
            if dst and dst["side"] == src["side"] and dst["slot"] != src["slot"]:
                self.ctx.play_view.pending.setdefault(src["side"], Command()).swap = (src["slot"], dst["slot"])
                self.ctx.armed.pop(src["side"], None)
            self.ctx.drag_item = None
            return
        if self.ctx.state == "addon":
            self.ctx.addon_screens.drag = False
        code = keys.mouse_code(button)
        if code is not None:
            self.ctx.held.discard(code)

    def on_mouse_button(self, button, pos=None):
        """В меню: левая — нажать то, что под курсором, правая — назад (как Esc); на экране «Клавиши»,
        пока ждём клавишу, — щелчок назначается (кнопка мыши — тоже клавиша).
        В партии кнопка мыши — клавиша: что ей назначено в «Клавишах» (по умолчанию левая — выстрел,
        правая — удар, средняя — прицел прямо). Левая по полосе магазина — покупка для её стороны."""
        code = keys.mouse_code(button)
        if self.ctx.state == "keys" and self.ctx.keys_view.wait and code is not None:
            self.ctx.keys_key(code)
            return
        if button in (1, 3) and self.ctx.state == "play" and not self.ctx.session.paused \
                and not self.ctx.session.snap.get("winner"):
            # панель: ЛКМ по ячейке — как её клавиша (выбрать / применить), ПКМ — тянуть артефакт в другую ячейку;
            # ЛКМ по кнопке «Жжение земли» — включить. Выстрел и удар при этом не срабатывают.
            hud = self.ctx.mouse_pos if getattr(self.ctx, "mouse_captured", False) else (pos or getattr(self.ctx, "ui_mouse", None))
            who = self.ctx.burn_at(hud)
            if who is not None and who in self.my_pids():
                if button == 1:
                    self.press(who, "burn")
                return
            hit = self.ctx.item_at(hud)
            if hit and hit["side"] in self.my_pids():
                if hit.get("kind"):
                    if button == 1 and self.ctx.get_state("sell_offer")(hit["side"], hit["slot"]) is not None:
                        self.buy_item(hit["side"], f"sell:{hit['slot']}")    # в своём магазине щелчок — продажа
                    elif button == 1:
                        self.press(hit["side"], "slot", hit["slot"])
                    else:
                        self.ctx.drag_item = dict(hit, button=button)
                return
        if self.in_ui():
            if button == 1:
                hit = self.ui_hit(self.ctx.ui_mouse)
                if hit:
                    hit[1]()
            elif button == 3 and self.ctx.state != "menu" and not (self.ctx.state == "play" and self.ctx.net_session.net and not self.ctx.session.paused):
                self.on_key(pygame.KSCAN_ESCAPE)      # назад (в главном меню Esc — выход из игры, а в лобби
                                                      # комнаты — уход из неё: там только кнопками)
            return
        if button == 1 and self.ctx.pick_field_click and self.ctx.pick_field_click(pos or self.ctx.ui_mouse):
            return
        if button == 1 and self.ctx.shops_visible():
            at = self.ctx.shop_cursor() if self.ctx.mouse_captured else (pos or self.ctx.ui_mouse)
            hit = self.ctx.shop_at(at)
            if hit:
                self.buy_item(hit["side"], hit["kind"])
                return
        side = self.mouse_button_side()
        if self.ctx.state != "play" or side is None or (self.ctx.net_session.net and self.ctx.net_session.net_waiting and not self.ctx.net_session.warmup):
            return
        if button == 1 and self.hawk_click(side):
            return                                # щелчок по ястребу / по полю, куда его послать — не выстрел
        if not self.ctx.net_keys_mode() and side != "blue":
            return                                # за одним компьютером мышь — у левого игрока
        if code is not None:
            self.ctx.held.add(code)                   # зажатая кнопка — как зажатая клавиша
            self.on_key(code)

    def stick_turn_rate(self):
        """Скорость поворота прицела к стику, рад/с; None — сразу (уровень 10)."""
        level = self.ctx.app.settings.get("aim_stick", 6)
        if level >= settings.AIM_LEVELS[1]:
            return None
        return math.radians(120 * 1.35 ** (level - 1))

    def reset_aim(self, pid):
        """Прицел прямо на соперника (R2 / средняя кнопка мыши); перекрестие мыши — перед магом."""
        forward = 0.0 if DIR[pid] > 0 else math.pi
        self.ctx.aim_reset[pid] = forward
        self.ctx.stick_aim[pid] = forward
        if self.mouse_side() == pid:
            p = next((p for p in self.ctx.session.snap.get("players", []) if p["id"] == pid), None)
            if p:
                self.ctx.mouse_pos = (p["x"] + DIR[pid] * 150, p["y"])

    def reach_for(self, pid):
        """До курсора, пикс (огненный круг встаёт там): этот маг целится мышью — расстояние до перекрестия;
        иначе (стик, клавиши, прицел «по движению») — REACH_FAR: на всю дальность."""
        if (not self.aim_by_move(pid) and self.mouse_side() == pid and self.ctx.mouse_pos is not None
                and self.ctx.aim_source.get(pid) == "mouse"):
            p = next((p for p in self.ctx.session.snap.get("players", []) if p["id"] == pid), None)
            if p:
                ox, oy = p["mirage"] if p.get("mirage") else (p["x"], p["y"])   # «Мираж»: колдует копия
                return round(math.hypot(self.ctx.mouse_pos[0] - ox, self.ctx.mouse_pos[1] - oy), 1)
        return REACH_FAR

    def aim_for(self, pid, move=(0, 0)):
        """Прицел игрока на этот такт. Режим «по движению»: куда идёт маг, а стоит — прямо на
        соперника. Режим «стик и мышь»: правый стик, если наклонён; иначе — к перекрестию мыши;
        иначе None (прицел не меняется)."""
        if self.aim_by_move(pid):
            dx, dy = move
            return math.atan2(dy, dx) if (dx or dy) else (0.0 if DIR[pid] > 0 else math.pi)
        if pid in self.ctx.aim_reset:         # сброс прицела — на этот такт, потом как обычно
            return self.ctx.aim_reset.pop(pid)
        target = self.ctx.pads.aim(self.pad_of(pid))
        if target is not None:
            self.ctx.aim_source[pid] = "pad"
            rate = self.stick_turn_rate()
            cur = self.ctx.stick_aim.get(pid)
            if rate is None or cur is None:
                p = next((p for p in self.ctx.session.snap.get("players", []) if p["id"] == pid), None)
                cur = target if rate is None or p is None else p.get("aim", target)
            diff = (target - cur + math.pi) % (2 * math.pi) - math.pi      # кратчайший поворот
            step = abs(diff) if rate is None else rate * STEP
            cur += max(-step, min(step, diff))
            self.ctx.stick_aim[pid] = cur
            return cur
        if (self.mouse_side() == pid and self.ctx.mouse_pos is not None
                and self.ctx.aim_source.get(pid) == "mouse"):
            p = next((p for p in self.ctx.session.snap.get("players", []) if p["id"] == pid), None)
            if p:
                mx, my = self.ctx.mouse_pos
                ox, oy = p["mirage"] if p.get("mirage") else (p["x"], p["y"])   # «Мираж»: стреляет копия
                if (mx, my) != (round(ox), round(oy)):
                    return math.atan2(my - oy, mx - ox)
        return None
