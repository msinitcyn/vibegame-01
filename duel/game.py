"""Приложение (ядро): окно, главный цикл, партия за одним компьютером, события → звук и надписи.

Правила — в матче (duel/match.py). Приложение превращает ввод в команды игроков, делает шаги
матча с фиксированным тактом и превращает события матча в звук и всплывающие надписи на языке
игрока. Остальное подмешано в Game по смыслу:
    client_input.py   — ввод (клавиатура, геймпады, мышь, прицел)
    client_menus.py   — меню, настройки, клавиши, обновление, выбор героев
    client_lobby.py   — серверы, лобби, вход, вызовы, разминка
    client_net.py     — сетевая партия
    screens*.py       — отрисовка (ScreensMixin)
"""
import gc

import pygame

from .platform import WEB
from . import config
from . import settings
from .audio import MUSIC_END
from .ai_env import bot_levels, make_game_bot
from .brain import LEVEL_NAMES, pick_hero
from .replay import Player as ReplayPlayer, Recorder
from . import logs
from .logs import log
from .commands import Command
from .client_addons import AddonScreens
from .client_admin import Admin
from .client_recent import Recent
from .client_seats import Seats
from .client_away import Away
from .screen_table import ScreenFrames
from .client_chat import Chat, ChatContext
from .demos import has_demo
from .config import (
    AMMO_COLOR,
    BAD_TEXT,
    DEFAULT_HERO,
    FPS,
    HERO_COLOR,
    MOB_IDLE_COLOR,
    MONEY_COLOR,
    POPUP_TIME,
    TOP,
    WIDTH,
)
from .discovery import DISCOVERY_PORT
from .gamepad import Gamepads
from .i18n import t
from .heroes import PLAYABLE_HEROES
from .lives import LifeProvider
from .items import item_name, ITEMS, ring_color
from .match import Match, STEP
from .net import PORT
from .render import DIR
from .scene import Shake
from .screens import ScreensMixin
from .snapshot import player as snap_player
from .client_common import MAX_STEPS_PER_FRAME, GO_FLASH, PLAYER_IDS, MENU_STATES
from .client_input import Input, InputContext
from .client_lobby import Lobby, LobbyContext
from .client_menus import Menus, MenusContext
from .client_net import NetClient, NetContext
from .session import Session
from .app import App
from .net_session import NetSession
from .screen_stack import ScreenStack
from .play_view import PlayView
from .screen_context import screen_context
from .ui.screen import ScreenUI
from .screen_lang_pick import LangPick
from .settings_view import KeysView, SettingsView


def collect_garbage():
    """Сборка мусора — только из главного потока (автоматическая выключена в Game): иначе она могла сработать
    в потоке своего сервера и освобождать шрифты и поверхности pygame, пока главный поток ими рисует, —
    падение процесса (Segmentation fault). Пороги — как у автоматической."""
    c0, c1, c2 = gc.get_count()
    t0, t1, t2 = gc.get_threshold()
    if c0 >= t0:
        gc.collect(2 if c2 >= t2 else 1 if c1 >= t1 else 0)


_FACADE_NAMES = frozenset({"match", "snap", "paused", "settings", "net", "countdown"})

# Владельцы полей, которые до A11-1 отдавались свойствами-адаптерами Game.
_OWNER_FIELDS = {
    "session": """match snap paused replay replay_speed replay_paused replay_acc replay_back
                  recorder rec_match""".split(),
    "app": """settings audio screen fullscreen updater clock font measure_font small tiny tiny_text
              big""".split(),
    "net_session": """net me net_seats net_waiting net_phase net_paused net_hold net_menus net_pauses
                      net_can_hold net_countdown net_room net_spectators net_test_mode net_bot_level
                      net_bot_levels net_addr net_token net_end reconnect_until menu_sent lobby_conn
                      lobby_addr lobby_server lobby_players lobby_games lobby_you lobby_index
                      lobby_error lobby_notice lobby_id lobby_bots lobby_levels finder notice_until
                      incoming outgoing seeking address join_error join_pick join_touched
                      host_server net_port discovery_port warmup toast""".split(),
    "play_view": """pending countdown time_acc popups win_time go_flash pick_field death_seen""".split(),
}
_VIEW_FIELDS = {
    "settings_page": "settings_view.page",
    "settings_back": "settings_view.back",
    "settings_index": "settings_view.index",
    "main_rows": "settings_view.main_rows",
    "advanced_rows": "settings_view.advanced_rows",
    "keys_tab": "keys_view.tab",
    "keys_col": "keys_view.col",
    "keys_row": "keys_view.row",
    "keys_wait": "keys_view.wait",
    "keys_msg": "keys_view.msg",
    "settings_rows": "settings_view.rows",
}
_REMOVED_ADAPTERS = {name: f"{owner}.{name}" for owner, names in _OWNER_FIELDS.items() for name in names}
_REMOVED_ADAPTERS.update(_VIEW_FIELDS)
for _name in _FACADE_NAMES:
    _REMOVED_ADAPTERS.pop(_name, None)


def _facade(owner, field):
    """Свойство тестового фасада: читает и пишет того же владельца, второй копии не заводит."""
    def get(self):
        return getattr(getattr(self, owner), field)

    def set_value(self, value):
        setattr(getattr(self, owner), field, value)

    return property(get, set_value, doc=f"Фасад {owner}.{field} для тестов и аддонов (A11-1).")


def _lobby_field(field):
    """Свойство-делегат состояния Lobby (A11-2e, часть 2): один владелец — объект."""
    def get(self):
        return getattr(self.lobby, field)

    def set_value(self, value):
        setattr(self.lobby, field, value)

    return property(get, set_value, doc=f"Состояние Lobby.{field} (A11-2e).")


class Game(ScreensMixin, ScreenFrames):
    """Приложение поверх матча: хотсит — оба игрока за одним компьютером."""

    KEY_ROWS = Menus.KEY_ROWS          # строки экрана «Клавиши» (A11-2f)
    LAND_COLS = Menus.LAND_COLS        # квадратиков земель в ряду справки
    WALK_ARRIVE = Input.WALK_ARRIVE    # ближе стольких пикселей к цели — пришёл (A11-2g)
    PAUSE_ROWS = Input.PAUSE_ROWS
    NET_PAUSE_ROWS = Input.NET_PAUSE_ROWS

    # Явный фасад для тестов и аддонов: внутри `duel/` не использовать (A11-1).
    # Код приложения читает и пишет владельцев: `self.session.match`, `self.app.settings`,
    # `self.net_session.net`, `self.play_view.pending`, `self.settings_view.page`.
    match = _facade("session", "match")
    snap = _facade("session", "snap")
    paused = _facade("session", "paused")
    settings = _facade("app", "settings")
    net = _facade("net_session", "net")
    countdown = _facade("play_view", "countdown")

    def __setattr__(self, name, value):
        """Сторож на время A11: удалённое имя адаптера не должно молча завести второй адрес."""
        path = _REMOVED_ADAPTERS.get(name)
        if path is not None:
            raise AttributeError(
                f"Game.{name} удалён (A11-1): пиши self.{path}, а не self.{name}")
        super().__setattr__(name, value)

    # Текущий экран — в ScreenStack (duel/screen_stack.py); Game.state — адаптер (A5b/B3).
    @property
    def state(self):
        return self.screen_stack.name

    @state.setter
    def state(self, name):
        self.screen_stack.replace(name)

    @property
    def held(self):
        """Зажатые физические клавиши — один и тот же set: объекты держат ссылку, тесты — присваивают."""
        return self._held

    @held.setter
    def held(self, value):
        if "_held" not in self.__dict__:
            self._held = set()
        value = set(value)            # |=/ -= приходят тем же set: копия до clear
        self._held.clear()
        self._held.update(value)

    @property
    def watching(self):
        """Сетевая игра без своего места — зритель (владелец — `net_client`)."""
        return self.net_client.watching

    @property
    def net_mode(self):
        """Режим сетевой комнаты (1v1/2v2) — владелец `net_client`."""
        return self.net_client.mode

    @net_mode.setter
    def net_mode(self, value):
        self.net_client.mode = value

    @property
    def net_captains(self):
        """Капитаны сетевой комнаты — владелец `net_client`."""
        return self.net_client.captains

    @net_captains.setter
    def net_captains(self, value):
        self.net_client.captains = value

    @property
    def net_stats(self):
        """Статистика связи игроков — владелец `net_client`."""
        return self.net_client.stats

    @net_stats.setter
    def net_stats(self, value):
        self.net_client.stats = value

    lobby_chat = _lobby_field("lobby_chat")
    lobby_typing = _lobby_field("lobby_typing")
    lobby_text = _lobby_field("lobby_text")
    lobby_swallow = _lobby_field("lobby_swallow")
    entry_name = _lobby_field("entry_name")
    entry_row = _lobby_field("entry_row")
    acc_name = _lobby_field("acc_name")
    acc_password = _lobby_field("acc_password")
    acc_row = _lobby_field("acc_row")
    acc_error = _lobby_field("acc_error")
    acc_register = _lobby_field("acc_register")
    server_db = _lobby_field("server_db")
    server_info = _lobby_field("server_info")
    warm_acc = _lobby_field("warm_acc")
    warm_bot = _lobby_field("warm_bot")
    connecting = _lobby_field("connecting")
    account_user = _lobby_field("account_user")
    account_admin = _lobby_field("account_admin")

    @property
    def context(self):
        """Контекст экрана: session/app/net_session/play_view/screen_stack (A5b/B3c)."""
        return screen_context(self)

    @property
    def memo(self):
        """Словарь мелких кэшей экранов (раньше писали прямо в `self.__dict__`)."""
        return self.__dict__

    @property
    def hits(self):
        """Кликабельные места кадра (совместимость; владелец — `game.ui`)."""
        return self.ui.hits

    @hits.setter
    def hits(self, value):
        self.ui.hits = value

    @property
    def item_hits(self):
        """Ячейки инвентаря последнего layout (совместимость; источник — duel/ui/layout.py)."""
        layout = getattr(self, "layout", None)
        return layout.items if layout is not None else []

    @property
    def status_hits(self):
        """Значки статус-бара последнего layout."""
        layout = getattr(self, "layout", None)
        return layout.status if layout is not None else []

    @property
    def shop_hits(self):
        """Строки магазина последнего layout."""
        layout = getattr(self, "layout", None)
        return layout.shops if layout is not None else []

    @property
    def pick_field_rects(self):
        """Карточки выбора героя последнего layout."""
        layout = getattr(self, "layout", None)
        return layout.picks if layout is not None else {}

    def __init__(self, windowed=False, net=None, pad=0, replay=None, movie=None, intro=False, test_2v2=False):
        """net — (соединение, место от сервера, адрес) для сетевого клиента; pad — номер своего геймпада;
        replay — данные повтора партии (duel/replay.py): игра только показывает его; movie — показать ролик;
        intro — обычный запуск main.py: показать ролик, если стоит галка «Показывать при старте»."""
        gc.disable()                  # мусор собирает только главный поток — collect_garbage() в каждом кадре
        self.session = Session()      # партия, снимок, пауза, повтор — одно место (duel/session.py)
        self.app = App(windowed)      # окно, звук, настройки, шрифты, цикл (duel/app.py)
        self.net_session = NetSession(address=self.app.settings.get("last_address", "localhost"),
                                      net_port=PORT, discovery_port=DISCOVERY_PORT)
        self.screen_stack = ScreenStack("menu")   # какой экран сейчас; Game.state — адаптер
        self.play_view = PlayView()               # очередь, отсчёт, попапы и часы гибели
        self.lang_pick = LangPick()               # выбор языка на первом запуске (экраном владеет B3c)

        self.held = set()             # зажатые физические клавиши
        self.pads = Gamepads()
        # пункты меню и клавиши инициализируются после создания Menus (A11-2f)
        self.replay_list, self.replay_index = [], 0       # экран «Повторы»: файлы и выбранный
        self.session.replay_back = None       # повтор открыт из «Повторов» — Esc возвращает туда, а не закрывает игру
        main_rows = ["lang", "name", "aim_mode", "aim_stick", "aim_mouse", "bot_level", "music", "sfx", "keys",
                     "updates", "check_now", "crash_reports", "advanced", "back"]
        if WEB:                           # в браузере: прицел «по движению» не бывает, обновлений, отчётов и файлов нет
            main_rows = [r for r in main_rows
                         if r not in ("aim_mode", "updates", "check_now", "crash_reports", "advanced")]
        self.settings_view = SettingsView(
            main_rows, ["quick_items", "save_replays", "dev_mode", "show_cast_range", "show_attack_range", "show_aggro_range",
             "replay_dir", "replays", "addons", "back"])
        self.keys_view = KeysView()
        self.addons = None            # аддоны (duel/addons.py) — только настольная игра
        if not WEB:
            try:
                from .addons import Addons
                self.addons = Addons(self.app.settings, self)
            except Exception:         # noqa: BLE001 — аддоны не должны мешать игре запуститься
                log.exception("аддоны не загрузились")
        self.session.paused = False           # пауза в партии (Esc): за одним компьютером матч стоит
        self.pause_index = 0
        self.menu_message = None      # ошибка или «связь потеряна» — показывается в меню
        self.test_bot = None          # тестовый режим: бот за красного (за одним компьютером)
        self.test_mode = False        # чекбокс «Тестовый режим»: команды консоли в любой партии
        self.play_view.countdown = 0.0          # отсчёт перед партией за этим компьютером (хотсит, разминка), сек
        self.play_view.go_flash = 0.0           # сколько ещё показывать «В бой!»
        self.ui = ScreenUI(self)      # кликабельные места кадра и мелкие UI-хелперы (duel/ui/screen.py)
        self.addon_screens = AddonScreens(self.app, self.ui, self.screen_stack,
                                          addons=lambda: self.addons,
                                          on_key=lambda sc: self.on_key(sc),
                                          ui_mouse=lambda: self.ui_mouse)
        self.seat_ctl = Seats(self.pads, self.bot_level, self.ui, self.app, changed=self.seats_changed)
        self.away = Away(self.net_session, self.app, self.ui, self.screen_stack,
                         net_frame=self.net_frame, leave_net=self.leave_net,
                         lobby_frame=self.lobby_frame, poll_connecting=self.poll_connecting,
                         answer_challenge=self.answer_challenge,
                         connecting=lambda: getattr(self, "connecting", None))
        self.chat = Chat(ChatContext(
            self.app, self.net_session, self.session, self.away, self.screen_stack,
            self.settings_view, self.held,
            common_keys=lambda: self.common_keys,
            net_stats=lambda: self.net_stats,
            test_bot=lambda: getattr(self, "test_bot", None),
            mates=lambda: getattr(self, "mates", {}),
            warm_bot=lambda: getattr(self, "warm_bot", None),
            rec=self.rec,
            apply_keys=lambda: self.apply_keys(),
            pause_key_p=lambda: self.pause_key_p(),
            server_can=self.server_can,
            set_language=self.set_language,
            my_net_stats=self.my_net_stats,
            net_match=self.net_match,
            watching=lambda: self.watching,
            player_label=self.player_label,
            side_color=self.side_color,
        ))
        self.net_client = NetClient(NetContext(
            self.app, self.session, self.net_session, self.play_view, self.chat, self.held,
            self.screen_stack,
            aim_for=self.aim_for,
            axis=self.axis,
            pad_held=self.pad_held,
            walk_move=self.walk_move,
            reach_for=self.reach_for,
            player_name=self.player_name,
            restart=self.restart,
            tick_popups=self.tick_popups,
            handle_events=self.handle_events,
            show_lobby=self.show_lobby,
            open_join=self.open_join,
            saved_account=self.saved_account,
            sync_menu=self.sync_menu,
            pick_pool=self.pick_pool,
            account_user=lambda: getattr(self, "account_user", None),
            reset_pick_spell=lambda: setattr(self, "pick_spell", {}),
        ))
        self.admin = Admin(self.net_session, self.app, self.ui, self.screen_stack, self.away,
                           account_admin=lambda: getattr(self, "account_admin", False),
                           notify=self.notify, sync_menu=self.sync_menu)
        self.recent = Recent(self.net_session, self.screen_stack, self.session,
                             start_replay=self.start_replay, notify=self.notify,
                             server_can=self.server_can,
                             account_user=lambda: getattr(self, "account_user", None),
                             player_name=self.player_name, context=lambda: self.context)
        self.lobby = Lobby(LobbyContext(
            self.app, self.net_session, self.session, self.play_view, self.away,
            self.chat, self.recent, self.admin, self.screen_stack, self.held,
            player_name=lambda *a, **k: self.player_name(*a, **k),
            bot_level=lambda *a, **k: self.bot_level(*a, **k),
            set_name=lambda *a, **k: self.set_name(*a, **k),
            restart=lambda *a, **k: self.restart(*a, **k),
            count_down=lambda *a, **k: self.count_down(*a, **k),
            rec=lambda *a, **k: self.rec(*a, **k),
            record_local=lambda *a, **k: self.record_local(*a, **k),
            handle_events=lambda *a, **k: self.handle_events(*a, **k),
            pad_held=lambda *a, **k: self.pad_held(*a, **k),
            axis=lambda *a, **k: self.axis(*a, **k),
            walk_move=lambda *a, **k: self.walk_move(*a, **k),
            aim_for=lambda *a, **k: self.aim_for(*a, **k),
            reach_for=lambda *a, **k: self.reach_for(*a, **k),
            enter_net=lambda *a, **k: self.enter_net(*a, **k),
            leave_net=lambda *a, **k: self.leave_net(*a, **k),
            open_lobby=lambda *a, **k: self.open_lobby(*a, **k),
            stop_own_server=lambda *a, **k: self.stop_own_server(*a, **k),
            sync_menu=lambda *a, **k: self.sync_menu(*a, **k),
            set_menu_index=lambda i: setattr(self, "menu_index", i),
            set_menu_message=lambda text: setattr(self, "menu_message", text),
            heroes=lambda: getattr(self, "heroes", None),
            forget_addresses=lambda: self.__dict__.pop("_addresses", None),
        ))
        self.menus = Menus(MenusContext(
            self.app, self.session, self.net_session, self.play_view, self.away,
            self.admin, self.seat_ctl, lambda: self.context,
            start=lambda *a, **k: self.start(*a, **k),
            start_movie=lambda *a, **k: self.start_movie(*a, **k),
            start_replay=lambda *a, **k: self.start_replay(*a, **k),
            connect_web=lambda *a, **k: self.connect_web(*a, **k),
            open_join=lambda *a, **k: self.open_join(*a, **k),
            toggle_intro_on_start=lambda *a, **k: self.toggle_intro_on_start(*a, **k),
            human_pids=lambda *a, **k: self.human_pids(*a, **k),
            ensure_layout=lambda *a, **k: self.ensure_layout(*a, **k),
            draw_update=lambda *a, **k: self.draw_update(*a, **k),
            clear_hits=lambda: setattr(self, "hits", []),
            set_mouse_quiet=lambda v: setattr(self, "mouse_quiet", v),
            get_state=lambda name: getattr(self, name),
            set_state=lambda name, value: setattr(self, name, value),
        ))
        self.menu = self.base_menu()
        self.apply_keys()
        self.pick_spell = {}          # выбор артефакта на экране героев (Menus.open_pick)
        self.input = Input(InputContext(
            self.app, self.session, self.net_session, self.play_view, self.screen_stack,
            self.chat, self.settings_view, self.keys_view, self.pads, self.seat_ctl,
            self.addon_screens, self.context,
            account_text=lambda *a, **k: self.account_text(*a, **k),
            leave_room=lambda *a, **k: self.leave_room(*a, **k),
            end_movie=lambda *a, **k: self.end_movie(*a, **k),
            net_pick_control=lambda *a, **k: self.net_pick_control(*a, **k),
            net_pick_side=lambda *a, **k: self.net_pick_side(*a, **k),
            net_pick_switch=lambda *a, **k: self.net_pick_switch(*a, **k),
            send_ready=lambda *a, **k: self.send_ready(*a, **k),
            set_name=lambda *a, **k: self.set_name(*a, **k),
            set_replay_dir=lambda *a, **k: self.set_replay_dir(*a, **k),
            start_movie=lambda *a, **k: self.start_movie(*a, **k),
            start_warmup=lambda *a, **k: self.start_warmup(*a, **k),
            stop_warmup=lambda *a, **k: self.stop_warmup(*a, **k),
            sync_menu=lambda *a, **k: self.sync_menu(*a, **k),
            restart=lambda *a, **k: self.restart(*a, **k),
            replay_key=lambda *a, **k: self.replay_key(*a, **k),
            pick_field_click=lambda *a, **k: self.pick_field_click(*a, **k),
            pick_field_key=lambda *a, **k: self.pick_field_key(*a, **k),
            popup=lambda *a, **k: self.popup(*a, **k),
            item_at=lambda *a, **k: self.item_at(*a, **k),
            shop_at=lambda *a, **k: self.shop_at(*a, **k),
            shop_cursor=lambda *a, **k: self.shop_cursor(*a, **k),
            shops_visible=lambda *a, **k: self.shops_visible(*a, **k),
            human_pids=lambda *a, **k: self.human_pids(*a, **k),
            keys_key=lambda *a, **k: self.keys_key(*a, **k),
            lobby_chat_type=lambda *a, **k: self.lobby_chat_type(*a, **k),
            pop_memo=lambda name: self.__dict__.pop(name, None),
            net_keys_mode=lambda *a, **k: self.net_keys_mode(*a, **k),
            screen_key=lambda name, sc: getattr(self, name)(sc),
            get_state=lambda name: getattr(self, name),
            set_state=lambda name, value: setattr(self, name, value),
        ))
        self.hits = []                # [(Rect, по щелчку, при наведении)] — отмечает экран при отрисовке
        self.layout = None            # геометрия текущего кадра (duel/ui/layout.py)
        self.ui_mouse = None          # где курсор (в меню)
        self.menu_index = 0
        pygame.display.flip = self.away.show_frame     # кадр меню — с уведомлением, если подключён к серверу
        self.walk_to = None           # кнопка мыши «идти»: куда идёт маг; walk_hold — кнопка зажата
        self.walk_hold, self.walk_pid, self.walk_code = False, None, None
        self.help_page = self.help_index = 0      # справка: вкладка и артефакт в ней
        self.help_full = False                    # «Подробнее»: сценка во весь экран
        self.state = "menu"
        self.start_hp = None              # None — жизни героев (/hp в консоли — свои)
        self.pad_index = pad
        self.chat.reset()
        self.net_stats_reset()
        self.sound_demo = None        # чья сценка звучит в справке (сменилась — звуки обрываем)
        self.demo_snap = None         # снимок идущей сценки — для звуков-циклов
        self.mouse_pos = None         # перекрестие мыши на поле (логические координаты окна)
        self.mouse_captured = False   # в партии курсор спрятан, мышь двигает перекрестие
        self.focused = True
        self.aim_source = {}          # чем игрок целился последним: "mouse" или "pad"
        self.stick_aim = {}           # плавный прицел стиком: текущий угол игрока
        self.aim_reset = {}           # сброс прицела прямо: игрок -> угол на ближайший такт
        self.restart()
        self.session.replay = None
        if net:
            self.enter_net(*net)
        self.shaker = Shake()         # тряска поля на больших заклинаниях
        self.armed = {}               # выбранный (первым нажатием) артефакт: игрок -> (ячейка, артефакт); только у себя
        self.movie = None             # идущий ролик (duel/movie.py) и куда вернуться после
        self.movie_back = "menu"
        if replay:
            self.start_replay(replay)
        elif test_2v2:                        # проба 2×2: ты — синий ведущий, остальные трое — боты
            self.start(heroes={"blue": "fire", "red": "frost"}, bot=True, mode="2v2")
        elif movie:
            self.start_movie(movie)
        else:
            if logs.ready() and logs.unsent_crashes() and self.app.settings.get("crash_reports", "ask") == "ask":
                self.state = "crash_ask"      # в прошлый раз игра упала — спросить, можно ли отправлять отчёты
            if intro and not self.app.settings.get("lang_chosen"):
                self.open_lang_pick(then_intro=True)      # самый первый запуск: язык, потом ролик
            elif intro:
                self.first_start_intro()

    def bot_level(self):
        """Бот из настроек: easy / normal / hard или «ai:имя» (обученная сеть, если она есть)."""
        level = self.app.settings.get("bot_level", "normal")
        return level if level in LEVEL_NAMES or (level.startswith("ai:") and level in bot_levels()) else "normal"

    def seats_changed(self):
        """Сменились игроки за компьютером — стороны выбирают героев заново (колбэк `Seats`)."""
        ctl = self.__dict__.get("pick_ctl")
        if ctl is not None:
            for side in ("blue", "red"):
                ctl.session.reset(side)

    # --- экраны, которые таблица зовёт по имени: тонкие делегаты объектам (A11-2b/2c)
    def draw_admin(self):
        self.admin.draw()

    def admin_key(self, sc):
        self.admin.key(sc)

    def draw_recent(self):
        self.recent.draw(self.context)

    def recent_key(self, sc):
        self.recent.key(self.context, sc)

    def draw_addons(self):
        self.addon_screens.draw_list()

    def addons_key(self, sc):
        self.addon_screens.key_list(sc)

    def draw_addon(self):
        self.addon_screens.draw_item()

    def addon_key(self, sc):
        self.addon_screens.key_item(sc)

    # --- сетевые точки входа: тонкие делегаты объекту NetClient (A11-2e, часть 1)
    def net_frame(self, dt):
        return self.net_client.frame(dt)

    def net_stats_reset(self):
        return self.net_client.stats_reset()

    def my_net_stats(self, now=None):
        return self.net_client.my_stats(now)

    def on_net_message(self, msg, now):
        return self.net_client.on_message(msg, now)

    def net_pick_control(self):
        return self.net_client.pick_control()

    def net_pick_side(self):
        return self.net_client.pick_side()

    def net_pick_switch(self):
        return self.net_client.pick_switch()

    def my_ready(self):
        return self.net_client.ready()

    def send_ready(self, ready):
        return self.net_client.send_ready(ready)

    def enter_net(self, conn, seat, address=None):
        return self.net_client.enter(conn, seat, address)

    def leave_room(self):
        return self.net_client.leave_room()

    def leave_net(self, message=None, voluntary=True):
        return self.net_client.leave(message, voluntary)


    def create_own_server(self, *args, **kwargs):
        return self.lobby.create_own_server(*args, **kwargs)

    def own_address(self, *args, **kwargs):
        return self.lobby.own_address(*args, **kwargs)

    def stop_own_server(self, *args, **kwargs):
        return self.lobby.stop_own_server(*args, **kwargs)

    def open_join(self, *args, **kwargs):
        return self.lobby.open_join(*args, **kwargs)

    def connect_web(self, *args, **kwargs):
        return self.lobby.connect_web(*args, **kwargs)

    def close_finder(self, *args, **kwargs):
        return self.lobby.close_finder(*args, **kwargs)

    def join_games(self, *args, **kwargs):
        return self.lobby.join_games(*args, **kwargs)

    def join_rows(self, *args, **kwargs):
        return self.lobby.join_rows(*args, **kwargs)

    def join_autopick(self, *args, **kwargs):
        return self.lobby.join_autopick(*args, **kwargs)

    def join_move(self, *args, **kwargs):
        return self.lobby.join_move(*args, **kwargs)

    def join_game(self, *args, **kwargs):
        return self.lobby.join_game(*args, **kwargs)

    def open_lobby(self, *args, **kwargs):
        return self.lobby.open_lobby(*args, **kwargs)

    def poll_connecting(self, *args, **kwargs):
        return self.lobby.poll_connecting(*args, **kwargs)

    def lobby_ready(self, *args, **kwargs):
        return self.lobby.lobby_ready(*args, **kwargs)

    def send_crash_reports(self, *args, **kwargs):
        return self.lobby.send_crash_reports(*args, **kwargs)

    def server_compat(self, *args, **kwargs):
        return self.lobby.server_compat(*args, **kwargs)

    def server_can(self, *args, **kwargs):
        return self.lobby.server_can(*args, **kwargs)

    def remember_server(self, *args, **kwargs):
        return self.lobby.remember_server(*args, **kwargs)

    def net_error(self, *args, **kwargs):
        return self.lobby.net_error(*args, **kwargs)

    def join_key(self, *args, **kwargs):
        return self.lobby.join_key(*args, **kwargs)

    def join_mouse(self, *args, **kwargs):
        return self.lobby.join_mouse(*args, **kwargs)

    def show_lobby(self, *args, **kwargs):
        return self.lobby.show_lobby(*args, **kwargs)

    def enter_lobby(self, *args, **kwargs):
        return self.lobby.enter_lobby(*args, **kwargs)

    def entering_key(self, *args, **kwargs):
        return self.lobby.entering_key(*args, **kwargs)

    def open_entry(self, *args, **kwargs):
        return self.lobby.open_entry(*args, **kwargs)

    def play_guest(self, *args, **kwargs):
        return self.lobby.play_guest(*args, **kwargs)

    def entry_key(self, *args, **kwargs):
        return self.lobby.entry_key(*args, **kwargs)

    def entry_pick(self, *args, **kwargs):
        return self.lobby.entry_pick(*args, **kwargs)

    def lobby_rows(self, *args, **kwargs):
        return self.lobby.lobby_rows(*args, **kwargs)

    def lobby_frame(self, *args, **kwargs):
        return self.lobby.lobby_frame(*args, **kwargs)

    def notify(self, *args, **kwargs):
        return self.lobby.notify(*args, **kwargs)

    def lobby_key(self, *args, **kwargs):
        return self.lobby.lobby_key(*args, **kwargs)

    def open_lobby_chat(self, *args, **kwargs):
        return self.lobby.open_lobby_chat(*args, **kwargs)

    def lobby_chat_type(self, *args, **kwargs):
        return self.lobby.lobby_chat_type(*args, **kwargs)

    def lobby_pick(self, *args, **kwargs):
        return self.lobby.lobby_pick(*args, **kwargs)

    def lobby_mouse(self, *args, **kwargs):
        return self.lobby.lobby_mouse(*args, **kwargs)

    def challenge(self, *args, **kwargs):
        return self.lobby.challenge(*args, **kwargs)

    def answer_challenge(self, *args, **kwargs):
        return self.lobby.answer_challenge(*args, **kwargs)

    def toggle_seek(self, *args, **kwargs):
        return self.lobby.toggle_seek(*args, **kwargs)

    def saved_account(self, *args, **kwargs):
        return self.lobby.saved_account(*args, **kwargs)

    def save_account(self, *args, **kwargs):
        return self.lobby.save_account(*args, **kwargs)

    def on_auth(self, *args, **kwargs):
        return self.lobby.on_auth(*args, **kwargs)

    def account_click(self, *args, **kwargs):
        return self.lobby.account_click(*args, **kwargs)

    def open_account(self, *args, **kwargs):
        return self.lobby.open_account(*args, **kwargs)

    def account_key(self, *args, **kwargs):
        return self.lobby.account_key(*args, **kwargs)

    def send_auth(self, *args, **kwargs):
        return self.lobby.send_auth(*args, **kwargs)

    def account_text(self, *args, **kwargs):
        return self.lobby.account_text(*args, **kwargs)

    def start_warmup(self, *args, **kwargs):
        return self.lobby.start_warmup(*args, **kwargs)

    def stop_warmup(self, *args, **kwargs):
        return self.lobby.stop_warmup(*args, **kwargs)

    def warm_frame(self, *args, **kwargs):
        return self.lobby.warm_frame(*args, **kwargs)

    @staticmethod
    def can_join_team(game):
        return Lobby.can_join_team(game)

    def on_key(self, *args, **kwargs):
        return self.input.on_key(*args, **kwargs)

    def quit_match(self, *args, **kwargs):
        return self.input.quit_match(*args, **kwargs)

    def net_match(self, *args, **kwargs):
        return self.input.net_match(*args, **kwargs)

    def pause_rows(self, *args, **kwargs):
        return self.input.pause_rows(*args, **kwargs)

    def pause_key(self, *args, **kwargs):
        return self.input.pause_key(*args, **kwargs)

    def pause_key_p(self, *args, **kwargs):
        return self.input.pause_key_p(*args, **kwargs)

    def pause_select(self, *args, **kwargs):
        return self.input.pause_select(*args, **kwargs)

    def on_text(self, *args, **kwargs):
        return self.input.on_text(*args, **kwargs)

    def pad_keys(self, *args, **kwargs):
        return self.input.pad_keys(*args, **kwargs)

    def pick_pad(self, *args, **kwargs):
        return self.input.pick_pad(*args, **kwargs)

    def on_pad(self, *args, **kwargs):
        return self.input.on_pad(*args, **kwargs)

    def pad_side(self, *args, **kwargs):
        return self.input.pad_side(*args, **kwargs)

    def pad_of(self, *args, **kwargs):
        return self.input.pad_of(*args, **kwargs)

    def pad_held(self, *args, **kwargs):
        return self.input.pad_held(*args, **kwargs)

    def local_seats(self, *args, **kwargs):
        return self.input.local_seats(*args, **kwargs)

    def layout_pid(self, *args, **kwargs):
        return self.input.layout_pid(*args, **kwargs)

    def pid_layout(self, *args, **kwargs):
        return self.input.pid_layout(*args, **kwargs)

    def axis(self, *args, **kwargs):
        return self.input.axis(*args, **kwargs)

    def press(self, *args, **kwargs):
        return self.input.press(*args, **kwargs)

    def own_pid(self, *args, **kwargs):
        return self.input.own_pid(*args, **kwargs)

    def slot_press(self, *args, **kwargs):
        return self.input.slot_press(*args, **kwargs)

    def armed_slot(self, *args, **kwargs):
        return self.input.armed_slot(*args, **kwargs)

    def pointer(self, *args, **kwargs):
        return self.input.pointer(*args, **kwargs)

    def field_scale(self, *args, **kwargs):
        return self.input.field_scale(*args, **kwargs)

    def my_pids(self, *args, **kwargs):
        return self.input.my_pids(*args, **kwargs)

    def aim_by_move(self, *args, **kwargs):
        return self.input.aim_by_move(*args, **kwargs)

    def mouse_side(self, *args, **kwargs):
        return self.input.mouse_side(*args, **kwargs)

    def mouse_factor(self, *args, **kwargs):
        return self.input.mouse_factor(*args, **kwargs)

    def mouse_button_side(self, *args, **kwargs):
        return self.input.mouse_button_side(*args, **kwargs)

    def in_ui(self, *args, **kwargs):
        return self.input.in_ui(*args, **kwargs)

    def ui_hit(self, *args, **kwargs):
        return self.input.ui_hit(*args, **kwargs)

    def on_mouse_move(self, *args, **kwargs):
        return self.input.on_mouse_move(*args, **kwargs)

    def want_mouse_capture(self, *args, **kwargs):
        return self.input.want_mouse_capture(*args, **kwargs)

    def sync_mouse_capture(self, *args, **kwargs):
        return self.input.sync_mouse_capture(*args, **kwargs)

    def start_walk(self, *args, **kwargs):
        return self.input.start_walk(*args, **kwargs)

    def walk_move(self, *args, **kwargs):
        return self.input.walk_move(*args, **kwargs)

    def buy_item(self, *args, **kwargs):
        return self.input.buy_item(*args, **kwargs)

    def on_mouse_up(self, *args, **kwargs):
        return self.input.on_mouse_up(*args, **kwargs)

    def on_mouse_button(self, *args, **kwargs):
        return self.input.on_mouse_button(*args, **kwargs)

    def stick_turn_rate(self, *args, **kwargs):
        return self.input.stick_turn_rate(*args, **kwargs)

    def reset_aim(self, *args, **kwargs):
        return self.input.reset_aim(*args, **kwargs)

    def reach_for(self, *args, **kwargs):
        return self.input.reach_for(*args, **kwargs)

    def aim_for(self, *args, **kwargs):
        return self.input.aim_for(*args, **kwargs)

    def start_update_check(self, *args, **kwargs):
        return self.menus.start_update_check(*args, **kwargs)

    def check_updates_now(self, *args, **kwargs):
        return self.menus.check_updates_now(*args, **kwargs)

    def update_status(self, *args, **kwargs):
        return self.menus.update_status(*args, **kwargs)

    def update_status_text(self, *args, **kwargs):
        return self.menus.update_status_text(*args, **kwargs)

    def sync_menu(self, *args, **kwargs):
        return self.menus.sync_menu(*args, **kwargs)

    def refresh_menu(self, *args, **kwargs):
        return self.menus.refresh_menu(*args, **kwargs)

    def update_frame(self, *args, **kwargs):
        return self.menus.update_frame(*args, **kwargs)

    def update_key(self, *args, **kwargs):
        return self.menus.update_key(*args, **kwargs)

    def menu_key(self, *args, **kwargs):
        return self.menus.menu_key(*args, **kwargs)

    def menu_label(self, *args, **kwargs):
        return self.menus.menu_label(*args, **kwargs)

    def menu_select(self, *args, **kwargs):
        return self.menus.menu_select(*args, **kwargs)

    def replay_folder(self, *args, **kwargs):
        return self.menus.replay_folder(*args, **kwargs)

    def set_replay_dir(self, *args, **kwargs):
        return self.menus.set_replay_dir(*args, **kwargs)

    def open_advanced(self, *args, **kwargs):
        return self.menus.open_advanced(*args, **kwargs)

    def close_advanced(self, *args, **kwargs):
        return self.menus.close_advanced(*args, **kwargs)

    def open_replays(self, *args, **kwargs):
        return self.menus.open_replays(*args, **kwargs)

    def open_replays_at(self, *args, **kwargs):
        return self.menus.open_replays_at(*args, **kwargs)

    def load_replay_list(self, *args, **kwargs):
        return self.menus.load_replay_list(*args, **kwargs)

    def read_replay_row(self, *args, **kwargs):
        return self.menus.read_replay_row(*args, **kwargs)

    def shown_replay_folder(self, *args, **kwargs):
        return self.menus.shown_replay_folder(*args, **kwargs)

    def replays_key(self, *args, **kwargs):
        return self.menus.replays_key(*args, **kwargs)

    def replays_ready(self, *args, **kwargs):
        return self.menus.replays_ready(*args, **kwargs)

    def replay_click(self, *args, **kwargs):
        return self.menus.replay_click(*args, **kwargs)

    def watch_replay(self, *args, **kwargs):
        return self.menus.watch_replay(*args, **kwargs)

    def close_replay(self, *args, **kwargs):
        return self.menus.close_replay(*args, **kwargs)

    def close_settings(self, *args, **kwargs):
        return self.menus.close_settings(*args, **kwargs)

    def help_kinds(self, *args, **kwargs):
        return self.menus.help_kinds(*args, **kwargs)

    def open_land(self, *args, **kwargs):
        return self.menus.open_land(*args, **kwargs)

    def help_kind(self, *args, **kwargs):
        return self.menus.help_kind(*args, **kwargs)

    def open_lang_pick(self, *args, **kwargs):
        return self.menus.open_lang_pick(*args, **kwargs)

    def lang_order(self, *args, **kwargs):
        return self.menus.lang_order(*args, **kwargs)

    def lang_pick_key(self, *args, **kwargs):
        return self.menus.lang_pick_key(*args, **kwargs)

    def choose_lang(self, *args, **kwargs):
        return self.menus.choose_lang(*args, **kwargs)

    def watch_intro(self, *args, **kwargs):
        return self.menus.watch_intro(*args, **kwargs)

    def help_tab(self, *args, **kwargs):
        return self.menus.help_tab(*args, **kwargs)

    def help_key(self, *args, **kwargs):
        return self.menus.help_key(*args, **kwargs)

    def lands_key(self, *args, **kwargs):
        return self.menus.lands_key(*args, **kwargs)

    def crash_answer(self, *args, **kwargs):
        return self.menus.crash_answer(*args, **kwargs)

    def crash_ask_key(self, *args, **kwargs):
        return self.menus.crash_ask_key(*args, **kwargs)

    def settings_key(self, *args, **kwargs):
        return self.menus.settings_key(*args, **kwargs)

    def set_language(self, *args, **kwargs):
        return self.menus.set_language(*args, **kwargs)

    def set_name(self, *args, **kwargs):
        return self.menus.set_name(*args, **kwargs)

    def net_keys_mode(self, *args, **kwargs):
        return self.menus.net_keys_mode(*args, **kwargs)

    def sync_keys_mode(self, *args, **kwargs):
        return self.menus.sync_keys_mode(*args, **kwargs)

    def apply_keys(self, *args, **kwargs):
        return self.menus.apply_keys(*args, **kwargs)

    def open_keys(self, *args, **kwargs):
        return self.menus.open_keys(*args, **kwargs)

    def keys_key(self, *args, **kwargs):
        return self.menus.keys_key(*args, **kwargs)

    def keys_pick(self, *args, **kwargs):
        return self.menus.keys_pick(*args, **kwargs)

    def open_pick(self, *args, **kwargs):
        return self.menus.open_pick(*args, **kwargs)

    def is_dev_mode(self, *args, **kwargs):
        return self.menus.is_dev_mode(*args, **kwargs)

    def pick_pool(self, *args, **kwargs):
        return self.menus.pick_pool(*args, **kwargs)

    def pick_bot_sides(self, *args, **kwargs):
        return self.menus.pick_bot_sides(*args, **kwargs)

    def pick_start(self, *args, **kwargs):
        return self.menus.pick_start(*args, **kwargs)

    def pick_key(self, *args, **kwargs):
        return self.menus.pick_key(*args, **kwargs)

    def pick_field_candidates(self, *args, **kwargs):
        return self.menus.pick_field_candidates(*args, **kwargs)

    def pick_field_key(self, *args, **kwargs):
        return self.menus.pick_field_key(*args, **kwargs)

    def pick_field_click(self, *args, **kwargs):
        return self.menus.pick_field_click(*args, **kwargs)

    @staticmethod
    def base_menu():
        return Menus.base_menu()

    @staticmethod
    def land_items(land):
        return Menus.land_items(land)

    def first_start_intro(self):
        """Запуск игры: ролик (если в «Об игре» стоит галка «Показывать при старте»), потом — туда, куда шли
        (меню или вопрос об отчётах о падениях)."""
        if self.app.settings.get("intro_on_start", True) and not self.net_session.net:
            self.start_movie(config.INTRO_MOVIE, back=self.state)

    def toggle_intro_on_start(self):
        """Галка «Показывать при старте» на вкладке «Об игре»."""
        self.app.settings["intro_on_start"] = not self.app.settings.get("intro_on_start", True)
        settings.save(self.app.settings)

    def start_shake(self, power, seconds):
        """Тряска поля (большое заклинание) — общий Shake (duel/scene.py), часы — настоящие."""
        self.shaker.start(power, seconds)

    def shake_offset(self):
        return self.shaker.offset()

    def start_movie(self, name, back="menu"):
        """Показать ролик assets/movies/<name>; кончился или Esc — в back."""
        from .movie import Movie
        self.movie, self.movie_back = Movie(name), back
        self.state = "movie"
        log.info("ролик: %s", name)

    def end_movie(self):
        self.movie = None
        self.app.audio.set_music_fade(1.0)
        self.app.audio.stop_sounds()
        self.state = self.movie_back

    def movie_frame(self, dt):
        """Кадр ролика: сцены идут, звучат, рисуются; кончился — назад."""
        self.movie.update(dt)
        self.app.audio.set_music_fade(self.movie.music_gain())   # надпись летит — музыка нарастает
        self.event_sounds(self.movie.take_events())
        if self.movie.done:
            self.end_movie()
            return
        self.movie.render(self, self.app.screen)
        pygame.display.flip()

    @property
    def players(self):
        return self.session.match.players

    def start(self, hp=None, heroes=None, bot=False, mode="1v1", seats=None, seat_bots=None, lives=None):
        """Новая партия (тест — бот за красного; /hp и тестовые команды) — после отсчёта.
        mode="2v2" — команды по двое. seats — {устройство: маг} с экрана выбора, seat_bots — {маг: уровень}
        (остальные маги — боты); без seats — люди за blue и red как раньше, напарники в 2×2 — боты.
        hp=None — жизни героев; lives — жизней у игрока в 1×1 (None — config.LIVES)."""
        self.start_hp = hp
        self.lives = config.LIVES if lives is None else lives
        self.mode = mode
        self.seats = seats
        self.seat_bots = dict(seat_bots or {})
        self.test_bot = make_game_bot(None, "red", self.level_of("red"), 7) if bot else None   # на правилах или ИИ
        if bot:
            self.chat.system(t("cmd.test_hello", **self.chat.hint_keys()))
        self.heroes = dict(heroes or DEFAULT_HERO)
        log.info("партия за одним компьютером%s: %s, жизней %s", " (тест с ботом)" if bot else "", self.heroes, hp)
        self.state = "play"
        self.held.clear()
        self.restart()
        self.play_view.countdown = float(config.COUNTDOWN)

    def count_down(self, dt):
        """Отсчёт перед партией за этим компьютером (хотсит, разминка). True — ещё идёт: матч стоит,
        нажатия не копятся. Кончился — полсекунды «В бой!»."""
        if self.play_view.countdown <= 0:
            return False
        self.play_view.countdown -= dt
        self.play_view.pending = self.fresh_pending()
        if self.play_view.countdown <= 0:
            self.play_view.countdown = 0.0
            self.play_view.go_flash = GO_FLASH
            self.play_view.time_acc = 0.0
            return False
        return True

    def countdown_left(self):
        """Сколько секунд отсчёта осталось на экране: по сети — с сервера, иначе — свой."""
        if self.net_session.net and not self.net_session.warmup:
            return self.net_session.net_countdown
        return self.play_view.countdown

    def restart(self, seed=None):
        # без зерна — каждый раз новая партия; герои — выбранные перед партией
        pool = config.HEROES if self.is_dev_mode() else PLAYABLE_HEROES
        lives = getattr(self, "lives", config.LIVES)
        self.session.match = Match(self.start_hp, seed, getattr(self, "heroes", None), getattr(self, "mode", "1v1"),
                           lives=lives, hero_pool=pool, life_provider=LifeProvider(pool, lives))
        if getattr(self, "test_bot", None):   # новая партия — бот снова играет (/bot stop — на одну партию)
            self.test_bot = make_game_bot(self.session.match, "red", self.level_of("red"), 7)
        # остальные маги без людей — боты (уровень — с экрана выбора или из настроек)
        humans = self.human_pids()
        self.mates = {p.id: make_game_bot(self.session.match, p.id, self.level_of(p.id), 11 + i)
                      for i, p in enumerate(self.session.match.players)
                      if p.id not in humans and not (p.id == "red" and getattr(self, "test_bot", None))}
        self.play_view.death_seen = {}          # часы анимации гибели — с новой партией заново
        self.play_view.popups = []              # [текст, x, y, время, цвет]
        self.play_view.pending = self.fresh_pending()   # нажатия до следующего такта
        self.play_view.time_acc = 0.0           # накопленное время кадров для фиксированного такта
        self.play_view.win_time = 0
        self.stick_aim = {}           # плавный прицел стиком начинается заново с новой партией
        self.refresh_snap()

    # ------------------------------------------------------------------ повтор партии

    REPLAY_SPEEDS = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0)

    def start_replay(self, data):
        """Показать повтор: свой матч из записи, шагает сам; управление — только просмотр."""
        self.session.replay = ReplayPlayer(data)
        self.session.replay_speed, self.session.replay_paused, self.session.replay_acc = 1.0, False, 0.0
        self.heroes = dict(data.get("heroes") or DEFAULT_HERO)
        self.session.match = self.session.replay.match
        self.state, self.play_view.countdown, self.play_view.popups, self.play_view.win_time = "play", 0.0, [], 0
        self.refresh_snap()

    def replay_frame(self, dt):
        """Кадр повтора: такты по скорости; события — в звук и надписи, как в игре."""
        r = self.session.replay
        if self.session.replay_paused or r.done:
            return
        self.session.replay_acc += dt * self.session.replay_speed
        steps = 0
        while self.session.replay_acc >= STEP and not r.done and steps < 600:
            self.session.replay_acc -= STEP
            steps += 1
            self.handle_events(r.step())
        self.session.match = r.match
        self.refresh_snap()
        self.tick_popups(dt)

    def replay_key(self, sc):
        """Пробел — пауза, ←/→ — скорость, ↑ — вперёд на 10 с, R — сначала, Esc — выход."""
        K = pygame
        r = self.session.replay
        if sc == K.KSCAN_ESCAPE:
            if self.session.replay_back:
                self.close_replay()
                return
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        elif sc == K.KSCAN_SPACE:
            self.session.replay_paused = not self.session.replay_paused
        elif sc in (K.KSCAN_LEFT, K.KSCAN_RIGHT):
            i = self.REPLAY_SPEEDS.index(self.session.replay_speed) + (1 if sc == K.KSCAN_RIGHT else -1)
            self.session.replay_speed = self.REPLAY_SPEEDS[max(0, min(len(self.REPLAY_SPEEDS) - 1, i))]
        elif sc == K.KSCAN_UP:
            for _ in range(int(10 / STEP)):           # перемотка: без звука и надписей
                if r.done:
                    break
                r.step()
        elif sc == K.KSCAN_R:
            r.restart()
            self.play_view.popups, self.play_view.win_time = [], 0
        self.session.match = r.match
        self.refresh_snap()

    def replay_banner(self):
        """Строка повтора внизу: время, скорость, клавиши."""
        r = self.session.replay
        now, total = r.n * STEP, r.length * STEP
        return t("replay.banner", now=f"{int(now // 60)}:{int(now % 60):02d}",
                 total=f"{int(total // 60)}:{int(total % 60):02d}", speed=f"{self.session.replay_speed:g}",
                 state=t("replay.paused") if self.session.replay_paused else "")

    def local_mode(self):
        return "warmup" if self.net_session.warmup else "test" if self.test_bot else "hotseat"

    def rec(self):
        """Запись партии за этим компьютером (повтор): новая — для каждого нового матча."""
        if getattr(self.session, "recorder", None) is None or self.session.rec_match is not self.session.match:
            self.session.recorder, self.session.rec_match = Recorder(self.session.match, self.local_mode()), self.session.match
        return self.session.recorder

    def record_local(self):
        """Итог партии за этим компьютером (хотсит, тест с ботом, разминка) — статистика баланса и повтор."""
        if self.session.replay:
            return                            # смотрим повтор — это не новая партия
        mode = self.local_mode()
        logs.record_match(self.session.match.summary(), mode)
        if logs.ready() and getattr(self.session, "rec_match", None) is self.session.match and self.app.settings.get("save_replays", True):
            path = self.session.recorder.save(self.replay_folder(), self.session.match, sub="")
            if path:
                log.info("повтор: %s", path)
        log.info("партия окончена (%s): победил %s", mode, self.session.snap["winner"])

    def level_of(self, pid):
        """Уровень бота за мага pid: выбранный на экране выбора или из настроек."""
        return (getattr(self, "seat_bots", None) or {}).get(pid) or self.bot_level()

    def human_pids(self):
        """Маги, которыми управляют люди за этим компьютером: с экрана мест «2 vs 2» — севшие, иначе — оба."""
        seats = getattr(self, "seats", None)
        if seats is None:
            return list(PLAYER_IDS)
        return [p for p in ("blue", "blue2", "red", "red2") if p in seats.values()]

    def fresh_pending(self):
        """Пустые команды до следующего такта — для каждого мага партии (2×2 — четверо)."""
        m = getattr(self.session, "match", None)
        return {pid: Command() for pid in ([p.id for p in m.players] if m else PLAYER_IDS)}

    def refresh_snap(self):
        """Снимок матча — экран и надписи читают только его (как будет у клиента в сети)."""
        self.session.refresh()

    def update(self, dt=STEP):
        """Один такт матча с текущим вводом; события → звук и надписи."""
        held = self.held | self.pad_held()
        commands = {}
        for pid in self.human_pids():
            cmd = self.play_view.pending[pid]
            cmd.move = self.walk_move(pid, self.axis(pid, held))
            cmd.aim = self.aim_for(pid, cmd.move)
            cmd.reach = self.reach_for(pid)
            commands[pid] = cmd
        if self.test_bot:                     # тестовый режим: красным играет бот
            commands["red"] = Command(*self.test_bot.act())
        for pid, b in getattr(self, "mates", {}).items():     # 2×2: напарники-боты
            commands[pid] = Command(*b.act())
        for pid in [p.id for p in self.session.match.players
                    if self.session.match.flow.is_picking(p) and p.id not in self.human_pids()]:
            p = self.session.match.player(pid)
            candidates = self.session.match.pick_candidates(p)
            cmds = commands.get(pid) or Command()
            cmds.pick = pick_hero(p, self.session.match.other(p), candidates)
            commands[pid] = cmds
        self.play_view.pending = self.fresh_pending()
        self.rec().tick(commands)
        events = self.session.step(commands, dt)
        self.handle_events(events)
        self.tick_popups(dt)

    def background_play(self, dt):
        """Пока открыты настройки с паузы: сетевую партию и лобби слушаем дальше (маг стоит)."""
        if self.net_session.warmup and self.net_session.lobby_conn:
            self.lobby_frame()
        elif self.net_session.net and not self.net_frame(dt):
            self.leave_net(t(self.net_session.net_end), voluntary=False)

    def run(self):
        """Главный цикл (крутит App); на выходе — закрыть сетевую игру и остановить свой сервер."""
        try:
            self.start_update_check()
            self.app.run(self.frame)
        finally:
            for conn in (self.net_session.net, self.net_session.lobby_conn):
                if conn and not conn.closed:
                    conn.send({"type": "leave"})
                    conn.flush()
                    conn.close()
            self.stop_own_server()

    async def run_web(self):
        """Браузер (pygbag): цикл App, тот же кадр; на выходе — остановить свой сервер."""
        try:
            await self.app.run_web(self.frame)
        finally:
            self.stop_own_server()

    def frame(self):
        """Один кадр игры: события, музыка и звуки, экран или партия. False — выйти из игры."""
        dt = self.app.clock.tick(FPS) / 1000
        self.play_view.go_flash = max(0.0, self.play_view.go_flash - dt)
        collect_garbage()
        # геометрия кадра — до событий: обработчики ввода видят то же, что нарисовано, а не layout
        # прошлого кадра (draw() пересоберёт его, если матч шагнул внутри этого кадра)
        self.layout = self.build_frame_layout()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return False
            self.on_event(e)
        if self.session.snap["winner"] and not self.play_view.win_time:
            self.play_view.win_time = pygame.time.get_ticks()
            if not self.net_session.net:
                self.record_local()           # итог партии за этим компьютером — в matches.jsonl
        self.sync_keys_mode()                 # сеть или за одним компьютером — свой набор клавиш
        self.update_music()
        self.update_sounds()
        self.sync_mouse_capture()
        if self.state not in ("play", "settings", "keys"):
            self.session.paused = False               # вышли из партии — паузы нет
        self.hits = []                    # экран при отрисовке заново отмечает, что можно нажать мышью
        self.refresh_menu()
        if self.state == "update":
            if self.update_frame():
                return False
            self.draw_update()
        elif not self.screen_frame(dt):
            self.play_frame(dt)
        return True

    def on_event(self, e):
        """Событие окна: фокус, клавиши, мышь, текст, музыка, геймпады."""
        if e.type == pygame.WINDOWFOCUSLOST:
            self.held.clear()
            self.focused = False
        elif e.type == pygame.WINDOWFOCUSGAINED:
            self.focused = True
        elif e.type == pygame.KEYUP:
            self.held.discard(e.scancode)
        elif e.type == pygame.KEYDOWN:
            self.held.add(e.scancode)
            self.on_key(e.scancode)
        elif e.type == pygame.MOUSEMOTION:
            self.on_mouse_move(e.pos, e.rel)
        elif e.type == pygame.MOUSEBUTTONDOWN:
            if not self.mouse_captured:
                self.on_mouse_move(e.pos)
            self.on_mouse_button(e.button, e.pos)
        elif e.type == pygame.MOUSEBUTTONUP:
            self.on_mouse_up(e.button)
        elif e.type == pygame.TEXTINPUT:
            self.on_text(e.text)
        elif e.type == pygame.MOUSEWHEEL and self.chat.wheel(e.y):
            pass                                  # открытая консоль — листает свою историю
        elif e.type == pygame.MOUSEWHEEL and self.state == "recent":
            self.recent.wheel(e.y)
        elif e.type == pygame.MOUSEWHEEL and self.state == "addon":
            self.addon_screens.wheel(e.y)
        elif e.type == pygame.MOUSEWHEEL and self.state == "replays" and self.replay_list:
            self.replay_index = max(0, min(len(self.replay_list) - 1, self.replay_index - 3 * e.y))   # колесо — листать
        elif e.type == MUSIC_END:
            self.app.audio.on_music_end()
        elif e.type == pygame.CONTROLLERDEVICEADDED:
            self.pads.add(e.device_index)
        elif e.type == pygame.CONTROLLERDEVICEREMOVED:
            self.pads.remove(e.instance_id)
        elif e.type == pygame.CONTROLLERBUTTONDOWN:
            self.on_pad(e.instance_id, e.button)
        elif e.type == pygame.CONTROLLERAXISMOTION:
            btn = self.pads.axis_event(e)
            if btn:
                self.on_pad(e.instance_id, btn)

    def play_frame(self, dt):
        """Кадр партии: разминка из лобби, сетевая партия или за одним компьютером (пауза, отсчёт, такты)."""
        if self.session.replay:                       # повтор партии: матч шагает по записи
            if self.session.replay_back == "recent" and self.net_session.lobby_conn:
                self.lobby_frame()            # повтор из «Последних игр»: лобби сервера слушаем дальше
            self.replay_frame(dt)
            self.draw()
            return
        if self.net_session.warmup and self.net_session.lobby_conn:   # разминка из лобби: лобби слушаем, играем у себя
            self.lobby_frame()
            if self.state == "play" and self.net_session.warmup:
                if not self.session.paused:
                    self.warm_frame(dt)
                self.draw()                   # и на паузе — чтобы было видно меню паузы
            return
        if self.net_session.net:
            if not self.net_frame(dt):
                self.leave_net(t(self.net_session.net_end), voluntary=False)
                return
            if self.state != "play":          # соперник ушёл — мы снова в лобби сервера
                return
            if self.net_session.net_waiting:
                self.draw_lobby()
                return
        elif self.session.paused:
            pass                              # пауза — матч стоит
        elif self.count_down(dt):
            pass                              # отсчёт перед партией — матч стоит
        elif not self.session.snap["winner"]:
            # фиксированный такт: копим время кадров, делаем целое число шагов
            self.play_view.time_acc += dt
            steps = 0
            while self.play_view.time_acc >= STEP and steps < MAX_STEPS_PER_FRAME:
                self.update(STEP)
                self.play_view.time_acc -= STEP
                steps += 1
            if steps == MAX_STEPS_PER_FRAME:
                self.play_view.time_acc = 0.0
        self.draw()

    def popup(self, text, pid, color):
        """Надпись рядом с магом pid (положение — из снимка), со стороны соперника."""
        p = snap_player(self.session.snap, pid)
        self.play_view.popups.append([text, p["x"] + DIR[pid] * 90, p["y"], POPUP_TIME, color])

    def tick_popups(self, dt):
        for pp in self.play_view.popups:
            pp[2] -= 30 * dt
            pp[3] -= dt
        self.play_view.popups = [pp for pp in self.play_view.popups if pp[3] > 0]

    def event_sounds(self, events):
        """Звуки событий матча (в партии и в сценках справки)."""
        for ev in events:
            kind = ev[0]
            if kind == "shot":
                self.app.audio.shoot(ev[1])
            elif kind in ("melee", "mob_swing"):  # удар мага или моба (попал или мимо) — слышно
                self.app.audio.melee()
            elif kind == "hit_mage":              # пуля попала в мага
                self.app.audio.hit()
            elif kind == "dead":                  # маг погиб
                self.app.audio.death()
            elif kind in ("used", "buy"):
                if kind == "used":
                    log.info("артефакт: %s → %s", ev[2], ev[1])
                self.app.audio.item(ev[2])

    def handle_events(self, events):
        """События матча → звук, тряска поля и надписи на языке этого игрока."""
        self.event_sounds(events)
        for ev in events:
            kind = ev[0]
            if kind == "used" and len(ev) > 2 and ev[2] in config.EPIC_SHAKE:
                self.start_shake(*config.EPIC_SHAKE[ev[2]])       # большое заклинание — поле дрожит
            if kind == "no_ammo":
                self.popup(t("popup.noammo"), ev[1], BAD_TEXT)
            elif kind == "pickup":
                self.popup(item_name(ev[2]), ev[1], ring_color(ev[2]))
            elif kind == "immune":                # артефакт соперника отскочил от коры
                self.popup(t("popup.immune"), ev[1], ITEMS["immune"][1])
            elif kind == "pickup_at":             # двойник подобрал — надпись над ним
                pid, x, y, kind = ev[1:]
                self.play_view.popups.append([item_name(kind), x + DIR[pid] * 90, y, POPUP_TIME, ring_color(kind)])
            elif kind == "used":
                log.info("артефакт: %s → %s", ev[2], ev[1])
                self.popup(item_name(ev[2]) + "!", ev[1], ITEMS[ev[2]][1])
            elif kind == "ammo":
                self.popup(t("popup.ammo", n=ev[2]), ev[1], AMMO_COLOR)
            elif kind == "charged":           # старт: посох зарядился
                self.popup(t("popup.charged"), ev[1], AMMO_COLOR)
            elif kind == "money":
                self.popup(t("popup.money", n=ev[2]), ev[1], MONEY_COLOR)
            elif kind == "buy":
                self.popup(t("popup.buy", item=item_name(ev[2])), ev[1], ITEMS[ev[2]][1])
            elif kind == "mob_dead":
                self.play_view.popups.append([t("popup.mobdead"), ev[1], ev[2], POPUP_TIME, MOB_IDLE_COLOR])
            elif kind == "wave":
                n, count = ev[1], ev[2]
                hps = ev[3:]
                hp_min, hp_max = (hps[0], hps[-1]) if hps else (0, 0)
                if count:
                    hp = str(hp_min) if hp_min == hp_max else f"{hp_min}–{hp_max}"
                    text = t("wave.popup", n=n, count=count, hp=hp)
                else:
                    text = t("wave.full", n=n)
                self.play_view.popups.append([text, WIDTH / 2, TOP + 60, POPUP_TIME * 2, MOB_IDLE_COLOR])

    def side_hero(self, pid):
        """Герой стороны: в лобби — с места на сервере, в партии — из снимка."""
        if self.net_session.net and self.net_session.net_waiting:
            hero = (self.net_session.net_seats.get(pid) or {}).get("hero")
            if hero:
                return hero
        for p in self.session.snap.get("players", []):
            if p["id"] == pid and p.get("hero"):
                return p["hero"]
        return DEFAULT_HERO.get(pid) or DEFAULT_HERO["blue" if pid.startswith("blue") else "red"]

    def side_color(self, pid):
        return HERO_COLOR[self.side_hero(pid)]

    def player_label(self, pid):
        """Подпись игрока: в сетевой игре — имя или «Бот», иначе (и без имени) — имя героя."""
        if (self.net_session.warmup and pid != self.net_session.me) or (self.test_bot and not self.net_session.net and pid == "red"):
            return t("name.bot")
        if self.session.replay:                       # повтор: имена из записи (сервер пишет имена игроков)
            name = (self.session.replay.data.get("players") or {}).get(pid)
            if name == "bot":
                return t("name.bot")
            if name and name != "guest":
                return name
        if self.net_session.net:
            seat = self.net_session.net_seats.get(pid) or {}
            if seat.get("who") == "bot":
                return t("name.bot")
            if seat.get("name"):
                return seat["name"]
        return t("hero." + self.side_hero(pid))

    def player_name(self):
        """Своё имя для сетевой игры ('' — называть по цвету)."""
        return self.app.settings.get("name", "").strip()[:settings.NAME_MAX]

    def loop_keys(self, snap, scope):
        """Какие звуки-циклы нужны по снимку: шаги идущих магов и двойников, огонь чужой земли,
        ледяная тропа. scope отделяет партию от сценки в справке."""
        want = set()
        for p in snap.get("players", []):
            effects = p.get("effects", {})
            if "invisible" in effects:
                continue                      # невидимку не слышно
            if p.get("moving") and "freeze" not in effects:
                want.add((scope, p["id"], "steps"))
            if p.get("burn"):
                want.add((scope, p["id"], "enemy-land"))
            if "icewalk" in effects:
                want.add((scope, p["id"], "ice-road"))
        for c in snap.get("clones", []):      # двойники шагают так же — по звуку не отличить
            if c.get("moving") and "invisible" not in c.get("effects", {}):
                want.add((scope, f"clone{c.get('id')}", "steps"))
        return want

    def update_sounds(self):
        """Звуки-циклы этого кадра: в партии — по её снимку, в справке — по сценке, иначе тишина.
        Сменилась сценка или ушли из справки — всё, что звучало, обрываем."""
        demo = self.help_kind() if self.state == "help" else None
        if demo != self.sound_demo:
            self.app.audio.stop_sounds()
            self.sound_demo, self.demo_snap = demo, None
        if self.state == "movie" and self.movie and self.movie.last_snap:
            want = self.loop_keys(self.movie.last_snap, "movie") if self.movie.sounds_on() else set()
        elif self.state == "play" and not self.session.snap.get("winner") and not (self.session.paused and not self.net_session.net):
            want = self.loop_keys(self.session.snap, "play")
        elif demo and has_demo(demo) and self.demo_snap is not None:
            want = self.loop_keys(self.demo_snap, "demo")
        else:
            want = set()
        self.app.audio.set_loops(want)

    def update_music(self):
        if self.state == "movie" and self.movie:
            # громкость ролика — до запуска трека: иначе первый кадр играет на старой громкости
            self.app.audio.set_music_fade(self.movie.music_gain())
            self.app.audio.movie_music(self.movie.music)
            return
        in_menu = self.state in MENU_STATES or self.net_session.net_waiting
        if self.state == "help" and has_demo(self.help_kind() or ""):
            self.app.audio.music("quiet")         # идёт сценка — музыки нет, слышны её звуки
            return
        self.app.audio.music("menu" if in_menu else "game")
