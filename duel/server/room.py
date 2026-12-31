"""Комната сервера: одна партия — два места, матч, фазы, зрители, снимки.

Фазы: lobby (ждём, пока все места заняты и выбор героев (duel/pick, PickSession) завершён: «Забил» и «Готов»), play (матч идёт; пауза, пока
кто-то потерял связь), over (есть победитель; новая партия, когда все люди «готов»).
Потерявшему связь место держится HOLD секунд; «leave» освобождает сразу, и соединение
возвращается в лобби сервера. Снимки — раз в SEND_EVERY тактов (30 в секунду) со всеми
событиями с прошлого снимка.

Сервер (duel/server/__init__.py) отдаёт комнате соединения (seat), каждый такт вызывает read() и tick()
и забирает ушедших из комнаты (read() их возвращает).
"""
import random
from collections import deque
from pathlib import Path
import secrets
import threading

from .. import config, testcmd
from . import console
from ..brain import LEVELS
from ..commands import Command
from ..config import DEFAULT_HERO
from ..pick import ADVANCE, BACK, PREVIEW, make_session
from ..wire import NETWORK_FIELDS, decode_buy, decode_command
from . import protocol
from .runner import RECENT_TICKS, RunnerMixin
from .transport import broadcast


PIDS = ("blue", "red")
TEAM_PIDS = ("blue", "blue2", "red", "red2")      # 2×2: ведущий и напарник каждой команды
MODES = ("1v1", "2v2")


def team_of(pid):
    return "blue" if pid.startswith("blue") else "red"
SEND_EVERY = 2                    # снимок раз в 2 такта — 30 в секунду
NET_REPORTS_KEEP = 200            # отчётов о разрывах (logs/net-reports/) — последние столько
HOLD = 30.0                       # секунд держим место потерявшему связь
HOLD_ALONE = 600.0                # …если других людей в партии нет (игра с ботом): ждать некому, партия стоит
HOLD_PAUSED = 120.0               # …если партия на паузе (браузер в фоне не шлёт пингов — игрок отошёл)
SILENCE = 3.0                     # столько секунд без сообщений — связь потеряна
MAX_SPECTATORS = 8                # зрителей в комнате больше не пускаем
NAME_MAX = 16


# worst — худший кадр за секунду, code / render — наш код и отдача кадра видеокарте (мс), web — 1: браузер
STAT_KEYS = ("ping", "rate", "jitter", "buf", "fps", "worst", "code", "render", "web")


def clean_stats(stats):
    """Статистика связи от клиента: только известные поля-числа (чужое — не пересылаем)."""
    if not isinstance(stats, dict):
        return {}
    return {k: round(float(v), 1) for k, v in stats.items()
            if k in STAT_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e6}


def clean_name(text):
    return "".join(ch for ch in str(text or "") if ch.isprintable()).strip()[:NAME_MAX]


class Seat:
    """Место игрока: соединение, ключ для возврата, имя, готовность, удержание после обрыва."""

    def __init__(self):
        self.conn = None
        self.token = None
        self.name = ""
        self.ready = False
        self.away_until = None        # момент (monotonic), до которого место держится за отошедшим
        self.last_seen = 0.0
        self.hero = None              # герой игрока на этом месте (только вид)
        self.in_menu = False          # игрок открыл меню (игра у него идёт; сопернику видно «в меню»)
        self.last_chat = -1e9         # когда писал в чат (не чаще CHAT_GAP)
        self.stats = {}               # статистика связи, присланная игроком (пинг, снимков/с, …)
        self.bot = False              # на этом месте играет бот (поставили игроки комнаты; 1×1 — и сервер с --bot)

    @property
    def free(self):
        return self.conn is None and self.away_until is None


class Room(RunnerMixin):
    dev_tools = True                  # полная консоль (сервер ставит: LobbyMixin.dev_tools)

    def __init__(self, room_id, name="", bot=False, clock=None, log=print, record=None, replays=None, mode="1v1",
                 bot_level="normal", bot_levels=None, bots_dir=None):
        """mode="2v2" — четыре места (blue, blue2, red, red2); на свободное место игроки ставят бота;
        героя команды выбирает капитан — случайный из людей команды. bot_level — easy/normal/hard или
        ai:<имя> из папки bots_dir; bot_levels — список доступных уровней для проверки и показа."""
        self.id = room_id
        self.mode = mode if mode in MODES else "1v1"
        self.pids = TEAM_PIDS if self.mode == "2v2" else PIDS
        self.captain = {"blue": None, "red": None}
        self.pool = "main"            # пул героев комнаты: main (6) / all (24) — задаёт игрок сообщением draft/pool
        self.pick = make_session("net", self.pool, preview=dict(DEFAULT_HERO))
        self.name = clean_name(name)  # имя создателя комнаты
        self.clock = clock
        self.log = lambda text: log(f"[комната {room_id}] {text}")
        self.record = record          # record(итог партии) — в matches.jsonl сервера (None — не писать)
        self.replays = replays        # папка логов: повторы партий — в её replays/ (None — не писать)
        self.recorder = None          # запись идущей партии (duel/replay.py)
        self.seats = self.fresh_seats()
        self.spectators = []          # соединения зрителей: получают снимки, ничего не меняют
        self.open = False             # своя комната: свободные места открыты людям из лобби (видна в списке партий)
        self.bot_fill = bool(bot)     # сервер с --bot: в 1×1 свободное место сразу занимает бот (уступит человеку)
        if self.bot_fill and self.mode == "1v1":
            for x in self.seats.values():
                x.bot = True
        self.test_mode = False       # чекбокс «Тестовый режим»: команды консоли и против людей
        self.rng = random.Random()
        self.bot_level = bot_level if isinstance(bot_level, str) else "normal"
        if callable(bot_levels):
            self.bot_levels = bot_levels
        elif bot_levels:
            self.bot_levels = lambda: list(bot_levels)
        else:
            self.bot_levels = lambda: list(LEVELS)
        self.bots_dir = Path(bots_dir) if bots_dir else None
        self.bots = {pid: self.bot_for(pid) for pid in self.pids}   # бот на правилах или загруженная сеть
        self.tick_no = 0              # номер такта комнаты (для плавной анимации у клиентов)
        self.phase = "lobby"
        self.events = []              # события с прошлого снимка
        self.games = 0                # номер партии: клиент не сглаживает между партиями
        self.countdown = 0.0          # фаза countdown: секунд до начала партии
        self.hold = None              # кто поставил общую паузу (цвет) — партия стоит
        self.resume = 0.0             # паузу сняли: секунд отсчёта до продолжения
        self.pause_cool = 0.0         # после отсчёта: секунд, пока новую паузу ставить нельзя
        self.pauses = {pid: config.PAUSE_LIMIT for pid in self.pids}
        self.duel = False             # партия из лобби (вызов, подбор, бот): ушёл один — закрыть для всех
        self.closing = None           # причина закрыть партию: "left" / "lost" (сервер вернёт всех в лобби)
        self.recent = deque(maxlen=RECENT_TICKS)    # команды последних тактов — для файла ошибки комнаты
        self.new_match()

    # ------------------------------------------------------------------ места

    @property
    def conns(self):
        """Подключённые игроки: цвет -> соединение."""
        return {pid: s.conn for pid, s in self.seats.items() if s.conn}

    @property
    def names(self):
        return {pid: s.name for pid, s in self.seats.items() if s.name and not s.free}

    @property
    def started(self):
        return self.phase != "lobby"

    @property
    def empty(self):
        """В комнате никого: ни игроков, ни отошедших, ни зрителей — её можно убрать."""
        return not self.conns and not self.spectators and not any(s.away_until for s in self.seats.values())

    def fresh_seats(self):
        return {pid: Seat() for pid in self.pids}

    def open_seat(self):
        """Можно войти игроком: есть место без человека и без бота; в 1×1 бот уступает место человеку."""
        return any(s.free and (not s.bot or self.mode == "1v1") for s in self.seats.values())

    def bot_seats(self):
        """Места, где сейчас играет бот: свободные места с ботом (Seat.bot). Пока в комнате никого — ботов нет."""
        if not self.conns:
            return []
        return [pid for pid, s in self.seats.items() if s.free and s.bot]

    def full(self):
        """Все места заняты (людьми, отошедшими или ботами)."""
        return all(not s.free or s.bot for s in self.seats.values())

    def update_captains(self):
        """2×2: капитан команды — случайный из людей команды; ушёл — новый."""
        if self.mode != "2v2":
            return
        for team in ("blue", "red"):
            humans = [p for p, s in self.seats.items() if team_of(p) == team and not s.free]
            if self.captain.get(team) not in humans:
                self.captain[team] = self.rng.choice(humans) if humans else None

    def set_bot_level(self, level):
        """Сменить бота до начала партии; люди подтверждают готовность заново."""
        if self.phase != "lobby" or not isinstance(level, str) or level not in self.bot_levels() \
                or level == self.bot_level:
            return
        self.bot_level = level
        self.rebuild_bots()
        for side, x in self.pick.sides.items():    # другой бот выбирает заново; выбор людей остаётся
            if x.bot:
                self.pick.reset(side)
        self.log(f"бот: {level}")

    def set_seat_bot(self, pid, on):
        """Бот на свободное место (или убрать его) — до начала партии, в 1×1 и 2×2. Выбор героев остаётся:
        заново выбирает только сторона, у которой сменился игрок (sync_pick → pick.set_roles)."""
        s = self.seats.get(pid) if isinstance(pid, str) else None
        if self.phase != "lobby" or s is None or not s.free or s.bot == bool(on):
            return
        s.bot = bool(on)
        self.update_captains()
        self.sync_pick()
        self.log(f"{pid}: {'бот' if on else 'место открыто'}")

    # ------------------------------------------------------------------ своя комната: режим и места

    def seats_of(self, conn):
        """Места соединения (за одним компьютером их может быть несколько)."""
        return [pid for pid, s in self.seats.items() if s.conn is conn]

    def send_seats(self, conn):
        """Соединению — все его места (сообщение seats); первое — ещё и старым «seat» (клиенты до seats)."""
        mine = self.seats_of(conn)
        if mine:
            conn.send(protocol.seat(self.id, mine[0], self.seats[mine[0]].token))
            conn.send(protocol.seats(self.id, mine, {p: self.seats[p].token for p in mine}))

    def set_mode(self, mode):
        """Сменить режим комнаты (1×1 ↔ 2×2) до отсчёта. Места blue/red остаются с людьми, ботами и ключами;
        места напарников добавляются свободными или убираются (с ботами). Человек с места напарника садится на
        главное место своей команды, если там нет человека, иначе — зритель (или просто теряет лишнее место,
        если у его соединения есть другое). Выбор героев сторон не трогаем — стороны те же."""
        if self.phase != "lobby" or mode not in MODES or mode == self.mode:
            return
        pids = TEAM_PIDS if mode == "2v2" else PIDS
        seats = {pid: self.seats.get(pid) or Seat() for pid in pids}
        touched = set()
        for pid, s in self.seats.items():
            if pid in seats or s.free:
                continue
            main = team_of(pid)
            conn = s.conn
            if seats[main].free:
                seats[main] = s                       # тот же ключ: переподключение найдёт новое место
            elif conn is not None and not any(x.conn is conn for x in seats.values()):
                self.spectators.append(conn)
                conn.send(protocol.watch(self.id))
            if conn is not None:
                touched.add(conn)
        self.mode, self.pids, self.seats = mode, pids, seats
        self.captain = {"blue": None, "red": None}
        self.rebuild_bots()
        self.new_match()                              # поле и игроки другого режима; static уйдёт заново
        self.update_captains()
        self.sync_pick()
        for conn in touched | set(self.conns.values()):
            self.send_seats(conn)
        self.log(f"режим: {mode}")

    def add_local_seat(self, conn, pid):
        """Место pid — тому же соединению (второй игрок за этим компьютером); бот с места уходит."""
        s = self.seats.get(pid) if isinstance(pid, str) else None
        if self.phase != "lobby" or s is None or not s.free:
            return
        mine = self.seats_of(conn)
        if not mine:
            return
        s.conn, s.away_until, s.last_seen = conn, None, self.clock() if self.clock else 0.0
        s.token = secrets.token_hex(8)
        s.ready = False
        s.bot = False
        s.name = self.seats[mine[0]].name
        self.pending[pid] = Command()
        self.update_captains()
        self.sync_pick()
        self.send_seats(conn)
        self.log(f"{pid}: второй игрок за компьютером {mine[0]}")

    def drop_local_seat(self, conn, pid):
        """Освободить лишнее место соединения (у него остаётся хотя бы одно)."""
        if self.phase != "lobby" or pid not in self.seats or self.seats[pid].conn is not conn \
                or len(self.seats_of(conn)) < 2:
            return
        self.seats[pid] = Seat()
        self.pending[pid] = Command()
        self.update_captains()
        self.sync_pick()
        self.send_seats(conn)
        self.log(f"{pid}: место освобождено")

    def room_setup(self, conn, msg):
        """Настройка своей комнаты до отсчёта (любой человек комнаты): mode; seat + who (bot / local / free);
        open. Неверное — молча мимо."""
        if self.phase != "lobby" or not isinstance(msg, dict):
            return
        if msg.get("mode") in MODES:
            self.set_mode(msg["mode"])
        pid, who = msg.get("seat"), msg.get("who")
        if isinstance(pid, str) and pid in self.seats:
            s = self.seats[pid]
            if who == "bot":
                if s.conn is conn:
                    self.drop_local_seat(conn, pid)
                self.set_seat_bot(pid, True)
            elif who == "local":
                if s.bot:
                    self.set_seat_bot(pid, False)
                self.add_local_seat(conn, pid)
            elif who == "free":
                if s.conn is conn:
                    self.drop_local_seat(conn, pid)
                elif s.bot:
                    self.set_seat_bot(pid, False)
        if isinstance(msg.get("open"), bool):
            self.open = msg["open"]

    def switch_seat(self, pid, to):
        """2×2: пересесть на место без человека (свободное или с ботом — бот садится на прежнее место) до начала
        партии. Новое место — сразу клиенту."""
        if self.mode != "2v2" or self.phase != "lobby" or not isinstance(to, str) or to not in self.seats \
                or to == pid or not self.seats[to].free:
            return pid
        mine, other = self.seats[pid], self.seats[to]
        self.seats[pid], self.seats[to] = other, mine       # бот (если был) — на прежнее место
        mine.ready = False
        self.pending[to] = Command()
        self.update_captains()
        self.pick.reset(team_of(to))
        self.pick.reset(team_of(pid))
        mine.conn.send(protocol.seat(self.id, to, mine.token))
        self.log(f"{pid} пересел на {to}")
        return to

    def all_ready(self):
        """Можно начинать: все места заняты и выбор героев завершён (лобби); после партии — все люди «готов»
        к реваншу."""
        if self.phase == "lobby":
            self.sync_pick()
            return self.full() and self.pick.done()
        humans = [s for s in self.seats.values() if not s.free]
        return self.full() and all(s.ready for s in humans)

    # ------------------------------------------------------------------ выбор героев (duel/pick)

    def sync_pick(self):
        """Кто действует за стороны выбора: человек — за свою (в 2×2 — капитан за команду); за бота — люди
        другой стороны (1×1) или капитан своей/чужой команды (2×2). Стороны без людей и без бота — ничьи."""
        bots = set(self.bot_seats())
        humans = {pid for pid, s in self.seats.items() if not s.free}
        owners, bot_sides = {}, []
        for side in ("blue", "red"):
            pids = [p for p in self.pids if team_of(p) == side]
            people = [p for p in pids if p in humans]
            if self.mode == "2v2":
                cap = self.captain.get(side)
                if cap:
                    owners[side] = {cap}
                elif pids and all(p in bots for p in pids):
                    bot_sides.append(side)
            elif people:
                owners[side] = set(people)
            elif pids and all(p in bots for p in pids):
                bot_sides.append(side)
        for side in bot_sides:                # за бота выбирает тот, кто ведёт другую сторону
            other = "red" if side == "blue" else "blue"
            owners[side] = set(owners.get(other, ()))
        self.pick.set_roles(owners, bot_sides)

    def new_pick(self):
        """Новый выбор (новая партия, реванш, смена пула): просмотр — с прошлых героев."""
        old = {side: self.pick.current(side) for side in self.pick.sides}
        self.pick = make_session("net", self.pool, preview=old)
        self.sync_pick()

    def pick_action(self, pid, msg):
        """draft: {side, action: preview/advance/back/pool, hero, pool} — действие выбора (правила — в модели)."""
        if self.phase != "lobby":
            return
        self.sync_pick()
        action = msg.get("action")
        if action == "pool":
            if msg.get("pool") in ("main", "all") and msg.get("pool") != self.pool:
                self.pool = msg["pool"]
                self.new_pick()
                self.log(f"{pid}: пул героев {self.pool}")
            return
        side = msg.get("side")
        hero = msg.get("hero")
        if side in self.pick.sides and action in (PREVIEW, ADVANCE, BACK) and (hero is None or isinstance(hero, str)):
            if action == ADVANCE and hero:    # просмотр и «забил» одним сообщением
                self.pick.act(pid, side, PREVIEW, hero)
            self.pick.act(pid, side, action, hero)

    def pick_ready(self, pid, ready):
        """Старое «готов»: пройти все этапы своей стороны (False — снять их)."""
        self.sync_pick()
        side = team_of(pid)
        if side not in self.pick.sides:
            return
        for _ in range(len(self.pick.stages) + 1):
            acts = [a for a, _ in self.pick.actions(pid, side)]
            want = ADVANCE if ready else BACK
            if want not in acts:
                break
            self.pick.act(pid, side, want)

    def seat_ready(self, pid, s):
        """«Готов» места для показа: в лобби — сторона прошла все этапы выбора, после партии — реванш."""
        if self.phase == "lobby":
            side = self.pick.sides.get(team_of(pid))
            return bool(side and side.stage == len(self.pick.stages))
        return s.ready

    def seat_heroes(self):
        """Герой каждого места для показа: забитый (или выбранный за бота), иначе — на кого смотрит сторона."""
        return {pid: self.pick.current(team_of(pid)) for pid in self.pids}

    def to_lobby(self, why):
        self.log(why + " — снова лобби")
        self.phase = "lobby"
        self.new_match()
        self.new_pick()

    def free_seat(self, pid, why, close=True):
        """Место освободилось окончательно (ушёл сам или не вернулся). Возвращает соединение,
        если его не закрыли (ушёл сам — вернётся в лобби сервера)."""
        s = self.seats[pid]
        conn = s.conn
        if conn and close:
            conn.close()
        if self.phase in ("play", "countdown") and self.replays and self.recorder and not self.match.winner:
            self.save_replay(self.recorder, self.match, "повтор оборванной партии")   # тоже повтор (разбирать)
            self.recorder = None
        self.seats[pid] = Seat()
        self.seats[pid].bot = self.bot_fill and self.mode == "1v1"     # сервер с --bot: место снова у бота
        self.update_captains()
        self.log(f"{pid} {why}")
        if self.duel and (self.conns or self.spectators or any(x.away_until for x in self.seats.values())):
            self.closing = "left" if not close or why == "вышел" else "lost"
        if self.phase != "lobby":
            self.to_lobby("соперник вышел")
        return None if close else conn

    def drop(self, pid, why=""):
        """Связь с игроком потеряна: в партии место держится HOLD секунд (партия стоит), в лобби — свободно.
        В лог — причина и последняя связь игрока (что он сам мерил): по ним и по его отчёту (net_report) —
        разбирать разрывы."""
        s = self.seats[pid]
        st = s.stats or {}
        self.log(f"{pid} ({s.name or 'гость'}): обрыв — {why or 'причина неизвестна'}; фаза {self.phase}, "
                 f"последняя связь: пинг {st.get('ping', '—')} мс, снимков {st.get('rate', '—')}/с, "
                 f"джиттер {st.get('jitter', '—')}, fps {st.get('fps', '—')}, "
                             f"худший кадр {st.get('worst', '—')} мс, код {st.get('code', '—')}, "
                             f"отрисовка {st.get('render', '—')}" + (", браузер" if st.get("web") else ""))
        if s.conn:
            s.conn.close()
            s.conn = None
        if self.phase == "lobby":
            self.free_seat(pid, "отключился")
        else:
            hold = self.hold_time(pid)
            s.away_until = self.clock() + hold
            self.log(f"{pid} потерял связь — держим место {hold:.0f} с")

    def hold_time(self, pid):
        """Сколько держать место потерявшему связь: с ботами — долго (ждать некому), на паузе — дольше обычного."""
        bots = self.bot_seats()
        if not any(q != pid and q not in bots and not self.seats[q].free for q in self.seats):
            return HOLD_ALONE
        return HOLD_PAUSED if self.hold is not None else HOLD

    # ------------------------------------------------------------------ вход

    def seat(self, conn, join, now):
        """Посадить соединение по просьбе join (игрок или зритель). Отвечает клиенту сам.
        True — соединение теперь в комнате; False — отказ («мест нет»)."""
        if join.get("role") == "spectator":
            self.spectators = [c for c in self.spectators if not c.closed]
            if len(self.spectators) >= MAX_SPECTATORS:
                conn.send(protocol.full())
                return False
            self.spectators.append(conn)
            conn.send(protocol.watch(self.id))
            self.log(f"{conn.addr[0]}:{conn.addr[1]} смотрит (зрителей: {len(self.spectators)})")
            return True
        wanted = join.get("seats")
        if isinstance(wanted, list) and wanted:   # несколько мест одному соединению (хотсит, протокол v2)
            ok = False
            for w in wanted[:len(self.seats)]:
                if isinstance(w, str) and w in self.seats and self.seats[w].free \
                        and (not self.seats[w].bot or self.mode == "1v1"):
                    ok = self.seat(conn, dict(join, seats=None, seat=w), now) or ok
            if not ok:
                conn.send(protocol.full())
            return ok
        token = join.get("token")
        pid = next((p for p, s in self.seats.items() if token and s.token == token), None)
        back = pid is not None
        if back and self.seats[pid].conn:     # сервер ещё не заметил обрыв — ключ важнее старого соединения
            old = self.seats[pid]
            self.log(f"{pid} ({old.name or 'гость'}): обрыв — вернулся раньше, чем сервер заметил "
                     f"(тишина {now - old.last_seen:.1f} с)")
            old.conn.close()
        want = join.get("seat")
        if pid is None and isinstance(want, str) and want in self.seats and self.seats[want].free:
            pid = want                        # 2×2: место выбрали в лобби
        if pid is None:
            pid = next((p for p, s in self.seats.items() if s.free and not s.bot), None)
        if pid is None and self.mode == "1v1":    # 1×1: бот уступает место человеку
            pid = next((p for p, s in self.seats.items() if s.free), None)
        if pid is None:
            conn.send(protocol.full())
            return False
        s = self.seats[pid]
        s.conn, s.away_until, s.last_seen = conn, None, now
        if not back:
            s.token = secrets.token_hex(8)
            s.ready = False
            s.bot = False
            self.pending[pid] = Command()
        s.name = clean_name(join.get("name")) or s.name
        if not self.name and pid == "blue":
            self.name = s.name
        self.update_captains()
        self.sync_pick()
        conn.send(protocol.seat(self.id, pid, s.token))
        self.log(f"{conn.addr[0]}:{conn.addr[1]} {'вернулся' if back else 'вошёл'} — {pid}")
        return True

    # ------------------------------------------------------------------ чтение

    def read(self, now):
        """Сообщения игроков и зрителей. Возвращает соединения, ушедшие из комнаты сами (leave) —
        сервер вернёт их в лобби."""
        left = self.read_spectators()
        inbox = self.read_shared(now)
        for pid, s in self.seats.items():
            if s.conn is None:
                if s.away_until is not None and now > s.away_until:
                    self.free_seat(pid, "не вернулся")
                continue
            try:
                gone = self.read_player(pid, s, now, inbox.get(pid))
            except Exception as e:        # последний рубеж: ошибка одного соединения — как обрыв связи
                self.log(f"{pid}: ошибка в сообщении — {e!r}")
                gone = None
                if s.conn:
                    s.conn.close()
            if gone is not None:
                left.append(gone)
            if self.seats.get(pid) is not s or s.conn is None:
                continue              # место освободили выше
            if s.conn.violation:
                self.log(f"{pid}: нарушение протокола — {s.conn.violation}")
                s.conn.violation = None
            if s.conn.closed or now - s.last_seen > SILENCE:
                why = "соединение закрыто" if s.conn.closed else f"тишина {now - s.last_seen:.1f} с"
                self.drop(pid, why)
        return list(dict.fromkeys(left))      # соединение с несколькими местами — один раз

    def read_shared(self, now):
        """Соединения с несколькими местами (хотсит): прочитать один раз и раздать сообщения местам —
        по полю seat (только своё место соединения), без него — первому месту; leave — всем."""
        owners = {}
        for pid, s in self.seats.items():
            if s.conn:
                owners.setdefault(id(s.conn), []).append(pid)
        inbox = {}
        for pids in owners.values():
            if len(pids) < 2:
                continue
            msgs = self.seats[pids[0]].conn.recv()
            for p in pids:
                inbox[p] = []
                if msgs:
                    self.seats[p].last_seen = now
            for i, m in enumerate(msgs):
                if protocol.kind(m) == "leave":    # ушли все места соединения; следом — уже для лобби
                    for p in pids:
                        inbox[p].append(m)
                    self.seats[pids[0]].conn.unread(msgs[i + 1:])
                    break
                target = m.get("seat") if isinstance(m, dict) else None
                inbox[target if target in pids else pids[0]].append(m)
        return inbox

    def read_spectators(self):
        """Зрители ничего не шлют, кроме «ушёл»; закрытые соединения убираем."""
        keep, left = [], []
        for conn in self.spectators:
            if any(protocol.kind(m) == "leave" for m in conn.recv()) and not conn.closed:
                left.append(conn)
                self.log("зритель вышел")
            elif conn.closed:
                self.log("зритель ушёл")
            else:
                keep.append(conn)
        self.spectators = keep
        return left

    def read_player(self, pid, s, now, msgs=None):
        """Сообщения игрока за такт: команды, имя, готовность, герой, бот, выход (msgs — уже прочитанные
        для места соединения с несколькими местами). Возвращает соединение, если игрок вышел (leave)."""
        batch = s.conn.recv() if msgs is None else msgs
        for i, msg in enumerate(batch):
            s.last_seen = now
            kind = protocol.kind(msg)
            if kind == "cmd":
                # одно место разбора: строгие проверки полей живут в duel/wire.py; несколько
                # сообщений за такт складываются в прежнюю команду (движение, нажатия, прицел).
                self.pending[pid] = decode_command(msg, self.pending[pid], only=NETWORK_FIELDS)
            elif kind == "buy":              # покупка в магазине: проверяет Match.buy (ассортимент, цена, место)
                kind_item = decode_buy(msg.get("kind"))
                if self.phase == "play" and not self.match.winner and kind_item is not None:
                    self.pending[pid].buy = kind_item     # в ближайшем такте — и в повтор партии
            elif kind == "name":
                if not getattr(s.conn, "user", None):     # у вошедшего — всегда имя аккаунта
                    s.name = clean_name(msg.get("name"))
            elif kind == "ready":
                s.ready = bool(msg.get("ready", True))
                if self.phase == "lobby":     # старое «готов» — все этапы своей стороны
                    self.pick_ready(pid, s.ready)
            elif kind == "draft":             # выбор героев: действие за сторону (duel/pick)
                self.pick_action(pid, msg)
            elif kind == "play":              # «Играть», а соединение уже в своей комнате: напомнить места
                self.send_seats(s.conn)
            elif kind == "room_setup":        # своя комната: режим, кто на месте, открыта ли лобби
                conn = s.conn
                self.room_setup(conn, msg)
                if self.seats.get(pid) is not s:
                    return None               # места поменялись — остальное — в следующем такте
            elif kind == "seat_bot":          # бот на свободное место (или убрать) — 1×1 и 2×2
                self.set_seat_bot(msg.get("seat"), msg.get("on", True))
            elif kind == "switch":            # 2×2: пересесть на свободное место
                if self.switch_seat(pid, msg.get("seat")) != pid:
                    return None               # места поменялись — остальное — в следующем такте
            elif kind == "hero":              # старое «герой»: снять выбор своей стороны и смотреть этого
                if self.phase == "lobby" and isinstance(msg.get("hero"), str):
                    self.pick_ready(pid, False)
                    self.pick.act(pid, team_of(pid), PREVIEW, msg["hero"])
            elif kind == "pick":
                if self.phase == "play" and isinstance(msg.get("hero"), str):
                    self.pending[pid].pick = msg.get("hero")[:32]
            elif kind == "bot":               # бот на свободное место — сразу и «готов» за себя
                if self.phase == "lobby" and self.mode == "1v1" and not self.bot_seats():
                    for x in self.seats.values():
                        if x.free:
                            x.bot = True
                    s.ready = True
                    self.pick_ready(pid, True)
                    self.log(f"{pid} позвал бота")
            elif kind == "bot_level":         # сложность/сеть бота — до готовности
                self.set_bot_level(msg.get("level"))
            elif kind == "net_report":        # клиент вернулся после разрыва — его журнал связи
                self.save_net_report(pid, s, msg)
            elif kind == "ping":              # пинг: сразу ответ; статистика связи игрока — в снимки обоим
                if isinstance(msg.get("t"), (int, float)):
                    s.conn.send(protocol.pong(msg["t"]))
                s.stats = clean_stats(msg.get("stats"))
            elif kind == "chat":              # чат: пересылаем обоим игрокам и зрителям
                self.chat(pid, s, msg.get("text"), now)
            elif kind == "test_mode":         # чекбокс «Тестовый режим» — на всю комнату
                self.test_mode = bool(msg.get("on"))
                self.log(f"{pid}: тестовый режим {'вкл' if self.test_mode else 'выкл'}")
            elif kind == "test":              # тестовые команды — с чекбоксом или если в партии есть бот
                bots = {p: self.bots[p] for p in self.bot_seats()}
                if self.phase == "play" and not self.match.winner \
                        and (self.test_mode or bots) and testcmd.run(self.match, bots, pid, msg):
                    self.rec().action(pid, {k: v for k, v in msg.items() if k != "type"})
                    self.log(f"{pid} тест: {msg.get('do')} {msg.get('kind') or msg.get('mode') or msg.get('use') or msg.get('on')}")
            elif kind == "console":           # консоль Godot-клиента (~): разбор и ответ — duel/server/console.py
                s.conn.send(protocol.console(console.run(self, pid, msg.get("text"))))
            elif kind == "menu":              # открыл/закрыл меню — игра у него идёт
                s.in_menu = bool(msg.get("open"))
            elif kind == "pause":             # "pause": false — то же, что resume
                if msg.get("pause", True) is False:
                    self.release_hold(pid)
                else:
                    self.set_hold(pid)
            elif kind == "resume":
                self.release_hold(pid)
            elif kind == "leave":
                if msgs is None:          # пришедшее следом — уже не комнате: лобби прочитает его само
                    s.conn.unread(batch[i + 1:])
                return self.free_seat(pid, "вышел", close=False)
        return None

    # ------------------------------------------------------------------ чат

    def chat(self, pid, s, text, now):
        """Сообщение игрока: только печатные знаки, не длиннее CHAT_MAX, не чаще CHAT_GAP — всем в комнате."""
        if not isinstance(text, str) or now - s.last_chat < config.CHAT_GAP:
            return
        text = "".join(ch for ch in text if ch.isprintable()).strip()[:config.CHAT_MAX]
        if not text:
            return
        s.last_chat = now
        broadcast(self.all_conns(), protocol.chat(pid, s.name, text))
        self.log(f"чат {pid}: {text}")

    # ------------------------------------------------------------------ общая пауза

    def alone(self):
        """Люди в комнате — одно соединение (с ботом или вдвоём за одним компьютером), зрителей нет: пауза своя —
        без лимита, без запрета сразу после и без отсчёта при снятии."""
        return len({id(c) for c in self.conns.values()}) <= 1 and not self.spectators

    def can_hold(self, pid):
        """Можно ли игроку pid поставить общую паузу: идёт бой или отсчёт перед ним, паузы нет, остались паузы,
        не сразу после."""
        if not (self.phase in ("play", "countdown") and not self.match.winner and self.hold is None):
            return False
        return self.alone() or (self.resume <= 0 and self.pause_cool <= 0 and self.pauses.get(pid, 0) > 0)

    def set_hold(self, pid):
        if self.can_hold(pid):
            self.hold = pid
            self.resume = 0.0
            if not self.alone():
                self.pauses[pid] -= 1
            self.events.append(["hold", pid])
            self.log(f"{pid} поставил паузу (осталось {self.pauses.get(pid)})")

    def release_hold(self, pid):
        """Снять паузу может любой игрок; по сети игра продолжится после отсчёта, в своей партии — сразу."""
        if self.hold is not None:
            self.hold = None
            self.resume = 0.0 if self.alone() else config.PAUSE_RESUME
            self.events.append(["unhold", pid])
            self.log(f"{pid} снял паузу")

    # ------------------------------------------------------------------ такт

    def seats_info(self):
        now = self.clock()
        out = {}
        bots = self.bot_seats()
        heroes = self.seat_heroes()
        for pid, s in self.seats.items():
            if s.conn:
                who = "human"
            elif s.away_until is not None:
                who = "away"
            elif pid in bots:
                who = "bot"
            else:
                who = None
            out[pid] = {"who": who, "name": s.name if who in ("human", "away") else "",
                        "ready": self.seat_ready(pid, s) or who == "bot", "hero": heroes.get(pid),
                        "away_left": max(0, round(s.away_until - now)) if who == "away" else 0,
                        "level": self.bot_level if who == "bot" else None}
        return out

    def listed(self):
        """Видна ли комната в списке партий лобби: идёт партия, выбирают люди с разных компьютеров (смотреть) или
        открыта людям из лобби и есть место для человека (open_seat). Только хозяин, его боты и второй игрок за
        его компьютером на выборе героев — не видна."""
        if self.phase != "lobby" or len(set(map(id, self.conns.values()))) > 1:
            return True                       # партия или выбор людей с разных компьютеров — смотреть
        return self.open and self.open_seat()

    def game_info(self):
        """Строка списка партий в лобби: кто против кого, какими героями, сколько идёт, зрители."""
        seats, heroes = self.seats_info(), self.seat_heroes()
        side = {pid: {"name": (seats[pid]["name"] or ("bot" if seats[pid]["who"] == "bot" else "")),
                      "hero": heroes.get(pid), "who": seats[pid]["who"]} for pid in self.pids}
        return {"room": self.id, "phase": self.phase, "time": round(self.match.match_time),
                "spectators": len(self.spectators), "mode": self.mode,
                "open": sum(1 for s in self.seats.values() if s.free and not s.bot), **side}

    def info(self):
        """Строка списка комнат."""
        return {"id": self.id, "name": self.name, "phase": self.phase, "seats": self.seats_info(),
                "spectators": len(self.spectators)}

    def who(self, pid):
        """Кто на месте: «имя (герой)», бот — «бот (герой)»."""
        s = self.seats[pid]
        name = s.name or ("бот" if pid in self.bot_seats() else "гость")
        return f"{name} ({self.match.player(pid).hero})"

    def log_result(self):
        """Итог партии в лог: кто кого, кем, сколько шла, с какими жизнями."""
        m = self.match
        w = getattr(m.winner, "id", m.winner)
        hp = ", ".join(f"{pid} {m.player(pid).hp}" for pid in self.pids)
        res = f"победил {self.who(w)}" if w in self.pids else f"итог {w}"
        self.log(f"партия окончена: {res}; {self.who('blue')} против {self.who('red')}, "
                 f"{m.match_time:.0f} с, волна {m.mob_wave}, жизни: {hp}, зерно {m.seed}")
        if self.replays and self.recorder:
            self.save_replay(self.recorder, m, "повтор")
        if self.record:
            bots = self.bot_seats()
            self.record({**m.summary(), "room": self.id,
                         "players": {pid: "bot" if pid in bots else (self.seats[pid].name or "guest") for pid in self.pids}},
                        "net-bot" if bots else "net")

    def save_replay(self, recorder, match, label):
        """Повтор — в файл в фоновом потоке: JSON и gzip всей партии — сотни миллисекунд, а такт сервера общий
        для всех комнат (раньше на это время вставали все партии). Партия и запись больше не меняются:
        следующая партия — новый Match и новая запись."""
        def save():
            path = recorder.save(self.replays, match)
            if path:
                self.log(f"{label}: {path.name}")
        threading.Thread(target=save, name=f"replay-room{self.id}", daemon=True).start()

    def save_net_report(self, pid, s, msg):
        """Отчёт клиента о разрыве: в лог — строка, в logs/net-reports/ — весь журнал (последние NET_REPORTS_KEEP)."""
        journal = msg.get("journal")
        if not isinstance(journal, list):
            return
        journal = [[str(x)[:200] for x in row][:3] for row in journal[:80] if isinstance(row, list)]
        info = {k: str(msg.get(k, ""))[:80] for k in ("why", "client", "version", "away", "tries")}
        self.log(f"{pid} ({s.name or 'гость'}) вернулся, отчёт о разрыве: {info['why']}; {info['client']} "
                 f"v{info['version']}, без связи {info['away']} с, попыток {info['tries']}")
        if not self.replays:
            return
        import json
        import time
        from pathlib import Path
        try:
            folder = Path(self.replays) / "net-reports"
            folder.mkdir(parents=True, exist_ok=True)
            name = f"{time.strftime('%Y%m%d-%H%M%S')}-room{self.id}-{pid}.json"
            (folder / name).write_text(json.dumps({**info, "room": self.id, "player": pid, "name": s.name,
                                                   "phase": self.phase, "journal": journal},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
            for old in sorted(folder.glob("*.json"))[:-NET_REPORTS_KEEP]:
                old.unlink(missing_ok=True)
        except OSError as e:
            self.log(f"отчёт о разрыве не записан: {e}")

    def log_stats(self):
        """Раз в минуту боя — связь игроков (что они сами меряют и шлют, см. /net)."""
        parts = []
        for pid, s in self.seats.items():
            if s.conn and s.stats:
                st = s.stats
                parts.append(f"{pid} пинг {st.get('ping', '—')} мс, снимков {st.get('rate', '—')}/с, "
                             f"джиттер {st.get('jitter', '—')}, fps {st.get('fps', '—')}")
        if parts:
            self.log("связь: " + "; ".join(parts))

    def dump(self):
        """Состояние для файла ошибки: чтобы повторить партию у себя (зерно, герои, команды)."""
        m = self.match
        return {"room": self.id, "phase": self.phase, "tick": self.tick_no, "game": self.games,
                "seed": m.seed, "time": round(m.match_time, 3),
                "heroes": {p.id: p.hero for p in m.players},
                "seats": {pid: {"name": s.name, "who": "human" if s.conn else "bot" if pid in self.bot_seats()
                                else None} for pid, s in self.seats.items()},
                "players": {p.id: {"hp": p.hp, "ammo": p.ammo, "items": p.inventory.kinds(),
                                   "gear": list(p.inventory.gear),
                                   "effects": {k: round(v, 3) for k, v in p.effects.items()}} for p in m.players},
                "recent": list(self.recent)}

    def all_conns(self):
        return list(dict.fromkeys(self.conns.values())) + self.spectators
