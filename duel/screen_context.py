"""Контекст экрана: партия, окно, сеть, кадр и стек — вместо всего `Game`.

Экран получает `ScreenContext` и не должен знать остальные поля `Game`. Пока в контексте есть
делегаты (`hit`, `button`, `wrap`, действия экранов), которые ещё живут в `Game`; новые экраны
должны использовать `ctx.app`/`ctx.session`/… и эти делегаты. Ссылки на `Game` снаружи нет:
внутреннее поле `_game` нужно только делегатам и не является API экрана.
"""
import functools


def screen_method(fn):
    """Экранный метод: при вызове у `Game` идёт через `ScreenContext`.

    Так экраны, которые ещё лежат в миксинах, получают контекст, а не весь `Game`; перенос кода
    в модули — A11-2/A12. Статические методы не оборачиваются: у них нет `self`.
    """
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        if not isinstance(self, ScreenContext):
            self = self.context
        return fn(self, *args, **kwargs)
    return wrapper


def _forward(name):
    """Свойство экрана → поле `Game` (B3c; временно, до A11)."""
    def get(self):
        return getattr(self._game, name)
    def set_value(self, value):
        setattr(self._game, name, value)
    return property(get, set_value, doc=f"Поле экрана {name} (B3c).")


_SCREEN_METHODS = frozenset("""_bot_level_name _net_seat_row account_click account_key admin_key draw_account draw_addon draw_addons draw_admin draw_challenge_popup draw_recent draw_crash_ask draw_demo draw_entering draw_entry draw_help draw_help_about draw_help_focus draw_help_full draw_help_list draw_help_rules draw_help_tabs draw_join draw_keys draw_lands draw_lang_pick draw_lobby draw_lobby_chat draw_lobby_screen draw_menu draw_net_notice draw_pick draw_replay_row draw_replays draw_settings draw_team_lobby draw_update draw_watch_banner entering_key entry_key game_line help_color help_demo_box help_icon help_key help_name help_tab_label help_text join_key land_color land_picture list_row lobby_key menu_key net_send own_addresses movie_frame recent_key pick_key settings_click side_row small_button""".split())
_SCREEN_STATIC_METHODS = frozenset(['_bot_level_name', 'land_color'])


class ScreenContext:
    """Всё, что нужно экрану: состояние и узкие делегаты UI."""

    def __init__(self, session, app, net_session, play_view, screen_stack, game):
        self.session = session
        self.app = app
        self.net_session = net_session
        self.play_view = play_view
        self.screen_stack = screen_stack
        self._game = game           # только для делегатов ниже; экран сюда не ходит

    @property
    def context(self):
        """Сам контекст — для делегатов, которые привыкли к `self.context`."""
        return self

    @property
    def memo(self):
        """Словарь мелких кэшей экрана (раньше — `Game.__dict__`)."""
        return self._game.__dict__

    @property
    def away(self):
        """Уход в меню при живом соединении и уведомления (duel/client_away.py)."""
        return self._game.away

    @property
    def seat_ctl(self):
        """Списки «кто играет» на экране выбора (duel/client_seats.py)."""
        return self._game.seat_ctl

    @property
    def admin(self):
        """Админ-меню сервера (duel/client_admin.py)."""
        return self._game.admin

    @property
    def recent(self):
        """«Последние игры» лобби (duel/client_recent.py)."""
        return self._game.recent

    @property
    def addon_screens(self):
        """Экраны аддонов (duel/client_addons.py)."""
        return self._game.addon_screens

    @property
    def chat(self):
        """Чат, консоль и тестовые команды (duel/client_chat.py)."""
        return self._game.chat

    # ------------------------------------------------------------------ UI-делегаты

    @property
    def ui(self):
        """Кликабельные места и кнопки кадра (duel/ui/screen.py)."""
        return self._game.ui

    def hit(self, rect, click, hover=None):
        """Отметить кликабельное место на кадре."""
        self.ui.hit(rect, click, hover)

    def hovered(self, rect):
        """Курсор над прямоугольником (для подсветки)."""
        override = self._game.__dict__.get("hovered")     # тест/ролик подменил у экземпляра
        if override is not None:
            return override(rect)
        return self.ui.hovered(rect)

    def button(self, center, label, click, w=None, sel=False, color=None):
        """Кнопка — общая для экранов (duel/ui/screen.py)."""
        return self.ui.button(center, label, click, w=w, sel=sel, color=color)

    def wrap(self, text, width, font=None):
        """Разбить текст на строки по ширине."""
        return self.ui.wrap(text, width, font)

    def apply_keys(self):
        """Перечитать раскладки после смены языка/настроек (пока в Game)."""
        self._game.apply_keys()

    def start_intro(self):
        """Показать вступление после выбора языка (пока в Game)."""
        self._game.first_start_intro()

    # ------------------------------------------------------------------ действия экранов (пока в Game)

    def back_button(self):
        """Кнопка «←» — назад, как Esc."""
        self.ui.back_button()

    def on_key(self, sc):
        """Передать клавишу обычному обработчику Game (переходы экранов)."""
        self._game.on_key(sc)

    @property
    def ui_mouse(self):
        """Курсор в меню (для клика по половине строки)."""
        return self._game.ui_mouse

    @property
    def addons(self):
        """Аддоны (только настольная игра; None — нет)."""
        return self._game.addons

    def update_status_text(self, short=False):
        return self._game.update_status_text(short)

    def replay_folder(self):
        return self._game.replay_folder()

    def shown_replay_folder(self):
        """Папка, которую сейчас показывает список повторов (для подписи пути)."""
        return self._game.shown_replay_folder()

    def load_replay_list(self):
        """Перечитать список повторов текущей папки."""
        self._game.load_replay_list()

    def read_replay_row(self, row):
        """Прочитать строку без оглавления (по одной за кадр)."""
        self._game.read_replay_row(row)

    def replays_ready(self):
        """Список открыт достаточно давно, чтобы Enter запускал повтор."""
        return self._game.replays_ready()

    def watch_replay(self, i):
        """Открыть повтор из списка."""
        self._game.watch_replay(i)

    def recent_watch(self, i):
        """Запросить повтор «Последних игр» с сервера."""
        self._game.recent.watch(i)

    def player_name(self):
        """Своё имя в лобби/сети."""
        return self._game.player_name()

    @property
    def state(self):
        """Имя текущего экрана (ScreenStack)."""
        return self._game.state

    @state.setter
    def state(self, name):
        self._game.state = name

    @property
    def replay_folders(self):
        """Папки повторов: сначала своя, потом прогоны лаборатории."""
        return getattr(self._game, "replay_folders", None)

    @property
    def replay_folder_i(self):
        return getattr(self._game, "replay_folder_i", 0)

    @replay_folder_i.setter
    def replay_folder_i(self, i):
        self._game.replay_folder_i = i

    @property
    def replay_list(self):
        return getattr(self._game, "replay_list", [])

    @property
    def replays_back(self):
        """Куда вернуться из списка повторов."""
        return getattr(self._game, "replays_back", "settings")

    @property
    def replay_index(self):
        return getattr(self._game, "replay_index", 0)

    @replay_index.setter
    def replay_index(self, i):
        self._game.replay_index = i

    @property
    def recent_list(self):
        return self._game.recent.list

    @property
    def recent_index(self):
        return self._game.recent.index

    @recent_index.setter
    def recent_index(self, i):
        self._game.recent.index = i

    @property
    def recent_mine(self):
        return self._game.recent.mine

    @recent_mine.setter
    def recent_mine(self, on):
        self._game.recent.mine = on

    @property
    def recent_loading(self):
        return self._game.recent.loading

    @property
    def lobby_notice(self):
        return getattr(self._game, "lobby_notice", None)

    @property
    def account_user(self):
        return getattr(self._game, "account_user", None)

    @account_user.setter
    def account_user(self, name):
        self._game.account_user = name

    def bot_level(self):
        return self._game.bot_level()

    def open_keys(self):
        self._game.open_keys()

    def open_replays(self, i=0):
        self._game.open_replays(i)

    def open_addons(self):
        self._game.addon_screens.open()

    def background_play(self, dt):
        return self._game.background_play(dt)

    def poll_connecting(self):
        return self._game.poll_connecting()

    def join_autopick(self):
        return self._game.join_autopick()

    def lobby_frame(self):
        return self._game.lobby_frame()

    def ensure_layout(self):
        return self._game.ensure_layout()

    def armed_slot(self, pid):
        return self._game.armed_slot(pid)

    def countdown_left(self):
        return self._game.countdown_left()

    def mouse_button_side(self):
        return self._game.mouse_button_side()

    def my_pids(self):
        return self._game.my_pids()

    def net_match(self):
        return self._game.net_match()

    def pad_of(self, pid):
        return self._game.pad_of(pid)

    def pause_rows(self):
        return self._game.pause_rows()

    def pause_select(self, row):
        return self._game.pause_select(row)

    def pick_field_candidates(self, pid):
        return self._game.pick_field_candidates(pid)

    def pid_layout(self, pid):
        return self._game.pid_layout(pid)

    def pointer(self):
        return self._game.pointer()

    def reach_for(self, pid):
        return self._game.reach_for(pid)

    def replay_banner(self):
        return self._game.replay_banner()

    def shake_offset(self):
        return self._game.shake_offset()

    def side_color(self, pid):
        return self._game.side_color(pid)

    def side_hero(self, pid):
        return self._game.side_hero(pid)

    def open_advanced(self):
        self._game.open_advanced()

    def close_settings(self):
        self._game.close_settings()

    def check_updates_now(self):
        self._game.check_updates_now()

    def start_update_check(self):
        self._game.start_update_check()

    def net_keys_mode(self):
        return self._game.net_keys_mode()

    def set_language(self, code):
        self._game.set_language(code)

    def set_name(self, name):
        self._game.set_name(name)

    def set_replay_dir(self, path):
        self._game.set_replay_dir(path)


    # ------------------------------------------------------------------ хелперы экранов (B3c)

    # Поля оставшихся экранов пока живут у Game: экран получает явное свойство, а не весь Game.
    BASIC_FRAME = _forward("BASIC_FRAME")
    JOIN_ROWS = _forward("JOIN_ROWS")
    LAND_COLS = _forward("LAND_COLS")
    _addresses = _forward("_addresses")
    _help_focus = _forward("_help_focus")
    about_row = _forward("about_row")
    acc_error = _forward("acc_error")
    acc_name = _forward("acc_name")
    acc_password = _forward("acc_password")
    acc_register = _forward("acc_register")
    acc_row = _forward("acc_row")
    account_admin = _forward("account_admin")
    answer_challenge = _forward("answer_challenge")
    can_join_team = _forward("can_join_team")
    close_finder = _forward("close_finder")
    connect_web = _forward("connect_web")
    controls = _forward("controls")
    demo_snap = _forward("demo_snap")
    enter_lobby = _forward("enter_lobby")
    entry_name = _forward("entry_name")
    entry_pick = _forward("entry_pick")
    entry_row = _forward("entry_row")
    event_sounds = _forward("event_sounds")
    held = _forward("held")
    help_full = _forward("help_full")
    help_index = _forward("help_index")
    help_kind = _forward("help_kind")
    help_kinds = _forward("help_kinds")
    help_land = _forward("help_land")
    help_page = _forward("help_page")
    help_tab = _forward("help_tab")
    is_dev_mode = _forward("is_dev_mode")
    join_game = _forward("join_game")
    join_games = _forward("join_games")
    join_mouse = _forward("join_mouse")
    join_move = _forward("join_move")
    keys_view = _forward("keys_view")
    land_index = _forward("land_index")
    land_items = _forward("land_items")
    lands_key = _forward("lands_key")
    lang_pick = _forward("lang_pick")
    leave_net = _forward("leave_net")
    layout = _forward("layout")
    shop_hover = _forward("shop_hover")
    mouse_pos = _forward("mouse_pos")
    mouse_captured = _forward("mouse_captured")
    key_names = _forward("key_names")
    item_hover = _forward("item_hover")
    drag_item = _forward("drag_item")
    pause_index = _forward("pause_index")
    _big_field = _forward("_big_field")
    _field_bg = _forward("_field_bg")
    _scene_field = _forward("_scene_field")
    lobby_chat = _forward("lobby_chat")
    lobby_mouse = _forward("lobby_mouse")
    lobby_pick = _forward("lobby_pick")
    lobby_rows = _forward("lobby_rows")
    lobby_text = _forward("lobby_text")
    lobby_typing = _forward("lobby_typing")
    menu = _forward("menu")
    menu_index = _forward("menu_index")
    menu_label = _forward("menu_label")
    menu_message = _forward("menu_message")
    menu_select = _forward("menu_select")
    mouse_quiet = _forward("mouse_quiet")
    my_ready = _forward("my_ready")
    net_captains = _forward("net_captains")
    net_mode = _forward("net_mode")
    notify = _forward("notify")
    open_entry = _forward("open_entry")
    open_land = _forward("open_land")
    open_lobby_chat = _forward("open_lobby_chat")
    pads = _forward("pads")
    pick_ctl = _forward("pick_ctl")
    net_pick_control = _forward("net_pick_control")
    net_pick_side = _forward("net_pick_side")
    pick_spell = _forward("pick_spell")
    player_label = _forward("player_label")
    quit_match = _forward("quit_match")
    save_account = _forward("save_account")
    saved_account = _forward("saved_account")
    scene_frame = _forward("scene_frame")
    send_auth = _forward("send_auth")
    send_ready = _forward("send_ready")
    server_can = _forward("server_can")
    server_compat = _forward("server_compat")
    server_info = _forward("server_info")
    settings_view = _forward("settings_view")
    sync_menu = _forward("sync_menu")
    toggle_intro_on_start = _forward("toggle_intro_on_start")
    toggle_seek = _forward("toggle_seek")
    watch_intro = _forward("watch_intro")
    watching = _forward("watching")
    web_tried = _forward("web_tried")

    def __getattr__(self, name):
        """Хелпер экрана из белого списка получает контекст (B3c; временно до A11-2)."""
        if name in _SCREEN_STATIC_METHODS:
            return getattr(type(self._game), name)
        if name in _SCREEN_METHODS:
            override = self._game.__dict__.get(name)
            if override is not None:          # тест/аддон подменил метод у экземпляра
                return override
            return getattr(self._game, name)  # Game → ScreensMixin.__getattr__ → модуль экрана
        raise AttributeError(f"ScreenContext не знает {name!r}")

    def clipboard_text(self):
        from .client_menus import clipboard_text
        return clipboard_text()


def screen_context(game):
    """Собрать контекст из готовых объектов `Game`."""
    return ScreenContext(game.session, game.app, game.net_session, game.play_view,
                         game.screen_stack, game)
