"""ИИ-бот (гибрид) и среда для его обучения.

Раз в DECIDE_EVERY секунд бот на правилах перечисляет варианты действий (duel/options.py: фарм кемпа с такой-то
точки по такому-то маршруту, бой, байт, магазин, домой…), сеть оценивает каждый по его признакам и общим входам
(duel/ai_features.py) и выбирает; между решениями бот исполняет выбранный вариант: идёт по тайлам маршрута,
бьёт с точки, начинает выбранным способом. *Как* — ходить, целиться, уклоняться — делает бот на правилах
(duel/brain.py) с человеческими ограничениями: реакция, разброс. Рефлексы (уйти с линии пули, с жгучей земли) —
правило. Сеть заодно решает, применить ли артефакт из ячейки (0 — нет, 1–4 — ячейка).

Среда — Env: шаг = одно решение. Награда — изменение перевеса (потенциал: жизни, опыт, деньги и вещи, контроль
поля — разница с соперником, веса REWARD_* в duel/config/bots.py) плюс итог партии: +1 победа, −1 поражение.
Обучение — tools/ai_train.py (torch), в игре — duel/ai_policy.py (numpy).
"""
import math
import random
from pathlib import Path

from . import config
from .ai_features import common, common_names, land_control, level_progress, wealth
from .brain import SmartBot
from .commands import Command
from .config import AI_MAX_TIME, DECIDE_EVERY, OPTION_ARRIVED, BOT_MOVE
from .heroes import PLAYABLE_HEROES
from .match import STEP, Match
from .options import features, nearest_option, option_names, options

N_ITEMS = 5                                   # 0 — не применять, 1–4 — ячейка
POSITION_DIR = Path(__file__).resolve().parent.parent / "assets" / "ai"   # оценщики положения
MAX_TIME = AI_MAX_TIME                        # страховка от зависшей партии (tools/ai_train.py --max-time)
REWARD_TIME = 0.0                             # цена секунды партии (--time-tax)


def outcome(m, side):
    """Итог партии для стороны side: "win" или "loss" — ничьих нет. Партия упёрлась в MAX_TIME (не должна:
    её кончает земля мобов) — выиграл тот, у кого перевес (potential), при равенстве — синий."""
    w = getattr(m.winner, "id", m.winner)
    if w is None:
        blue, red = m.player("blue"), m.player("red")
        w = "blue" if potential(m, blue, red) >= 0 else "red"
    w = getattr(w, "team", w)
    return "win" if w == side else "loss"


def load_position(position="default"):
    """Оценщик положения: "default" — assets/ai/<POSITION_FILE>.json, если есть; путь — этот файл; None — без него.
    Оценщик не грузится (другая раскладка) — без него, причина — в журнал."""
    if position is None:
        return None
    path = Path(position) if position != "default" else POSITION_DIR / f"{config.POSITION_FILE}.json"
    if not path.exists():
        if position != "default":
            raise FileNotFoundError(f"оценщик положения {path} не найден (tools/position_train.py)")
        return None
    from .position_net import load_cached   # numpy — только когда оценщик есть (в CI и сборках без него — не нужен)
    try:
        return load_cached(path)
    except ValueError as e:
        import logging
        logging.getLogger(__name__).warning("оценщик положения не загружен: %s", e)
        return None


def potential(m, me, foe):
    """Перевес глазами me: Φ = HP×(доли жизней) + XP×(уровни)/10 + WEALTH×(деньги и вещи)/WEALTH_NORM + LAND×(поле)."""
    hp = (me.hp / max(1, me.max_hp) if me.dead_at is None else 0.0) - \
        (foe.hp / max(1, foe.max_hp) if foe.dead_at is None else 0.0)
    xp = (level_progress(me) - level_progress(foe)) / 10
    money = (wealth(me) - wealth(foe)) / config.WEALTH_NORM
    mine, his, _ = land_control(m, me, foe)
    return config.REWARD_HP * hp + config.REWARD_XP * xp + config.REWARD_WEALTH * money + config.REWARD_LAND * (mine - his)


class AiBot(SmartBot):
    """Бот, у которого вариант действия и артефакт выбирает policy (duel/ai_policy.py) или среда (next_action)."""

    def __init__(self, match=None, pid="red", level="normal", seed=7, policy=None, temperature=0.0, position="default"):
        super().__init__(match, pid, level, seed)
        self.policy = policy
        self.position_net = load_position(position)   # оценщик положения (duel/position_net.py) или None
        self.foe_memory = None
        self.temperature = temperature
        self.next_action = None
        self.ai_item = 0
        self.decisions = 0

    def reset_memory(self):
        super().reset_memory()
        self.option = None            # выбранный вариант (duel/options.py)
        self.route_i = 0              # до какой точки маршрута дошёл
        self.cast_done = False        # «начать заклинанием» — уже применил
        self.cast_slot = None
        self.decide_at = 0.0          # когда следующее решение сети
        self.pending = None           # варианты, которые видела сеть (наблюдение перед решением)

    # ------------------------------------------------------------------ решения

    def wants_decision(self):
        """Решит ли бот на следующем такте (среда спрашивает сеть до него)."""
        if self.mode != "play" or self.match is None:
            return False
        me = self.me()
        return me.dead_at is None and self.think_left - STEP <= 0 and self.match.match_time >= self.decide_at - 1e-9 \
            and self.match is self.bound_to

    def item_mask(self, me):
        slots = self.usable_slots(me)
        return [True] + [i in slots for i in range(4)]

    def observe_now(self, me, foe, threats):
        """Наблюдение: (общие входы, признаки вариантов, маска ячеек); варианты запоминаются для решения."""
        opts, _ = options(self, me, foe)
        rows, _ = features(self, me, opts)
        vals, _ = common(self, me, foe, threats)
        self.pending = opts
        return vals, rows, self.item_mask(me)

    def observation(self):
        """Наблюдение сейчас (для среды — перед решением)."""
        me = self.me()
        foe, _, threats = self.perceived() if self.seen else ((self.foe().x, self.foe().y), (0, 0), [])
        return self.observe_now(me, foe, threats)

    def decide(self, me, foe, threats):
        if self.match.match_time >= self.decide_at - 1e-9:
            self.decide_at = self.match.match_time + DECIDE_EVERY
            if self.next_action is not None and self.pending is not None:     # среда уже спросила сеть
                idx, it = self.next_action
                opts = self.pending
            else:
                common_vals, rows, item_mask = self.observe_now(me, foe, threats)
                opts = self.pending
                idx, it = self.ask(common_vals, rows, item_mask)
            self.next_action = None
            self.decisions += 1
            mask = self.item_mask(me)
            self.ai_item = it if 0 <= it < N_ITEMS and mask[it] else 0
            self.set_option(opts[idx] if 0 <= idx < len(opts) else opts[0])
        if self.reflex(me, foe, threats):
            return
        self.run_option(me, foe)

    def ask(self, common_vals, rows, item_mask):
        if self.policy is None:
            return 0, 0
        if callable(self.policy) and not hasattr(self.policy, "act"):
            return self.policy(common_vals, rows, item_mask)
        return self.policy.act(common_vals, rows, item_mask, self.temperature, (common_names(), option_names()))

    def set_option(self, opt):
        prev = self.option
        same = prev is not None and prev.kind == opt.kind and prev.camp == opt.camp and prev.start == opt.start \
            and math.hypot(prev.point[0] - opt.point[0], prev.point[1] - opt.point[1]) < 30
        if not same:
            self.route_i = 0
            if opt.route is not None and opt.route.points:   # начать с ближайшей точки маршрута (первые — рядом)
                me = self.me()
                head = opt.route.points[:3]
                self.route_i = min(range(len(head)), key=lambda i: math.hypot(head[i][0] - me.x, head[i][1] - me.y))
            self.cast_done = False
            self.goal_since = self.match.match_time
        self.option = opt

    def rule_action(self):
        """Что выбрал бы бот на правилах сейчас (его дело и цель — ближайший вариант) и ячейка — для подражания."""
        me = self.me()
        foe, _, _ = self.perceived() if self.seen else ((self.foe().x, self.foe().y), (0, 0), [])
        opts = self.pending or []
        scored = [(s + (0.0 if g != self.goal else 0.0), g, d) for s, g, d in self.goal_options(me, foe)]
        _, goal, data = max(scored, key=lambda o: o[0])
        idx = nearest_option(opts, goal, data) if opts else 0
        ready = [i for i, _ in self.ready_items(me, foe)]
        item = ready[0] + 1 if ready and self.rng.random() <= self.L["items"] else 0
        return idx, item if self.item_mask(me)[item] else 0

    # ------------------------------------------------------------------ исполнение варианта

    def walk_to(self, me, point):
        """Шаг к точке напрямик (маршрут уже выбран по тайлам), камни — обходом по сетке."""
        around = point
        if hasattr(self.match, "nav_point") and not self.match.body_free(me, *point):
            body = self.__dict__.get("_nav_body")
            if body is None:
                from types import SimpleNamespace
                body = self._nav_body = SimpleNamespace(x=0.0, y=0.0, radius=0.0, nav_path=None, nav_sig=None,
                                                        nav_goal=None, nav_at=-1e9)
            body.x, body.y, body.radius = me.x, me.y, me.radius
            around = self.match.nav_point(body, *point)
        return self.step_toward_plain(me, around, anywhere=True)

    def run_option(self, me, foe):
        o = self.option
        if o is None:
            self.execute(me, foe, "home", self.home_point(me))
            return
        self.goal = o.goal or o.kind
        if o.route is not None:
            pts = o.route.points
            self.route_i = min(self.route_i, len(pts) - 1)
            while self.route_i < len(pts) - 1 and math.hypot(pts[self.route_i][0] - me.x,
                                                             pts[self.route_i][1] - me.y) < OPTION_ARRIVED:
                self.route_i += 1
            last = self.route_i >= len(pts) - 1
            arrived = last and math.hypot(pts[-1][0] - me.x, pts[-1][1] - me.y) < OPTION_ARRIVED * 1.5
            near_foe = foe is not None and o.kind in ("close", "hold", "punish") and \
                math.hypot(foe[0] - me.x, foe[1] - me.y) < self.style(me)["range"] + 40
            if not arrived and not near_foe and not (o.kind in ("pickup", "ammo", "money", "shop", "steal") and last):
                self.move = self.walk_to(me, pts[self.route_i])
                self.pick_target(me, foe)
                if o.camp:                    # идёт фармить — по пути уже стреляет по кемпу, если достаёт
                    mob = self._camp_mob(me, o)
                    if mob is not None and math.hypot(mob.x - me.x, mob.y - me.y) < self.fire_dist(me):
                        self.target = ("mob", mob)
                return
        self.at_point(me, foe, o)

    def _camp_mob(self, me, o):
        alive = [x for x in o.camp if x.alive]
        return min(alive, key=lambda x: math.hypot(x.x - me.x, x.y - me.y)) if alive else None

    def at_point(self, me, foe, o):
        """Вариант у цели: что делать на месте."""
        if o.kind == "farm":
            mob = self._camp_mob(me, o)
            if mob is None:
                self.move = (0, 0)
                self.pick_target(me, foe)
                return
            self.target = ("mob", mob)
            if o.start == "cast" and not self.cast_done and o.slot is not None:
                self.cast_slot = o.slot
                self.cast_done = True
            if o.start == "melee":
                self.move = self.walk_to(me, (mob.x, mob.y))
            elif math.hypot(o.point[0] - me.x, o.point[1] - me.y) > OPTION_ARRIVED * 3:
                self.move = self.walk_to(me, o.point)
            else:
                self.move = self.strafe_move(me, mob.x, mob.y)
        elif o.kind == "close" and foe is not None:
            self.target = ("foe",)
            self.move = self.walk_to(me, foe)
        elif o.kind in ("hold", "close") and foe is not None:
            self.execute(me, foe, "duel", foe)
        elif o.kind == "bait":
            self.target = ("foe",) if foe is not None else None
            if math.hypot(o.point[0] - me.x, o.point[1] - me.y) > OPTION_ARRIVED * 2:
                self.move = self.walk_to(me, o.point)
            else:
                self.move = self.strafe_move(me, *foe) if foe is not None else (0, 0)
            self.pick_target(me, foe)
        elif o.kind == "stay" or o.goal is None or (o.goal in ("duel", "punish") and foe is None):
            self.move = (0, 0)
            self.pick_target(me, foe)
        else:
            data = foe if o.goal in ("duel", "punish") else o.data
            self.execute(me, foe, o.goal, data)
            self.goal = o.goal

    def choose_item(self, me, foe):
        drink = self.potion_slot(me)          # банки (свои ячейки) — по правилам бота, не сеть
        if drink is not None:
            self.item_cd = BOT_MOVE["item_pause"]
            return drink, None
        slot, self.cast_slot = self.cast_slot, None
        if slot is not None and slot in self.usable_slots(me) and self.option is not None and self.option.camp:
            mob = self._camp_mob(me, self.option)
            if mob is not None:
                self.cast_at = {slot: (mob.x, mob.y)}
                try:
                    return self.use_slot(me, foe, slot)
                finally:
                    self.cast_at = {}
        it, self.ai_item = self.ai_item, 0
        if it and (it - 1) in self.usable_slots(me):
            return self.use_slot(me, foe, it - 1)
        return None, None


def set_casts(m, casts):
    """Фиксированные арты: каждому магу его лавка продаёт только касты из casts[герой]. Героя нет в casts —
    у него всё как обычно. casts пустой — ничего не меняем."""
    if not casts:
        return
    pool = {p.team: set(casts[p.hero]) for p in m.players if p.hero in casts}
    m.cast_pool = pool or None


class Env:
    """Среда: ИИ-бот (learner) против соперника (бот на правилах или ИИ с готовой сетью).
    reset() -> наблюдение; step((вариант, ячейка)) -> (наблюдение, награда, конец, итог).
    Наблюдение — (общие входы, признаки вариантов, маска ячеек).
    Награда: reward="position" — изменение шанса победы по оценщику положения (position — его файл) плюс ±1 за
    итог; "weights" — прежний перевес с весами REWARD_* (potential)."""

    def __init__(self, seed=0, hero=None, foe_hero=None, opponent=("normal", "hero"), level="normal",
                 position="default", reward="weights", casts=None):
        self.position, self.reward = position, reward
        self.casts = casts                    # {герой: [касты]} — фиксированные арты (учебный план); None — свободно
        if reward == "position" and load_position(position) is None:
            raise FileNotFoundError("награда по оценщику положения, а оценщика нет: tools/position_data.py, "
                                    "затем tools/position_train.py (или --reward weights)")
        self.rng = random.Random(seed)
        self.seed = seed
        self.hero, self.foe_hero = hero, foe_hero
        self.opponent = opponent              # (уровень, стратегия) или ("policy", Policy)
        self.level = level
        # Запись партии для оценщика (сервис обучения: оценщик доучивается на партиях ИИ-бота): раз в record
        # секунд — снимок глазами синего и красного, как tools/position_data.py; конец — finished = (снимки,
        # синий выиграл, длина, «синий-красный»). 0 — не записывать.
        self.record = 0.0
        self.finished = None

    def reset(self):
        self.seed += 1
        side = self.rng.choice(("blue", "red"))
        hero = self.hero or self.rng.choice(PLAYABLE_HEROES)
        foe_hero = self.foe_hero if self.foe_hero and self.foe_hero != hero else \
            self.rng.choice([h for h in PLAYABLE_HEROES if h != hero])
        other = "red" if side == "blue" else "blue"
        self.match = m = Match(seed=self.seed, heroes={side: hero, other: foe_hero})
        set_casts(m, self.casts)
        self.side, self.other = side, other
        self.bot = AiBot(m, side, self.level, self.seed * 7 + 1, position=self.position)
        kind, arg = self.opponent
        if kind == "policy":
            self.foe_bot = AiBot(m, other, self.level, self.seed * 7 + 2, policy=arg, position=self.position)
        else:
            self.foe_bot = SmartBot(m, other, kind, self.seed * 7 + 2, arg)
        self.t = m.match_time
        self.snaps, self.next_snap, self.finished = [], 0.0, None
        self.advance()
        self.phi = self.potential()
        return self.bot.observation()

    def snap(self):
        """Снимок положения для оценщика, если пора (record > 0)."""
        m = self.match
        if self.record <= 0 or m.match_time < self.next_snap:
            return
        from .position import MageView, SharedView, pair_inputs
        self.next_snap = m.match_time + self.record
        a, b = pair_inputs(MageView.of(m, m.blue), MageView.of(m, m.red), SharedView.of(m))
        self.snaps.append((a, b, m.match_time))

    def tick(self):
        """Один такт партии: снимок (если пора) и ходы обоих."""
        self.snap()
        self.match.step(STEP, {self.side: Command(*self.bot.act()), self.other: Command(*self.foe_bot.act())})

    def potential(self):
        """Перевес для награды: шанс победы по оценщику (настоящие ресурсы обоих) или ручной перевес."""
        m = self.match
        me, foe = m.player(self.side), m.player(self.other)
        net = self.bot.position_net if self.reward == "position" else None
        if net is None:
            return potential(m, me, foe)
        from .position import MageView, SharedView, pair_inputs
        a, b = pair_inputs(MageView.of(m, me), MageView.of(m, foe), SharedView.of(m))
        return float(net.win(a, b))

    def advance(self):
        """Такты, пока ИИ-боту не пора решать (или партия не кончилась). True — кончилась."""
        m = self.match
        while not m.winner and m.match_time < MAX_TIME:
            if self.bot.wants_decision() and self.bot.next_action is None:
                return False
            self.tick()
        return True

    def rule_step(self):
        """Шаг, где решает бот на правилах; возвращает и его действие (обучение подражанием)."""
        action = self.bot.rule_action()
        return (*self.step(action), action)

    def step(self, action):
        self.bot.next_action = tuple(action)
        m = self.match
        self.tick()
        done = self.advance() if not m.winner else True
        phi = self.potential()
        reward = phi - self.phi - REWARD_TIME * (m.match_time - self.t)
        self.phi, self.t = phi, m.match_time
        result = None
        obs = None
        if done:
            result = outcome(m, self.side)
            reward += 1.0 if result == "win" else -1.0
            if self.record > 0 and self.snaps:
                self.finished = (self.snaps, outcome(m, "blue") == "win", m.match_time,
                                 f"{m.blue.hero}-{m.red.hero}")
        else:
            obs = self.bot.observation()
        return obs, reward, done, result


_game_policies = {}


def input_names():
    """Имена входов игры: (общие, признаки варианта)."""
    return common_names(), option_names()


def bot_levels():
    """Уровни бота для настроек: лёгкий, обычный, сложный и обученные сети (если лежат в assets/ai/)."""
    from .ai_policy import available
    from .brain import LEVEL_NAMES
    return list(LEVEL_NAMES) + [f"ai:{name}" for name in available()]


def make_game_bot(match, pid, level, seed=7):
    """Бот для игры по настройке: «ai:имя» — ИИ-бот (реакция обычная), иначе бот на правилах.
    Сеть не загрузилась (нет файла, старый формат) — бот на правилах, обычный; причина — в журнале."""
    if level.startswith("ai:"):
        from .ai_policy import load
        name = level[3:]
        try:
            if name not in _game_policies:
                _game_policies[name] = load(name)
            return AiBot(match, pid, "normal", seed, policy=_game_policies[name])
        except (OSError, ValueError, KeyError, TypeError) as e:
            import logging
            logging.getLogger("duel").warning("ИИ-бот %s не загрузился (%s) — играет бот на правилах", name, e)
            level = "normal"
    return SmartBot(match, pid, level, seed)
