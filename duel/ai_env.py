"""ИИ-бот (гибрид) и среда для его обучения.

ИИ решает *что делать*: дело из GOALS (бой, фарм, оборона, лут, патроны, кража, домой, добить замороженного) и
применить ли артефакт из ячейки (0 — нет, 1–4 — ячейка). *Как* — ходить, целиться, уклоняться — исполняет бот
на правилах (duel/brain.py) с теми же человеческими ограничениями: реакция, разброс, частота решений. Рефлексы
(уйти с линии пули, уйти с жгучей земли) — правило; артефакт ИИ может применить и в этот миг.

Наблюдение — observe(): ~230 чисел в [-1, 1], всё, что видно игроку (соперник — с задержкой реакции,
невидимый — не виден). Среда — Env: шаг = одно решение ИИ (до следующего «подумать»), награда — +1 победа,
−1 поражение, плюс REWARD_DAMAGE × (урон сопернику − урон себе). Обучение — tools/ai_train.py (torch), в игре —
duel/ai_policy.py (чистый Python).
"""
import math
import random

from .brain import SmartBot
from .commands import Command
from .field import F
from .config import DURATION, GEAR_ITEMS, GEAR_STACK, HEIGHT, HEROES, RETIRED_ITEMS, TOP, XP_LEVELS

# Раскладка наблюдения до Воды: старые сети (obs=230) читают этот префикс без изменений.
LEGACY_HEROES = tuple(h for h in HEROES if h != "water")
from .entities import zone_at
from .heroes import PLAYABLE_HEROES
from .items import ITEMS, is_cast, item_level, mana_cost
from .match import STEP, Match

GOALS = ("duel", "farm", "defend", "pickup", "ammo", "steal", "home", "punish", "money", "shop")
SLOT_KINDS = tuple(sorted(k for k in ITEMS if k not in GEAR_ITEMS and k not in RETIRED_ITEMS))
EFFECTS = tuple(sorted(k for k in DURATION if k not in RETIRED_ITEMS))
# Входы сети — порядок заморожен (сеть fire-1 учена на нём): новые эффекты и предметы НЕ вставляются
# в середину, а дописываются в конец наблюдения (OBS_EXTRA_*), и сеть при --resume получает для них
# нулевые веса (tools/ai_train.py). Иначе все входы сдвигаются и обученного бота пришлось бы учить заново.
OBS_EFFECTS = (
    "airpit", "alpha", "anchor", "backstab", "bear", "biome", "blessed", "bloodrage", "bone_cage", "burnstrip",
    "cauldron", "chain", "cloning", "cloudwall", "damage_steal", "dive", "dome", "druze", "ebb", "evasion",
    "evil_eye", "explosive", "firewings", "firmground", "fog", "freeze", "grow2", "guard", "harvest", "hawk",
    "haze", "heal_mobs", "hexed", "homing", "icewalk", "immune", "invert", "invisible", "judgement", "landswap",
    "lassoed", "lens", "mark", "mine", "mirage", "mobpeace", "nofire", "noitems", "oath", "overclock", "pelts",
    "pressure", "quake", "quickstep", "raise", "raising", "rapid", "redemption", "regen", "sapped", "scorch",
    "sealed", "shards", "shield", "shopsteal", "shrink", "slow", "slowfoe", "slowshot", "spellsteal", "static",
    "teleport", "tentacle", "thorns", "tornado", "trial", "triple", "updraft", "vortex", "watertrio", "wave",
    "wrath",
)
OBS_SLOT_KINDS = (                  # порядок заморожен: убранные виды (flare) остаются местами во входах
    "acidrain", "airpit", "alpha", "anchor", "ash", "backstab", "beam", "bear", "biome_wall", "blessed_blade",
    "blessing", "bloodrage", "bone_cage", "bulletvortex", "burnstrip", "cauldron", "chain", "charges", "cleanse",
    "clearfoe", "clones", "cloud", "cloudwall", "damage_steal", "dive", "dome", "druze", "ebb", "evasion",
    "evil_eye", "explosive", "firering", "firewings", "firmground", "flare", "flash", "foe_freeze", "foe_grow",
    "foe_invert", "foe_nofire", "foe_noitems", "foe_slow", "fog", "guard_aura", "gust", "harvest", "hawk", "haze",
    "heal", "heal_mobs", "heat", "hex", "holy_ground", "homing", "icewalk", "immune", "invisible", "judgement",
    "landswap", "lasso", "lens", "mana", "mark", "mine", "mirage", "mobpeace", "mobswap", "napalm", "oath",
    "overclock", "pelts", "pressure", "quake", "raise_mob", "rapid", "ratesteal", "redemption", "regen", "rocket",
    "scorch", "seal_shop", "sentries", "shadowstep", "shards", "shield", "shopsteal", "shrink", "slowfoe",
    "speedsteal", "spellsteal", "static", "teleport", "tentacle", "thorns", "tornado", "trees", "trial", "triple",
    "updraft", "wall", "walls", "watertrio", "wave", "whirlpool", "wolf", "wrath", "zombies",
)
# Хвост — группами (эффекты, ячейки), каждая дописывается целиком после прежних: группу, по которой сеть
# уже училась, не менять — только добавить новую в конец OBS_TAIL_GROUPS. Последняя (авто) — всё остальное новое.
OBS_TAIL_GROUPS = (
    (("rebirth",), ("smoke",)),                       # Огонь (fire-1, обучение 907)
    (("nullified", "shocked"), ()),                   # Свет: «Обнуление», микростан «Статики»
    ((), (), ("levels",)),                            # 25 уровней: уровни, доли и запасы жизней обоих
    (("chilled", "drained", "gripped", "splash", "tethered", "vampire"),          # Тьма, Вода, Земля (fire-1, 954)
     ("blackhole", "manadrain", "rewind", "splash", "vampirism")),
    ((), (), ("deadline",)),                          # сколько осталось до предела партии (по времени — поражение)
    ((), (), ("supply",)),                            # точки снабжения: патроны и мана на нейтральных землях, у фонтана
)
_TAILED_E = set(OBS_EFFECTS).union(*(g[0] for g in OBS_TAIL_GROUPS))
_TAILED_S = set(OBS_SLOT_KINDS).union(*(g[1] for g in OBS_TAIL_GROUPS))
OBS_TAIL_GROUPS += ((tuple(e for e in EFFECTS if e not in _TAILED_E), tuple(k for k in SLOT_KINDS if k not in _TAILED_S)),)
MAX_LEVEL = len(XP_LEVELS)


def _levels(me, foe_p, m=None):
    """Уровни и жизни: старые входы жизней (÷30) упираются в 1 на высоких уровнях — здесь доли и запасы."""
    return [me.level / MAX_LEVEL, foe_p.level / MAX_LEVEL,
            _clip(me.hp / max(1, me.max_hp), 0.0), _clip(foe_p.hp / max(1, foe_p.max_hp), 0.0),
            _clip(me.max_hp / 150), _clip(foe_p.max_hp / 150)]


def _deadline(me, foe_p, m):
    """До предела партии (MAX_TIME): доля оставшегося и «осталась минута» — старый вход времени упирается в 3 мин."""
    left = max(0.0, MAX_TIME - m.match_time)
    return [_clip(left / max(1.0, MAX_TIME), 0.0), 1.0 if left < 60 else 0.0]


OBS_EXTRAS = {"levels": _levels, "deadline": _deadline}            # + "supply" (ниже, у магазинов)
OBS_EXTRA_EFFECTS = tuple(e for g in OBS_TAIL_GROUPS for e in g[0])
OBS_EXTRA_SLOTS = tuple(k for g in OBS_TAIL_GROUPS for k in g[1])
GEARS = tuple(GEAR_ITEMS)
N_ITEMS = 5                                   # 0 — не применять, 1–4 — ячейка
REWARD_DAMAGE = 0.02                          # награда за каждую жизнь урона (сопернику +, себе −)
REWARD_MONEY = 0.0005                         # за каждую заработанную монету: 1000 монет — полпобеды (--money)
MAX_TIME = 600.0                              # партия дольше — поражение обоим (обучение; tools/ai_train.py --max-time)
OBS_TIME = 180.0                              # время партии во входах сети — в этих единицах (не трогать: сеть привыкла)
DRAW_REWARD = -2.0                            # кончилось время — хуже поражения: отсидеться нельзя (--draw)
REWARD_TIME = 0.0                             # цена секунды партии (--time-tax): за 600 с — 600×цена
REWARD_DEAL = 1.0                             # урон сопернику весит во столько раз больше своего (--deal)
MUTUAL_REWARD = 0.5                           # погибли оба разом — ничья (--mutual)
NEAR_MOBS, NEAR_ARTS, NEAR_PACKS, NEAR_MONEY = 3, 3, 2, 3


def _clip(v, lo=-1.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def _one_hot(value, options):
    return [1.0 if value == o else 0.0 for o in options]


SHOP_SLOTS = ("blue", "red", "neutral_tl", "neutral_br", "arena")   # входы магазинов: по месту (нет магазина — нули)
_SHOP_FLIP = {"blue": "red", "red": "blue", "neutral_tl": "neutral_br", "neutral_br": "neutral_tl", "arena": "arena"}


def _shop_order(m, flip):
    """Магазины во входах по SHOP_SLOTS (None — такого нет): у красных — как у синих после поворота на 180°."""
    by_kind = {s.kind: s for s in m.shops}
    return [by_kind.get(_SHOP_FLIP[k] if flip else k) for k in SHOP_SLOTS]


def _supply(me, foe_p, m):
    """Точки снабжения глазами синих: общие (по порядку после поворота) и своя у фонтана —
    есть ли пачка, скоро ли, где и как далеко."""
    f = -1.0 if me.id == "red" else 1.0
    cx, cy = F().arena
    pts = [s for s in getattr(m, "supply", ()) if s.team is None]
    if f < 0:                                                   # красный видит повёрнутое поле
        pts = [min(pts, key=lambda t: math.hypot(t.x - (2 * cx - s.x), t.y - (2 * cy - s.y))) for s in pts]
    pts += [s for s in getattr(m, "supply", ()) if s.team == me.team]
    out = []
    for i in range(SUPPLY_SLOTS):
        if i < len(pts):
            s = pts[i]
            ready = s.pack is not None and s.pack.life > 0
            out += [1.0, 1.0 if ready else 0.0, 0.0 if ready else _clip(s.timer / 15, 0.0),
                    _clip(f * (s.x - me.x) / F().width), _clip(f * (s.y - me.y) / HEIGHT),
                    _clip(math.hypot(s.x - me.x, s.y - me.y) / 1000), 1.0 if s.kind == "mana" else 0.0]
        else:
            out += [0.0] * 7
    return out + [_clip(getattr(me, "mana", 0) / max(1, getattr(me, "max_mana", 1)), 0.0)]


SUPPLY_SLOTS = 5                                  # 4 точки на нейтральных землях + своя у фонтана
OBS_EXTRAS["supply"] = _supply


def observe(bot, me, foe, threats, goal_mask, cuts=None):
    """Вектор наблюдения ИИ-бота (порядок постоянный — сеть привыкает к нему).
    Поле — глазами синих: у красных всё повёрнуто на 180° (карта так и устроена), и одна сеть
    одинаково играет за обе стороны."""
    m = bot.match
    f = -1.0 if me.id == "red" else 1.0                    # поворот: координаты и смещения меняют знак
    foe_p = m.other(me)
    zone = zone_at(me.x, me.y)
    own = me.id
    zones = ("own", "neutral", "arena", "foe", "mixed")
    z = "own" if zone == own else zone if zone in ("neutral", "arena", "mixed") else "foe"
    out = [_clip(me.hp / 30), _clip(me.max_hp / 30), _clip(me.ammo / 60), _clip(me.money / 100),
           f * (me.x / F().width * 2 - 1), f * ((me.y - TOP) / (F().bottom - TOP) * 2 - 1), _clip(me.speed / 300),
           *_one_hot(z, zones), 1.0 if m.danger(me)[0] > 0 else 0.0,
           _clip(bot.threat_score(me.x, me.y, threats)), 1.0 if bot.item_cd > 0 else 0.0,
           _clip(m.match_time / OBS_TIME)]
    out += [_clip(me.effects.get(e, 0.0) / 8) for e in OBS_EFFECTS]
    out += [_clip(getattr(me, "mana", 0) / 100), _clip(getattr(foe_p, "mana", 0) / 100)]
    for kind in me.inventory.kinds():                       # ячейки: что лежит, готова ли, хватает ли маны
        out += _one_hot(kind, OBS_SLOT_KINDS)
        out += [_clip(me.inventory.cooldown(kind) / 10) if kind else 0.0,
                1.0 if kind and is_cast(kind) and getattr(me, "mana", 0) >= mana_cost(kind) else 0.0]
    out += [me.inventory.gear.count(g) / GEAR_STACK for g in GEARS]
    out += _one_hot(me.hero, LEGACY_HEROES) + _one_hot(foe_p.hero, LEGACY_HEROES)
    if foe is not None:                                    # соперник — как видно (с задержкой реакции)
        dx, dy = foe[0] - me.x, foe[1] - me.y
        out += [1.0, _clip(f * dx / F().width), _clip(f * dy / HEIGHT), _clip(math.hypot(dx, dy) / 1000)]
    else:
        out += [0.0, 0.0, 0.0, 0.0]
    out += [_clip(foe_p.hp / 30), _clip(foe_p.ammo / 60), 1.0 if zone_at(foe_p.x, foe_p.y) == foe_p.id else 0.0]
    out += [_clip(foe_p.effects.get(e, 0.0) / 8) for e in OBS_EFFECTS]
    foe_items = [k for k in foe_p.inventory.kinds() if k]   # что у соперника в ячейках (видно на панели)
    out += [1.0 if k in foe_items else 0.0 for k in OBS_SLOT_KINDS]
    mobs = sorted((x for x in m.mobs if x.alive and x.zombie_of is None),
                  key=lambda x: math.hypot(x.x - me.x, x.y - me.y))[:NEAR_MOBS]
    for i in range(NEAR_MOBS):
        if i < len(mobs):
            x = mobs[i]
            out += [1.0, _clip(f * (x.x - me.x) / F().width), _clip(f * (x.y - me.y) / HEIGHT), _clip(x.hp / 9),
                    1.0 if x.target is me else 0.0, 1.0 if x.target is foe_p else 0.0, 1.0 if x.ranged else 0.0]
        else:
            out += [0.0] * 7
    arts = sorted(m.artifacts, key=lambda a: math.hypot(a.x - me.x, a.y - me.y))[:NEAR_ARTS]
    for i in range(NEAR_ARTS):
        if i < len(arts):
            a = arts[i]
            out += [1.0, _clip(f * (a.x - me.x) / F().width), _clip(f * (a.y - me.y) / HEIGHT),
                    1.0 if zone_at(a.x, a.y) == "arena" else 0.0, item_level(a.kind) / 4]
        else:
            out += [0.0] * 5
    packs = sorted((a for a in m.ammo_packs if a.life > 0 and getattr(a, "kind", "ammo") == "ammo"
                    and getattr(a, "team", None) in (None, me.team)), key=lambda a: math.hypot(a.x - me.x, a.y - me.y))[:NEAR_PACKS]
    for i in range(NEAR_PACKS):
        if i < len(packs):
            a = packs[i]
            out += [1.0, _clip(f * (a.x - me.x) / F().width), _clip(f * (a.y - me.y) / HEIGHT), _clip(a.life / 10),
                    1.0 if zone_at(a.x, a.y) == m.foe_zone_of(me) else 0.0]   # life — до 10, у точек — 1
        else:
            out += [0.0] * 5
    coins = sorted((c for c in m.money if c.life > 0), key=lambda c: math.hypot(c.x - me.x, c.y - me.y))[:NEAR_MONEY]
    for i in range(NEAR_MONEY):
        if i < len(coins):
            c = coins[i]
            out += [1.0, _clip(f * (c.x - me.x) / F().width), _clip(f * (c.y - me.y) / HEIGHT), _clip(c.amount / 20)]
        else:
            out += [0.0] * 4
    at = m.shop_for(me)
    for shop in _shop_order(m, f < 0):                  # магазины: куда идти и есть ли доступный товар
        if shop is None:
            out += [0.0] * 7
            continue
        want = bot.shop_want(me, shop)
        d = math.hypot(shop.x - me.x, shop.y - me.y)
        out += [1.0, _clip(f * (shop.x - me.x) / F().width), _clip(f * (shop.y - me.y) / HEIGHT), _clip(d / 1000),
                1.0 if shop is at else 0.0, _clip(len(want) / 7), 1.0 if want else 0.0]
    out += [1.0 if ok else 0.0 for ok in goal_mask]
    out += _one_hot(bot.goal, GOALS + ("dodge", "retreat"))      # чем занят сейчас и сколько уже
    out += [_clip((m.match_time - getattr(bot, "goal_since", 0.0)) / 3)]
    out += [1.0 if me.hero == "water" else 0.0, 1.0 if foe_p.hero == "water" else 0.0]
    # ---- хвост: всё, что появилось после заморозки порядка (дописывать только сюда)
    kinds = me.inventory.kinds()
    for effects, slots, *extras in OBS_TAIL_GROUPS:         # группа за группой: старые входы не сдвигаются
        if cuts is not None:
            cuts.append(len(out))
        out += [_clip(me.effects.get(e, 0.0) / 8) for e in effects]
        out += [_clip(foe_p.effects.get(e, 0.0) / 8) for e in effects]
        for kind in kinds:
            out += _one_hot(kind, slots)
        out += [1.0 if k in foe_items else 0.0 for k in slots]
        for name in (extras[0] if extras else ()):
            out += OBS_EXTRAS[name](me, foe_p, m)
    return out


def obs_size():
    """Длина наблюдения (для сети) — по пробной партии."""
    return obs_cuts()[-1]


def obs_cuts():
    """Длины наблюдения, которые может читать сеть: перед каждой группой хвоста и полная.
    Старая сеть читает начало наблюдения — до границы группы, после которой её учили."""
    m = Match(seed=1)
    b = AiBot(m, "blue", policy=lambda *a: (0, 0))
    cuts = []
    cuts.append(len(observe(b, m.blue, (m.red.x, m.red.y), [], [True] * len(GOALS), cuts)))
    return cuts


class AiBot(SmartBot):
    """Бот, у которого дело и артефакт выбирает policy(obs, goal_mask, item_mask) -> (дело, ячейка).
    policy — Policy из duel/ai_policy.py (в игре) или None: тогда решение берётся из next_action (среда)."""

    def __init__(self, match=None, pid="red", level="normal", seed=7, policy=None, temperature=0.0):
        super().__init__(match, pid, level, seed)
        self.policy = policy
        self.temperature = temperature
        self.next_action = None
        self.ai_item = 0
        self.decisions = 0

    def wants_decision(self):
        """Решит ли бот на следующем такте (среда спрашивает сеть до него)."""
        if self.mode != "play" or self.match is None:
            return False
        me = self.me()
        return me.dead_at is None and self.think_left - STEP <= 0

    def situation(self, me, foe):
        """Возможные дела ({дело: данные}) и маски для сети."""
        avail = {}
        for score, goal, data in self.goal_options(me, foe):
            if goal in GOALS and (goal not in avail or score > avail[goal][0]):
                avail[goal] = (score, data)
        avail.setdefault("home", (0.0, self.home_point(me)))
        goal_mask = [g in avail for g in GOALS]
        slots = self.usable_slots(me)
        item_mask = [True] + [i in slots for i in range(4)]
        return avail, goal_mask, item_mask

    def observation(self):
        """Наблюдение и маски сейчас (для среды — перед решением)."""
        me = self.me()
        foe, _, threats = self.perceived() if self.seen else ((self.foe().x, self.foe().y), (0, 0), [])
        _, goal_mask, item_mask = self.situation(me, foe)
        return observe(self, me, foe, threats, goal_mask), goal_mask, item_mask

    def decide(self, me, foe, threats):
        avail, goal_mask, item_mask = self.situation(me, foe)
        if self.next_action is not None:                   # среда уже спросила сеть
            g, it = self.next_action
            self.next_action = None
        else:
            obs = observe(self, me, foe, threats, goal_mask)
            g, it = self.ask(obs, goal_mask, item_mask)
        self.decisions += 1
        self.ai_item = it if 0 <= it < N_ITEMS and item_mask[it] else 0
        if self.reflex(me, foe, threats):
            return
        goal = GOALS[g] if 0 <= g < len(GOALS) and goal_mask[g] else max(avail, key=lambda k: avail[k][0])
        self.execute(me, foe, goal, avail[goal][1])

    def rule_action(self):
        """Что выбрал бы бот на правилах сейчас: (дело, ячейка) — для обучения подражанием."""
        me = self.me()
        foe, _, _ = self.perceived() if self.seen else ((self.foe().x, self.foe().y), (0, 0), [])
        avail, goal_mask, item_mask = self.situation(me, foe)
        _, goal, _ = self.choose([(s, g, d) for g, (s, d) in avail.items()])
        ready = [i for i, _ in self.ready_items(me, foe)]
        item = ready[0] + 1 if ready and self.rng.random() <= self.L["items"] else 0
        return GOALS.index(goal), item if item_mask[item] else 0

    def ask(self, obs, goal_mask, item_mask):
        if self.policy is None:
            return GOALS.index("duel") if goal_mask[0] else goal_mask.index(True), 0
        if callable(self.policy) and not hasattr(self.policy, "act"):
            return self.policy(obs, goal_mask, item_mask)
        return self.policy.act(obs, goal_mask, item_mask, self.temperature)

    def choose_item(self, me, foe):
        it, self.ai_item = self.ai_item, 0
        if it and (it - 1) in self.usable_slots(me):
            return self.use_slot(me, foe, it - 1)
        return None, None


class Env:
    """Среда: ИИ-бот (learner) против соперника (бот на правилах или ИИ с готовой сетью).
    reset() -> (obs, goal_mask, item_mask); step((дело, ячейка)) -> (obs, маски, награда, конец, итог)."""

    def __init__(self, seed=0, hero=None, foe_hero=None, opponent=("normal", "hero"), level="normal"):
        self.rng = random.Random(seed)
        self.seed = seed
        self.hero, self.foe_hero = hero, foe_hero
        self.opponent = opponent              # (уровень, стратегия) или ("policy", Policy)
        self.level = level

    def reset(self):
        self.seed += 1
        side = self.rng.choice(("blue", "red"))
        hero = self.hero or self.rng.choice(PLAYABLE_HEROES)
        foe_hero = self.foe_hero if self.foe_hero and self.foe_hero != hero else \
            self.rng.choice([h for h in PLAYABLE_HEROES if h != hero])
        other = "red" if side == "blue" else "blue"
        self.match = m = Match(seed=self.seed, heroes={side: hero, other: foe_hero})
        self.side, self.other = side, other
        self.bot = AiBot(m, side, self.level, self.seed * 7 + 1)
        kind, arg = self.opponent
        if kind == "policy":
            self.foe_bot = AiBot(m, other, self.level, self.seed * 7 + 2, policy=arg)
        else:
            self.foe_bot = SmartBot(m, other, kind, self.seed * 7 + 2, arg)
        self.hp = (m.player(side).hp, m.player(other).hp)
        self.earned = m.stats[side]["earned"]
        self.t = m.match_time
        self.advance()
        out = self.bot.observation()
        self.obs_len = len(out[0])
        return out

    def advance(self):
        """Такты, пока ИИ-боту не пора решать (или партия не кончилась). True — кончилась."""
        m = self.match
        while not m.winner and m.match_time < MAX_TIME:
            if self.bot.wants_decision() and self.bot.next_action is None:
                return False
            m.step(STEP, {self.side: Command(*self.bot.act()), self.other: Command(*self.foe_bot.act())})
        return True

    def rule_step(self):
        """Шаг, где решает бот на правилах; возвращает и его действие (обучение подражанием)."""
        action = self.bot.rule_action()
        return (*self.step(action), action)

    def step(self, action):
        self.bot.next_action = tuple(action)
        m = self.match
        m.step(STEP, {self.side: Command(*self.bot.act()), self.other: Command(*self.foe_bot.act())})
        done = self.advance() if not m.winner else True
        me, foe = m.player(self.side), m.player(self.other)
        dealt = max(0, self.hp[1] - foe.hp)              # урон сопернику (лечение не в счёт)
        taken = max(0, self.hp[0] - me.hp)
        self.hp = (me.hp, foe.hp)
        earned = m.stats[self.side]["earned"]
        reward = REWARD_DAMAGE * (REWARD_DEAL * dealt - taken) + REWARD_MONEY * max(0, earned - self.earned) \
            - REWARD_TIME * (m.match_time - self.t)       # каждая секунда без развязки — в минус: тянуть невыгодно
        self.earned, self.t = earned, m.match_time
        result = None
        if done:
            w = getattr(m.winner, "id", m.winner)
            result = "win" if w == self.side else "loss" if w == self.other else "draw"
            draw = MUTUAL_REWARD if w == "draw" else DRAW_REWARD    # погибли оба — ничья; кончилось время — хуже поражения
            reward += {"win": 1.0, "loss": -1.0, "draw": draw}[result]
            obs, gm, im = [0.0] * self.obs_len, [True] * len(GOALS), [True] + [False] * 4
        else:
            obs, gm, im = self.bot.observation()
        return obs, gm, im, reward, done, result



_game_policies = {}


def bot_levels():
    """Уровни бота для настроек: лёгкий, обычный, сложный и обученные сети (если лежат в assets/ai/)."""
    from .ai_policy import available
    from .brain import LEVEL_NAMES
    return list(LEVEL_NAMES) + [f"ai:{name}" for name in available()]


def make_game_bot(match, pid, level, seed=7):
    """Бот для игры по настройке: «ai:имя» — ИИ-бот (реакция обычная), иначе бот на правилах.
    Сеть не загрузилась (нет файла, другая раскладка наблюдения) — бот на правилах, обычный."""
    if level.startswith("ai:"):
        from .ai_policy import load
        name = level[3:]
        try:
            if name not in _game_policies:
                _game_policies[name] = load(name)
            policy = _game_policies[name]
            if policy.obs_size not in obs_cuts():   # сеть старше — новые входы в хвосте, она их не читает
                raise ValueError("другая раскладка наблюдения")
            return AiBot(match, pid, "normal", seed, policy=policy)
        except (OSError, ValueError, KeyError) as e:
            import logging
            logging.getLogger("duel").warning("ИИ-бот %s не загрузился (%s) — играет бот на правилах", name, e)
            level = "normal"
    return SmartBot(match, pid, level, seed)
