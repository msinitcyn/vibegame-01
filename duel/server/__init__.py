"""Сервер без окна: лобби с комнатами на одном порту.

    python -m duel.server                 # сервер с лобби; комнаты создают игроки
    python -m duel.server --name "Дом"    # имя в списке серверов (иначе — имя компьютера)
    python -m duel.server --bot           # в новых комнатах пустое место сразу занимает бот
    python -m duel.server --port 5555

Протокол 19 (подробно — duel/net.py): сервер шлёт hello; клиент в лобби просит список комнат
(rooms), создаёт комнату (create) или входит в неё (join — игроком или зрителем). В комнате —
партия (duel/server/room.py). Вышедший из комнаты (leave) возвращается в лобби на том же соединении.

Сервер шагает все комнаты 60 раз в секунду, раз в секунду шлёт список комнат тем, кто в лобби;
пустые комнаты убирает. Свой сервер внутри игры («Создать свой сервер») — тот же класс в потоке.
"""
import argparse
import base64
import gc
import gzip
import json
import os
import re
import select
import shutil
import socket
import sys
import threading
import types
import time
import traceback
from pathlib import Path

from .. import discovery
from ..accounts import ADMIN_NAME, AuthError, Accounts, default_path
from ..brain import LEVELS
from ..net import FEATURES, PORT, PROTO
from .room import Room, Seat, clean_name
from ..status import Health, serve as serve_status
from ..ws import WS_PORT
from ..config.net import CONTENT_PORT, SEAT_HOLD, SLOW_LAG
from ..match import STEP
from ..replay import load as replay_load, read_index as replay_index
from . import protocol
from . import lobby as _lobby_impl
from . import transport as _transport_impl
from .lobby import (CHALLENGE_TIME, FAIL_WINDOW, MAX_FAILS, MAX_REGS, MAX_ROOMS, REG_WINDOW,
                    LobbyMixin)
from .transport import MAX_CONNS, MAX_PENDING, TransportMixin, create_listeners, open_fd

RECENT_KEEP = 50                  # «Последние игры»: столько последних сетевых партий (повторы хранятся столько же)
RECENT_INDEX = "recent_index.json"   # оглавление «Повторов» рядом с ними: строки списка без чтения повторов
RECENT_BATCH_TIME = 0.25          # список «Повторов» читается дольше — клиенту уходит готовая часть
RECENT_CHUNK = 48 * 1024          # повтор — кусками не длиннее (сообщение — не длиннее MAX_LINE = 64 КБ)
REPLAY_ID_FROM = 10000            # номера комнат повтора (не пересекаются с обычными)
REPLAY_PARTS = 64                 # присланный повтор — не больше стольких кусков RECENT_CHUNK (~3 МБ)
RECENT_NAME = re.compile(r"^\d{8}-\d{6}-net(-bot)?-\d+(-\d+)?\.json\.gz$")   # только сетевые; путь не подсунуть
# Партии проверок обучения ИИ (свой сервер разработчика, --lab-replays ai_runs): «lab~прогон~проверка~файл» —
# ai_runs/<прогон>/eval/<проверка>/<файл>; части без «/» и «..» — из папки не выйти
LAB_NAME = re.compile(r"^lab~([A-Za-z0-9_][\w.-]*)~([A-Za-z0-9_][\w.-]*)~(\d{8}-\d{6}-lab-\d+\.json\.gz)$")

JOIN_WAIT = 5.0                   # новичок без запроса столько секунд — закрываем
LIST_EVERY = 30                   # список игроков и партий тем, кто в лобби, — два раза в секунду (тактов)
CRASH_REPORTS = 3                 # отчётов о падениях с одного соединения
CRASH_MAX = 20_000                # и длина каждого
CRASH_FILES_MAX = 500             # файлов отчётов в папке — больше не пишем (только строка в лог)
MAX_BOTS = 32                     # загруженных сетей на сервере
BOT_MAX = 64 * 1024 * 1024        # сама сеть — не больше, байт (оценщик 512×512 по ~2000 входам — десятки МБ)
BOT_CHUNK = 48 * 1024             # кусок base64 в сообщении (лимит строки — 64 КБ)
BOT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")
# для сервера в интернете (python -m duel.server): лимиты включены; у сервера в игре и в тестах — нет
MAX_PER_IP = 6                    # соединений с одного адреса (семья из одного дома — один адрес)
MSG_BURST, MSG_RATE = 240, 150    # сообщений от соединения: запас и в секунду (игра шлёт ~65/с)

__all__ = ["Server", "Room", "Seat", "clean_name", "open_fd", "start_in_thread", "users_command",
           "main", "protocol", "FEATURES", "PROTO", "PORT", "JOIN_WAIT", "LIST_EVERY",
           "RECENT_KEEP", "RECENT_CHUNK", "RECENT_NAME", "CHALLENGE_TIME", "MAX_FAILS",
           "FAIL_WINDOW", "MAX_ROOMS", "MAX_REGS", "REG_WINDOW", "MAX_PENDING", "MAX_CONNS",
           "CRASH_REPORTS", "CRASH_MAX", "CRASH_FILES_MAX", "MAX_BOTS", "BOT_MAX", "BOT_CHUNK",
           "BOT_NAME", "MAX_PER_IP", "MSG_BURST", "MSG_RATE", "ADMIN_NAME", "AuthError",
           "Accounts", "default_path"]


PRIVATE_FIRST_WAIT = 60.0                 # приватный сервер: ждать первого клиента, с
PRIVATE_GRACE = 3.0                       # и после ухода последнего (переподключение после короткого обрыва)
MAX_MATCHES = 8                           # партий разом на сервере (--max-matches); замер: ~1,3 мс такта на партию
LAN_IDLE_MIN = 30.0                       # сервер для сети: без клиентов столько минут — выйти (упавшая игра не держит)
# Роли сервера (--role) — наборы умолчаний ключей; явные ключи сильнее. own — свой сервер игры на компьютере
# (порты даёт игра), lan — «Создать игру для сети» (порты по умолчанию: занят — уже работает), public — в интернете.
ROLES = {
    "own": {"host": "127.0.0.1", "no_discovery": True, "private": True, "name": "Local", "max_matches": 0,
            "dev_tools": True},
    "lan": {"host": "0.0.0.0", "no_discovery": False, "private": False, "lan_idle": LAN_IDLE_MIN, "dev_tools": True},
    "public": {"no_discovery": True, "private": False},
}

def own_bots_dir():
    """Свой сервер игры берёт ИИ-ботов прямо из assets/ai/ — туда кладут сети обучение и сервис обучения:
    свежий бот сразу доступен для спарринга в «1 vs 1» (уровень бота «ai:…»)."""
    from ..ai_policy import AI_DIR
    return AI_DIR


class Server(LobbyMixin, TransportMixin):
    def __init__(self, port=PORT, bot=False, host="0.0.0.0", proto=PROTO, log=print,
                 discovery_port=discovery.DISCOVERY_PORT, clock=time.monotonic, name=None, db=":memory:",
                 dump_dir=None, records=None, ws_port=None, max_per_ip=None, msg_rate=None,
                 bots_dir=None, admin_password=None, content_dir=None, content_port=0, content_url=None, refresh_records=False,
                 lab_replays=None):
        from ..logs import version
        self.version = version()      # версия игры сервера — клиентам в hello и в ответ на поиск
        self.health = Health(self.version)    # для страницы состояния (--status-port, duel/status.py)
        self.log = self.health.watch(log)     # ошибки и итоги партий — ещё и в счётчики здоровья
        self.dump_dir = dump_dir      # куда писать файлы ошибок комнат (None — не писать)
        self.lab_replays = Path(lab_replays) if lab_replays else None   # ai_runs: партии проверок — в «Повторах»
        self.records = records        # matches.jsonl — итоги партий для баланса (None — не писать)
        self.max_per_ip = max_per_ip  # соединений с одного адреса (None — без лимита)
        self.msg_rate = msg_rate      # (запас, в секунду) сообщений от соединения (None — без лимита)
        self.regs = {}                # адрес -> [моменты регистраций]
        self.clock = clock            # часы (тесты подменяют, чтобы не ждать секунды)
        # TCP — для обычных игр, WebSocket — для браузера (wss через прокси): тот же протокол в кадрах
        self.listener, self.port, self.ws_listener, self.ws_port = create_listeners(host, port, ws_port)
        self.name = clean_name(name) or socket.gethostname()[:16]
        self.solo_rooms = {}        # комнаты повтора (протокол v2): номер -> ReplayRoom
        self._bg_done = []          # готовые ответы фоновых потоков: (соединение, [сообщения]) — шлёт основной цикл
        self._recent_lock = threading.Lock()   # список «Повторов» собирает один поток за раз (общий кеш)
        self.next_replay = REPLAY_ID_FROM
        self.content, self.content_port, self.content_url, self.content_httpd = None, None, content_url, None
        if content_dir is not None:           # пакет содержимого для клиентов v2: собрать и раздавать
            from ..content_pack import build
            self.content = build(content_dir)
            if content_url is None:
                from .content_http import serve
                self.content_httpd, self.content_port = serve(content_dir, host, content_port)
            if refresh_records:               # сценки «Обучения» — под нынешние правила; старт не ждёт
                threading.Thread(target=self.refresh_records, args=(Path(content_dir),), daemon=True).start()
        self.accounts = Accounts(db)  # аккаунты этого сервера (файл SQLite; тесты — в памяти)
        self.id = self.accounts.server_id
        self.bots_dir = Path(bots_dir) if bots_dir else (Path(dump_dir) / "bots" if dump_dir else None)
        if self.bots_dir is not None:
            self.bots_dir.mkdir(parents=True, exist_ok=True)
        try:
            created = self.accounts.ensure_admin(
                admin_password or os.environ.get("SPELLGUNNERS_ADMIN_PASSWORD"))
        except AuthError:
            self.log("пароль админа короче 4 символов — генерирую случайный")
            created = self.accounts.ensure_admin(None)
        if created:                   # пароль в журнал — только сгенерированный (заданный владелец и так знает)
            shown = "задан при запуске" if (admin_password or os.environ.get("SPELLGUNNERS_ADMIN_PASSWORD")) \
                and created == str(admin_password or os.environ.get("SPELLGUNNERS_ADMIN_PASSWORD")) else created
            self.log(f"админ «{ADMIN_NAME}» создан; пароль: {shown} (сменить — users reset {ADMIN_NAME})")
        elif not self.accounts.is_admin(ADMIN_NAME):
            self.log(f"аккаунт «{ADMIN_NAME}» есть, но не отмечен админом (заведён до админки?) — выдать права: "
                     f"python -m duel.server users admin {ADMIN_NAME}")
        self.fails = {}               # адрес -> [моменты неудачных входов]
        self.finder_sock = None       # отвечает на поиск игр в сети (None — поиск выключен)
        if discovery_port is not None:
            try:
                self.finder_sock = discovery.listen_socket(discovery_port)
            except OSError as e:
                log(f"поиск игр в сети не работает (порт {discovery_port}: {e}) — подключаться по адресу")
        self.newcomers = []           # [(Conn, когда подключился)] — ещё ничего не попросили
        self.lobby = []               # соединения в лобби: смотрят список комнат
        self.lobby_chat_log = []      # последние сообщения чата лобби (LOBBY_CHAT_KEEP)
        self.rooms = {}               # номер -> Room
        self.next_room = 1
        self.bot = bot                # новые комнаты — сразу с ботом
        self.proto = proto            # версия протокола в приветствии (тесты проверяют несовпадение)
        self.next_member = 1          # номера участников лобби
        self.challenges = {}          # номер вызвавшего -> {"to": номер вызванного, "until": момент}
        self.gone_seats = {}          # ключ места отошедшего -> (почему закрыли партию, до какого момента помнить)
        self.seeking = []             # соединения тех, кто ищет соперника (по порядку)
        self.tick_no = 0
        self.running = True

    # ------------------------------------------------------------------ комнаты

    def refresh_records(self, content_dir):
        """Фоном: сценки «Обучения» устарели (поменялись правила) — перезаписать и пересобрать пакет содержимого.
        Новый пакет собирается рядом и подменяет старый целиком; кто в лобби — получает новую версию сразу
        (повторный hello: клиент докачивает изменившееся), остальные — при следующем подключении."""
        from ..scene_records import fresh
        try:
            if not fresh(self.log):
                return
            from ..content_pack import build
            new, old = content_dir.with_name(content_dir.name + ".new"), content_dir.with_name(content_dir.name + ".old")
            version = build(new)
            shutil.rmtree(old, ignore_errors=True)
            content_dir.rename(old)
            new.rename(content_dir)
            shutil.rmtree(old, ignore_errors=True)
            self.content = version
            self.log("пакет содержимого пересобран со свежими сценками")
            hello = protocol.hello2(self.name, self.version, self.features(), self.content,
                                    self.content_url, self.content_port)
            for conn in list(self.lobby):     # кто в лобби — сразу докачает новый пакет (клиент: повторный hello)
                if getattr(conn, "proto2", False):
                    self._bg_done.append((conn, [hello]))
        except Exception:
            self.log("сценки не перезаписались:\n" + traceback.format_exc())

    @property
    def room(self):
        """Первая комната (удобно, когда она одна — в тестах и простой игре вдвоём)."""
        return next(iter(self.rooms.values()), None)

    def players(self):
        return sum(len(r.conns) for r in self.rooms.values())

    def all_conns(self):
        out = list(self.lobby) + [c for c, _ in self.newcomers]
        for r in list(self.rooms.values()) + list(self.solo_rooms.values()):
            out += r.all_conns()
        return list(dict.fromkeys(out))       # без повторов (новичок мог уже попасть в лобби)

    def rooms_info(self):
        return [r.info() for r in sorted(self.rooms.values(), key=lambda r: r.id) if r.listed()]

    # ------------------------------------------------------------------ боты сервера

    def is_admin_conn(self, conn):
        return bool(getattr(conn, "user", None)) and self.accounts.is_admin(conn.user)

    def bots_info(self):
        """Загруженные сети: [{name, size}]. Без папки (тесты, сервер в памяти) — пусто. Читает папку, только
        если она изменилась (лобби спрашивает список на каждое обновление каждого игрока)."""
        if self.bots_dir is None:
            return []
        try:
            stamp = self.bots_dir.stat().st_mtime_ns
        except OSError:
            stamp = None
        cached = getattr(self, "_bots_cache", None)
        if cached and cached[0] == stamp and stamp is not None:
            return cached[1]
        out = self._read_bots()
        self._bots_cache = (stamp, out)
        return out

    def _read_bots(self):
        from ..ai_policy import FORMAT, file_format
        out = []
        try:
            files = sorted(self.bots_dir.glob("*.json"), key=lambda p: -p.stat().st_mtime)    # свежие — первыми
        except OSError:
            return out
        for p in files:
            if len(out) >= MAX_BOTS:
                break
            if not BOT_NAME.fullmatch(p.stem) or p.stem in LEVELS or file_format(p) != FORMAT:
                continue                          # старый формат весов и не сеть бота (оценщик положения) — не бот
            try:
                out.append({"name": p.stem, "size": p.stat().st_size})
            except OSError:
                continue
        return out

    def bot_levels(self):
        return list(LEVELS) + [f"ai:{b['name']}" for b in self.bots_info()]

    def normalize_bot_level(self, level):
        if level in LEVELS:
            return level
        if isinstance(level, str) and level.startswith("ai:") \
                and level[3:] in {b["name"] for b in self.bots_info()}:
            return level
        return "normal"

    def send_bots(self, conn):
        conn.send(protocol.bots(self.bots_info(), self.bot_levels()))

    def broadcast_bots(self):
        msg = protocol.bots(self.bots_info(), self.bot_levels())
        for conn in self.lobby:
            if getattr(conn, "member", None) is not None and not conn.closed:
                conn.send(msg)

    def bot_error(self, conn, why, name=""):
        conn.bot_upload = None
        conn.send(protocol.bot_error(why, name))
        self.log(f"админ: загрузка бота не удалась ({why})")

    def validate_bot(self, raw):
        """Проверить JSON сети до записи: формат 3 (оценщик вариантов), имена входов и рабочие слои."""
        from ..ai_env import input_names
        from ..ai_policy import FORMAT, Policy
        if len(raw) > BOT_MAX:
            raise ValueError("size")
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ValueError("format")
        for key in ("inputs", "option_inputs"):
            if not isinstance(data.get(key), list) or not data[key] or not all(isinstance(n, str) for n in data[key]):
                raise ValueError("obs")
        policy = Policy(data)                         # слои сходятся (Policy.check_shapes), иначе ValueError
        names = input_names()
        policy.act([0.0] * len(names[0]), [[0.0] * len(names[1])], [True] + [False] * 4, names=names)
        return data

    def store_bot(self, conn, name, raw):
        if self.bots_dir is None:
            self.bot_error(conn, "storage", name)
            return
        try:
            self.validate_bot(raw)
        except (ValueError, KeyError, TypeError, IndexError, UnicodeDecodeError) as e:
            self.bot_error(conn, "format", name)
            self.log(f"админ: сеть «{name}» не принята — {e}")
            return
        path = self.bots_dir / f"{name}.json"
        if not path.exists() and len(self.bots_info()) >= MAX_BOTS:
            self.bot_error(conn, "limit", name)
            return
        tmp = path.with_suffix(".json.tmp")
        try:
            tmp.write_bytes(raw)
            tmp.replace(path)
        except OSError as e:
            self.bot_error(conn, "storage", name)
            self.log(f"админ: не записал сеть «{name}» — {e}")
            return
        self._bots_cache = None           # список сетей — заново
        conn.send(protocol.bot_uploaded(name))
        self.broadcast_bots()
        self.log(f"админ загрузил сеть «{name}» ({len(raw)} байт)")

    def bot_upload(self, conn, msg):
        """Куски base64 от админа; собираем на соединении и пишем только целиком."""
        if not self.is_admin_conn(conn):
            self.bot_error(conn, "admin", str(msg.get("name") or ""))
            return
        name = msg.get("name")
        if not isinstance(name, str) or not BOT_NAME.fullmatch(name) or name in LEVELS:
            self.bot_error(conn, "name", str(name or ""))
            return
        i, n, data = msg.get("i"), msg.get("n"), msg.get("data")
        if not isinstance(i, int) or isinstance(i, bool) or not isinstance(n, int) or isinstance(n, bool) \
                or not 1 <= n <= 128 or not 0 <= i < n:
            self.bot_error(conn, "data", name)
            return
        if not isinstance(data, str) or not data or len(data) > BOT_CHUNK:
            self.bot_error(conn, "data", name)
            return
        up = getattr(conn, "bot_upload", None)
        if not up or up["name"] != name or up["n"] != n:
            up = conn.bot_upload = {"name": name, "n": n, "parts": {}, "size": 0}
        if i in up["parts"]:
            self.bot_error(conn, "data", name)
            return
        up["parts"][i] = data
        up["size"] += len(data)
        if up["size"] > BOT_MAX * 4 // 3 + 4096:
            self.bot_error(conn, "size", name)
            return
        if len(up["parts"]) < n:
            return
        conn.bot_upload = None
        try:
            raw = base64.b64decode("".join(up["parts"][j] for j in range(n)), validate=True)
        except (ValueError, TypeError):
            self.bot_error(conn, "data", name)
            return
        self.store_bot(conn, name, raw)

    def bot_delete(self, conn, msg):
        if not self.is_admin_conn(conn):
            self.bot_error(conn, "admin", str(msg.get("name") or ""))
            return
        name = msg.get("name")
        if not isinstance(name, str) or not BOT_NAME.fullmatch(name) or self.bots_dir is None:
            self.bot_error(conn, "name", str(name or ""))
            return
        path = self.bots_dir / f"{name}.json"
        try:
            path.unlink()
        except FileNotFoundError:
            self.bot_error(conn, "missing", name)
            return
        except OSError as e:
            self.bot_error(conn, "storage", name)
            self.log(f"админ: не удалил сеть «{name}» — {e}")
            return
        conn.send(protocol.bot_deleted(name))
        self._bots_cache = None
        self.broadcast_bots()
        self.log(f"админ удалил сеть «{name}»")

    def recent_folder(self):
        return Path(self.dump_dir) / "replays" if self.dump_dir else None

    def replay_path(self, name):
        """Файл повтора по имени из списка «Повторов» (сетевой или партия проверки ИИ) или None — чужое имя."""
        if not isinstance(name, str):
            return None
        folder = self.recent_folder()
        if folder is not None and RECENT_NAME.match(name):
            return folder / name
        m = LAB_NAME.match(name)
        if m and self.lab_replays is not None:
            return self.lab_replays / m[1] / "eval" / m[2] / m[3]
        return None

    def _lab_files(self):
        """Партии проверок обучения: (имя для списка, путь, подпись «прогон u0054», строка оглавления или None).
        Строки — из оглавления папки (index.json, пишет обучение): повторы большие, читать их все — секунды,
        а сервер всё это время молчит (клиент без ответа 3 с считает связь оборванной)."""
        if self.lab_replays is None:
            return []
        out = []
        try:
            for d in self.lab_replays.glob("*/eval/*"):
                if not d.is_dir():
                    continue
                index = replay_index(d)
                for p in d.glob("*.json.gz"):
                    name = f"lab~{d.parent.parent.name}~{d.name}~{p.name}"
                    if LAB_NAME.match(name):
                        row = index.get(p.name)
                        out.append((name, p, d.name, row if isinstance(row, dict) else None))
        except OSError:
            return []
        return out

    def recent_games(self):
        """Последние сетевые партии сервера (повторы в logs/replays, хранятся последние 50) — новые сверху.
        Оглавление кешируется по имени и времени файла (и в файле RECENT_INDEX рядом с повторами — между
        запусками сервера): список открывается без чтения всех повторов. Зовётся и из фонового потока."""
        return [row for part in self.recent_batches() for row in part]

    def recent_messages(self):
        """«Повторы» для клиента — частями, по мере чтения (in_background шлёт каждую сразу): recent с list —
        очередной кусок, more — будут ещё; первый кусок — reset (начать список заново)."""
        first = True
        for part in self.recent_batches():
            if part or first:
                yield protocol.recent(part, more=True, reset=first)
                first = False
        yield protocol.recent([], more=False, reset=False)

    def recent_batches(self):
        with self._recent_lock:
            yield from self._recent_batches()

    def _load_recent_index(self, folder):
        """Оглавление прошлых запусков: {имя: [mtime, строка]} из RECENT_INDEX (нет, битое — пусто)."""
        try:
            data = json.loads((folder / RECENT_INDEX).read_text("utf-8"))
            return {k: (v[0], v[1]) for k, v in data.items() if isinstance(v, list) and len(v) == 2}
        except (OSError, ValueError, TypeError, AttributeError, IndexError):
            return {}

    def _save_recent_index(self, folder, cache):
        try:
            tmp = folder / (RECENT_INDEX + ".tmp")
            tmp.write_text(json.dumps({k: [v[0], v[1]] for k, v in cache.items()}), "utf-8")
            tmp.replace(folder / RECENT_INDEX)
        except OSError:
            pass

    def _recent_batches(self):
        folder = self.recent_folder()
        cache = self.__dict__.get("recent_cache")
        if cache is None:
            cache = self.recent_cache = self._load_recent_index(folder) if folder is not None else {}
        out = []
        read = 0                              # сколько повторов прочитано с диска заново
        last = time.monotonic()
        files = []                            # (имя, путь, подпись)
        if folder is not None:
            try:
                files = [(p.name, p, None, None) for p in folder.glob("*.json.gz") if RECENT_NAME.match(p.name)]
            except OSError:
                files = []
        files += self._lab_files()
        files.sort(key=lambda f: f[1].name[:15], reverse=True)    # по времени партии (начало имени файла)
        for name, p, label, row in files[:RECENT_KEEP]:
            try:
                mtime = p.stat().st_mtime
                hit = cache.get(name)
                if hit is None and row is not None:         # партия проверки: строка из оглавления, файл не читаем
                    hit = cache[name] = (mtime, {
                        "id": name, "when": p.name[:15], "mode": row.get("mode"),
                        "players": row.get("players") or {}, "heroes": row.get("heroes") or {},
                        "winner": row.get("winner"), "time": row.get("time", 0), "version": None, "lab": label})
                if hit is None or hit[0] != mtime:
                    read += 1
                    data = replay_load(p)
                    res = data.get("result") or {}
                    hit = cache[name] = (mtime, {
                        "id": name, "when": p.name[:15], "mode": data.get("mode"),
                        "players": data.get("players") or {}, "heroes": data.get("heroes") or {},
                        "winner": res.get("winner"), "time": res.get("time", data.get("length", 0) / 60),
                        "version": data.get("version"), "lab": label})
                out.append(hit[1])
            except (OSError, ValueError, EOFError):
                continue
            if out and time.monotonic() - last > RECENT_BATCH_TIME:   # долго читаем — отдать, что есть
                yield out
                out, last = [], time.monotonic()
        if read and folder is not None:
            self._save_recent_index(folder, {k: v for k, v in cache.items() if RECENT_NAME.match(k)})
        yield out


    def send_recent_game(self, conn, name):
        """Повтор партии — кусками (сообщение не длиннее MAX_LINE): recent_part i из n, байты — gzip в base64."""
        for m in self.recent_game_parts(name):
            conn.send(m)

    def recent_game_parts(self, name):
        path = self.replay_path(name)
        if path is None:
            return [protocol.recent_part(name, error="noreplay")]
        try:
            raw = path.read_bytes()
        except OSError:
            return [protocol.recent_part(name, error="noreplay")]
        b64 = base64.b64encode(raw).decode()
        parts = [b64[i:i + RECENT_CHUNK] for i in range(0, len(b64), RECENT_CHUNK)] or [""]
        return [protocol.recent_part(name, i=i, n=len(parts), data=part) for i, part in enumerate(parts)]

    def in_background(self, conn, make):
        """Ответ, которому нужен диск (список «Повторов», файл повтора): make() -> [сообщения] — в отдельном потоке.
        Сервер однопоточный: пока он читает файлы, он не отвечает никому (ни на пинг, ни ходы партий), а клиент
        без ответа 3 с считает связь оборванной. Отправляет готовое основной цикл (send_background)."""
        def run():                            # make() — список или генератор: каждое сообщение уходит, как готово
            try:
                for m in make():
                    if conn.closed:
                        return
                    self._bg_done.append((conn, [m]))      # list.append атомарен
            except Exception as e:            # noqa: BLE001 — сломанный файл не должен ронять сервер
                self.log(f"фоновый ответ: ошибка — {e!r}")
        threading.Thread(target=run, daemon=True).start()

    def send_background(self):
        while self._bg_done:
            conn, msgs = self._bg_done.pop(0)
            if not conn.closed:
                for m in msgs:
                    conn.send(m)

    def read_lobby(self):
        """Новички и соединения в лобби: rooms / create / join."""
        self.send_background()                # готовое фоновыми потоками (список «Повторов» и т. п.)
        now = self.clock()
        keep_new = []
        for conn, since in self.newcomers:
            if self.too_many_from(conn):
                continue
            try:
                where = self.handle(conn, now)
            except Exception as e:        # последний рубеж: виновато одно соединение — закрыть его
                self.log(f"{conn.addr[0]}: ошибка — {e!r}")
                conn.close()
                continue
            if where == "lobby" and not getattr(conn, "in_room", False) and conn not in self.lobby:
                self.lobby.append(conn)
            elif where is None and not conn.closed and now - since <= JOIN_WAIT:
                keep_new.append((conn, since))
            elif where is None:
                if conn.violation:
                    self.log(f"{conn.addr[0]}: нарушение протокола — {conn.violation}")
                conn.close()
        self.newcomers = keep_new
        keep = []
        for conn in list(self.lobby):        # копия: вызов может увести из лобби и другого
            try:
                where = self.handle(conn, now)
            except Exception as e:
                self.log(f"{conn.addr[0]}: ошибка — {e!r}")
                conn.close()
                continue
            if where in ("lobby", None) and not conn.closed:
                keep.append(conn)
        self.lobby = [c for c in keep if not getattr(c, "in_room", False)]

    def too_many_from(self, conn):
        """Лимит соединений с одного адреса. Адрес WebSocket известен после рукопожатия (за прокси — из
        X-Forwarded-For), поэтому проверяем новичка, как только адрес стал настоящим, один раз."""
        if not self.max_per_ip or getattr(conn, "ip_checked", False):
            return False
        if not getattr(conn, "handshaken", True):
            return False                      # WebSocket ещё здоровается — проверим позже
        conn.ip_checked = True
        ip = conn.addr[0]
        same = sum(1 for c in self.all_conns() if c is not conn and not c.closed and c.addr[0] == ip)
        if same >= self.max_per_ip:
            self.log(f"{ip}: слишком много соединений с адреса ({same + 1}) — закрываем")
            conn.close()
            return True
        return False

    def answer_finders(self):
        """Ответить всем, кто ищет серверы в сети: порт, имя, комнат и игроков."""
        while self.finder_sock:
            try:
                data, addr = self.finder_sock.recvfrom(discovery.MAX_PACKET + 1)
            except (BlockingIOError, InterruptedError):
                return
            except OSError:
                return
            msg = discovery.decode(data)
            if msg and msg["type"] == "who":
                try:
                    self.finder_sock.sendto(discovery.answer(self.port, self.name, len(self.rooms),
                                                             self.players(), self.version, self.ws_port), addr)
                except OSError:
                    pass

    # ------------------------------------------------------------------ такт

    def step(self):
        """Один такт сервера: подключения, лобби, все комнаты."""
        self.answer_finders()
        self.accept()
        self.read_lobby()
        self.tick()

    def tick(self):
        self.tick_no += 1
        now = self.clock()
        for frm, ch in list(self.challenges.items()):   # вызов без ответа — снять
            if now > ch["until"]:
                del self.challenges[frm]
                a, b = self.find_member(frm), self.find_member(ch["to"])
                if b:
                    b.send(protocol.challenge_over(frm))
                if a:
                    a.send(protocol.declined(self.member_name(b), "timeout"))
        self.seeking = [c for c in self.seeking if not c.closed and c in self.lobby]
        self.gone_seats = {t: v for t, v in self.gone_seats.items() if now < v[1]}
        for room in list(self.rooms.values()):
            try:
                for conn in room.read(now):          # вышли из комнаты — снова в лобби
                    self.back_to_lobby(conn)
                if room.closing:                     # партия двоих: один ушёл — все в лобби
                    for conn in room.all_conns():
                        conn.send(protocol.room_closed(room.closing))
                        self.back_to_lobby(conn)
                    for s in room.seats.values():    # отошедшие узнают, когда вернутся (seat_check)
                        if s.token and s.conn is None and s.away_until is not None:
                            self.gone_seats[s.token] = (room.closing, now + SEAT_HOLD)
                    room.seats = room.fresh_seats()
                    room.spectators = []
                if not room.empty:
                    room.tick()
            except Exception:             # ошибка одной комнаты не роняет остальные
                text = traceback.format_exc()
                where = self.dump_room(room, text)
                self.log(f"ошибка в комнате {room.id}" + (f" (состояние — {where})" if where else "") + ":\n" + text)
                for conn in room.all_conns():
                    conn.close()
                room.seats = room.fresh_seats()
                room.spectators = []
            if room.empty:
                del self.rooms[room.id]
                self.log(f"комната {room.id} пуста — убрана")
        self.tick_solo(now)
        for mid in [frm for frm, ch in self.challenges.items()
                    if not self.find_member(frm) or not self.find_member(ch["to"])]:
            self.drop_challenges(mid)                # вызвавший или вызванный пропал
        if self.tick_no % LIST_EVERY == 0 and self.lobby:
            self.send_rooms([c for c in self.lobby if getattr(c, "member", None) is None])
            self.push_lobby()

    # Партий разом не больше max_matches (0 — без предела): иначе такт сервера не успевает и лагает у всех.
    # Комнаты, где все готовы, а места нет, — в очереди по порядку прихода.
    max_matches = 0
    _match_queue = None                   # id комнаты -> [с какого такта ждёт, последний такт, когда спрашивала]

    def match_slot(self, room):
        """Можно ли комнате начинать партию: (да/нет, место в очереди с 1, предел)."""
        if not self.max_matches:
            return True, 0, 0
        if self._match_queue is None:
            self._match_queue = {}
        running = sum(1 for r in self.rooms.values() if r.phase in ("countdown", "play"))
        q = self._match_queue
        for rid in [rid for rid, (_, last) in q.items() if rid not in self.rooms or self.tick_no - last > 2]:
            del q[rid]                    # ушла из очереди (передумали, закрылась)
        first, _ = q.get(room.id, (self.tick_no, 0))
        q[room.id] = (first, self.tick_no)
        order = sorted(q, key=lambda rid: (q[rid][0], rid))
        pos = order.index(room.id) + 1
        if pos <= self.max_matches - running:
            del q[room.id]
            return True, 0, self.max_matches
        return False, pos, self.max_matches

    def tick_solo(self, now):
        for room in list(self.solo_rooms.values()):
            try:
                for conn in room.read(now):
                    conn.stream2 = None
                    self.back_to_lobby(conn)
                if not room.empty:
                    room.tick()
            except Exception:
                self.log(f"ошибка в комнате повтора {room.id}:\n{traceback.format_exc()}")
                for conn in room.all_conns():
                    conn.close()
                room.viewers = []
            if room.empty:
                room.close()
                del self.solo_rooms[room.id]

    def open_replay(self, conn, msg):
        """replay_open: повтор из «Последних игр» (name) или присланный кусками (i, n, data).
        True — соединение ушло в комнату повтора."""
        from .replay_room import ReplayError, ReplayRoom
        from .solo import MAX_SOLO_ROOMS
        if isinstance(msg.get("n"), int):
            raw = self.collect_upload(conn, msg)
            if raw is None:
                return False                  # ждём остальные куски (или ошибка уже отправлена)
            try:
                data = json.loads(gzip.decompress(raw))
            except (OSError, ValueError, EOFError):
                conn.send(protocol.replay_error("bad"))
                return False
        else:
            path = self.replay_path(msg.get("name"))
            if path is None:
                conn.send(protocol.replay_error("noreplay"))
                return False
            try:
                data = replay_load(path)
            except (OSError, ValueError, EOFError):
                conn.send(protocol.replay_error("noreplay"))
                return False
        if len(self.solo_rooms) >= MAX_SOLO_ROOMS:
            conn.send(protocol.replay_error("full"))
            return False
        try:
            room = ReplayRoom(self.next_replay, data, conn, self.log)
        except ReplayError as e:
            conn.send(protocol.replay_error(str(e)))
            return False
        self.enter_solo(conn, room)
        self.log(f"{conn.addr[0]}: смотрит повтор (комната {room.id})")
        return True

    def open_scenario(self, conn, msg):
        """scenario_open: комната-сценарий (обучение). True — соединение ушло в неё."""
        from .scenario_room import ScenarioError, ScenarioRoom
        from .solo import MAX_SOLO_ROOMS
        if len(self.solo_rooms) >= MAX_SOLO_ROOMS:
            conn.send(protocol.scenario_error("full"))
            return False
        try:
            room = ScenarioRoom(self.next_replay, msg.get("name"), conn, self.log)
        except ScenarioError as e:
            conn.send(protocol.scenario_error(str(e)))
            return False
        self.enter_solo(conn, room)
        self.log(f"{conn.addr[0]}: сценарий {room.name} (комната {room.id})")
        return True

    def open_adventure(self, conn, msg):
        """adventure_open: уровень приключения одному игроку. True — соединение ушло в него."""
        from .adventure_room import AdventureRoom
        from .solo import MAX_SOLO_ROOMS
        if len(self.solo_rooms) >= MAX_SOLO_ROOMS:
            conn.send(protocol.scenario_error("full"))
            return False
        room = AdventureRoom(self.next_replay, conn, msg.get("hero"), msg.get("seed"), self.log)
        self.enter_solo(conn, room)
        self.log(f"{conn.addr[0]}: приключение, {room.hero or 'герой по умолчанию'}, зерно {room.seed} (комната {room.id})")
        return True

    def enter_solo(self, conn, room):
        self.solo_rooms[room.id] = room
        self.next_replay += 1
        conn.stream2 = None
        self.leave_lobby(conn)

    def collect_upload(self, conn, msg):
        """Куски присланного повтора; все пришли — байты файла, иначе None."""
        i, n, part = msg.get("i"), msg.get("n"), msg.get("data")
        if not (isinstance(i, int) and isinstance(n, int) and isinstance(part, str)) or not 0 <= i < n <= REPLAY_PARTS:
            conn.send(protocol.replay_error("bad"))
            conn.replay_parts = None
            return None
        parts = getattr(conn, "replay_parts", None)
        if i == 0 or parts is None:
            parts = conn.replay_parts = {}
        parts[i] = part
        if len(parts) < n:
            return None
        conn.replay_parts = None
        try:
            return base64.b64decode("".join(parts[k] for k in range(n)), validate=True)
        except (KeyError, ValueError):
            conn.send(protocol.replay_error("bad"))
            return None

    def back_to_lobby(self, conn):
        """Соединение снова в лобби сервера (ушло из комнаты или комнату закрыли)."""
        conn.in_room = False
        if conn not in self.lobby:
            self.lobby.append(conn)
        if getattr(conn, "member", None) is not None:
            self.push_lobby([conn])
        else:
            self.send_rooms([conn])

    def stop(self):
        """Остановить сервер (можно из другого потока): цикл run() завершится, порт освободится."""
        self.running = False

    def close(self):
        """Закрыть всё; подключённым — «bye»: сервер закрывается, переподключаться некуда."""
        if self.content_httpd is not None:
            self.content_httpd.shutdown()
            self.content_httpd.server_close()
            self.content_httpd = None
        conns = self.all_conns()
        for conn in conns:
            conn.send(protocol.bye())
            conn.flush()
            try:
                conn.sock.shutdown(socket.SHUT_WR)   # «bye» и конец передачи — до закрытия
            except OSError:
                pass
        # дочитать входящее: закрыть сокет с непрочитанными данными — это сброс (RST),
        # и клиент потерял бы уже пришедшее «bye»
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline and any(not c.closed for c in conns):
            for conn in conns:
                if not conn.closed:
                    conn.flush()
                    conn.recv()
            time.sleep(0.005)
        for conn in conns:
            conn.close()
        self.newcomers, self.lobby, self.rooms = [], [], {}
        self.accounts.close()
        for s in (self.listener, self.ws_listener, self.finder_sock):
            try:
                if s:
                    s.close()
            except OSError:
                pass

    def record_match(self, summary, mode):
        from ..logs import record_match
        record_match(summary, mode, path=Path(self.records), server=self.name)

    def save_crash_report(self, conn, msg):
        """Отчёт о падении от игры: не больше CRASH_REPORTS с соединения, текст до CRASH_MAX знаков —
        в logs/client-crashes/ (без папки логов — только строка в лог)."""
        text, ver = msg.get("text"), msg.get("version")
        n = getattr(conn, "crash_reports", 0)
        if not isinstance(text, str) or not text.strip() or n >= CRASH_REPORTS:
            return
        conn.crash_reports = n + 1
        ver = ver[:20] if isinstance(ver, str) else "?"
        ip = conn.addr[0]
        first = text.strip().splitlines()[-1][:200]
        where = ""
        if self.dump_dir:
            try:
                folder = Path(self.dump_dir) / "client-crashes"
                folder.mkdir(parents=True, exist_ok=True)
                if sum(1 for _ in folder.glob("*.txt")) >= CRASH_FILES_MAX:
                    raise OSError("папка отчётов полна")      # не даём забить диск
                path = folder / time.strftime(f"%Y%m%d-%H%M%S-{ip.replace(':', '_')}-{n + 1}.txt")
                path.write_text(f"от {ip}, игра v{ver}, сервер v{self.version}\n\n{text[:CRASH_MAX]}",
                                encoding="utf-8")
                where = f" → {path.name}"
            except OSError:
                pass
        self.log(f"{ip}: отчёт о падении игры v{ver}: {first}{where}")

    def dump_room(self, room, text):
        """Файл ошибки комнаты: зерно, герои, такт, команды последних секунд и текст ошибки."""
        if not self.dump_dir:
            return None
        if room.recorder:                 # и повтор партии до ошибки — посмотреть, что было
            room.recorder.save(self.dump_dir, None)
        try:
            path = Path(self.dump_dir) / time.strftime(f"room-error-%Y%m%d-%H%M%S-{room.id}.json")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({**room.dump(), "error": text}, ensure_ascii=False), encoding="utf-8")
            return path
        except Exception:                 # файл не записался — ошибка всё равно будет в логе
            return None

    def collect_health(self):
        """Раз в секунду: сводка для страницы состояния (из главного потока — комнаты не трогает чужой поток)."""
        playing = sum(1 for r in self.rooms.values() if r.phase in ("countdown", "play"))
        self.health.collect(name=self.name, rooms=len(self.rooms), playing_rooms=playing,
                            players=self.players(), lobby=len(self.lobby),
                            spectators=sum(len(r.spectators) for r in self.rooms.values()))

    def _lagged(self, late):
        self.health.lagged(late)
        playing = sum(1 for r in self.rooms.values() if r.phase in ("countdown", "play"))
        self.log(f"подвисание: такт опоздал на {late * 1000:.0f} мс (самый долгий такт за минуту "
                 f"{self.health.summary.get('tick_ms_max_last_min', 0)} мс; игроков {self.players()}, "
                 f"партий {playing})")

    def run(self):
        self.log(f"сервер «{self.name}» ждёт игроков на порту {self.port}"
                 + (f", WebSocket — {self.ws_port}" if self.ws_port else "")
                 + (" (в новых комнатах — бот)" if self.bot else ""))
        try:
            self.loop(time.monotonic())
        finally:
            self.close()

    # Приватный сервер одной партии (игра на компьютере запускает его на «1×1», «2×2»): ушёл последний клиент —
    # сервер завершается; если никто так и не подключился за PRIVATE_FIRST_WAIT — тоже. Упала игра — сервер не висит.
    private_idle = None                   # с какого момента нет ни одного клиента (None — сервер не приватный)
    private_seen = False                  # кто-то уже подключался
    idle_limit = None                     # сервер для сети (--lan-idle): столько секунд без клиентов — выйти

    def check_private(self):
        now = time.monotonic()
        if any(not c.closed for c in self.all_conns()):
            self.private_seen = True
            self.private_idle = now
            return
        if self.idle_limit is not None:
            limit = self.idle_limit
        else:
            limit = PRIVATE_GRACE if self.private_seen else PRIVATE_FIRST_WAIT
        if now - self.private_idle > limit:
            self.log("приватный сервер: клиентов нет — выхожу")
            self.running = False

    def loop(self, next_tick):
        while self.running:
            # не дольше 0,1 с, чтобы stop() из другого потока срабатывал быстро
            wait = min(0.1, max(0.0, next_tick - time.monotonic()))
            # ждём только то, что читаем сразу: подключения, лобби, новичков. Сокеты комнат читаются в такте —
            # их непрочитанная команда будила бы select мгновенно, и цикл крутился бы вхолостую до такта
            socks = [self.listener] + ([self.ws_listener] if self.ws_listener else []) + list(self.lobby) \
                + [c for c, _ in self.newcomers]
            if self.finder_sock:
                socks.append(self.finder_sock)
            select.select([x for x in socks if open_fd(x)], [], [], wait)   # закрытый сокет — fileno -1: ValueError
            self.health.beat()
            try:
                self.answer_finders()
                self.accept()
                self.read_lobby()
                now = time.monotonic()
                if now - next_tick > SLOW_LAG:   # подвис (такт, отправка, вход, база — неважно где): в журнал
                    self._lagged(now - next_tick)
                while now >= next_tick:
                    t0 = time.perf_counter()
                    self.tick()
                    self.health.tick_took(time.perf_counter() - t0)
                    if self.tick_no % 60 == 0:
                        self.collect_health()
                    next_tick += STEP
                    if now - next_tick > 0.25:  # после долгой паузы не догоняем
                        next_tick = now
            except Exception:             # последний рубеж: записать и работать дальше
                self.log("ошибка в такте сервера:\n" + traceback.format_exc())
                next_tick = time.monotonic() + STEP
            for conn in self.all_conns():
                conn.flush()
            if self.private_idle is not None:
                self.check_private()


def start_in_thread(port=PORT, bot=False, log=None, discovery_port=discovery.DISCOVERY_PORT, name=None,
                    db=":memory:"):
    """Сервер в фоновом потоке («Создать свой сервер»). Порт занят — OSError сразу.
    Остановить: server.stop(); server.thread.join()."""
    dump_dir = None
    if log is None:                   # свой сервер в игре — в game.log с пометкой, ошибки комнат — в logs/
        from ..logs import log as game_log, log_dir, to_logger
        log, dump_dir = to_logger(game_log, "[сервер] "), log_dir()
    records = dump_dir / "matches.jsonl" if dump_dir else None
    srv = Server(port, bot, log=log, discovery_port=discovery_port, name=name, db=db, dump_dir=dump_dir,
                 records=records)
    srv.thread = threading.Thread(target=srv.run, name="duel-server", daemon=True)
    srv.thread.start()
    return srv


def users_command(argv):
    """python -m duel.server users [--db ПУТЬ] list | reset ИМЯ | ban ИМЯ | unban ИМЯ | delete ИМЯ | admin papanja"""
    ap = argparse.ArgumentParser(prog="python -m duel.server users", description="Аккаунты сервера")
    ap.add_argument("--db", default=str(default_path()), help="файл базы сервера")
    ap.add_argument("action", choices=["list", "reset", "ban", "unban", "delete", "admin"])
    ap.add_argument("name", nargs="?")
    args = ap.parse_args(argv)
    acc = Accounts(args.db)
    try:
        if args.action == "list":
            rows = acc.users()
            for name, created, banned, sessions in rows:
                when = time.strftime("%Y-%m-%d", time.localtime(created))
                print(f"{name:16}  с {when}  входов: {sessions}" +
                      ("  ЗАБЛОКИРОВАН" if banned else "") + ("  АДМИН" if acc.is_admin(name) else ""))
            print(f"всего: {len(rows)}")
            return 0
        if not args.name:
            ap.error("нужно имя аккаунта")
        if args.action == "reset":
            print(f"новый пароль для «{args.name}»: {acc.reset_password(args.name)}")
        elif args.action == "admin":          # выдать права админа (ник — только papanja)
            if not args.name or args.name.lower() != ADMIN_NAME:
                raise SystemExit(f"админом может быть только «{ADMIN_NAME}»")
            acc.make_admin(args.name)
            print(f"«{args.name}» — админ")
        elif args.action in ("ban", "unban"):
            acc.set_banned(args.name, args.action == "ban")
            print(f"«{args.name}» {'заблокирован' if args.action == 'ban' else 'разблокирован'}")
        else:
            acc.delete(args.name)
            print(f"«{args.name}» удалён")
        return 0
    except AuthError:
        print(f"нет аккаунта «{args.name}»")
        return 1
    finally:
        acc.close()


def main(argv=None):
    import sys
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["users"]:
        raise SystemExit(users_command(argv[1:]))
    if argv[:1] == ["--selftest"]:
        from .selftest import run
        raise SystemExit(run())
    ap = argparse.ArgumentParser(prog="python -m duel.server", description="Сервер Spellgunners")
    ap.add_argument("--role", choices=sorted(ROLES), default=None,
                    help="роль: own — свой сервер игры (только этот компьютер, не виден в сети, выходит без клиентов); "
                         "lan — игра для сети (виден в сети, один на компьютер); public — сервер в интернете. "
                         "Явные ключи сильнее роли")
    ap.add_argument("--lan-idle", type=float, default=None,
                    help=f"сервер для сети: выйти, если клиентов нет столько минут (роль lan — {LAN_IDLE_MIN:g})")
    ap.add_argument("--max-matches", type=int, default=MAX_MATCHES,
                    help=f"партий разом (по умолчанию {MAX_MATCHES}; 0 — без предела): остальные ждут в очереди — "
                         f"лучше меньше партий без лагов, чем много с лагами")
    ap.add_argument("--dev-tools", action="store_true",
                    help="полная консоль (по умолчанию выкл.: в консоли — /help и /items); "
                         "свой сервер игры и игра для сети — вкл.")
    ap.add_argument("--lobby-chat", action="store_true",
                    help="включить чат лобби (по умолчанию выключен: модерировать некому)")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--name", default=None, help="имя сервера в списке (иначе — имя компьютера)")
    ap.add_argument("--bot", action="store_true", help="в новых комнатах пустое место занимает бот")
    ap.add_argument("--db", default=str(default_path()), help="файл базы аккаунтов")
    ap.add_argument("--no-discovery", action="store_true", help="не отвечать на поиск игр в локальной сети (UDP)")
    ap.add_argument("--host", default="0.0.0.0",
                    help="на каком адресе слушать (127.0.0.1 — только эта машина, наружу — через прокси с TLS)")
    ap.add_argument("--max-per-ip", type=int, default=MAX_PER_IP,
                    help=f"соединений с одного адреса (по умолчанию {MAX_PER_IP}; 0 — без лимита)")
    ap.add_argument("--msg-rate", type=int, default=MSG_RATE,
                    help=f"сообщений в секунду от соединения (по умолчанию {MSG_RATE}; 0 — без лимита)")
    ap.add_argument("--ws-port", type=int, default=WS_PORT,
                    help=f"порт WebSocket (браузер, wss через прокси); 0 — не слушать (по умолчанию {WS_PORT})")
    ap.add_argument("--content-port", type=int, default=CONTENT_PORT,
                    help=f"пакет содержимого для клиентов v2 по HTTP (по умолчанию {CONTENT_PORT}); 0 — не раздавать")
    ap.add_argument("--content-url", default=None,
                    help="адрес пакета снаружи, если его раздаёт прокси (Caddy) из <logs>/content")
    ap.add_argument("--logs", default=None, help="папка логов (по умолчанию — logs рядом с настройками)")
    ap.add_argument("--bots", default=None,
                    help="папка загруженных сетей ботов (по умолчанию — <logs>/bots)")
    ap.add_argument("--admin-password", default=None,
                    help=f"пароль админа «{ADMIN_NAME}» при первом запуске (иначе SPELLGUNNERS_ADMIN_PASSWORD "
                         f"или случайный)")
    ap.add_argument("--lab-replays", default=None,
                    help="папка прогонов обучения ИИ (ai_runs): партии их проверок — в «Повторах» (свой сервер)")
    ap.add_argument("--private", action="store_true",
                    help="сервер одной партии: выйти, когда ушёл последний клиент (или никто не пришёл за минуту)")
    ap.add_argument("--status-port", type=int, default=0,
                    help="страница состояния по HTTP на этом порту (/ — сводка JSON, /health — жив ли); 0 — нет")
    ap.add_argument("--status-host", default="127.0.0.1",
                    help="на каком адресе страница состояния (по умолчанию только этот компьютер)")
    role = ap.parse_known_args(argv)[0].role
    if role:
        ap.set_defaults(**ROLES[role])          # роль — набор умолчаний; явные ключи командной строки сильнее
    args = ap.parse_args(argv)
    from .. import logs
    folder = Path(args.logs) if args.logs else logs.log_dir()
    log = logs.setup_server(folder)
    try:
        srv = Server(args.port, args.bot, host=args.host, log=log,
                     discovery_port=None if args.no_discovery else discovery.DISCOVERY_PORT, name=args.name, db=args.db, dump_dir=folder,
                     records=folder / "matches.jsonl", ws_port=args.ws_port or None,
                     max_per_ip=args.max_per_ip or None,
                     msg_rate=(MSG_BURST, args.msg_rate) if args.msg_rate else None,
                     bots_dir=Path(args.bots) if args.bots else (own_bots_dir() if role == "own" else folder / "bots"),
                     admin_password=args.admin_password,
                     content_dir=folder / "content" if args.content_port or args.content_url else None,
                     content_port=args.content_port, content_url=args.content_url,
                     lab_replays=args.lab_replays, refresh_records=True)
    except OSError as e:
        if role == "lan":                         # один сервер для сети на компьютер: порт занят — он уже работает
            raise SystemExit(f"сервер для сети уже работает на этом компьютере (порт {args.port} занят) — "
                             f"второй не запускаю")
        raise SystemExit(f"не удалось запустить сервер на порту {args.port}: {e.strerror or e}.\n"
                         f"Порт занят — уже работает другой сервер или игра со своим сервером; "
                         f"остановите его или запустите на другом порту: --port {args.port + 10}")
    srv.max_matches = max(0, args.max_matches)
    srv.lobby_chat_on = args.lobby_chat
    srv.dev_tools = args.dev_tools
    if args.private:
        srv.private_idle = time.monotonic()
    elif args.lan_idle:
        srv.private_idle = time.monotonic()
        srv.idle_limit = args.lan_idle * 60
    if args.status_port:
        try:
            serve_status(srv.health, args.status_host, args.status_port)
            log(f"страница состояния: http://{args.status_host}:{args.status_port}/ (и /health)")
        except OSError as e:
            log(f"страница состояния не запустилась (порт {args.status_port}): ошибка {e}")
    # сборка мусора: то, что загружено при старте, — «заморожено» (полная сборка его не обходит), пороги выше:
    # полные сборки реже — без пауз в десятки миллисекунд посреди такта (такт общий для всех партий)
    gc.collect()
    gc.freeze()
    gc.set_threshold(20000, 20, 50)
    try:
        srv.run()
    except KeyboardInterrupt:
        log("сервер остановлен (Ctrl+C)")



class _CompatModule(types.ModuleType):
    """Подмена константы в старом `duel.server` действует и в новых модулях (тесты патчат JOIN_WAIT и др.)."""

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        for mod in (_lobby_impl, _transport_impl):
            if name in mod.__dict__:
                setattr(mod, name, value)


sys.modules[__name__].__class__ = _CompatModule


if __name__ == "__main__":
    main()

