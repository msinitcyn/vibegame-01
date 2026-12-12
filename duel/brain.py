"""Бот на правилах — соперник, похожий на человека (не обучение: ИИ-бот — отдельный шаг).

Видит партию с задержкой реакции (свежие пули замечает не сразу), несколько раз в секунду выбирает, что
выгоднее: уклониться, отступить с опасной земли, подобрать артефакт, бить мобов ради дропа, драться с
соперником на своей дистанции; стреляет с упреждением и разбросом, бьёт вблизи, применяет артефакты по
простым правилам. Уровни сложности — одни правила, разные числа (LEVELS); стиль героя — веса (STYLES).

Интерфейс как у старого случайного бота (duel/bot.py): act() -> (движение, выстрел, удар, ячейка, прицел,
до курсора); режимы /bot stop|fire|stand|noshoot|use N — те же поля (mode, walk, shoot, use_next).
Партию бот читает сам: SmartBot(match, "red"); новая партия — bot.match = новая.
"""
import math
from types import SimpleNamespace
import random
from collections import deque

from .field import F
from .config import (LAND_BURN_TIME, MOB_HIT_COOLDOWN, MOB_SPEED, MOB_AGGRO_R, MOB_AGGRO_R_RANGED, HAWK_R, HAWK_RANGE, TETHER_RANGE, FOE_LAND_DPS, LAND_DAMAGE, 
    ROCKET_RANGE,
    TRIAL_RANGE,
    BULLET_R,
    BULLET_SPEED,
    FIRE_RING_RANGE,
    ACID_RANGE,
    GEAR_ITEMS,
    GEAR_STACK,
    MOB_SHOT_R,
    MOB_SHOT_SPEED,
    TOP,
    WALL_RANGE,
    ZOMBIE_RADIUS,
)
from . import field
from .entities import in_arena, zone_at
from .heroes import stat_of
from .items import ARTIFACTS, BAD_EFFECTS, ITEMS, cast_spec, is_cast, item_price, mana_cost, need_level

STEP = 1 / 60
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

# уровни: реакция (с), разброс прицела (рад), раз в сколько секунд решение, поворот прицела (рад/с),
# с какой вероятностью применит артефакт, когда «пора», насколько далеко вперёд видит угрозы и «температура»
# выбора: 0 — всегда лучшее по оценке, больше — чаще не лучшее (слабый игрок не всегда видит лучший ход)
LEVELS = {
    "easy":   {"reaction": 0.35, "aim_sigma": math.radians(14), "think": 0.25, "turn": 5.0, "items": 0.5,
               "dodge_horizon": 0.45, "temperature": 0.35},
    "normal": {"reaction": 0.25, "aim_sigma": math.radians(8), "think": 0.15, "turn": 8.0, "items": 0.8,
               "dodge_horizon": 0.6, "temperature": 0.12},
    "hard":   {"reaction": 0.17, "aim_sigma": math.radians(4), "think": 0.10, "turn": 12.0, "items": 1.0,
               "dodge_horizon": 0.75, "temperature": 0.0},
}
HAWK_ORDER_EVERY = 1.5           # бот переводит ястреба к сопернику не чаще
BURN_RETURN = 8.0                # хард идёт на чужую землю, если её «Жжение» перезаряжается ещё столько секунд
CAMP_MARGIN = 26                 # хард обходит обзор спокойных мобов с таким запасом, пикс
LAND_TOLERATE = 20.0             # прокачанный маг идёт на чужую землю, если жизней хватит на столько секунд жжения
STICK = 0.2                       # прежнее дело — с прибавкой: без неё слабый бот дёргался бы между делами
LEVEL_NAMES = tuple(LEVELS)

# стиль героя: агрессия (0..1 — как охотно идёт в бой), фарм (как охотно бьёт мобов), дистанция боя (пикс)
STYLES = {
    # люди играют так: агрессия и лут — все стили напористые, разница — в оттенках
    "fire":   {"aggro": 1.0, "farm": 0.8, "range": 210},
    "frost":  {"aggro": 0.85, "farm": 0.9, "range": 260},
    "nature": {"aggro": 0.9, "farm": 0.9, "range": 230},
    "dark":   {"aggro": 0.85, "farm": 1.0, "range": 250},
    "light":  {"aggro": 0.9, "farm": 0.9, "range": 270},
    "earth":  {"aggro": 0.95, "farm": 0.9, "range": 230},
    "phoenix": {"aggro": 0.9, "farm": 0.7, "range": 230},
    "bomber": {"aggro": 0.8, "farm": 0.95, "range": 210},
    "sun": {"aggro": 0.9, "farm": 0.8, "range": 400},
    "priest": {"aggro": 0.7, "farm": 0.8, "range": 300},
    "warden": {"aggro": 0.8, "farm": 0.7, "range": 420},
    "paladin": {"aggro": 0.95, "farm": 0.8, "range": 180},
    "wind": {"aggro": 0.9, "farm": 0.8, "range": 220},
    "storm": {"aggro": 0.8, "farm": 0.7, "range": 460},
    "tornado": {"aggro": 0.9, "farm": 0.8, "range": 300},
    "mist": {"aggro": 0.8, "farm": 0.8, "range": 280},
    "tide": {"aggro": 0.8, "farm": 0.8, "range": 260},
    "abyss": {"aggro": 0.85, "farm": 0.8, "range": 250},
    "shadow": {"aggro": 1.0, "farm": 0.6, "range": 180},
    "necro": {"aggro": 0.8, "farm": 1.0, "range": 260},
    "witch": {"aggro": 0.85, "farm": 0.8, "range": 330},
    "crystal": {"aggro": 0.85, "farm": 0.8, "range": 250},
    "beastmaster": {"aggro": 0.85, "farm": 0.9, "range": 240},
}
DEFAULT_STYLE = {"aggro": 0.9, "farm": 0.9, "range": 240}

# стратегии (для лаборатории баланса: есть ли выигрышная): поверх стиля героя; "hero" — стиль героя как есть
STRATEGIES = {
    "hero":   {},
    "rush":   {"aggro": 1.0, "farm": 0.0, "range": 170},       # сразу давит соперника, мобов не трогает
    "kite":   {"aggro": 0.8, "farm": 0.2, "range": 460},       # бой с самой дальней дистанции
    "farm":   {"aggro": 0.15, "farm": 1.0},                    # сначала мобы и артефакты, бой — потом
    "turtle": {"aggro": 0.1, "farm": 0.2, "range": 480},       # сидит у себя, бьёт подходящих
}
FIRE_DIST = 560                   # дальше — не стреляет (пуля долго летит, легко уклониться)
FIRE_DIST_LOW = 320               # последний патрон — только ближе этого
FIRE_PER_AMMO = 7                 # каждый патрон — на столько пикселей дальше (20 патронов — 460, 35 — предел 560)
LOW_AMMO = 6
FARM_AMMO = 12                    # меньше — мобов не трогает
AMMO_PLENTY = 40                  # столько патронов — «хватает», за дальней пачкой не идёт

SELF_COMBAT = {"triple", "rapid", "shield", "shrink", "clones", "sentries", "trees", "beam", "zombies", "bear",
               "invisible", "slowfoe", "clearfoe", "speedsteal", "watertrio", "evasion",
               "shadowstep", "wolf", "cloud"}
FOE_TARGETED = {"foe_grow", "foe_nofire", "foe_invert", "foe_noitems", "lasso", "quake", "foe_slow",
                "hex", "ratesteal", "whirlpool"}
FOE_SHOT_GAP = 0.8               # издалека по сопернику — не чаще (от дальней пули уворачиваются: 3 из 4 мимо)
FOE_SHOT_NEAR = 300               # ближе — стреляет как может
PUNISH_DIST = 130
STEAL_DEPTH = 70                  # пачку на чужой земле так близко к границе — можно украсть (обожжётся чуть)
STEAL_HP = 12                      # меньше жизней — не ворует
AMBUSH_FOE_AMMO = 6               # у соперника патронов меньше — пачка рядом с ним станет его целью: стреляем туда
ARENA_LOOT_RANGE = 520            # «Твёрдая почва» — когда в арене есть лут не дальше этого                 # к замороженному сопернику — так близко (не промахнуться, добить мечом)


CAST_DANGER = 220                 # пули соперника ближе — бот не начинает каст, который сбивается уроном

BOT_MANA_RESERVE = 30            # вне своей земли бот не тратит ману ниже этого (кроме ближнего боя)

MOB_CASTS = ("firering", "acidrain", "rocket", "hawk", "foe_freeze")   # касты, которыми бот отбивается и от мобов

class SmartBot:
    def __init__(self, match=None, pid="red", level="normal", seed=7, strategy="hero"):
        self.match, self.pid = match, pid
        self.level = level if level in LEVELS else "normal"
        self.strategy = strategy if strategy in STRATEGIES else "hero"
        self.rng = random.Random(seed)
        self.mode = "play"
        self.walk = True              # /bot stand — не ходит
        self.shoot = True             # /bot noshoot — не стреляет
        self.use_next = None          # /bot use N
        self.forward = 0.0 if pid == "blue" else math.pi
        self.reset_memory()

    # ------------------------------------------------------------------ память и восприятие

    def reset_memory(self):
        self.seen = deque()           # (такт, соперник (x, y), пули [(x, y, vx, vy)], снаряды мобов)
        self.tick = 0
        self.think_left = 0.0
        self.move = (0, 0)
        self.goal = "idle"
        self.goal_since = 0.0
        self.target = None            # во что целится: ("foe",) / ("mob", моб) / None
        self.aim = None
        self.strafe = self.rng.choice((-1, 1))
        self.item_cd = 0.0
        self.buy_cd = 0.0
        self.bound_to = self.match

    @property
    def L(self):
        return LEVELS[self.level]

    def me(self):
        return self.match.player(self.pid)

    def foe(self):
        return self.match.other(self.me())

    def remember(self):
        """Что видно сейчас — в память; бот решает по тому, что было «реакцию» назад."""
        m, me = self.match, self.me()
        foe = self.foe()
        visible = not ({"invisible", "fog"} & set(foe.effects)) and foe.dead_at is None and not foe.offstage \
            and not m.smoke_hides(foe.x, foe.y, me.team)            # в дыму (а нас там нет) — не видно
        bullets = [(b.x, b.y, b.vx, b.vy) for b in m.bullets if b.alive and b.owner.team != me.team]
        shots = [(s.x, s.y, s.dx * MOB_SHOT_SPEED, s.dy * MOB_SHOT_SPEED) for s in m.mob_shots
                 if s.alive and (s.owner is None or s.owner.team != me.team)]
        self.seen.append((self.tick, m.mirage_shown(foe) if visible else None, bullets, shots))   # «Мираж» — копия
        lag = int(self.L["reaction"] / STEP)
        while len(self.seen) > lag + 2:
            self.seen.popleft()

    def perceived(self):
        """(соперник, его скорость, угрозы) — как их видно с задержкой реакции; пули продлены до «сейчас»
        (полёт прямой — человек его предугадывает), но выпущенные позже — ещё не замечены."""
        lag = int(self.L["reaction"] / STEP)
        old = self.seen[0] if len(self.seen) <= lag else self.seen[-1 - lag]
        prev = self.seen[0] if len(self.seen) <= lag + 1 else self.seen[-2 - lag]
        age = (self.tick - old[0]) * STEP
        foe, vel = old[1], (0.0, 0.0)
        if foe and prev[1]:
            vel = ((foe[0] - prev[1][0]) / STEP, (foe[1] - prev[1][1]) / STEP)
        threats = [(x + vx * age, y + vy * age, vx, vy, BULLET_R) for x, y, vx, vy in old[2]]
        threats += [(x + vx * age, y + vy * age, vx, vy, MOB_SHOT_R) for x, y, vx, vy in old[3]]
        return foe, vel, threats

    # ------------------------------------------------------------------ ход

    def act(self):
        """Решение на такт — с геометрией поля своей партии (2×2 — поле больше, duel/field.py)."""
        with field.use(getattr(self.match, "field", None)):
            action = self._act()
            burn = self.want_land_burn()
        buy, self.buy_next = getattr(self, "buy_next", None), None
        # покупка и «Жжение земли» — частью команды такта (попадают в повтор, как и всё остальное)
        return (*action, buy, None, None, burn, self.hawk_order())

    def hawk_order(self):
        """Свой ястреб далеко от соперника — послать к нему (не чаще раза в HAWK_ORDER_EVERY)."""
        now = self.match.match_time
        if now < getattr(self, "hawk_next", 0.0):
            return None
        me = self.match.player(self.pid)
        hawk = next((s for s in self.match.summons if s.alive and s.owner is me and s.kind == "hawk"), None)
        foe = self.perceived()[0] if self.seen else None
        if hawk is None or foe is None:
            return None
        if math.hypot(foe[0] - hawk.x, foe[1] - hawk.y) < HAWK_R * 0.6:
            return None
        self.hawk_next = now + HAWK_ORDER_EVERY
        return (round(foe[0], 1), round(foe[1], 1))

    def want_land_burn(self):
        """«Жжение земли»: готово, а враг стоит на нашей земле (или в общем центре) — включить; или сам ранен и
        стоит на своей земле — включить, чтобы лечиться."""
        m = self.match
        if self.mode != "play" or m is None:
            return False
        me = self.me()
        if me.dead_at is not None or me.land_burn > 0 or me.land_burn_cd > 0:
            return False
        if me.team in m.land_owners(zone_at(me.x, me.y)) and me.hp <= me.max_hp - 12:
            return True
        if "landswap" in me.effects:          # земли поменялись — жечь сразу, иначе обмен впустую
            return True
        return any(q.team != me.team and q.dead_at is None and not getattr(q, "out", False)
                   and me.team in m.land_owners(zone_at(q.x, q.y)) for q in m.players)

    def _act(self):
        """Решение на такт: (движение, выстрел, удар, ячейка, прицел, до курсора)."""
        slot, self.use_next = self.use_next, None
        if self.mode != "play" or self.match is None:
            return (0, 0), self.mode == "fire", False, slot, self.forward, None
        if self.match is not self.bound_to:           # новая партия — память заново
            self.reset_memory()
        me = self.me()
        self.tick += 1
        self.remember()
        if me.dead_at is not None:
            return (0, 0), False, False, None, None, None
        foe, foe_vel, threats = self.perceived()
        self.item_cd = max(0.0, self.item_cd - STEP)
        self.buy_cd = max(0.0, self.buy_cd - STEP)
        if self.buy_cd <= 0:
            self.buy_next = self.try_buy(me)
            if self.buy_next:
                self.buy_cd = 0.5
        self.think_left -= STEP
        if self.think_left <= 0:
            self.think_left = self.L["think"] * self.rng.uniform(0.8, 1.2)
            self.decide(me, foe, threats)
            if slot is None:
                slot, reach_override = self.choose_item(me, foe)
            else:
                reach_override = None
        else:
            reach_override = None
        aim, reach = self.aim_at(me, foe, foe_vel)
        if reach_override is not None:
            reach = reach_override
        self.foe_gap = max(0.0, getattr(self, "foe_gap", 0.0) - STEP)
        fire = self.shoot and self.target is not None and me.cooldown <= 0 and me.ammo > 0 and \
            self.foe_shot_ok(reach) and \
            abs(self.angle_diff(aim, me.aim)) < 0.25 and reach is not None and \
            reach < self.fire_dist(me)                # далеко — патроны не тратит
        melee = self.melee_ready(me)
        move = self.move if self.walk else (0, 0)
        if fire and self.target[0] in ("foe", "spot") and reach >= FOE_SHOT_NEAR:
            self.foe_gap = FOE_SHOT_GAP * self.rng.uniform(0.7, 1.3)
        return move, fire, melee, slot, aim, reach

    # ------------------------------------------------------------------ решения

    def style(self, me):
        return {**STYLES.get(me.hero, DEFAULT_STYLE), **STRATEGIES[self.strategy]}

    def choose(self, options):
        """Выбор дела: лучшее по оценке (прежнее — с прибавкой STICK); с «температурой» — случайно, но
        хорошее вероятнее (softmax): так ошибается человек — не «всегда третье», а «иногда не лучшее»."""
        scored = [(s + (STICK if g == self.goal else 0.0), g, d) for s, g, d in options]
        temp = self.L["temperature"]
        if temp <= 0 or len(scored) == 1:
            return max(scored, key=lambda o: o[0])
        top = max(s for s, _, _ in scored)
        weights = [math.exp((s - top) / temp) for s, _, _ in scored]
        return self.rng.choices(scored, weights)[0]

    def decide(self, me, foe, threats):
        """Раз в think секунд: рефлексы (уклониться, уйти с жгучей земли), иначе — какое дело выбрать из
        возможных (goal_options → pick_goal: у бота на правилах — по оценке, у ИИ-бота — сеть) и исполнить."""
        if self.reflex(me, foe, threats):
            return
        _, goal, data = self.pick_goal(self.goal_options(me, foe), me, foe)
        self.execute(me, foe, goal, data)

    def pick_goal(self, options, me, foe):
        return self.choose(options)

    def reflex(self, me, foe, threats):
        """Летит пуля — уйти с линии; жжёт земля (а не воруем пачку) — уйти домой; мало жизней и
        грызут мобы — отступить к дому и отстреливаться. True — сделано."""
        danger = self.threat_score(me.x, me.y, threats)
        if danger > 0.5:                              # летит — уйти с линии
            self.goal, self.move = "dodge", self.best_dodge(me, threats)
            self.pick_target(me, foe)
            return True
        stealing = self.goal == "steal" and self.steal_target(me, foe) is not None
        angry = [x for x in self.match.mobs if x.alive and x.zombie_of is None and x.target is me]
        low_mobs = len(angry) >= 2 and me.hp <= max(10, me.max_hp * 0.45)
        losing = self.level == "hard" and angry and self.mob_odds(me, angry) < 1.0   # хард: проигрышная драка — сразу
        if (low_mobs or losing or me.hp <= max(6, me.max_hp * 0.3)) and angry and not stealing \
                and not self.stand_ground(me, angry):
            self.goal = "retreat"                    # не стоять в толпе: домой (раненый — к фонтану), целясь в ближайшего
            self.move = self.step_toward(me, self.retreat_point(me), anywhere=True)
            self.pick_target(me, foe)
            return True
        if self.match.danger(me)[0] > 0 and not self.burning_ok(me) and not stealing:
            self.goal = "retreat"
            self.move = self.step_toward(me, self.home_point(me), anywhere=True)   # уйти — хоть через опасное
            self.pick_target(me, foe)
            return True
        return False

    def goal_options(self, me, foe):
        """Возможные сейчас дела: [(оценка бота на правилах, дело, данные)]. Не бывает пустым."""
        m = self.match
        st = self.style(me)
        steal = self.steal_target(me, foe)
        stealing = self.goal == "steal" and steal is not None
        low = me.hp <= max(8, me.max_hp * 0.3)
        options = []
        foe_p = self.foe()
        if foe is not None and "freeze" in foe_p.effects:      # соперник стоит — бить, пока не оттаял
            options.append((2.0, "punish", foe))
        home = self.ammo_home(me)
        if me.ammo < LOW_AMMO:                    # патронов нет — к себе: оттуда до любой пачки близко
            options.append((1.25 if me.ammo == 0 else 0.8, "home", home))
        art = self.nearest_safe(me, [(a.x, a.y) for a in m.artifacts], 560)
        if art:                                       # лут — главное: за артефактом идёт и издалека
            options.append((1.55 - math.hypot(art[0] - me.x, art[1] - me.y) / 900, "pickup", art))
        need = 1.0 - min(me.ammo, AMMO_PLENTY) / AMMO_PLENTY
        packs = [a for a in self.supply_spots(me, "ammo") if self.safe_spot(me, a.x, a.y)
                 and math.hypot(a.x - me.x, a.y - me.y) < 650]
        if packs:                                     # патроны: рядом — берёт всегда, далеко — когда мало
            a = min(packs, key=lambda a: math.hypot(a.x - me.x, a.y - me.y))
            d = math.hypot(a.x - me.x, a.y - me.y)
            score = max(0.9 + 1.3 * need - d / 1000, 1.5 if d < 160 else 0.0)
            if a.life < 4 and d / max(1.0, me.speed) < a.life:   # скоро пропадёт, а успеваем — не пропускать
                score += 0.3
            options.append((score, "ammo", (a.x, a.y)))
        mana_need = 1.0 - me.mana / max(1, me.max_mana)
        flasks = [a for a in self.supply_spots(me, "mana") if self.safe_spot(me, a.x, a.y)
                  and math.hypot(a.x - me.x, a.y - me.y) < 650]
        if flasks and mana_need > 0.3:                # мана с точки снабжения — когда её заметно не хватает
            a = min(flasks, key=lambda a: math.hypot(a.x - me.x, a.y - me.y))
            d = math.hypot(a.x - me.x, a.y - me.y)
            options.append((0.6 + 1.0 * mana_need - d / 1000, "ammo", (a.x, a.y)))
        money = self.nearest_money(me)
        if money:                                     # деньги с мобов — на них покупаются артефакты
            d = math.hypot(money[0] - me.x, money[1] - me.y)
            options.append((max(1.0, 1.55 - d / 900), "money", money))
        shop, value = self.best_shop(me)
        if shop is not None:                          # есть деньги и нужный товар — дойти до магазина
            d = math.hypot(shop.x - me.x, shop.y - me.y)
            options.append((1.15 + min(0.35, value * 0.1) - d / 1400, "shop", (shop, value)))
        if steal is not None:                         # пачка у самой границы на чужой земле — украсть
            options.append((1.05 + 1.0 * need + (STICK if stealing else 0.0), "steal", steal))
        if firm_loot := self.arena_loot(me):          # «Твёрдая почва» действует — бегом за лутом в арену
            options.append((1.9, "pickup", firm_loot))
        angry = [x for x in m.mobs if x.alive and x.zombie_of is None and x.target is me]
        # мобы — источник лута: бить и тех, что в арене (стреляет с безопасного места рядом)
        calm = [x for x in m.mobs if x.alive and x.zombie_of is None and x.target is None
                and math.hypot(x.x - me.x, x.y - me.y) < 560]
        if angry:
            if me.hp <= max(10, me.max_hp * 0.45) and len(angry) >= 2:   # окружили — домой, а не в толпу
                options.append((1.8, "home", home))
            else:
                options.append((1.3, "defend", min(angry, key=lambda x: math.hypot(x.x - me.x, x.y - me.y))))
        if calm:                                       # драки, которую не вытянуть, не начинать (с запасом)
            calm = [x for x in calm if self.mob_odds(me, [x] + angry) >= 2.5]
        if calm and me.ammo > FARM_AMMO:               # патронов мало — мобов не злит (на соперника нужнее)
            # чем больше мобов рядом, тем меньше желания начинать драку: промах заденет соседа
            farm_score = 0.6 + st["farm"] * 0.6 - 0.1 * max(0, len(calm) - 1)
            if me.hp <= max(10, me.max_hp * 0.45) and len(calm) >= 2:
                options.append((max(0.2, farm_score), "home", home))
            else:
                options.append((max(0.2, farm_score), "farm",
                                min(calm, key=lambda x: math.hypot(x.x - me.x, x.y - me.y))))
        if foe is not None:
            unarmed = me.ammo == 0 and math.hypot(foe[0] - me.x, foe[1] - me.y) > 160   # с пустыми руками — не лезет
            gap = me.level - foe_p.level              # далеко впереди по уровням — идти добивать, хоть к нему домой
            push = min(1.5, 0.25 * max(0, gap - 3))
            if self.level == "hard":                  # хард реализует преимущество: сильнее в дуэли — давит, слабее — не лезет
                odds = self.duel_odds(me, foe_p)
                push = max(push, min(1.2, 0.6 * (odds - 1.0))) if odds > 1.3 else push
                if odds >= 1.0 and foe_p.hp <= foe_p.max_hp * 0.35:
                    push += 0.5                       # соперник добит почти — догнать и закончить
                if odds < 0.7:
                    push -= 0.4
            options.append((0.5 + st["aggro"] * 0.7 + push - (0.5 if low else 0.0) - (0.8 if unarmed else 0.0),
                            "duel", foe))
        fountain = m.fountains().get(me.team)
        if fountain is not None and me.hp < me.max_hp:
            hurt = 1.0 - me.hp / me.max_hp               # ранен — к своему фонтану (лечение только там)
            healing = m.in_fountain(me) and self.goal == "home"
            if hurt >= 0.4 or (healing and hurt > 0.05):
                options.append((0.9 + 1.4 * hurt + (0.6 if healing else 0.0), "home", fountain))
        if not options:
            options.append((0.1, "home", self.home_point(me)))
        return options

    def execute(self, me, foe, goal, data):
        """Исполнить дело: куда идти и во что целиться."""
        st = self.style(me)
        if goal != self.goal:
            self.goal_since = self.match.match_time       # с какого времени этим делом занят (ИИ видит)
        self.goal = goal
        if goal in ("pickup", "ammo", "home", "money"):
            self.move = self.step_toward(me, data)
            self.pick_target(me, foe)
        elif goal == "shop":
            shop = data[0]
            if self.match.shop_for(me) is shop:
                self.move = (0, 0)                    # уже стоим на магазине — покупка идёт в _act
            elif math.hypot(shop.x - me.x, shop.y - me.y) < 90:     # рядом (магазин в углу) — напрямую, без сетки пути
                dx, dy = shop.x - me.x, shop.y - me.y
                self.move = ((dx > 2) - (dx < -2), (dy > 2) - (dy < -2))
            else:
                self.move = self.step_toward(me, (shop.x, shop.y), anywhere=True)
            self.pick_target(me, foe)
        elif goal == "steal":                         # за чужой пачкой — напрямик (обжечься немного можно)
            self.move = self.step_toward(me, data, anywhere=True)
            self.pick_target(me, foe)
        elif goal == "punish":
            self.target = ("foe",)
            d = math.hypot(foe[0] - me.x, foe[1] - me.y)
            self.move = self.step_toward(me, foe, anywhere=d < 260) if d > PUNISH_DIST else (0, 0)
        elif goal in ("farm", "defend"):
            self.target = ("mob", data)
            d = math.hypot(data.x - me.x, data.y - me.y)
            if goal == "defend" and me.ammo > 0 and not data.ranged and d < 170:
                self.move = self.step_toward(me, (2 * me.x - data.x, 2 * me.y - data.y))   # не подпускать: отходит
            else:
                want = 60 if (goal == "defend" and me.ammo == 0) else 260   # без патронов — вплотную, мечом
                self.move = self.step_toward(me, (data.x, data.y)) if d > want + 60 else self.strafe_move(me, data.x, data.y)
        else:
            self.target = ("foe",)
            spot = self.ambush_spot(me, foe)
            if spot is not None and self.rng.random() < 0.5:   # соперник без патронов идёт к пачке — бьём туда
                self.target = ("spot", spot)
            d = math.hypot(foe[0] - me.x, foe[1] - me.y)
            if d > st["range"] + 60:
                self.move = self.step_toward(me, foe)
            elif d < st["range"] - 80:
                self.move = self.step_toward(me, (2 * me.x - foe[0], 2 * me.y - foe[1]))
            else:
                self.move = self.strafe_move(me, foe[0], foe[1])
        if self.rng.random() < 0.15:
            self.strafe = -self.strafe                # иногда меняет сторону, как человек

    def pick_target(self, me, foe):
        """Во что стрелять, если основное дело — не бой: злой моб рядом, иначе соперник."""
        angry = [x for x in self.match.mobs if x.alive and x.zombie_of is None and x.target is me]
        if angry:
            self.target = ("mob", min(angry, key=lambda x: math.hypot(x.x - me.x, x.y - me.y)))
        elif foe is not None:
            self.target = ("foe",)
        else:
            self.target = None

    # ------------------------------------------------------------------ движение

    def can_outrun(self, me, mobs):
        """Убежать от погони выйдет: ближних рядом нет или маг заметно быстрее мобов (ботинки)."""
        melee = [x for x in mobs if not x.ranged and math.hypot(x.x - me.x, x.y - me.y) < 140]
        return not melee or me.speed >= MOB_SPEED * 1.2

    def stand_ground(self, me, mobs):
        """Злые мобы, жизней мало: драться, а не бежать? Бегство от ближних, которые не отстают, — смерть с
        хвостом; если патронов хватит и маг их переживёт — добить. Убежать можно — бежит, если драка не верная."""
        if me.ammo <= 0 or not mobs:
            return False
        need = sum(max(0, x.hp) for x in mobs) / max(0.1, 0.6 * stat_of(me, "damage"))
        if me.ammo < need:                            # патронов не хватит добить
            return False
        if self.level == "hard" and all(x.ranged for x in mobs):
            return True                               # от стрелка не убежать (бьёт издали и гонится) — добить, уворачиваясь
        odds = self.mob_odds(me, mobs)
        return odds >= (2.0 if self.can_outrun(me, mobs) else 1.1)

    def duel_odds(self, me, foe_p):
        """Дуэль один на один: во сколько раз дольше маг продержится, чем будет убивать соперника (>1 — выигрывает).
        Грубо — по урону, частоте выстрелов и жизням (касты и артефакты не учтены, кроме щита)."""
        mine = stat_of(me, "damage") / max(0.05, stat_of(me, "shot_cd"))
        his = stat_of(foe_p, "damage") / max(0.05, stat_of(foe_p, "shot_cd"))
        my_hp = me.hp + (me.shield_hits if "shield" in me.effects else 0)
        his_hp = foe_p.hp + (foe_p.shield_hits if "shield" in foe_p.effects else 0)
        return (my_hp / max(0.1, his)) / max(0.1, his_hp / max(0.1, mine))

    def mob_odds(self, me, mobs):
        """Драка с этими мобами: во сколько раз дольше маг продержится, чем будет их убивать (>1 — выигрывает).
        Грубо: попадает 60 % выстрелов; мобы бьют раз в MOB_HIT_COOLDOWN; щит и зомби не учитываются."""
        if not mobs:
            return 9.0
        dps = 0.6 * stat_of(me, "damage") / max(0.05, stat_of(me, "shot_cd"))
        kill = sum(max(0, x.hp) for x in mobs) / max(0.1, dps)
        hurt = sum(getattr(x, "damage", 1) for x in mobs) / MOB_HIT_COOLDOWN
        foe = self.match.other(me)                   # соперник рядом стреляет туда же — драка тяжелее
        if foe is not None and foe.dead_at is None and math.hypot(foe.x - me.x, foe.y - me.y) < 420:
            hurt += 0.4 * stat_of(foe, "damage") / max(0.05, stat_of(foe, "shot_cd"))
        return (me.hp / max(0.1, hurt)) / max(0.1, kill)

    def burning_ok(self, me):
        """Жжёт, а уходить не надо: тропа, твёрдая почва в арене; хард — так прокачан, что жжение ему нипочём."""
        if "icewalk" in me.effects or ("firmground" in me.effects and zone_at(me.x, me.y) == "arena"):
            return True
        return self.shrugs_burn(me) if self.level == "hard" else self.land_tolerable(me)

    def shrugs_burn(self, me):
        """Полное «Жжение» (LAND_BURN_TIME с) отнимет меньше трети жизней — можно не бегать."""
        rate = FOE_LAND_DPS * LAND_DAMAGE * self.match.land_factor(me)
        return rate * LAND_BURN_TIME <= me.hp / 3

    def land_open(self, me, zone):
        """Хард: на чужую землю — пока её «Жжение» на перезарядке (успеть туда и обратно) и жизней хватает."""
        if self.shrugs_burn(me):
            return True
        owners = [q for q in self.match.players if q.team == zone and q.dead_at is None]
        if any(q.land_burn > 0 for q in owners):
            return False
        return all(q.land_burn_cd >= BURN_RETURN for q in owners) and me.hp >= me.max_hp * 0.5

    def land_tolerable(self, me):
        """Прокачан: жжение чужой земли (ослабленное уровнем) терпимо — жизней хватит секунд на LAND_TOLERATE."""
        rate = FOE_LAND_DPS * LAND_DAMAGE * self.match.land_factor(me)
        return rate <= 0 or me.hp >= LAND_TOLERATE * rate

    def safe_spot(self, me, x, y):
        """Можно ли туда идти: своя земля и нейтральная полоса — да; арена и чужая земля — только под защитой."""
        z = zone_at(x, y)
        if z in (me.team, "neutral", "mixed"):
            return True
        if z == "arena":
            return "firmground" in me.effects or "icewalk" in me.effects    # тропа: арена — как своя земля
        if "icewalk" in me.effects:
            return True
        return self.land_open(me, z) if self.level == "hard" else self.land_tolerable(me)

    def retreat_point(self, me):
        """Куда отступать: раненый хард — к своему фонтану (там лечат), если он не сильно дальше дома."""
        home = self.home_point(me)
        if self.level != "hard" or me.hp >= me.max_hp * 0.6:
            return home
        spot = self.match.fountains().get(me.team)
        if spot is None:
            return home
        if math.hypot(spot[0] - me.x, spot[1] - me.y) <= math.hypot(home[0] - me.x, home[1] - me.y) + 220:
            return spot
        return home

    def home_point(self, me):
        """Безопасная точка: середина своей земли на своей высоте."""
        x = me.land[0] + (me.land[1] - me.land[0]) * (0.3 if me.dir > 0 else 0.7)
        return x, max(TOP + 40, min(F().bottom - 40, me.y))

    @staticmethod
    def hot_for(me, x, y):
        """Жжёт ли там мага без «Ледяной тропы»: чужая земля, арена (если нет твёрдой почвы)."""
        z = zone_at(x, y)
        return (z == "arena" and "firmground" not in me.effects) or z not in (me.team, "neutral", "mixed", "arena")

    def wants_hot_ground(self, me, foe):
        """Есть ли зачем на жгучую землю: соперник, деньги или артефакт рядом."""
        if foe is not None and math.hypot(foe[0] - me.x, foe[1] - me.y) < 520 and self.hot_for(me, *foe):
            return True
        points = [(a.x, a.y) for a in self.match.artifacts] + [(c.x, c.y) for c in self.match.money]
        return any(self.hot_for(me, x, y) and math.hypot(x - me.x, y - me.y) < 400 for x, y in points)

    def arena_money(self, me):
        """Деньги в арене мобов не дальше ARENA_LOOT_RANGE."""
        return [c for c in self.match.money if zone_at(c.x, c.y) == "arena"
                and math.hypot(c.x - me.x, c.y - me.y) < ARENA_LOOT_RANGE]

    def arena_loot(self, me):
        """Под «Твёрдой почвой» — ближайшие деньги в арене (или None)."""
        if "firmground" not in me.effects:
            return None
        coins = self.arena_money(me)
        c = min(coins, key=lambda c: math.hypot(c.x - me.x, c.y - me.y)) if coins else None
        return (c.x, c.y) if c else None

    def nearest_money(self, me, limit=700):
        """Ближайшие деньги, до которых можно безопасно дойти."""
        return self.nearest_safe(me, [(c.x, c.y) for c in self.match.money if c.life > 0.3], limit)

    def shop_want(self, me, shop):
        """Что из этого магазина бот хочет и может купить прямо сейчас."""
        if me.money <= 0:
            return []
        have = {k for k in me.inventory.kinds() if k} | set(me.inventory.queue)
        out = []
        for kind in self.match.shop_stock(shop):
            if kind in have or (self.match.level_gate and me.level < need_level(kind)):
                continue
            if is_cast(kind) and self.match.team_has_cast(me, kind):
                continue                      # уже у нас или у напарника
            if is_cast(kind) and shop.kind in ("blue", "red") and shop.kind != me.team:
                continue                          # касты — только в своём магазине
            if kind == "heal" and me.hp > me.max_hp - 8:
                continue                          # расходники — когда нужны
            if kind == "mana" and me.mana > me.max_mana * 0.5:
                continue
            if kind == "charges" and me.ammo >= 20:
                continue
            if kind in GEAR_ITEMS:
                if me.inventory.gear.count(kind) >= GEAR_STACK:
                    continue
            elif not self.match.can_carry(me, kind):
                continue
            price = item_price(kind, me.inventory.gear)
            if price is not None and price <= me.money:
                out.append(kind)
        return out

    @staticmethod
    def item_value(me, shop, kind):
        """Насколько боту нужен товар: своя земля важнее чужой, снаряжение — всегда полезно."""
        if kind in GEAR_ITEMS:
            return 2.6
        if shop.kind == me.team:
            return 3.0
        if shop.kind in ("neutral_tl", "neutral_br"):
            return 2.0
        return 1.4

    def best_shop(self, me):
        """Лучший магазин, где есть желанный и доступный товар: (Shop, ценность) или (None, 0)."""
        best, best_score = None, 0.0
        for shop in self.match.shops:
            want = self.shop_want(me, shop)
            if not want:
                continue
            value = max(self.buy_value(me, shop, kind) for kind in want)
            d = math.hypot(shop.x - me.x, shop.y - me.y)
            score = value - d / 1400
            if best is None or score > best_score:
                best, best_score = shop, score
        return best, max(0.0, best_score)

    def try_buy(self, me):
        """Стоим на магазине — что купить (самый нужный товар из ассортимента) или None. Покупает матч — по
        команде такта (Command.buy), как и у людей."""
        shop = self.match.shop_for(me)
        if shop is None:
            return None
        want = self.shop_want(me, shop)
        if not want:
            return None
        return max(want, key=lambda k: self.buy_value(me, shop, k))

    def buy_value(self, me, shop, kind):
        """Ценность товара + свой вкус бота (случайный на партию): касты одной цены берутся разные, а не первые
        по списку — и в партиях встречаются все касты героя (ИИ учится на всех)."""
        taste = getattr(self, "_taste", None)
        if taste is None:
            taste = self._taste = {}
        if kind not in taste:
            taste[kind] = self.rng.random() * 0.4 if is_cast(kind) else 0.0
        return self.item_value(me, shop, kind) + taste[kind]

    def steal_target(self, me, foe):
        """Пачка на чужой земле у самой границы (не глубже STEAL_DEPTH), путь — не через арену, соперник не рядом,
        жизней хватает: её можно украсть. (x, y) или None."""
        if me.hp <= STEAL_HP:
            return None
        foe_zone = self.match.foe_zone_of(me)
        best = None
        for a in self.match.ammo_packs:
            if a.life <= 0.5 or zone_at(a.x, a.y) != foe_zone or getattr(a, "team", None) not in (None, me.team):
                continue
            depth = abs(a.x - F().arena[0]) - F().neutral_half
            if depth > STEAL_DEPTH or in_arena((a.x + me.x) / 2, (a.y + me.y) / 2, 0):
                continue
            if foe is not None and math.hypot(foe[0] - a.x, foe[1] - a.y) < 130:
                continue
            d = math.hypot(a.x - me.x, a.y - me.y)
            if d < 420 and (best is None or d < best[0]):
                best = (d, (a.x, a.y))
        return best[1] if best else None

    def ambush_spot(self, me, foe):
        """У соперника кончаются патроны, а рядом с ним пачка — он пойдёт за ней: точка, куда стрелять."""
        if foe is None or self.foe().ammo >= AMBUSH_FOE_AMMO or me.ammo < LOW_AMMO:
            return None
        near = [a for a in self.match.ammo_packs if a.life > 0.5
                and math.hypot(a.x - foe[0], a.y - foe[1]) < 260 and math.hypot(a.x - me.x, a.y - me.y) < FIRE_DIST]
        a = min(near, key=lambda a: math.hypot(a.x - foe[0], a.y - foe[1])) if near else None
        return (a.x, a.y) if a else None

    def ammo_home(self, me):
        """Куда идти без патронов: к своему фонтану — там своя маленькая пачка (и лечение)."""
        spot = self.match.fountains().get(me.team)
        if spot is not None:
            return spot
        x = (me.land[0] + me.land[1]) / 2
        return x, (TOP + F().bottom) / 2

    def supply_spots(self, me, kind):
        """Пачки kind, которые маг может взять, и точки, где пачка появится, пока он дойдёт ((x, y, life))."""
        out = [a for a in self.match.ammo_packs if a.life > 0 and getattr(a, "kind", "ammo") == kind
               and getattr(a, "team", None) in (None, me.team)]
        for s in getattr(self.match, "supply", ()):
            if s.kind != kind or s.team not in (None, me.team) or s.pack is not None:
                continue
            travel = math.hypot(s.x - me.x, s.y - me.y) / max(1.0, me.speed)
            if s.timer <= travel + 0.5:              # успеет к появлению — идти заранее
                out.append(SimpleNamespace(x=s.x, y=s.y, life=99.0))
        return out

    def nearest_safe(self, me, points, limit):
        ok = [p for p in points if self.safe_spot(me, *p) and math.hypot(p[0] - me.x, p[1] - me.y) < limit]
        return min(ok, key=lambda p: math.hypot(p[0] - me.x, p[1] - me.y)) if ok else None

    def step_toward(self, me, point, anywhere=False):
        """Из 8 направлений — ближайшее к цели, не ведущее на опасную землю (anywhere — любое, в пределах поля).
        Хард обходит спокойных мобов: шаг в их обзор — с штрафом (злить лагерь по дороге — гибель с хвостом)."""
        point = self.route(me, point)
        camps = self.calm_camps(me, point) if not self.match.danger(me)[0] else []   # жжёт — не до обходов
        here = self.camp_penalty(me.x, me.y, camps)
        best, best_d = (0, 0), math.hypot(point[0] - me.x, point[1] - me.y) + here
        for dx, dy in DIRS:
            k = 0.7071 if dx and dy else 1.0
            nx, ny = me.x + dx * k * 40, me.y + dy * k * 40
            if not (self.in_field(me, nx, ny) if anywhere else self.walkable(me, nx, ny)):
                continue
            d = math.hypot(point[0] - nx, point[1] - ny) + self.camp_penalty(nx, ny, camps)
            if d < best_d - 1:
                best, best_d = (dx, dy), d
        if best == (0, 0) and camps:                  # обход упёрся (лагерь прямо на пути) — идти как есть
            return self.step_toward_plain(me, point, anywhere)
        return best

    def route(self, me, point):
        """Хард обходит препятствия: прямо не пройти — к ближайшей видимой точке пути по сетке (как мобы)."""
        if self.level != "hard" or not hasattr(self.match, "nav_point"):
            return point
        if self.match.body_free(me, *point):
            return point
        body = self.__dict__.get("_nav_body")
        if body is None:
            body = self._nav_body = SimpleNamespace(x=0.0, y=0.0, radius=0.0, nav_path=None, nav_sig=None,
                                                    nav_goal=None, nav_at=-1e9)
        body.x, body.y, body.radius = me.x, me.y, me.radius
        return self.match.nav_point(body, *point)

    def step_toward_plain(self, me, point, anywhere=False):
        best, best_d = (0, 0), math.hypot(point[0] - me.x, point[1] - me.y)
        for dx, dy in DIRS:
            k = 0.7071 if dx and dy else 1.0
            nx, ny = me.x + dx * k * 40, me.y + dy * k * 40
            if not (self.in_field(me, nx, ny) if anywhere else self.walkable(me, nx, ny)):
                continue
            d = math.hypot(point[0] - nx, point[1] - ny)
            if d < best_d - 1:
                best, best_d = (dx, dy), d
        return best

    def calm_camps(self, me, point):
        """Спокойные мобы, чей обзор стоит обходить (только хард; не тот, к кому идём, — не цель пути)."""
        if self.level != "hard" or self.goal in ("farm", "defend"):
            return []
        out = []
        for x in self.match.mobs:
            if not x.alive or x.target is not None or x.zombie_of is not None:
                continue
            if math.hypot(x.x - point[0], x.y - point[1]) < 40:      # идём к самому мобу — не обходить
                continue
            if math.hypot(x.x - me.x, x.y - me.y) > 260:
                continue
            sight = (MOB_AGGRO_R_RANGED if x.ranged else MOB_AGGRO_R) + me.radius + CAMP_MARGIN
            out.append((x.x, x.y, sight))
        return out

    @staticmethod
    def camp_penalty(x, y, camps):
        """Штраф точке за обзор спокойных мобов: чем глубже, тем больше."""
        pen = 0.0
        for cx, cy, r in camps:
            d = math.hypot(x - cx, y - cy)
            if d < r:
                pen += 400 + 6 * (r - d)
        return pen

    def strafe_move(self, me, tx, ty):
        """Боком к цели (не стоять мишенью), в выбранную сторону; упёрся — в другую."""
        ax, ay = tx - me.x, ty - me.y
        d = math.hypot(ax, ay) or 1.0
        px, py = -ay / d * self.strafe, ax / d * self.strafe
        dx = 0 if abs(px) < 0.38 else (1 if px > 0 else -1)
        dy = 0 if abs(py) < 0.38 else (1 if py > 0 else -1)
        if not self.walkable(me, me.x + dx * 40, me.y + dy * 40):
            self.strafe = -self.strafe
            dx, dy = -dx, -dy
            if not self.walkable(me, me.x + dx * 40, me.y + dy * 40):
                return 0, 0                           # и там нельзя — стоит
        return dx, dy

    @staticmethod
    def in_field(me, x, y):
        r = me.radius
        return r < x < F().width - r and TOP + r < y < F().bottom - r

    def walkable(self, me, x, y):
        return self.in_field(me, x, y) and self.safe_spot(me, x, y)

    # ------------------------------------------------------------------ уклонение

    def threat_score(self, x, y, threats, horizon=None):
        """Насколько опасно стоять в (x, y): пули, что пройдут рядом в ближайшие horizon секунд."""
        horizon = self.L["dodge_horizon"] if horizon is None else horizon
        r = self.me().radius + 6
        score = 0.0
        for tx, ty, vx, vy, tr in threats:
            v2 = vx * vx + vy * vy
            if v2 < 1:
                continue
            t = max(0.0, ((x - tx) * vx + (y - ty) * vy) / v2)
            if t > horizon:
                continue
            cx, cy = tx + vx * t, ty + vy * t
            if math.hypot(cx - x, cy - y) < r + tr:
                score += 1.0 - t / horizon * 0.5
        return score

    def best_dodge(self, me, threats):
        """Куда шагнуть, чтобы угроз было меньше всего (через полсекунды пути), не на опасную землю."""
        best, best_s = (0, 0), self.threat_score(me.x, me.y, threats)
        step = me.speed * 0.3
        for dx, dy in DIRS:
            k = 0.7071 if dx and dy else 1.0
            nx, ny = me.x + dx * k * step, me.y + dy * k * step
            if not self.walkable(me, nx, ny):
                continue
            s = self.threat_score(nx, ny, threats) + self.rng.random() * 0.05
            if s < best_s:
                best, best_s = (dx, dy), s
        return best

    # ------------------------------------------------------------------ прицел, выстрел, удар

    @staticmethod
    def angle_diff(a, b):
        return (a - b + math.pi) % (2 * math.pi) - math.pi

    def aim_at(self, me, foe, foe_vel):
        """Прицел на цель с упреждением и человеческим разбросом; поворот — не мгновенный. И «до курсора»."""
        tx = ty = None
        if self.target and self.target[0] == "foe" and foe is not None:
            d = math.hypot(foe[0] - me.x, foe[1] - me.y)
            t = d / BULLET_SPEED
            tx, ty = foe[0] + foe_vel[0] * t, foe[1] + foe_vel[1] * t
        elif self.target and self.target[0] == "spot":
            tx, ty = self.target[1]
            if not any(a.life > 0 and abs(a.x - tx) < 1 and abs(a.y - ty) < 1 for a in self.match.ammo_packs):
                self.target = ("foe",)                # пачку забрали — снова по сопернику
                tx = ty = None
        elif self.target and self.target[0] == "mob":
            mob = self.target[1]
            if mob.alive:
                tx, ty = mob.x, mob.y
            else:
                self.target = None
        if tx is None:
            want = self.forward
            reach = None
        else:
            ox, oy = (me.mirage_x, me.mirage_y) if "mirage" in me.effects else (me.x, me.y)   # «Мираж»: стреляет копия
            want = math.atan2(ty - oy, tx - ox)
            reach = math.hypot(tx - ox, ty - oy)
        if self.aim is None:
            self.aim = me.aim
        if self.think_left >= self.L["think"] * 0.75:     # при каждом решении — новый разброс руки
            # По стоящей цели рука почти не дрожит; по движущейся — обычный человеческий разброс.
            speed = math.hypot(*foe_vel) if self.target and self.target[0] == "foe" and foe_vel else 0.0
            moving = min(1.0, speed / 140.0)
            self.jitter = self.rng.gauss(0, self.L["aim_sigma"] * (0.15 + 0.85 * moving))
        want += getattr(self, "jitter", 0.0)
        turn = self.L["turn"] * STEP
        self.aim += max(-turn, min(turn, self.angle_diff(want, self.aim)))
        return self.aim, reach

    def foe_shot_ok(self, reach):
        """Дальний выстрел по сопернику — с паузой FOE_SHOT_GAP (кроме замороженного); вблизи и по мобам — сразу."""
        if not (self.target and self.target[0] in ("foe", "spot")) or reach is None or reach < FOE_SHOT_NEAR \
                or "freeze" in self.foe().effects:
            return True
        return self.foe_gap <= 0

    def fire_dist(self, me):
        """Дальше этого не стреляет: патронов мало — подпускает ближе (издалека пуля — мимо: от неё уходят);
        по замороженному — с любой дистанции боя (он не увернётся)."""
        if "freeze" in self.foe().effects and self.target and self.target[0] == "foe":
            return FIRE_DIST
        return min(FIRE_DIST, FIRE_DIST_LOW + FIRE_PER_AMMO * me.ammo)

    def melee_ready(self, me):
        """Вблизи — меч: соперник или злой моб у самого мага."""
        if me.melee_cd > 0:
            return False
        reach = me.radius + stat_of(me, "melee_range") + 12
        foe = self.foe()
        if foe.dead_at is None and "invisible" not in foe.effects and \
                math.hypot(foe.x - me.x, foe.y - me.y) < reach + foe.radius:
            return True
        return any(x.alive and x.zombie_of is not me and math.hypot(x.x - me.x, x.y - me.y) < reach + x.radius
                   for x in self.match.mobs)

    # ------------------------------------------------------------------ артефакты

    def choose_item(self, me, foe):
        """Ячейка, которую применить сейчас (или None), и «до курсора» для заклинаний на область."""
        ready = self.ready_items(me, foe)
        if not ready or self.rng.random() > self.L["items"]:
            return None, None
        return self.use_slot(me, foe, *ready[0])

    def ready_items(self, me, foe):
        """Ячейки, которые правила считают уместным применить сейчас: [(ячейка, «до курсора»)] (без действия)."""
        if self.item_cd > 0 or "noitems" in me.effects or me.stunned or me.busy:
            return []
        under_fire = any(b.alive and b.owner.team != me.team and math.hypot(b.x - me.x, b.y - me.y) < CAST_DANGER
                         for b in self.match.bullets)
        ready = []
        fd = math.hypot(foe[0] - me.x, foe[1] - me.y) if foe else 1e9
        fight = fd < 520 or any(x.target is me for x in self.match.mobs if x.alive)
        bad = [e for e in me.effects if e in BAD_EFFECTS]
        angry = [x for x in self.match.mobs if x.alive and x.target is me and x.zombie_of is None]
        near_mobs = [x for x in self.match.mobs if x.alive and x.zombie_of is None
                     and math.hypot(x.x - me.x, x.y - me.y) < ZOMBIE_RADIUS]
        own_land = me.team in self.match.land_owners(zone_at(me.x, me.y))
        self.cast_at = {}                      # ячейка → точка каста по мобам (use_slot целится туда)
        mob_fight = bool(angry) and (len(angry) >= 2 or me.hp < me.max_hp * 0.6 or self.mob_odds(me, angry) < 1.5)
        for i, slot in enumerate(me.inventory.slots):
            kind = slot.kind
            if kind is None or me.inventory.cooldown(kind) > 0:
                continue
            if is_cast(kind):                 # мана: хватает ли; вне своей земли — держать запас
                left = me.mana - mana_cost(kind)
                if left < 0 or (not own_land and left < BOT_MANA_RESERVE and fd > 200):
                    continue
            cast, _, _, interrupt, _ = cast_spec(kind)
            if cast > 0 and "damage" in interrupt and under_fire:
                continue                  # каст собьют пули — не начинать
            reach = None
            ok = False
            if kind == "heal":
                ok = me.hp <= me.max_hp - 8
            elif kind == "cleanse":
                ok = bool(bad)
            elif kind == "immune":
                ok = bool(bad) or (fight and fd < 400)
            elif kind == "mobpeace":
                ok = len(angry) >= 2
            elif kind == "mobswap":
                ok = len(angry) >= 1 and foe is not None
            elif kind == "zombies":
                ok = len(near_mobs) >= 1
            elif kind in ("firering", "acidrain"):
                ok = foe is not None and fd < (FIRE_RING_RANGE if kind == "firering" else ACID_RANGE) + 40
                reach = fd
            elif kind == "wall":
                ok = foe is not None and fd < 600 and self.threat_score(me.x, me.y, self.perceived()[2], 1.0) > 0
                reach = min(WALL_RANGE, max(90, fd * 0.4))
            elif kind == "firmground":            # «Твёрдая почва» — за деньгами в арену мобов
                ok = bool(self.arena_money(me)) and "firmground" not in me.effects
            elif kind == "icewalk":               # тропа — чтобы зайти туда, где жжёт: к сопернику или артефакту
                ok = self.wants_hot_ground(me, foe)
            elif kind == "foe_freeze":            # заморозка: добить самому, отдать мобам или остановить натиск
                foe_p = self.foe()
                mobs_on_foe = any(x.alive and x.target is foe_p and math.hypot(x.x - foe[0], x.y - foe[1]) < 220
                                  for x in self.match.mobs) if foe else False
                ok = foe is not None and ((fd < 280 and me.ammo >= 4) or fd < 140 or
                                          (fd < 420 and mobs_on_foe) or ("bear" in foe_p.effects and fd < 300))
            elif kind == "rocket":                # ракета — под соперника (летит к точке, не дальше ROCKET_RANGE)
                ok = foe is not None and fd < ROCKET_RANGE
                reach = fd
            elif kind == "smoke":                 # дым — на себя: побит или под огнём вблизи
                ok = fight and (me.hp <= me.max_hp * 0.5 or (under_fire and fd < 320))
                reach = 0
            elif kind == "ash":                   # «Из пепла» — когда почти убили
                ok = fight and me.hp <= me.max_hp * 0.35
            elif kind == "firewings":             # крылья: побит — улететь; цел и соперник рядом — пролететь сквозь
                ok = foe is not None and (me.hp <= me.max_hp * 0.4 and fd < 400 or fd < 170)
            elif kind == "static":                # «Статика» — когда соперник рядом и стреляет
                ok = foe is not None and fd < 380 and (under_fire or fd < 260)
            elif kind == "trial":                 # «Испытание»: цел — рывок с ударом; побит — к мобу подальше от врага
                ok = (foe is not None and fd < TRIAL_RANGE - 20 and me.hp > me.max_hp * 0.35) or \
                    (me.hp <= me.max_hp * 0.35 and self.trial_escape(me, foe) is not None)
                esc = None if me.hp > me.max_hp * 0.35 else self.trial_escape(me, foe)
                reach = fd if esc is None else esc[1]            # «курсор» — на цели
            elif kind == "mirage":                # «Мираж» — в бою, когда достаётся
                ok = foe is not None and fd < 450
            elif kind == "foe_noitems":           # «Обнуление» — соперник рядом, метки ещё нет
                ok = foe is not None and fd < 420 and "nullified" not in self.foe().effects
            elif kind == "bulletvortex":          # «Вихрь пуль» — в перестрелке: щит из своих пуль
                ok = fight and me.ammo >= 6 and (under_fire or fd < 320)
            elif kind == "haze":                  # «Попутный ветер» — на соперника: свои пули быстрее, его — вязнут
                ok = foe is not None and fd < 450
            elif kind == "spellsteal":            # «Воровство» — есть что украсть
                ok = self.match.steal_kind(me) is not None
            elif kind == "hawk":                  # «Ястреб» — над соперником
                ok = foe is not None and fd < HAWK_RANGE and not any(
                    s.owner is me and s.kind == "hawk" for s in self.match.summons)
                reach = fd
            elif kind == "anchor":                # «Воздушная петля» — точка на соперника
                ok = foe is not None and fd < TETHER_RANGE
                reach = fd
            elif kind == "napalm":                # Напалм — когда в арене есть мобы
                ok = any(x.alive for x in self.match.mobs) and me.level >= 1
            elif kind in ARTIFACTS and ARTIFACTS[kind].bot == "farm":
                ok = any(x.alive for x in self.match.mobs)
            elif kind == "landswap":              # без «Жжения» обмен бесполезен: только когда оно горит или готово
                burn_ok = me.land_burn > 0 or me.land_burn_cd <= 0
                ok = burn_ok and foe is not None and zone_at(*foe) == self.foe().team   # соперник у себя — земля станет чужой
            elif kind in FOE_TARGETED:
                ok = foe is not None and fd < 420
            elif kind in SELF_COMBAT:
                ok = fight and (kind != "bear" or fd < 260)
            elif ITEMS.get(kind, ("self",))[0] == "gear":
                ok = False
            else:
                ok = fight
            if not ok and mob_fight and kind in MOB_CASTS:   # нет повода по сопернику — по мобам, что гонятся
                spot = self.mob_cast_spot(me, kind, angry)
                if spot is not None:
                    ok, reach = True, math.hypot(spot[0] - me.x, spot[1] - me.y)
                    self.cast_at[i] = spot
            if ok:
                ready.append((i, reach))
        if "nullified" in me.effects and ready:   # «Обнуление» на нас: сбросить самый дешёвый каст
            kinds = me.inventory.slots
            ready = [min(ready, key=lambda r: mana_cost(kinds[r[0]].kind) if is_cast(kinds[r[0]].kind) else 0)]
        return ready

    def mob_cast_spot(self, me, kind, angry):
        """Куда колдовать по мобам, что гонятся: круг и кислота — в середину пачки, ракета и ястреб —
        в ближайшего, заморозка — на себя (морозит погоню вокруг). None — некуда."""
        if kind == "foe_freeze":
            return (me.x, me.y) if self.match.freeze_targets(me) else None
        if kind == "hawk" and any(s.alive and s.owner is me and s.kind == "hawk" for s in self.match.summons):
            return None
        limit = {"firering": FIRE_RING_RANGE, "acidrain": ACID_RANGE, "rocket": ROCKET_RANGE, "hawk": HAWK_RANGE}[kind]
        near = [x for x in angry if math.hypot(x.x - me.x, x.y - me.y) < limit]
        if not near:
            return None
        if kind in ("firering", "acidrain"):
            melee = [x for x in near if not x.ranged] or near
            return (sum(x.x for x in melee) / len(melee), sum(x.y for x in melee) / len(melee))
        x = min(near, key=lambda u: math.hypot(u.x - me.x, u.y - me.y))
        return (x.x, x.y)

    def trial_escape(self, me, foe):
        """(угол, расстояние) до моба для рывка «Испытания» — что дальше всех от соперника (и дальше нас от него), или None."""
        best, best_d = None, None
        for x in self.match.mobs:
            if not x.alive or (x.zombie_of is not None and x.zombie_of.team == me.team):
                continue
            if math.hypot(x.x - me.x, x.y - me.y) > TRIAL_RANGE:
                continue
            d = math.hypot(x.x - foe[0], x.y - foe[1]) if foe else 0.0
            if foe and d <= math.hypot(me.x - foe[0], me.y - foe[1]):
                continue
            if best is None or d > best_d:
                best, best_d = x, d
        return None if best is None else (math.atan2(best.y - me.y, best.x - me.x), math.hypot(best.x - me.x, best.y - me.y))

    def usable_slots(self, me):
        """Ячейки, которые сейчас можно применить вообще (не пусто, не снаряжение, нет запрета и паузы)."""
        if self.item_cd > 0 or "noitems" in me.effects or me.stunned:
            return []
        return [i for i, slot in enumerate(me.inventory.slots)
                if slot.kind is not None and ITEMS.get(slot.kind, ("self",))[0] != "gear"
                and me.inventory.cooldown(slot.kind) <= 0
                and (not is_cast(slot.kind) or me.mana >= mana_cost(slot.kind))]

    def use_slot(self, me, foe, slot, reach=None):
        """Применить ячейку: пауза перед следующим (как человек); заклинание на область — «до курсора» в соперника."""
        self.item_cd = 1.0
        kind = me.inventory.slots[slot].kind
        spot = getattr(self, "cast_at", {}).get(slot)
        if spot is not None:                      # каст по мобам — туда, куда выбрал ready_items
            self.aim = me.aim = math.atan2(spot[1] - me.y, spot[0] - me.x)
            return slot, math.hypot(spot[0] - me.x, spot[1] - me.y)
        if reach is None:
            reach = self.item_reach(kind, me, foe)
        if reach is not None and foe is not None:
            self.aim = math.atan2(foe[1] - me.y, foe[0] - me.x)
        if kind == "trial" and me.hp <= me.max_hp * 0.35:     # побит — рывок к мобу прочь от соперника
            esc = self.trial_escape(me, foe)
            if esc is not None:
                self.aim = me.aim = esc[0]
                me.reach = esc[1]
        elif kind == "trial" and foe is not None:
            self.aim = me.aim = math.atan2(foe[1] - me.y, foe[0] - me.x)
            me.reach = math.hypot(foe[0] - me.x, foe[1] - me.y)
        if kind == "firewings" and foe is not None:   # полёт — по прицелу: побит — от соперника, иначе — сквозь него
            to_foe = math.atan2(foe[1] - me.y, foe[0] - me.x)
            self.aim = to_foe + math.pi if me.hp <= me.max_hp * 0.4 else to_foe
            me.aim = self.aim
        return slot, reach

    def item_reach(self, kind, me, foe):
        """Куда ставить заклинание на область (огненный круг — под соперника, зеркало — между)."""
        if foe is None:
            return None
        fd = math.hypot(foe[0] - me.x, foe[1] - me.y)
        if kind in ("firering", "lasso", "acidrain", "rocket"):   # область — под соперника
            return fd
        if kind == "smoke":                             # дым — на себя
            return 0
        if kind == "wall":
            return min(WALL_RANGE, max(90, fd * 0.4))
        return None


def bot_for(match, pid, level="normal", seed=7):
    """Бот-соперник для игры: на правилах (SmartBot)."""
    return SmartBot(match, pid, level, seed)


__all__ = ["SmartBot", "LEVELS", "LEVEL_NAMES", "STYLES", "bot_for"]


def pick_hero(me, foe, candidates):
    """Герой следующей фракции по таймингу: отстаёт — early, впереди — carry, иначе mid."""
    from .heroes import HERO_TIMING
    if not candidates:
        return None

    def role(h):
        return HERO_TIMING.get(h)
    if foe is not None:
        behind = me.level < foe.level or me.lives < foe.lives
        ahead = me.level > foe.level and getattr(me, "money", 0) >= getattr(foe, "money", 0)
    else:
        behind = ahead = False
    want = "early" if behind else "carry" if ahead else "mid"
    for h in candidates:
        if role(h) == want:
            return h
    return candidates[0]
