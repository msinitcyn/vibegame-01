"""Меню без сети: главное меню, настройки, клавиши, обновление, выбор героев за одним компьютером.

Подмешивается в Game (duel/game.py); состояние — поля Game."""
import os
import shutil
import subprocess
import sys

import pygame

from .platform import WEB
from . import keys
from . import settings
from .config import DEFAULT_HERO, HELP_BASICS, HELP_LANDS, INTRO_MOVIE, HELP_PAGES, HELP_TABS, HERO_ONLY_ITEMS
from . import screen_pick
from .pick import make_session
from .pick_control import LocalPick
from .items import HELP_SECTIONS
from .i18n import get_lang, set_lang, t
from .replay import (folder as replay_dir, folders as replay_folders, load as replay_load, read_index,
                     summary as replay_summary)
from .screen_context import screen_method

PATH_MAX = 400
REPLAYS_GUARD_MS = 400            # столько после открытия «Повторов» список не запускает повтор


def clipboard_text():
    """Текст из буфера обмена (Ctrl+V в поле пути) или "" — если буфер недоступен."""
    try:
        if hasattr(pygame.scrap, "get_text"):            # pygame-ce
            text = pygame.scrap.get_text()
        else:
            if not pygame.scrap.get_init():
                pygame.scrap.init()
            raw = pygame.scrap.get("text/plain;charset=utf-8") or pygame.scrap.get(pygame.SCRAP_TEXT) or b""
            text = raw.decode("utf-8", "ignore").replace("\0", "") if isinstance(raw, bytes) else str(raw)
    except Exception:                                    # нет окна, нет буфера, другая система — без вставки
        return ""
    return "".join(ch for ch in (text or "").strip() if ch.isprintable())


def _clipboard_command():
    """Внешняя команда для копирования (Linux/Wayland/X11), если SDL не умеет."""
    if sys.platform.startswith("linux"):
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard", "-i"],
                    ["xsel", "--clipboard", "--input"]):
            if shutil.which(cmd[0]):
                return cmd
    elif sys.platform == "darwin" and shutil.which("pbcopy"):
        return ["pbcopy"]
    return None


def clipboard_set(text):
    """Положить текст в буфер обмена. SDL часто не умеет в Wayland — сначала wl-copy/xclip/xsel,
    потом SDL. Возвращает True, если хоть один способ сработал."""
    cmd = _clipboard_command()
    if cmd:
        try:
            done = subprocess.run(cmd, input=text, text=True, timeout=2, check=False)
            if done.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        if hasattr(pygame.scrap, "put_text"):            # pygame-ce
            pygame.scrap.put_text(text)
            return True
        if not pygame.scrap.get_init():
            pygame.scrap.init()
        pygame.scrap.put(pygame.SCRAP_TEXT, text.encode("utf-8"))
        return True
    except Exception:                                    # SDL не умеет этот буфер
        pass
    return False
from .client_common import Controls, PLAYER_IDS


class MenusMixin:
    def start_update_check(self):
        """Спросить GitHub о новой версии (в фоне), если не выключено в настройках и не в тестах."""
        if WEB:
            return                            # в браузере обновлять нечего: страница всегда свежая
        if self.app.settings.get("check_updates", True) and not os.environ.get("DUEL_NO_UPDATE_CHECK"):
            self.app.updater.check()

    def check_updates_now(self):
        """«Проверить обновления»: спросить GitHub сейчас (и при выключенной автоматической проверке)."""
        self.app.updater.recheck()

    def update_status(self):
        """Итог последней проверки для надписей: (ключ текста, версия, время) — из этой проверки или
        сохранённой в настройках с прошлого запуска."""
        u = self.app.updater
        if u.state == "checking":
            return "update.st_checking", None, None
        if u.checked_at is not None:
            result = "offline" if u.offline else ("new" if u.available else "latest")
            saved = {"at": u.checked_at, "result": result, "v": u.latest}
            if self.app.settings.get("last_update_check") != saved:
                self.app.settings["last_update_check"] = saved
                settings.save(self.app.settings)
        last = self.app.settings.get("last_update_check")
        if not isinstance(last, dict) or not isinstance(last.get("at"), (int, float)):
            return "update.st_never", None, None
        return "update.st_" + str(last.get("result")), last.get("v"), last["at"]

    def update_status_text(self, short=False):
        """«у вас последняя версия · сегодня в 14:32» (short — только время проверки)."""
        import time
        key, v, at = self.update_status()
        if at is None:
            return t(key, v=v or "")
        now, then = time.localtime(), time.localtime(at)
        when = time.strftime("%H:%M", then)
        if (now.tm_year, now.tm_yday) != (then.tm_year, then.tm_yday):
            when = time.strftime("%d.%m %H:%M", then)
        if short:
            return t("update.checked_at", t=when)
        return f"{t(key, v=v or '')} · {when}"

    @staticmethod
    def base_menu():
        """Пункты главного меню без подключения. Браузер — только игра на сервере (своей игры и сервера нет)."""
        if WEB:
            return ["net", "help", "settings"]
        return ["play", "team", "net", "help", "settings"]

    def sync_menu(self):
        """Подключён к серверу — «Вернуться в лобби / в партию», обучение, настройки, «Отключиться»."""
        base = self.base_menu()
        if self.away.connected():
            base = ["back", "help", "settings", "disconnect"]     # своя игра — после отключения
            if getattr(self, "account_admin", False) and getattr(self.net_session, "lobby_conn", None):
                base.insert(1, "admin")

        extra = [x for x in self.menu if x == "update"]
        if base + extra != self.menu:
            cur = self.menu[self.menu_index] if 0 <= self.menu_index < len(self.menu) else None
            self.menu = base + extra
            self.menu_index = self.menu.index(cur) if cur in self.menu else 0

    def refresh_menu(self):
        """Пункт «Обновить» появляется, когда нашлась новая версия и её можно поставить."""
        self.sync_menu()
        can = self.app.updater.available and self.app.updater.can_install
        if can and "update" not in self.menu:
            self.menu.append("update")
        elif not can and "update" in self.menu and self.state != "update":
            self.menu.remove("update")
            self.menu_index = min(self.menu_index, len(self.menu) - 1)

    def update_frame(self):
        """Делегат: кадр обновления — в App (duel/app.py)."""
        return self.app.update_frame(self.draw_update)

    def update_key(self, sc):
        """Делегат: клавиши экрана обновления — в duel/screen_update.py."""
        from .screen_update import key
        key(self.context, self.app.updater, sc)

    @screen_method
    def menu_key(self, sc):
        up = (pygame.KSCAN_W, pygame.KSCAN_UP)
        down = (pygame.KSCAN_S, pygame.KSCAN_DOWN)
        ok = (pygame.KSCAN_RETURN, pygame.KSCAN_KP_ENTER, pygame.KSCAN_SPACE)
        digits = (pygame.KSCAN_1, pygame.KSCAN_2, pygame.KSCAN_3, pygame.KSCAN_4, pygame.KSCAN_5,
                  pygame.KSCAN_6, pygame.KSCAN_7)
        if sc in up:
            self.menu_index = (self.menu_index - 1) % len(self.menu)
        elif sc in down:
            self.menu_index = (self.menu_index + 1) % len(self.menu)
        elif sc == pygame.KSCAN_ESCAPE and not WEB:   # Esc игру не закрывает — для этого кнопка «Выход»
            self.menu_message = t("menu.quit_hint")
        elif sc in digits and digits.index(sc) < len(self.menu):
            self.menu_index = digits.index(sc)
            self.menu_select()
        elif sc in ok:
            self.menu_select()

    def menu_label(self, i):
        return {"play": t("menu.two"), "team": t("menu.team"), "net": t("menu.net"),
                "back": t("menu.back_game") if getattr(self.net_session, "net", None) else t("menu.back_lobby"),
                "disconnect": t("menu.disconnect"),
                "admin": t("menu.admin"), "help": t("menu.help"),
                "settings": t("menu.settings"),
                "update": t("menu.update", v=self.app.updater.latest or "")}[self.menu[i]]

    def menu_select(self):
        action = self.menu[self.menu_index]
        self.menu_message = None
        if action == "help":
            self.state = "help"
            self.help_page = self.help_index = 0
            self.help_full = False
        elif action == "settings":
            self.state = "settings"
            self.settings_view.back = "menu"
            self.settings_view.page = "main"
            self.settings_view.index = 0
        elif action == "admin":
            self.open_admin()
        elif action == "team":
            self.open_pick(None, mode="2v2")     # обычная партия; больше жизней — /hp в консоли
        elif action == "net":
            if WEB:                           # в браузере — сразу на свой сервер (с которого открыта страница)
                self.connect_web()
            else:
                self.open_join()
        elif action == "back":
            self.away.back_to_server()
        elif action == "disconnect":
            self.away.disconnect()
        elif action == "update":
            self.state = "update"
            self.app.updater.start()
        else:
            self.open_pick(None)

    # ------------------------------------------------------------------ «Повторы»

    def replay_folder(self):
        return replay_dir(self.app.settings)

    def set_replay_dir(self, path):
        self.app.settings["replay_dir"] = path[:PATH_MAX]
        settings.save(self.app.settings)

    def open_advanced(self):
        """«Настройки → Дополнительно»: та же страница настроек, другие строки."""
        self.settings_view.page, self.settings_view.index = "advanced", 0
        self.hits = []                        # старые строки главной страницы не должны выбирать новые

    def close_advanced(self):
        self.settings_view.page = "main"
        self.settings_view.index = self.settings_view.rows.index("advanced")
        self.hits = []

    def open_replays(self, i=0):
        """Экран «Повторы»: записанные партии (новые сверху) — сами пишутся после каждой партии; ←/→ — другая
        папка (прогоны лаборатории баланса, tools/lab.py --replays)."""
        self.state = "replays"
        self.replays_back = "settings"
        self.replays_opened = pygame.time.get_ticks()    # первые мгновения нажатия не считаются (двойной щелчок)
        self.replay_folders = replay_folders(self.app.settings)
        self.replay_folder_i = i % len(self.replay_folders)
        self.load_replay_list()

    def open_replays_at(self, folder=None):
        """«Повторы» из аддона: сразу нужная папка; Esc — обратно в аддон."""
        back = self.state if self.state == "addon" else "settings"
        self.open_replays()
        self.replays_back = back
        if folder:
            from pathlib import Path
            want = Path(folder).resolve()
            for i, f in enumerate(self.replay_folders):
                if Path(f).resolve() == want:
                    self.replay_folder_i = i
                    self.load_replay_list()
                    break

    def load_replay_list(self):
        """Список папки: из оглавления (лаборатория — тысячи партий); файлы без оглавления не читаются сразу —
        строка заполняется, когда видна (read_replay_row), иначе тысячи файлов вешали бы меню."""
        folder = self.replay_folders[self.replay_folder_i]
        self.replay_index = 0
        self.replay_list = []
        index = read_index(folder)
        try:
            paths = sorted(folder.glob("*.json.gz"), reverse=True)
        except OSError:
            paths = []
        lab = folder != self.replay_folders[0]
        for path in (sorted(paths) if lab else paths):  # прогон лаборатории — по порядку партий
            entry = index.get(path.name) or {"mode": "", "heroes": {}, "players": {}, "winner": None, "time": 0,
                                              "tuning": [], "unread": True}
            self.replay_list.append({**entry, "path": path, "stamp": path.name[:13]})

    def read_replay_row(self, r):
        """Строка без оглавления — прочитать файл (только видимые строки, по одной за кадр)."""
        r.pop("unread", None)
        try:
            r.update(replay_summary(replay_load(r["path"])))
        except (OSError, ValueError, EOFError):
            r["broken"] = True

    def shown_replay_folder(self):
        folders = getattr(self, "replay_folders", None)
        return folders[self.replay_folder_i] if folders else self.replay_folder()

    def replays_key(self, sc):
        """Делегат: клавиши списка повторов — в duel/screen_replays.py."""
        from .screen_replays import key
        key(self.context, sc)

    def replays_ready(self):
        """Список только что открыт (тем же нажатием или двойным щелчком) — повтор не запускать."""
        return pygame.time.get_ticks() - getattr(self, "replays_opened", -10 ** 9) >= REPLAYS_GUARD_MS

    def replay_click(self, i):
        """Делегат: щелчок по строке повтора — в duel/screen_replays.py."""
        from .screen_replays import click
        click(self.context, i)

    def watch_replay(self, i):
        """Открыть повтор из списка; Esc в нём — обратно в список."""
        self.replay_index = i
        try:
            data = replay_load(self.replay_list[i]["path"])
        except (OSError, ValueError, EOFError, KeyError) as e:
            self.menu_message = str(e)
            return
        self.session.replay_back = "replays"
        self.start_replay(data)

    def close_replay(self):
        """Из повтора — в список повторов (подменённые лабораторией числа — вернуть)."""
        if self.session.replay:
            self.session.replay.close()
        back = self.session.replay_back or "replays"     # откуда открыли: «Повторы» или «Последние игры» сервера
        self.session.replay, self.session.replay_back = None, None
        self.play_view.popups, self.play_view.win_time = [], 0
        self.state = back

    def close_settings(self):
        """Из настроек — туда, откуда пришли: в меню или обратно в партию (на паузу); из «Дополнительно» —
        на главную страницу настроек."""
        if self.settings_view.page == "advanced":
            self.close_advanced()
            return
        self.state = self.settings_view.back if self.settings_view.back == "play" else "menu"
        self.settings_view.back = "menu"

    # ------------------------------------------------------------------ справка

    def help_kinds(self, page=None):
        """Артефакты вкладки справки (на «Правилах» — ни одного)."""
        tab = HELP_TABS[self.help_page if page is None else page]
        if tab in ("rules", "about"):
            return []
        if tab == "mages":
            return list(HELP_BASICS)
        return self.land_items(getattr(self, "help_land", None))      # «Артефакты»: внутри земли

    @staticmethod
    def land_items(land):
        """Артефакты земли: нейтральная — общие, мобов (арена) — снаряжение, земля героя — его; None — ни одного
        (на «Артефактах» сначала квадратики земель)."""
        if land is None:
            return []
        if land == "neutral":
            return [k for sec, ks in HELP_SECTIONS if sec not in ("hero", "gear") for k in ks]
        if land == "arena":
            return list(dict(HELP_SECTIONS)["gear"])
        return [k for k in dict(HELP_SECTIONS)["hero"] if HERO_ONLY_ITEMS.get(k) == land]

    def open_land(self, land):
        """«Артефакты»: квадратик земли нажат — её артефакты."""
        self.help_land, self.help_index, self.help_full = land, 0, False
        self.land_index = HELP_LANDS.index(land)

    def help_kind(self):
        kinds = self.help_kinds()
        return kinds[min(self.help_index, len(kinds) - 1)] if kinds else None

    # ------------------------------------------------------------------ выбор языка при первом запуске

    def open_lang_pick(self, then_intro=False):
        """Первый запуск: выбор языка (потом его можно сменить в настройках); then_intro — потом ролик."""
        self.lang_pick.open(self.state, then_intro)
        self.state = "lang_pick"

    def lang_order(self):
        """Порядок языков на экране (делегат; логика — в screen_lang_pick)."""
        return self.lang_pick.order()

    def lang_pick_key(self, sc):
        """Делегат: клавиши выбора языка — в duel/screen_lang_pick.py."""
        from .screen_lang_pick import key
        key(self.context, self.lang_pick, sc)

    def choose_lang(self, code):
        """Делегат: выбор языка — в duel/screen_lang_pick.py."""
        from .screen_lang_pick import choose
        choose(self.context, self.lang_pick, code)

    def watch_intro(self):
        """«Об игре» → «Смотреть ролик»: ролик первого запуска, потом — обратно сюда."""
        self.start_movie(INTRO_MOVIE, back="help")

    def help_tab(self, page):
        self.help_page, self.help_index, self.help_full = page % HELP_PAGES, 0, False
        self.about_row = 0
        self.help_land = None                 # «Артефакты» — с квадратиков земель

    @screen_method
    def help_key(self, sc):
        """Справка: W/S — артефакт, A/D — вкладка, Enter — подробнее (сценка во весь экран), Esc — назад."""
        K = pygame
        if self.help_full:
            if sc in (K.KSCAN_ESCAPE, K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE, K.KSCAN_BACKSPACE):
                self.help_full = False
            return
        n = len(self.help_kinds())
        tab = HELP_TABS[self.help_page]
        land = getattr(self, "help_land", None)
        if tab == "artifacts" and land is None and self.lands_key(sc):
            return
        if tab == "artifacts" and land is not None and sc in (K.KSCAN_A, K.KSCAN_LEFT, K.KSCAN_D, K.KSCAN_RIGHT):
            i = (HELP_LANDS.index(land) + (-1 if sc in (K.KSCAN_A, K.KSCAN_LEFT) else 1)) % len(HELP_LANDS)
            self.open_land(HELP_LANDS[i])     # внутри земли A/D — соседняя земля
            return
        if sc in (K.KSCAN_ESCAPE, K.KSCAN_BACKSPACE) and tab == "artifacts" and land is not None:
            self.help_land, self.help_full = None, False      # из земли — к квадратикам
            return
        if sc in (K.KSCAN_ESCAPE, K.KSCAN_BACKSPACE):
            self.state = "menu"
        elif HELP_TABS[self.help_page] == "about" and sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE):
            if getattr(self, "about_row", 0) == 1:
                self.toggle_intro_on_start()      # «Об игре»: Enter на галке — снять / поставить
            else:
                self.watch_intro()
        elif HELP_TABS[self.help_page] == "about" and sc in (K.KSCAN_W, K.KSCAN_UP, K.KSCAN_S, K.KSCAN_DOWN):
            self.about_row = 0 if sc in (K.KSCAN_W, K.KSCAN_UP) else 1
        elif sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE) and n:
            self.help_full = True
        elif sc in (K.KSCAN_W, K.KSCAN_UP, K.KSCAN_S, K.KSCAN_DOWN) and n:
            step = -1 if sc in (K.KSCAN_W, K.KSCAN_UP) else 1
            self.help_index = (self.help_index + step) % n
        elif sc in (K.KSCAN_A, K.KSCAN_LEFT, K.KSCAN_D, K.KSCAN_RIGHT):
            self.help_tab(self.help_page + (-1 if sc in (K.KSCAN_A, K.KSCAN_LEFT) else 1))

    LAND_COLS = 4                         # «Артефакты»: квадратиков земель в ряду

    def lands_key(self, sc):
        """Квадратики земель: стрелки и WASD — выбор (за краем — соседняя вкладка), Enter — открыть.
        True — клавиша съедена."""
        K = pygame
        i = getattr(self, "land_index", 0)
        n, cols = len(HELP_LANDS), self.LAND_COLS
        if sc in (K.KSCAN_RETURN, K.KSCAN_KP_ENTER, K.KSCAN_SPACE):
            self.open_land(HELP_LANDS[i])
        elif sc in (K.KSCAN_A, K.KSCAN_LEFT):
            if i == 0:
                return False                  # левее первого — предыдущая вкладка
            self.land_index = i - 1
        elif sc in (K.KSCAN_D, K.KSCAN_RIGHT):
            if i == n - 1:
                return False                  # правее последнего — следующая вкладка
            self.land_index = i + 1
        elif sc in (K.KSCAN_W, K.KSCAN_UP):
            self.land_index = i - cols if i >= cols else i
        elif sc in (K.KSCAN_S, K.KSCAN_DOWN):
            self.land_index = min(n - 1, i + cols)
        else:
            return False
        return True

    def crash_answer(self, yes):
        """Делегат: ответ на «Отправлять отчёты?» — в duel/screen_crash_ask.py."""
        from .screen_crash_ask import answer
        answer(self.context, yes)

    def crash_ask_key(self, sc):
        """Делегат: клавиши экрана — в duel/screen_crash_ask.py."""
        from .screen_crash_ask import key
        key(self.context, sc)

    def settings_key(self, sc):
        """Делегат: клавиши настроек — в duel/screen_settings.py."""
        from .screen_settings import key
        key(self.context, self.settings_view, sc)

    def set_language(self, code):
        """Сменить язык сразу и запомнить его между запусками."""
        set_lang(code)
        self.app.settings["lang"], self.app.settings["lang_chosen"] = get_lang(), True
        settings.save(self.app.settings)
        pygame.display.set_caption(t("title"))

    def set_name(self, name):
        self.app.settings["name"] = name
        settings.save(self.app.settings)

    def net_keys_mode(self):
        """Какой набор клавиш действует: «один игрок» (сеть, лобби сервера, разминка, тест с ботом) или
        «вдвоём за одним компьютером» (только игра двух людей)."""
        return bool(getattr(self.net_session, "net", None) or getattr(self.net_session, "warmup", False) or getattr(self.net_session, "lobby_conn", None)
                    or (getattr(self, "test_bot", None) and self.state == "play"))

    def sync_keys_mode(self):
        """Вошли в сеть или вышли — переключить набор клавиш (зовётся каждый кадр, дёшево)."""
        if self.net_keys_mode() != getattr(self, "keys_net", None):
            self.apply_keys()

    def apply_keys(self):
        """Управление и подписи ячеек — по назначенным клавишам (настройки), остальное — по умолчанию.
        По сети — свой набор (keys «net»), за одним компьютером — левый и правый игрок."""
        custom = self.app.settings.get("keys") or {}
        self.keys_net = self.net_keys_mode()
        self.controls = keys.build(custom, Controls, net=self.keys_net)
        self.common_keys = keys.common(custom)                # пауза и чат: кортежи клавиш
        self.key_names = {pid: [keys.label(ks[0]) if ks else "" for ks in self.controls[pid].items]
                          for pid in PLAYER_IDS}

    KEY_ROWS = len(keys.ACTIONS)      # строки действий; потом пауза | чат, потом «Сбросить»

    def open_keys(self):
        """Делегат: открыть экран клавиш — в duel/screen_keys.py."""
        from .screen_keys import open_screen
        open_screen(self.context, self.keys_view)

    def keys_key(self, sc):
        """Делегат: клавиши экрана — в duel/screen_keys.py."""
        from .screen_keys import key
        key(self.context, self.keys_view, sc)

    def keys_pick(self, col, row):
        """Делегат: выбор ячейки — в duel/screen_keys.py."""
        from .screen_keys import pick
        pick(self.context, self.keys_view, col, row)

    def open_pick(self, hp, bot=False, mode="1v1"):
        """Экран выбора героев перед партией за одним компьютером (duel/screen_pick.py, модель — duel/pick);
        последний выбор — просмотр по умолчанию. Сверху — кто играет (duel/client_seats.py). bot — тест: справа
        по умолчанию бот. mode="2v2" — команды по двое (героя команды выбирает её капитан)."""
        last = getattr(self, "heroes", None) or DEFAULT_HERO
        last = {pid: (h[0] if isinstance(h, (list, tuple)) else h) for pid, h in last.items()}
        self.pick_hp = hp
        self.pick_bot = bot
        self._test_lineups = {}
        self.seat_ctl.init_seats(mode, bot)
        session = make_session("local", self.pick_pool(), preview=last)
        self.pick_ctl = LocalPick(session, self.pick_bot_sides, self.pick_start)
        self.pick_ctl.sync()
        self.pick_spell = {pid: None for pid in PLAYER_IDS}
        self.state = "pick"

    def is_dev_mode(self):
        return bool(self.app.settings.get("dev_mode", False))

    def pick_pool(self):
        """Пул героев выбора: все 24 (настройка «Дополнительно») или основные 6."""
        return "all" if self.is_dev_mode() else "main"

    def pick_bot_sides(self):
        return [side for side in ("blue", "red") if self.seat_ctl.side_is_bot(side)]

    def pick_start(self, heroes):
        """Выбор завершён — партия с героями сторон."""
        seats, bots = self.seat_ctl.seat_args()
        self.start(self.pick_hp, heroes, bot="red" in bots and self.seat_ctl.mode == "1v1",
                   mode=self.seat_ctl.mode, seats=seats, seat_bots=bots)

    def pick_key(self, sc):
        """Каждый игрок — своими клавишами (по умолчанию левый A/D и Пробел, правый ←/→ и Enter): влево/вправо —
        листать героев, вверх/вниз — артефакты, выстрел — «выбрать» (ещё раз — снять), удар — снять;
        Tab — к спискам «кто играет»; Esc — меню."""
        self.mouse_quiet = True               # выбрали клавиатурой — дрожание мыши не перебивает
        if self.seat_ctl.seats_key(sc):
            return
        if sc == pygame.KSCAN_ESCAPE:
            self.state = "menu"
            return
        ctl = self.pick_ctl
        for layout in ("blue", "red"):
            side = self.seat_ctl.pick_side("kb:" + layout)
            if side is None:
                continue
            c = self.controls[layout]
            if sc in c.left or sc in c.right:
                screen_pick.move(ctl, side, -1 if sc in c.left else 1)
            elif sc in c.up or sc in c.down:
                screen_pick.spell_step(self.context, ctl, side, -1 if sc in c.up else 1)
            elif sc in c.fire:
                screen_pick.press(ctl, side)
            elif sc in c.melee:
                screen_pick.release(ctl, side)
            else:
                continue
            return

    # --- выбор героя следующей фракции после гибели (сцена партии) ---
    def pick_field_candidates(self, pid):
        p = next((q for q in self.session.snap.get("players", []) if q["id"] == pid), None)
        if not p or not p.get("picking"):
            return []
        return list(p.get("pick_options") or [])

    def pick_field_key(self, sc):
        for pid in self.human_pids():
            candidates = self.pick_field_candidates(pid)
            if not candidates:
                continue
            c = self.controls.get(pid)
            if c is None:
                continue
            idx = self.play_view.pick_field.get(pid, 0)
            if sc in c.left:
                self.play_view.pick_field[pid] = (idx - 1) % len(candidates)
                return True
            if sc in c.right:
                self.play_view.pick_field[pid] = (idx + 1) % len(candidates)
                return True
            if sc in c.fire or sc in c.melee:
                self.play_view.pending[pid].pick = candidates[idx % len(candidates)]
                return True
        return False


    def pick_field_click(self, pos):
        """Клик по карточке героя после гибели (за одним компьютером — левый игрок)."""
        for pid, cards in self.ensure_layout().picks.items():
            if pid not in self.human_pids():
                continue
            for rect, hero in cards:
                if rect.collidepoint(pos):
                    self.play_view.pending[pid].pick = hero
                    return True
        return False
