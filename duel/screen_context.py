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


_SCREEN_METHODS = frozenset("""_bot_level_name _draw_pick_factions _draw_pick_grid _draw_pick_heroes _draw_pick_row _draw_pick_spells _net_pick_hero _net_pick_interactive _net_pick_model _net_seat_row _pick_choose_click _pick_faction_click _pick_hero_click _pick_spell_click account_click account_key addon_build addon_click addon_copy addon_current addon_fire addon_key addon_label addon_selectable addon_selection_text addon_text addon_text_click addon_text_drag addon_wheel addons_key addons_list_rows admin_build admin_click admin_delete admin_key admin_message admin_row admin_upload draw_account draw_addon draw_addons draw_admin draw_challenge_popup draw_crash_ask draw_demo draw_entering draw_entry draw_help draw_help_about draw_help_focus draw_help_full draw_help_list draw_help_rules draw_help_tabs draw_join draw_keys draw_lands draw_lang_pick draw_lobby draw_lobby_chat draw_lobby_screen draw_menu draw_net_notice draw_pick draw_pick_backgrounds draw_pick_card draw_pick_half draw_pick_ready draw_pick_select draw_replay_row draw_replays draw_settings draw_team_lobby draw_update draw_watch_banner entering_key entry_key game_line help_color help_demo_box help_icon help_key help_name help_tab_label help_text join_key land_color land_picture list_row lobby_key log_admin menu_key net_send open_addon_screen open_admin own_addresses pick_key pick_keys settings_click side_row small_button""".split())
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
        self._game.recent_watch(i)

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
        return getattr(self._game, "recent_list", None)

    @property
    def recent_index(self):
        return getattr(self._game, "recent_index", 0)

    @recent_index.setter
    def recent_index(self, i):
        self._game.recent_index = i

    @property
    def recent_mine(self):
        return getattr(self._game, "recent_mine", False)

    @recent_mine.setter
    def recent_mine(self, on):
        self._game.recent_mine = on

    @property
    def recent_loading(self):
        return getattr(self._game, "recent_loading", None)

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
        self._game.open_addons()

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
    mono = _forward("mono")
    BASIC_FRAME = _forward("BASIC_FRAME")
    JOIN_ROWS = _forward("JOIN_ROWS")
    LAND_COLS = _forward("LAND_COLS")
    _addresses = _forward("_addresses")
    _help_focus = _forward("_help_focus")
    _pick_on_hero = _forward("_pick_on_hero")
    about_row = _forward("about_row")
    acc_error = _forward("acc_error")
    acc_name = _forward("acc_name")
    acc_password = _forward("acc_password")
    acc_register = _forward("acc_register")
    acc_row = _forward("acc_row")
    account_admin = _forward("account_admin")
    addon_drag = _forward("addon_drag")
    addon_index = _forward("addon_index")
    addon_notice_text = _forward("addon_notice_text")
    addon_notice_until = _forward("addon_notice_until")
    addon_rows = _forward("addon_rows")
    addon_screen = _forward("addon_screen")
    addon_scroll = _forward("addon_scroll")
    addon_sel = _forward("addon_sel")
    addon_sel_anchor = _forward("addon_sel_anchor")
    addon_text_box = _forward("addon_text_box")
    addons_index = _forward("addons_index")
    admin_back = _forward("admin_back")
    admin_index = _forward("admin_index")
    admin_list = _forward("admin_list")
    admin_notice = _forward("admin_notice")
    admin_uploading = _forward("admin_uploading")
    answer_challenge = _forward("answer_challenge")
    can_join_team = _forward("can_join_team")
    choose_hero = _forward("choose_hero")
    close_finder = _forward("close_finder")
    connect_web = _forward("connect_web")
    connected = _forward("connected")
    controls = _forward("controls")
    demo_snap = _forward("demo_snap")
    draw_chat = _forward("draw_chat")
    draw_seats_row = _forward("draw_seats_row")
    draw_test_toggle = _forward("draw_test_toggle")
    enter_lobby = _forward("enter_lobby")
    entry_name = _forward("entry_name")
    entry_pick = _forward("entry_pick")
    entry_row = _forward("entry_row")
    event_sounds = _forward("event_sounds")
    faction_heroes = _forward("faction_heroes")
    held = _forward("held")
    help_full = _forward("help_full")
    help_index = _forward("help_index")
    help_kind = _forward("help_kind")
    help_kinds = _forward("help_kinds")
    help_land = _forward("help_land")
    help_page = _forward("help_page")
    help_tab = _forward("help_tab")
    hint_keys = _forward("hint_keys")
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
    open_recent = _forward("open_recent")
    pads = _forward("pads")
    pick = _forward("pick")
    pick_back = _forward("pick_back")
    pick_confirm = _forward("pick_confirm")
    pick_enter = _forward("pick_enter")
    pick_hover_hero = _forward("pick_hover_hero")
    pick_in_movie = _forward("pick_in_movie")
    pick_move = _forward("pick_move")
    pick_ready = _forward("pick_ready")
    pick_roster = _forward("pick_roster")
    pick_set_faction = _forward("pick_set_faction")
    pick_set_hero = _forward("pick_set_hero")
    pick_side = _forward("pick_side")
    pick_spell = _forward("pick_spell")
    pick_spell_step = _forward("pick_spell_step")
    pick_spells = _forward("pick_spells")
    player_label = _forward("player_label")
    quit_match = _forward("quit_match")
    save_account = _forward("save_account")
    saved_account = _forward("saved_account")
    scene_frame = _forward("scene_frame")
    seats_key = _forward("seats_key")
    send_auth = _forward("send_auth")
    send_ready = _forward("send_ready")
    server_can = _forward("server_can")
    server_compat = _forward("server_compat")
    settings_view = _forward("settings_view")
    side_device = _forward("side_device")
    side_is_bot = _forward("side_is_bot")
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
            return functools.partial(getattr(type(self._game), name), self)
        raise AttributeError(f"ScreenContext не знает {name!r}")

    def clipboard_text(self):
        from .client_menus import clipboard_text
        return clipboard_text()


def screen_context(game):
    """Собрать контекст из готовых объектов `Game`."""
    return ScreenContext(game.session, game.app, game.net_session, game.play_view,
                         game.screen_stack, game)
