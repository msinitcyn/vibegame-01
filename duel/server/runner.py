"""Такт партии в комнате: отсчёт, команды мест и ботов, шаг матча и снимок.

`RunnerMixin` — примесь `Room` без собственного состояния: читает и пишет поля комнаты. Вынесено
из `room.py`, чтобы места и фазы не смешивались с ходом партии и ботами.
"""
from ..protocol2.stream import Stream
from collections import deque

from .. import config, testcmd
from ..brain import LEVELS, SmartBot
from ..commands import Command
from ..match import STEP, Match
from ..replay import Recorder
from ..snapshot import snapshot
from ..wire import command_from_args, encode_command
from . import protocol
from .transport import broadcast

RECENT_TICKS = 300                # команд скольких тактов помнить для файла ошибки (5 с)
STATS_LOG_EVERY = 3600            # связь игроков в лог — раз в столько тактов боя (минута)
SEND_EVERY = 2                    # снимок раз в 2 такта — 30 в секунду


class RunnerMixin:
    def bot_for(self, pid):
        """Бот места: загруженная сеть для ai:<имя> или бот на правилах. Битая сеть — откат на правила."""
        level = self.bot_level
        if level.startswith("ai:") and self.bots_dir is not None:
            name = level[3:]
            try:
                from ..ai_env import AiBot
                from ..ai_policy import load_shared
                policy = load_shared(self.bots_dir / f"{name}.json", seed=self.rng.randint(1, 10 ** 6))
                return AiBot(None, pid, "normal", self.rng.randint(1, 10 ** 6), policy=policy)
            except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
                self.log(f"бот {name} не загрузился ({e}) — играет бот на правилах")
                self.bot_level = level = "normal"
        return SmartBot(None, pid, level if level in LEVELS else "normal", self.rng.randint(1, 10 ** 6))

    def rebuild_bots(self):
        self.bots = {pid: self.bot_for(pid) for pid in self.pids}

    def new_match(self):
        self.games += 1
        self.recent = deque(maxlen=RECENT_TICKS)
        self.recorder = None
        self.match = Match(mode=self.mode, lives=config.LIVES if self.mode == "1v1" else 1)
        self.hold, self.resume, self.pause_cool = None, 0.0, 0.0
        self.pauses = {pid: config.PAUSE_LIMIT for pid in self.pids}
        self.pending = {pid: Command() for pid in self.pids}
        for b in self.bots.values():      # тестовый режим бота (/bot stop) — только на одну партию
            testcmd.set_bot_mode(b, "play")
            b.use_next = None
        for s in self.seats.values():
            s.ready = False
        self.log(f"новая партия (зерно {self.match.seed})")

    def start_countdown(self):
        """Все готовы: герои по местам, отсчёт перед партией (0 — сразу в бой)."""
        sides = self.pick.finish(choose=self.rng.choice)     # бот без выбора берёт свободного героя сам
        self.match.set_heroes({pid: sides["blue" if pid.startswith("blue") else "red"] for pid in self.pids})
        self.countdown = float(config.COUNTDOWN)
        self.phase = "countdown" if self.countdown > 0 else "play"

    # Сервер ограничивает партии, идущие разом (--max-matches): комната, где все готовы, ждёт свободного места
    # в очереди. slot(room) -> (можно ли начинать, место в очереди); None — без ограничения (свой сервер, тесты).
    slot = None
    queue = None                          # {"pos": место в очереди, "limit": партий разом} — пока ждём; иначе None

    def tick(self):
        self.tick_no += 1
        if self.phase == "lobby" and self.all_ready():
            ok, pos, limit = self.slot(self) if self.slot is not None else (True, 0, 0)
            if not ok:
                if self.queue is None:
                    self.log(f"все готовы, но партий на сервере уже {limit} — ждём места (в очереди {pos}-я)")
                self.queue = {"pos": pos, "limit": limit}
            else:
                self.queue = None
                self.start_countdown()
                for s in self.seats.values():
                    s.ready = False
                self.log("все готовы — отсчёт")
        elif self.phase == "lobby":
            self.queue = None                 # кто-то передумал (сменил героя, ушёл) — из очереди
        elif self.phase == "over" and self.all_ready():
            self.new_match()                  # реванш — снова выбор героя, потом отсчёт
            self.phase = "lobby"
            self.new_pick()
            self.log("реванш — выбор героя")
        paused = any(s.away_until is not None for s in self.seats.values())
        if self.phase not in ("play", "countdown"):   # пауза — и на отсчёте перед боем: отсчёт стоит
            self.hold, self.resume = None, 0.0
        if self.hold is None and self.resume > 0 and not paused:     # отсчёт после паузы
            self.resume = max(0.0, self.resume - STEP)
            if self.resume <= 0:
                self.pause_cool = config.PAUSE_COOLDOWN
                self.log("пауза кончилась — играем")
        held = self.hold is not None or self.resume > 0
        if held:                              # стоим: нажатия за паузу не копим
            self.pending = {pid: Command(move=(0, 0)) for pid in self.pids}
        elif self.phase == "play" and not paused:
            self.pause_cool = max(0.0, self.pause_cool - STEP)
        if self.phase == "countdown" and not paused and not held:
            self.countdown -= STEP
            if self.countdown <= 1e-9:
                self.countdown = 0.0
                self.phase = "play"
                self.log("партия началась")
        if self.phase == "play" and not paused and not held:
            self.play_tick()
            if self.match.winner:
                self.phase = "over"
                self.log_result()
            elif self.tick_no % STATS_LOG_EVERY == 0:
                self.log_stats()
        if self.tick_no % SEND_EVERY == 0:
            fields = dict(
                room=self.id, tick=self.tick_no, game=self.games, phase=self.phase,
                waiting=self.phase == "lobby", paused=paused,
                countdown=round(self.countdown if self.phase == "countdown" else self.resume, 2),
                hold=self.hold, menus={pid: s.in_menu for pid, s in self.seats.items() if s.conn},
                pauses=dict(self.pauses), can_hold={pid: self.can_hold(pid) for pid in self.pids},
                stats={pid: s.stats for pid, s in self.seats.items() if s.conn and s.stats},
                seats=self.seats_info(), spectators=len(self.spectators), mode=self.mode,
                captains=dict(self.captain), bot_level=self.bot_level, bots=self.bot_levels(),
                test_mode=self.test_mode, events=self.events, open=self.open,
                pick=self.pick.to_dict() if self.phase == "lobby" else None, queue=self.queue)
            self.events = []
            self.send_v2(fields)
            smokes = getattr(self.match, "smokes", None) if self.match is not None else None
            if not smokes:
                broadcast(self.v1(list(dict.fromkeys(self.conns.values())) + self.spectators),
                          protocol.state(snap=snapshot(self.match), **fields))
                return
            # дым: каждой команде — свой снимок (кого прячет облако, тех сервер ей не шлёт)
            teams = {p.id: p.team for p in self.match.players}
            by_team = {}
            for pid, conn in self.conns.items():
                if conn not in by_team.setdefault(teams.get(pid), []):
                    by_team[teams.get(pid)].append(conn)
            for team, conns in by_team.items():
                if self.v1(conns):
                    broadcast(self.v1(conns), protocol.state(snap=snapshot(self.match, team), **fields))
            if self.v1(self.spectators):
                broadcast(self.v1(self.spectators), protocol.state(snap=snapshot(self.match), **fields))

    @staticmethod
    def v1(conns):
        return [c for c in conns if not getattr(c, "proto2", False)]

    def send_v2(self, fields):
        """Протокол v2: каждому соединению — свой поток (room_state при изменении, static, разности).
        Снимок — глазами команды места (дым), зрителям — полный; один снимок на взгляд за такт."""
        teams = {p.id: p.team for p in self.match.players} if self.match is not None else {}
        viewers = []
        for pid, conn in self.conns.items():
            if getattr(conn, "proto2", False) and conn not in [c for c, _ in viewers]:
                viewers.append((conn, teams.get(pid)))
        viewers += [(c, None) for c in self.spectators if getattr(c, "proto2", False)]
        if not viewers:
            return
        meta = {k: v for k, v in fields.items() if k not in ("room", "tick", "events")}
        smokes = self.match is not None and getattr(self.match, "smokes", None)
        snaps = {}
        for conn, team in viewers:
            view = team if smokes else None       # как v1: свой снимок команде — только при дыме
            if self.match is not None and view not in snaps:
                snaps[view] = snapshot(self.match, view)
            stream = getattr(conn, "stream2", None)
            if stream is None:
                stream = conn.stream2 = Stream()
            for msg in stream.messages(self.id, self.tick_no, (self.id, self.games, id(self.match)), snaps.get(view), meta, fields["events"]):
                conn.send(msg)

    def rec(self):
        """Запись идущей партии (заводится в первом такте боя)."""
        if self.recorder is None:
            bots = self.bot_seats()
            self.recorder = Recorder(self.match, "net-bot" if bots else "net", room=self.id,
                                     players={pid: "bot" if pid in bots else (self.seats[pid].name or "guest")
                                              for pid in self.pids})
        return self.recorder

    def play_tick(self):
        commands = {}
        bots = self.bot_seats()
        for pid in self.pids:
            if self.seats[pid].conn:
                commands[pid] = self.pending[pid]
            elif pid in bots:
                self.bots[pid].match = self.match         # партия могла смениться (реванш)
                commands[pid] = command_from_args(self.bots[pid].act())
                p = self.match.player(pid)
                if self.match.flow.is_picking(p):
                    from ..brain import pick_hero
                    commands[pid].pick = pick_hero(p, self.match.other(p), self.match.pick_candidates(p))
        # нажатия — один раз; направление и прицел держатся до следующей команды клиента
        self.pending = {pid: Command(move=self.pending[pid].move) for pid in self.pids}
        self.rec().tick(commands)
        self.recent.append([self.tick_no, round(self.match.match_time, 3),
                            {pid: encode_command(c) for pid, c in commands.items()}])
        self.events += [list(e) for e in self.match.step(STEP, commands)]
