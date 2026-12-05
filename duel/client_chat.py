"""Чат двух игроков по сети: T — написать, Enter — отправить, Esc — отмена.

В тестовом режиме (чекбокс в паузе) — команды консоли /give, /ammo, /hp, /bot, /drops, /items
(см. testcmd.py); они работают и в 2×2, и против людей, а /bot — только на ботов.

Пока игрок пишет, его маг стоит (серверу — пустые команды). Сообщения видят оба игрока и зрители:
внизу слева — последние строки (гаснут), над магом — пузырь (у невидимки сопернику не показывается).
Сервер пересылает {"type": "chat", "from": цвет, "name", "text"} (см. net.py, room.py).

A11-2d: это объект, а не примесь `Game`. Состояние чата и консоли — поля `Chat`; зависимости —
`ChatContext`: стабильные объекты напрямую, изменяемые значения — колбэками. Три входа консоли
(клавиши/текст, колесо, рисование вне партии) и все точки вызова пересылают события объекту.
"""
import time

import pygame

from . import keys, settings as cfg, testcmd
from .config import AMMO_PACK, CHAT_BUBBLE, CHAT_KEEP, CHAT_MAX, TOP, BOTTOM, WIDTH
from .i18n import LANGS, t as tr
from .items import ITEMS, item_name
from .logs import log

CONSOLE_KEY = pygame.KSCAN_GRAVE      # ~ (перед 1): консоль внизу — история и ввод, после Enter не закрывается
CONSOLE_PART = 0.4                    # консоль — такая доля поля сверху
CONSOLE_SCROLLED = (255, 210, 120)
CONSOLE_SCREENS = ("menu", "help", "replays", "addons", "addon", "pick", "join", "recent", "admin")
KEEP_LINES = 200                      # строк в истории (консоль листается колесом, PgUp/PgDn, Home/End)
WHEEL_LINES = 3                       # строк за щелчок колеса

# команды чата: /команда (и её русские имена) — выполняются у себя, в чат не уходят
COMMANDS = {
    "net": ("net", "сеть", "stats", "стат"),               # статистика связи — своя и соперника
    "pause": ("pause", "пауза"),                           # пауза для всех / снять (как P)
    "disconnect": ("disconnect", "дисконнект", "отключиться"),   # оборвать связь (проверить переподключение)
    "help": ("help", "помощь", "?"),
    "give": ("give", "дать", "дай"),                       # тестовые — только в игре с ботом
    "items": ("items", "артефакты", "список"),
    "bot": ("bot", "бот"),
    "ammo": ("ammo", "патроны", "пт"),
    "hp": ("hp", "жизни", "хп"),
    "money": ("money", "деньги", "деньга", "монеты"),
    "drops": ("drops", "drop", "дроп", "выпадение"),
    "set": ("set", "настройка"),                           # настройки: /set — все, /set ключ значение
    "get": ("get",),
    "test": ("test", "тест"),                              # тестовый режим комнаты: /test on|off (по сети)
}


def wrap_text(font, text, width):
    """Строка по словам в куски не шире width (слово длиннее — режется по буквам). Хотя бы один кусок."""
    rows, cur = [], ""
    for word in text.split(" "):
        while font.size(word)[0] > width and len(word) > 1:      # одно слово шире строки
            cut = len(word)
            while cut > 1 and font.size(word[:cut])[0] > width:
                cut -= 1
            if cur:
                rows.append(cur)
                cur = ""
            rows.append(word[:cut])
            word = word[cut:]
        test = cur + " " + word if cur else word
        if cur and font.size(test)[0] > width:
            rows.append(cur)
            cur = word
        else:
            cur = test
    rows.append(cur)
    return rows


class ChatContext:
    """Узкий API приложения для чата и консоли (A11-2d).

    Объекты (`app`, сеть, сессия, уход, стек экранов, настройки, зажатые клавиши) — напрямую;
    значения, которые у `Game` меняются, — колбэками: чат читает их каждый раз.
    """

    def __init__(self, app, net_session, session, away, screen_stack, settings_view, held,
                 common_keys, net_stats, test_bot, mates, warm_bot, rec,
                 apply_keys, pause_key_p, server_can, set_language, my_net_stats,
                 net_match, watching, player_label, side_color):
        self.app = app
        self.net_session = net_session
        self.session = session
        self.away = away
        self.screen_stack = screen_stack
        self.settings_view = settings_view
        self.held = held
        self.common_keys = common_keys
        self.net_stats = net_stats
        self.test_bot = test_bot
        self.mates = mates
        self.warm_bot = warm_bot
        self.rec = rec
        self.apply_keys = apply_keys
        self.pause_key_p = pause_key_p
        self.server_can = server_can
        self.set_language = set_language
        self.my_net_stats = my_net_stats
        self.net_match = net_match
        self.watching = watching
        self.player_label = player_label
        self.side_color = side_color


class Chat:
    """Чат двух игроков, консоль и тестовые команды; состояние — поля объекта."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.typing = False           # открыто поле ввода
        self.text = ""
        self.swallow = False          # первая буква после T/~ — сама эта клавиша, её не печатаем
        self.lines = []               # [(цвет | "sys" | "cmd", имя, текст, когда пришло)]
        self.console = False          # открыта консоль (~): ввод не закрывается после Enter
        self.console_scroll = 0       # на сколько строк консоль пролистана назад
        self.history = []             # история команд консоли (↑/↓)
        self.history_i = 0
        self.show_netstats = False    # /net в чате — панель статистики связи

    def key_code(self):
        """Клавиши чата (по умолчанию T, переназначаются в настройках) — кортеж."""
        return self.ctx.common_keys()["chat"]

    def hint_keys(self):
        """Подписи клавиш паузы и чата — для подсказок (основная клавиша)."""
        first = {a: (ks[0] if ks else None) for a, ks in self.ctx.common_keys().items()}
        return {"pause": keys.label(first["pause"]), "chat": keys.label(first["chat"])}

    def reset(self):
        self.typing = False      # открыто поле ввода
        self.text = ""
        self.swallow = False     # первая буква после T — это сама T, её не печатаем
        self.lines = []          # [(цвет | "sys" | "cmd", имя, текст, когда пришло)]
        self.console = False          # открыта консоль (~): ввод не закрывается после Enter
        self.console_scroll = 0       # на сколько строк консоль пролистана назад
        self.history_i = len(self.history)

    def test_mode_on(self):
        """Тестовые команды консоли: за одним компьютером — всегда; по сети — если в комнате включили /test on."""
        if self.ctx.net_match():
            return bool(getattr(self.ctx.net_session, "net_test_mode", False))
        return True

    def test_mode_cmd(self, args):
        """/test on|off — тестовый режим сетевой комнаты (для всех в ней); без слова — показать."""
        if not self.ctx.net_match():
            self.system(tr("cmd.test_local"))
            return
        if args and args[0] in ("on", "off") and self.ctx.net_session.me:
            self.ctx.net_session.net_test_mode = args[0] == "on"
            self.ctx.net_session.net.send({"type": "test_mode", "on": self.ctx.net_session.net_test_mode})
        self.system(tr("cmd.test_state_on" if self.test_mode_on() else "cmd.test_state_off"))

    def local_bots(self):
        """Боты своего матча: {цвет: бот} (2×2 — напарники, тест — красный, разминка)."""
        bots = dict(self.ctx.mates() or {})
        if self.ctx.test_bot():
            bots["red"] = self.ctx.test_bot()
        if self.ctx.net_session.warmup and self.ctx.warm_bot():
            bots["red" if self.ctx.net_session.me == "blue" else "blue"] = self.ctx.warm_bot()
        return bots

    def test_pids(self):
        if self.ctx.net_session.net:
            return [p["id"] for p in self.ctx.session.snap.get("players", []) if p.get("id")]
        return [p.id for p in getattr(self.ctx.session.match, "players", ())]

    def test_bot_pids(self):
        if self.ctx.net_session.net:
            return {pid for pid, seat in (self.ctx.net_session.net_seats or {}).items() if (seat or {}).get("who") == "bot"}
        if self.ctx.net_session.warmup:
            return {"red" if self.ctx.net_session.me == "blue" else "blue"}
        return set(self.local_bots())

    def test_targets(self, args):
        """(цели, остаток слов) — цели ищутся только в начале команды."""
        return testcmd.parse_targets(args, self.test_pids(), self.test_bot_pids(), self.ctx.net_session.me or "blue")

    def test_target_label(self, targets):
        return ", ".join(targets) if targets else "—"

    def can_chat(self):
        """Писать может игрок сетевой партии (не зритель) — в бою, при выборе героя, после;
        в разминке и тестовом режиме — для себя (тестовые команды)."""
        if self.ctx.screen_stack.name != "play":
            return False
        if self.ctx.net_session.warmup or self.local_test():
            return True
        return bool(self.ctx.net_session.net) and not self.ctx.watching()

    def local_test(self):
        """Тестовый режим за одним компьютером (бот за красного)."""
        return bool(self.ctx.test_bot()) and not self.ctx.net_session.net and not self.ctx.net_session.warmup

    def shown(self):
        return bool(self.ctx.net_session.net) or self.ctx.net_session.warmup or self.local_test()

    def can_console(self):
        """Консоль (~) — в любом игровом режиме, кроме просмотра и повтора, и на экранах меню (настройки /set
        нужны всегда), кроме тех, где ~ — это ввод (имя, путь, пароль, переназначение клавиш)."""
        if getattr(self.ctx.session, "replay", None):
            return False
        if self.ctx.screen_stack.name == "play":
            return not self.ctx.watching()
        if self.ctx.screen_stack.name == "settings":
            view = self.ctx.settings_view
            return view.rows[view.index] not in ("name", "replay_dir") if view.rows else True
        return self.ctx.screen_stack.name in CONSOLE_SCREENS

    def menu_key(self, sc):
        """Клавиша на экране вне партии: открыть консоль или ввод в открытую. True — съедена."""
        if self.typing and self.console:
            return self.key(sc)
        if sc == CONSOLE_KEY and self.can_console():
            return self.key(sc)
        return False

    def has_bots(self):
        """Есть ли в текущей партии бот (тогда доступны тестовые команды)."""
        if self.ctx.net_session.warmup:
            return bool(self.ctx.warm_bot())
        if self.local_test():
            return bool(self.ctx.test_bot())
        if self.ctx.net_session.net:
            return any((seat or {}).get("who") == "bot" for seat in (self.ctx.net_session.net_seats or {}).values())
        return bool(self.ctx.mates() or self.ctx.test_bot())

    def test_context(self):
        """Где выполнять тестовую команду: ("local", None, мой цвет) — свой матч, ("net", None, мой цвет) —
        сервер; None — не в партии."""
        if self.ctx.net_session.net and not self.ctx.watching() and self.ctx.net_session.me in ("blue", "red", "blue2", "red2"):
            return "net", None, self.ctx.net_session.me
        if self.ctx.screen_stack.name == "play" and not self.ctx.session.replay and not self.ctx.watching():
            return "local", None, self.ctx.net_session.me or "blue"
        return None

    def key(self, sc):
        """Клавиша, пока открыт чат или консоль. True — клавиша съедена.
        T — одна строка (Enter — выполнить и закрыть), ~ — консоль (Enter — выполнить, ввод остаётся)."""
        if not self.typing:
            console = sc == CONSOLE_KEY and self.can_console()
            chat = sc in self.key_code() and self.can_chat()
            if console or chat:
                self.typing, self.text, self.swallow = True, "", True
                self.console, self.console_scroll = console, 0
                self.history_i = len(self.history)
                self.ctx.held.clear()
                return True
            return False
        if sc in (pygame.KSCAN_RETURN, pygame.KSCAN_KP_ENTER):
            text = self.text.strip()
            self.text, self.console_scroll = "", 0
            if not self.console:
                self.typing = False
            self.send(text)
        elif sc == pygame.KSCAN_ESCAPE or (sc == CONSOLE_KEY and self.console):
            self.typing, self.text, self.console = False, "", False
            self.swallow = sc == CONSOLE_KEY     # знак самой ~ придёт текстом — не печатаем
        elif sc == CONSOLE_KEY:                       # из строки T — в консоль, набранное остаётся
            self.console, self.swallow = True, True
        elif sc == pygame.KSCAN_BACKSPACE:
            self.text = self.text[:-1]
        elif sc == pygame.KSCAN_UP and self.console:
            hist = self.history
            if hist:
                self.history_i = max(0, self.history_i - 1)
                self.text = hist[self.history_i]
        elif sc == pygame.KSCAN_DOWN and self.console:
            hist = self.history
            if hist:
                self.history_i = min(len(hist), self.history_i + 1)
                self.text = hist[self.history_i] if self.history_i < len(hist) else ""
        elif sc == pygame.KSCAN_PAGEUP and self.console:
            self.console_scroll_by(5)
        elif sc == pygame.KSCAN_PAGEDOWN and self.console:
            self.console_scroll_by(-5)
        elif sc == pygame.KSCAN_HOME and self.console:
            self.console_scroll_by(len(self.lines))
        elif sc == pygame.KSCAN_END and self.console:
            self.console_scroll = 0
        self.ctx.held.clear()
        return True

    def console_scroll_by(self, n):
        """Пролистать историю консоли на n строк назад (n < 0 — вперёд); до первой строки, не дальше."""
        self.console_scroll = max(0, min(len(self.lines) - 1, self.console_scroll + n))

    def wheel(self, y):
        """Колесо мыши. True — съедено (консоль открыта): вверх — назад по истории."""
        if not (self.typing and self.console):
            return False
        self.console_scroll_by(WHEEL_LINES * y)
        return True

    def send(self, text):
        """Строка из поля ввода: /команда — выполнить у себя, иначе — сообщение в чат."""
        if text.startswith("/"):
            log.info("команда: %s", text)
            self.lines.append(("cmd", "", text, time.monotonic()))     # что ввели — в историю
            hist = self.history
            if not hist or hist[-1] != text:
                self.history = (hist + [text])[-50:]
            self.history_i = len(self.history)
            self.command(text[1:])
        elif text and self.ctx.net_session.net and not self.ctx.net_session.warmup:
            self.ctx.net_session.net.send({"type": "chat", "text": text[:CHAT_MAX]})
        elif text:                                # разминка, тестовый режим: только себе
            pid = self.ctx.net_session.me or "blue"
            self.received({"from": pid, "name": self.ctx.player_label(pid), "text": text})

    def typed(self, text):
        """Набранные буквы — в сообщение (первая после T или ~ — сама эта клавиша, пропускаем)."""
        if self.swallow:
            self.swallow = False
            text = text[1:]
        if not self.typing:
            return
        chars = "".join(ch for ch in text if ch.isprintable())
        self.text = (self.text + chars)[:CHAT_MAX]

    def command(self, line):
        """/команда в чате: выполняется у себя; ответ — серой строкой в чате."""
        words = line.split()
        word, args = (words[0].lower() if words else ""), [w.lower() for w in words[1:]]
        cmd = next((c for c, names in COMMANDS.items() if word in names), None)
        if cmd == "net":
            self.show_netstats = not self.show_netstats
            self.system(tr("cmd.net_on" if self.show_netstats else "cmd.net_off"))
        elif cmd == "pause":
            self.ctx.pause_key_p()
        elif cmd == "disconnect":
            self.system(tr("cmd.disconnect"))
            if self.ctx.net_session.net:
                self.ctx.net_session.net.close()                  # как пропала сеть: дальше — переподключение
        elif cmd == "help":
            self.system(tr("cmd.help" if self.ctx.net_session.net else "cmd.help_local"))
            if self.test_context() and (self.test_mode_on() or self.has_bots()):
                self.system(tr("cmd.help_test"))
                self.system(tr("cmd.target_help"))
            elif self.ctx.screen_stack.name == "play":
                self.system(tr("cmd.test_off"))          # тестовые команды — с галкой в паузе
        elif cmd == "give":
            self.test_give(args)
        elif cmd == "items":
            line = ""
            for kind in sorted(ITEMS):            # коды — по нескольку в строку
                if len(line) + len(kind) > 90:
                    self.system(line.rstrip(", "))
                    line = ""
                line += kind + ", "
            self.system(line.rstrip(", "))
        elif cmd == "test":
            self.test_mode_cmd(args)
        elif cmd == "bot":
            self.test_bot_cmd(args)
        elif cmd == "ammo":
            self.test_ammo(args)
        elif cmd == "hp":
            self.test_hp(args)
        elif cmd == "money":
            self.test_money(args)
        elif cmd == "set":
            self.console_set(words[1:])
        elif cmd == "get":
            self.console_get(words[1:])
        elif cmd == "drops":
            on = True if args and args[0] in testcmd.ON_WORDS else False if args and args[0] in testcmd.OFF_WORDS else None
            if on is None:
                self.system(tr("cmd.drops_usage"))
            elif self.test_send({"do": "drops", "on": on}):
                self.system(tr("cmd.drops_on" if on else "cmd.drops_off"))
        else:
            self.system(tr("cmd.unknown", cmd="/" + word))

    def console_get(self, args):
        """/get [часть ключа]: настройки с текущими значениями (все или чьё имя содержит часть)."""
        part = args[0].lower() if args else ""
        keys_ = [k for k in sorted(cfg.DEFAULTS) if part in k]
        if not keys_:
            self.system(tr("cmd.set_unknown", name=part))
        for k in keys_:
            self.system(f"{k} = {cfg.show_value(self.ctx.app.settings.get(k, cfg.DEFAULTS[k]))}")

    def console_set(self, args):
        """/set ключ значение (или ключ=значение, ключ = значение) — выставить настройку и сохранить;
        /set или /set часть — как /get."""
        line = " ".join(args)
        if "=" in line:                               # /set show_cast_range = true, /set show_cast_range=true
            key, _, rest = line.partition("=")
            args = key.split()[:1] + rest.split() if key.strip() else args
        if len(args) < 2:
            self.console_get(args)
            if not args:
                self.system(tr("cmd.set_usage"))
            return
        key, text = args[0].lower(), " ".join(args[1:])
        try:
            value = cfg.parse_value(key, text)
        except (ValueError, TypeError):
            self.system(tr("cmd.set_unknown", name=key) if key not in cfg.DEFAULTS
                             else tr("cmd.set_bad", name=key, value=text,
                                     default=cfg.show_value(cfg.DEFAULTS[key])))
            return
        if key == "lang":
            if value not in tuple(LANGS):
                self.system(tr("cmd.set_bad", name=key, value=text, default=", ".join(tuple(LANGS))))
                return
            self.ctx.set_language(value)
        else:
            self.ctx.app.settings[key] = value
            cfg.save(self.ctx.app.settings)
        self.settings_applied(key)
        self.system(f"{key} = {cfg.show_value(self.ctx.app.settings[key])}")

    def settings_applied(self, key):
        """Настройка поменялась из консоли — то, что зависит от неё, применить сразу."""
        if key in ("music_volume", "sfx_volume"):
            self.ctx.app.audio.set_volumes(self.ctx.app.settings.get("music_volume", 5), self.ctx.app.settings.get("sfx_volume", 5))
        elif key == "keys":
            self.ctx.apply_keys()

    def test_give(self, args):
        """/give [кому] <артефакт>: кому — side seat, all, bots, me или цвет."""
        targets, rest = self.test_targets(args)
        if len(rest) == len(args):                       # старый хвост: /give lasso bot
            if rest and rest[-1] in testcmd.FOE_WORDS:
                targets, rest = sorted(self.test_bot_pids()), rest[:-1]
            elif rest and rest[-1] in testcmd.ME_WORDS:
                targets, rest = [self.ctx.net_session.me or "blue"], rest[:-1]
        if not targets:
            self.system(tr("cmd.no_target"))
            return
        if not rest:
            self.system(tr("cmd.give_usage"))
            return
        kind = testcmd.find_item(" ".join(rest))
        if kind is None:
            self.system(tr("cmd.no_item", name=" ".join(rest)))
            return
        if self.test_send({"do": "give", "kind": kind, "targets": targets}):
            self.system(tr("cmd.gave_target", item=item_name(kind), targets=self.test_target_label(targets)))

    def test_ammo(self, args):
        """/ammo [кому] [N]: патроны цели (по умолчанию — себе)."""
        targets, rest = self.test_targets(args)
        if len(rest) == len(args):
            if rest and rest[-1] in testcmd.FOE_WORDS:
                targets, rest = sorted(self.test_bot_pids()), rest[:-1]
            elif rest and rest[-1] in testcmd.ME_WORDS:
                targets, rest = [self.ctx.net_session.me or "blue"], rest[:-1]
        if not targets:
            self.system(tr("cmd.no_target"))
            return
        n = rest[0] if rest else str(AMMO_PACK)
        if len(rest) > 1 or not n.isdigit() or not 1 <= int(n) <= testcmd.AMMO_MAX_GIVE:
            self.system(tr("cmd.ammo_usage"))
            return
        if self.test_send({"do": "ammo", "n": int(n), "targets": targets}):
            self.system(tr("cmd.ammo_target", n=n, targets=self.test_target_label(targets)))

    def test_hp(self, args):
        """/hp [кому] N: жизни цели — столько и есть, и максимум."""
        targets, rest = self.test_targets(args)
        if len(rest) == len(args):
            if rest and rest[-1] in testcmd.FOE_WORDS:
                targets, rest = sorted(self.test_bot_pids()), rest[:-1]
            elif rest and rest[-1] in testcmd.ME_WORDS:
                targets, rest = [self.ctx.net_session.me or "blue"], rest[:-1]
        if not targets:
            self.system(tr("cmd.no_target"))
            return
        if len(rest) != 1 or not rest[0].isdigit() or not 1 <= int(rest[0]) <= testcmd.HP_MAX_GIVE:
            self.system(tr("cmd.hp_usage", max=testcmd.HP_MAX_GIVE))
            return
        if self.test_send({"do": "hp", "n": int(rest[0]), "targets": targets}):
            self.system(tr("cmd.hp_target", n=rest[0], targets=self.test_target_label(targets)))

    def test_money(self, args):
        """/money [кому] N — деньги (1–99999), по умолчанию себе."""
        targets, rest = self.test_targets(args)
        if len(rest) == len(args):
            if rest and rest[-1] in testcmd.FOE_WORDS:
                targets, rest = sorted(self.test_bot_pids()), rest[:-1]
            elif rest and rest[-1] in testcmd.ME_WORDS:
                targets, rest = [self.ctx.net_session.me or "blue"], rest[:-1]
        if not targets:
            self.system(tr("cmd.no_target"))
            return
        if len(rest) != 1 or not rest[0].isdigit() or not 1 <= int(rest[0]) <= testcmd.MONEY_MAX_GIVE:
            self.system(tr("cmd.money_usage"))
            return
        if self.test_send({"do": "money", "n": int(rest[0]), "targets": targets}):
            self.system(tr("cmd.money_target", n=rest[0], targets=self.test_target_label(targets)))

    def test_bot_cmd(self, args):
        """/bot [кому] stop | fire | play | use N — только на ботов."""
        targets, rest = self.test_targets(args)
        if len(rest) == len(args):                       # без цели — все боты
            targets = sorted(self.test_bot_pids())
        bot_pids = self.test_bot_pids()
        if not targets:
            self.system(tr("cmd.bot_none"))
            return
        if not all(t in bot_pids for t in targets):
            self.system(tr("cmd.bot_only"))
            return
        word = rest[0] if rest else ""
        if word in testcmd.USE_WORDS:
            n = rest[1] if len(rest) > 1 else "1"
            if not n.isdigit() or not 1 <= int(n) <= 4:
                self.system(tr("cmd.bot_usage"))
                return
            if self.test_send({"do": "bot", "use": int(n) - 1, "targets": targets}):
                self.system(tr("cmd.bot_target", mode=f"use {n}", targets=self.test_target_label(targets)))
            return
        mode = next((m for m, names in testcmd.MODE_WORDS.items() if word in names), None)
        if mode is None:
            self.system(tr("cmd.bot_usage"))
            return
        if self.test_send({"do": "bot", "mode": mode, "targets": targets}):
            self.system(tr("cmd.bot_target", mode=mode, targets=self.test_target_label(targets)))

    def test_send(self, msg):
        """Тестовая команда: в своём матче — сразу, по сети — серверу."""
        if not (self.test_mode_on() or self.has_bots()):
            self.system(tr("cmd.test_off"))
            return False
        ctx = self.test_context()
        if ctx is None:
            self.system(tr("cmd.need_bot"))
            return False
        where, _, pid = ctx
        if where == "net":
            if not self.ctx.server_can("test"):           # старый сервер команду молча проигнорирует
                self.system(tr("cmd.server_old"))
                return False
            self.ctx.net_session.net.send({"type": "test", **msg})
        else:
            ok = testcmd.run(self.ctx.session.match, self.local_bots(), pid, msg)
            if not ok:
                self.system(tr("cmd.test_fail"))
                return False
            if msg.get("do") != "bot":
                self.ctx.rec().action(pid, msg)           # в повтор: команда игрока
        return True

    def system(self, text):
        self.lines.append(("sys", "", text, time.monotonic()))
        self.lines = self.lines[-KEEP_LINES:]

    def received(self, msg):
        pid = msg.get("from")
        text = str(msg.get("text") or "")[:CHAT_MAX]
        if pid in ("blue", "red", "blue2", "red2") and text:      # 2×2 — и напарники
            self.lines.append((pid, str(msg.get("name") or ""), text, time.monotonic()))
            self.lines = self.lines[-KEEP_LINES:]
            if pid != getattr(self.ctx.net_session, "me", None):
                self.ctx.away.chat_toast(str(msg.get("name") or self.ctx.player_label(pid)), text)

    # ------------------------------------------------------------------ рисование

    def draw(self):
        """Последние сообщения внизу слева (гаснут), пузыри над магами, поле ввода."""
        now = time.monotonic()
        if self.console and self.typing:
            if not self.ctx.net_session.net_waiting:
                self.draw_bubbles(now)
            self.draw_console(now)
            return
        if not self.shown():
            return
        self.draw_netstats()
        s = self.ctx.app.screen
        y = BOTTOM - 40 if self.typing else BOTTOM - 12
        for pid, name, text, at in reversed(self.lines[-5:]):
            age = now - at
            if age > CHAT_KEEP and not self.typing:
                continue
            alpha = 255 if self.typing else int(255 * min(1.0, (CHAT_KEEP - age) / 1.5))
            who, body = self.line_images(pid, name, text)
            box = pygame.Rect(8, y - who.get_height() - 4, who.get_width() + body.get_width() + 12,
                              who.get_height() + 4)
            back = pygame.Surface(box.size, pygame.SRCALPHA)
            back.fill((16, 12, 20, int(170 * alpha / 255)))
            s.blit(back, box)
            who.set_alpha(alpha)
            body.set_alpha(alpha)
            s.blit(who, (box.x + 6, box.y + 2))
            s.blit(body, (box.x + 6 + who.get_width(), box.y + 2))
            y = box.y - 2
        if not self.ctx.net_session.net_waiting:                  # пузыри — над магами на поле, не на выборе героя
            self.draw_bubbles(now)
        if self.typing:
            line = tr("chat.prompt") + ": " + self.text + ("▌" if int(now * 2) % 2 else " ")
            img = self.ctx.app.font.render(line, True, (255, 255, 255))
            box = pygame.Rect(8, BOTTOM - 36, max(420, img.get_width() + 20), 30)
            pygame.draw.rect(s, (16, 12, 20), box, border_radius=8)
            pygame.draw.rect(s, (110, 160, 255), box, 2, border_radius=8)
            s.blit(img, img.get_rect(midleft=(box.x + 10, box.centery)))
            hint = self.ctx.app.tiny_text.render(tr("chat.send_hint"), True, (190, 190, 200))
            s.blit(hint, (box.right + 10, box.centery - hint.get_height() // 2))

    def line_images(self, pid, name, text):
        """Строка истории: (кто, текст) картинками. sys — ответ команды, cmd — введённая команда."""
        if pid == "sys":                          # ответ команды — серым, без имени
            return self.ctx.app.small.render("• ", True, (170, 170, 180)), self.ctx.app.small.render(text, True, (190, 190, 200))
        if pid == "cmd":
            return self.ctx.app.small.render("> ", True, (120, 200, 140)), self.ctx.app.small.render(text, True, (150, 220, 160))
        who = self.ctx.app.small.render((name or self.ctx.player_label(pid)) + ": ", True, self.ctx.side_color(pid))
        return who, self.ctx.app.small.render(text, True, (240, 240, 240))

    def draw_console(self, now):
        """Консоль (~): внизу на CONSOLE_PART поля — история (чат, команды, ответы), под ней — ввод."""
        s = self.ctx.app.screen
        h = int((BOTTOM - TOP) * CONSOLE_PART)
        panel = pygame.Rect(0, BOTTOM - h, WIDTH, h)
        back = pygame.Surface(panel.size, pygame.SRCALPHA)
        back.fill((10, 8, 14, 225))
        s.blit(back, panel)
        pygame.draw.line(s, (110, 160, 255), panel.topleft, panel.topright, 2)
        line = "> " + self.text + ("▌" if int(now * 2) % 2 else " ")
        img = self.ctx.app.font.render(line, True, (255, 255, 255))
        s.blit(img, (12, panel.bottom - img.get_height() - 8))
        hint = self.ctx.app.tiny_text.render(tr("console.hint"), True, (150, 150, 165))
        s.blit(hint, hint.get_rect(bottomright=(WIDTH - 10, panel.bottom - 10)))
        y = panel.bottom - img.get_height() - 14
        end = len(self.lines) - self.console_scroll
        for pid, name, text, _ in reversed(self.lines[:max(0, end)]):
            who, _ = self.line_images(pid, name, "")
            rows = wrap_text(self.ctx.app.small, text, WIDTH - 24 - who.get_width())    # длинная строка — переносом
            _, body = self.line_images(pid, name, rows[0])
            imgs = [(who, body)] + [(None, self.line_images(pid, name, r)[1]) for r in rows[1:]]
            step = who.get_height() + 2
            if y - step * len(imgs) < panel.top + 4:
                break
            y -= step * len(imgs)
            for i, (w, b) in enumerate(imgs):
                if w is not None:
                    s.blit(w, (12, y + i * step))
                s.blit(b, (12 + who.get_width(), y + i * step))
        if self.console_scroll:
            more = self.ctx.app.tiny_text.render(tr("console.scrolled", n=self.console_scroll), True, CONSOLE_SCROLLED)
            s.blit(more, more.get_rect(topright=(WIDTH - 10, panel.top + 6)))

    def draw_netstats(self):
        """/net: панель статистики связи под верхней панелью — своя и соперника."""
        if not self.show_netstats or not self.ctx.net_session.net or self.ctx.net_session.warmup:
            return
        mine = self.ctx.my_net_stats()
        rows = []
        for pid in ("blue", "red"):
            st = mine if pid == self.ctx.net_session.me else (self.ctx.net_stats().get(pid) or {})
            name = self.ctx.player_label(pid)
            if not st:
                rows.append((pid, tr("stats.none", name=name)))
                continue
            ping = st.get("ping")
            rows.append((pid, tr("stats.line", name=name, ping="—" if ping is None else f"{ping:.0f}",
                                 rate=f"{st.get('rate', 0):.0f}", jitter=f"{st.get('jitter', 0):.0f}",
                                 buf=f"{st.get('buf', 0):.0f}", fps=f"{st.get('fps', 0):.0f}")))
        imgs = [(pid, self.ctx.app.tiny_text.render(text, True, self.ctx.side_color(pid))) for pid, text in rows]
        w = max(i.get_width() for _, i in imgs) + 16
        h = sum(i.get_height() + 2 for _, i in imgs) + 8
        back = pygame.Surface((w, h), pygame.SRCALPHA)
        back.fill((16, 12, 20, 200))
        self.ctx.app.screen.blit(back, (8, TOP + 6))
        y = TOP + 10
        for _, img in imgs:
            self.ctx.app.screen.blit(img, (16, y))
            y += img.get_height() + 2

    def draw_bubbles(self, now):
        """Пузырь над магом, который недавно написал (у невидимки — только себе)."""
        players = {p["id"]: p for p in self.ctx.session.snap.get("players", [])}
        last = {}
        for pid, _, text, at in self.lines:
            if now - at < CHAT_BUBBLE:
                last[pid] = text
        for pid, text in last.items():
            p = players.get(pid)
            if not p or ("invisible" in p.get("effects", {}) and pid != self.ctx.net_session.me):
                continue
            words, lines, cur = text.split(), [], ""
            for w in words:                       # перенос по ~22 знака, не больше двух строк
                if cur and len(cur) + 1 + len(w) > 22:
                    lines.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            lines.append(cur)
            if len(lines) > 2:
                lines = lines[:2]
                lines[1] = lines[1][:20] + "…"
            imgs = [self.ctx.app.tiny_text.render(line, True, (20, 16, 28)) for line in lines]
            w = max(i.get_width() for i in imgs) + 14
            h = sum(i.get_height() for i in imgs) + 8
            box = pygame.Rect(0, 0, w, h)
            box.midbottom = (int(p["x"]), int(p["y"] - p["r"] * 1.2 - 22))
            box.clamp_ip(pygame.Rect(0, TOP, WIDTH, BOTTOM - TOP))
            pygame.draw.rect(self.ctx.app.screen, (16, 12, 20), box.inflate(4, 4), border_radius=9)
            pygame.draw.rect(self.ctx.app.screen, (250, 250, 245), box, border_radius=8)
            tail = [(box.centerx - 5, box.bottom - 1), (box.centerx + 5, box.bottom - 1), (box.centerx, box.bottom + 6)]
            pygame.draw.polygon(self.ctx.app.screen, (250, 250, 245), tail)
            yy = box.y + 4
            for i in imgs:
                self.ctx.app.screen.blit(i, (box.x + 7, yy))
                yy += i.get_height()
