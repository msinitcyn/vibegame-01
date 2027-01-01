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

from .config import CELL_COLS, POTION_STACK
from .config.bots import (  # noqa: F401 — LEVELS, STYLES, STRATEGIES… берут отсюда и другие модули
    AMBUSH_FOE_AMMO, AMMO_PLENTY, BOT_CAST, BOT_DIST, BOT_HP, BOT_MANA_RESERVE, BOT_MOVE, BOT_ODDS,
    BOT_CAST_PREFER, BOT_SCORE, BOT_SHOP, BURN_RETURN, CAMP_MARGIN, CAST_DANGER, CELL_DOOR, DEFAULT_STYLE, ESCAPE_REACH, FARM_AMMO,
    FIRE_DIST, FIRE_DIST_LOW, FIRE_PER_AMMO, FOE_SHOT_GAP, FOE_SHOT_NEAR, FOE_TARGETED, HAWK_ORDER_EVERY,
    LAND_TOLERATE, LEVEL_NAMES, LEVELS, LOW_AMMO, MOB_CASTS, MOB_DEPTH_MAX, MOB_LAND_KEEP, MOB_LAND_LINGER,
    MOB_LAND_SPEND, PUNISH_DIST, SELF_COMBAT, STEAL_DEPTH, STEAL_HP, STICK, STRATEGIES, STYLES,
)
from .field import CELLS, F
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
from . import config, field, scaling
from .config import BOT_STYLE_REACH, BOT_ROUTE_AHEAD, BOT_ROUTE_KEEP, CAST_RANK_MAX, FREEZE_RANGE, POTIONS
from .items import ITEM_RANGE
from .rules.items import RANGED_FOE
from .entities import in_arena, zone_at
from .heroes import stat_of
from .items import ARTIFACTS, BAD_EFFECTS, ITEMS, cast_spec, is_cast, item_price, mana_cost, need_level

STEP = 1 / 60
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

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
        if math.hypot(foe[0] - hawk.x, foe[1] - hawk.y) < HAWK_R * BOT_MOVE["hawk_near"]:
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
        if me.team in m.land_owners(zone_at(me.x, me.y)) and me.max_hp - me.hp >= BOT_HP["burn_heal_lost"]:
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
                self.buy_cd = BOT_MOVE["buy_pause"]
        self.think_left -= STEP
        if self.think_left <= 0:
            self.think_left = self.L["think"] * self.rng.uniform(1 - BOT_MOVE["think_jitter"], 1 + BOT_MOVE["think_jitter"])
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
            abs(self.angle_diff(aim, me.aim)) < BOT_MOVE["aim_ok"] and reach is not None and \
            reach < self.fire_dist(me)                # далеко — патроны не тратит
        melee = self.melee_ready(me)
        move = self.move if self.walk else (0, 0)
        if fire and self.target[0] in ("foe", "spot") and reach >= FOE_SHOT_NEAR:
            self.foe_gap = FOE_SHOT_GAP * self.rng.uniform(1 - BOT_MOVE["foe_gap_jitter"], 1 + BOT_MOVE["foe_gap_jitter"])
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
        wall = self.match.thicket_of(me)
        if wall is not None:                                        # в чужих колючках — кратчайшим путём наружу
            self.goal, self.move = "retreat", self.thicket_exit(me, wall)
            self.pick_target(me, foe)
            return True
        danger = self.threat_score(me.x, me.y, threats)
        burning = self.match.danger(me)[0] > 0 and not self.burning_ok(me)
        if danger > BOT_MOVE["dodge"]:                              # летит — уйти с линии (жжёт — уходя с жгучей земли)
            self.goal, self.move = "dodge", self.best_dodge(me, threats, self.escape_point(me) if burning else None)
            self.pick_target(me, foe)
            return True
        stealing = self.goal == "steal" and self.steal_target(me, foe) is not None
        angry = [x for x in self.match.mobs if x.alive and x.zombie_of is None and x.target is me]
        low_mobs = len(angry) >= 2 and me.hp <= max(BOT_HP["crowd_min"], me.max_hp * BOT_HP["crowd"])
        losing = self.level == "hard" and angry and self.mob_odds(me, angry) < BOT_ODDS["losing"]   # хард: проигрышная драка — сразу
        if (low_mobs or losing or me.hp <= max(BOT_HP["retreat_min"], me.max_hp * BOT_HP["retreat"])) and angry and not stealing \
                and not self.stand_ground(me, angry):
            self.goal = "retreat"                    # не стоять в толпе: домой (раненый — к фонтану), целясь в ближайшего
            self.move = self.step_toward(me, self.retreat_point(me), anywhere=True)
            self.pick_target(me, foe)
            return True
        if burning and not stealing:
            self.goal = "retreat"
            self.move = self.step_toward(me, self.escape_point(me), anywhere=True)  # к ближайшему безопасному месту
            self.pick_target(me, foe)
            return True
        return False

    def goal_options(self, me, foe):
        """Возможные сейчас дела: [(оценка бота на правилах, дело, данные)]. Не бывает пустым."""
        m = self.match
        st = self.style(me)
        steal = self.steal_target(me, foe)
        stealing = self.goal == "steal" and steal is not None
        low = me.hp <= max(BOT_HP["low_min"], me.max_hp * BOT_HP["low"])
        options = []
        foe_p = self.foe()
        if foe is not None and "freeze" in foe_p.effects:      # соперник стоит — бить, пока не оттаял
            options.append((BOT_SCORE["punish"], "punish", foe))
        home = self.ammo_home(me)
        if me.ammo < LOW_AMMO:                    # патронов нет — к себе: оттуда до любой пачки близко
            options.append((BOT_SCORE["home_no_ammo"] if me.ammo == 0 else BOT_SCORE["home_low_ammo"], "home", home))
        art = self.nearest_safe(me, [(a.x, a.y) for a in m.artifacts], BOT_DIST["artifact"])
        if art:                                       # лут — главное: за артефактом идёт и издалека
            options.append((BOT_SCORE["pickup"] - math.hypot(art[0] - me.x, art[1] - me.y) / BOT_SCORE["pickup_fade"], "pickup", art))
        need = 1.0 - min(me.ammo, AMMO_PLENTY) / AMMO_PLENTY
        packs = [a for a in self.supply_spots(me, "ammo") if self.safe_spot(me, a.x, a.y)
                 and math.hypot(a.x - me.x, a.y - me.y) < BOT_DIST["supply"]]
        if packs:                                     # патроны: рядом — берёт всегда, далеко — когда мало
            a = min(packs, key=lambda a: math.hypot(a.x - me.x, a.y - me.y))
            d = math.hypot(a.x - me.x, a.y - me.y)
            score = max(BOT_SCORE["ammo"] + BOT_SCORE["ammo_need"] * need - d / BOT_SCORE["ammo_fade"], BOT_SCORE["ammo_near"] if d < BOT_DIST["ammo_near"] else 0.0)
            if a.life < BOT_MOVE["pack_expiring"] and d / max(1.0, me.speed) < a.life:   # скоро пропадёт, а успеваем — не пропускать
                score += BOT_SCORE["ammo_expiring"]
            options.append((score, "ammo", (a.x, a.y)))
        mana_need = 1.0 - me.mana / max(1, me.max_mana)
        flasks = [a for a in self.supply_spots(me, "mana") if self.safe_spot(me, a.x, a.y)
                  and math.hypot(a.x - me.x, a.y - me.y) < BOT_DIST["supply"]]
        stack_full = me.inventory.potions.get("mana_potion", 0) >= POTION_STACK   # точка маны даёт банку — некуда
        if flasks and mana_need > BOT_SCORE["mana_below"] and not stack_full:   # банка маны с точки — когда маны мало
            a = min(flasks, key=lambda a: math.hypot(a.x - me.x, a.y - me.y))
            d = math.hypot(a.x - me.x, a.y - me.y)
            options.append((BOT_SCORE["mana"] + BOT_SCORE["mana_need"] * mana_need - d / BOT_SCORE["mana_fade"], "ammo", (a.x, a.y)))
        shop, value = self.best_shop(me)
        if shop is not None:                          # есть деньги и нужный товар — дойти до магазина
            d = math.hypot(shop.x - me.x, shop.y - me.y)
            options.append((BOT_SCORE["shop"] + min(BOT_SCORE["shop_value_max"], value * BOT_SCORE["shop_value"]) - d / BOT_SCORE["shop_fade"], "shop", (shop, value)))
        if steal is not None:                         # пачка у самой границы на чужой земле — украсть
            options.append(((BOT_SCORE["steal"] + BOT_SCORE["steal_need"] * need) * st.get("steal", 1.0)
                            + (STICK if stealing else 0.0), "steal", steal))
        angry = [x for x in m.mobs if x.alive and x.zombie_of is None and x.target is me]
        # мобы — источник лута: бить и тех, что в арене (стреляет с безопасного места рядом)
        calm = [x for x in m.mobs if x.alive and x.zombie_of is None and x.target is None
                and math.hypot(x.x - me.x, x.y - me.y) < BOT_DIST["calm_mobs"]]
        if angry:
            if me.hp <= max(BOT_HP["crowd_min"], me.max_hp * BOT_HP["crowd"]) and len(angry) >= 2:   # окружили — домой, а не в толпу
                options.append((BOT_SCORE["crowd_home"], "home", home))
            else:
                options.append((BOT_SCORE["defend"], "defend", min(angry, key=lambda x: math.hypot(x.x - me.x, x.y - me.y))))
        if calm:                                       # драки, которую не вытянуть, не начинать (с запасом)
            calm = [x for x in calm if self.mob_odds(me, [x] + angry) >= BOT_ODDS["farm_start"]]
        if calm and me.ammo > FARM_AMMO:               # патронов мало — мобов не злит (на соперника нужнее)
            # чем больше мобов рядом, тем меньше желания начинать драку: промах заденет соседа
            farm_score = BOT_SCORE["farm"] + st["farm"] * BOT_SCORE["farm_style"] - BOT_SCORE["farm_crowd"] * max(0, len(calm) - 1)
            if me.hp <= max(BOT_HP["crowd_min"], me.max_hp * BOT_HP["crowd"]) and len(calm) >= 2:
                options.append((max(BOT_SCORE["farm_min"], farm_score), "home", home))
            else:
                options.append((max(BOT_SCORE["farm_min"], farm_score), "farm",
                                min(calm, key=lambda x: math.hypot(x.x - me.x, x.y - me.y))))
        if foe is not None:
            unarmed = me.ammo == 0 and math.hypot(foe[0] - me.x, foe[1] - me.y) > BOT_DIST["unarmed"]   # с пустыми руками — не лезет
            gap = me.level - foe_p.level              # далеко впереди по уровням — идти добивать, хоть к нему домой
            push = min(BOT_SCORE["level_push_max"], BOT_SCORE["level_push"] * max(0, gap - BOT_SCORE["level_push_from"]))
            if self.level == "hard":                  # хард реализует преимущество: сильнее в дуэли — давит, слабее — не лезет
                odds = self.duel_odds(me, foe_p)
                push = max(push, min(BOT_SCORE["odds_push_max"], BOT_SCORE["odds_push"] * (odds - 1.0))) if odds > BOT_ODDS["duel_strong"] else push
                if odds >= BOT_ODDS["duel_finish"] and foe_p.hp <= foe_p.max_hp * BOT_HP["foe_finish"]:
                    push += BOT_SCORE["finish"]                       # соперник добит почти — догнать и закончить
                if odds < BOT_ODDS["duel_weak"]:
                    push -= BOT_SCORE["weak"]
            options.append((BOT_SCORE["duel"] + st["aggro"] * BOT_SCORE["duel_aggro"] + push - (BOT_SCORE["duel_low"] if low else 0.0)
                            - (BOT_SCORE["duel_unarmed"] if unarmed else 0.0),
                            "duel", foe))
        fountain = m.fountains().get(me.team)
        if fountain is not None and me.hp < me.max_hp:
            hurt = 1.0 - me.hp / me.max_hp               # ранен — к своему фонтану (лечение только там)
            healing = m.in_fountain(me) and self.goal == "home"
            if hurt >= BOT_HP["fountain"] or (healing and hurt > BOT_HP["fountain_topup"]):
                options.append((BOT_SCORE["fountain"] + BOT_SCORE["fountain_hurt"] * hurt + (BOT_SCORE["fountain_stay"] if healing else 0.0),
                                "home", fountain))
        if not options:
            options.append((BOT_SCORE["idle"], "home", self.home_point(me)))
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
            elif math.hypot(shop.x - me.x, shop.y - me.y) < BOT_DIST["shop_direct"]:     # рядом (магазин в углу) — напрямую, без сетки пути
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
            self.move = self.step_toward(me, foe, anywhere=d < BOT_DIST["punish_direct"]) if d > PUNISH_DIST else (0, 0)
        elif goal in ("farm", "defend"):
            self.target = ("mob", data)
            d = math.hypot(data.x - me.x, data.y - me.y)
            if goal == "defend" and me.ammo > 0 and not data.ranged and d < BOT_DIST["defend_back"]:
                self.move = self.step_toward(me, (2 * me.x - data.x, 2 * me.y - data.y))   # не подпускать: отходит
            else:
                want = BOT_DIST["defend_melee"] if (goal == "defend" and me.ammo == 0) else min(BOT_DIST["farm_range"], self.style_reach(me))   # без патронов — вплотную, мечом
                self.move = self.step_toward(me, (data.x, data.y)) if d > want + BOT_DIST["farm_slack"] \
                    else self.strafe_move(me, data.x, data.y)
        else:
            self.target = ("foe",)
            spot = self.ambush_spot(me, foe)
            if spot is not None and self.rng.random() < BOT_MOVE["ambush"]:   # соперник без патронов идёт к пачке — бьём туда
                self.target = ("spot", spot)
            d = math.hypot(foe[0] - me.x, foe[1] - me.y)
            keep = min(st["range"], self.style_reach(me))      # луч и картечь — держится ближе
            if d > keep + BOT_DIST["duel_far"]:
                self.move = self.step_toward(me, foe)
            elif d < keep - BOT_DIST["duel_near"]:
                self.move = self.step_toward(me, (2 * me.x - foe[0], 2 * me.y - foe[1]))
            else:
                self.move = self.strafe_move(me, foe[0], foe[1])
        if self.rng.random() < BOT_MOVE["strafe_flip"]:
            self.strafe = -self.strafe                # иногда меняет сторону, как человек

    def pick_target(self, me, foe):
        """Во что стрелять, если основное дело — не бой: злой моб рядом, иначе соперник."""
        angry = [x for x in self.match.mobs if x.alive and x.zombie_of is None and x.target is me]
        if angry:
            near = lambda x: math.hypot(x.x - me.x, x.y - me.y)      # noqa: E731
            if stat_of(me, "attack") == "bounce":         # камень Земли: в того, у кого больше соседей для прыжков
                from .config import BOUNCE_R
                crowd = lambda x: sum(1 for y in angry if y is not x and math.hypot(y.x - x.x, y.y - x.y) <= BOUNCE_R)  # noqa: E731
                self.target = ("mob", max(angry, key=lambda x: (crowd(x), -near(x))))
            else:
                self.target = ("mob", min(angry, key=near))
        elif foe is not None:
            self.target = ("foe",)
        else:
            self.target = None

    # ------------------------------------------------------------------ движение

    def can_outrun(self, me, mobs):
        """Убежать от погони выйдет: ближних рядом нет или маг заметно быстрее мобов (ботинки)."""
        melee = [x for x in mobs if not x.ranged and math.hypot(x.x - me.x, x.y - me.y) < BOT_DIST["outrun_near"]]
        return not melee or me.speed >= MOB_SPEED * BOT_ODDS["outrun_speed"]

    def stand_ground(self, me, mobs):
        """Злые мобы, жизней мало: драться, а не бежать? Бегство от ближних, которые не отстают, — смерть с
        хвостом; если патронов хватит и маг их переживёт — добить. Убежать можно — бежит, если драка не верная."""
        if me.ammo <= 0 or not mobs:
            return False
        need = sum(max(0, x.hp) for x in mobs) / max(0.1, BOT_ODDS["hit_share"] * stat_of(me, "damage"))
        if me.ammo < need:                            # патронов не хватит добить
            return False
        if self.level == "hard" and all(x.ranged for x in mobs):
            return True                               # от стрелка не убежать (бьёт издали и гонится) — добить, уворачиваясь
        odds = self.mob_odds(me, mobs)
        return odds >= (BOT_ODDS["stand_outrun"] if self.can_outrun(me, mobs) else BOT_ODDS["stand"])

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
            return BOT_ODDS["no_mobs"]
        dps = BOT_ODDS["hit_share"] * stat_of(me, "damage") / max(0.05, stat_of(me, "shot_cd"))
        kill = sum(max(0, x.hp) for x in mobs) / max(0.1, dps)
        hurt = sum(x.damage for x in mobs) / MOB_HIT_COOLDOWN
        foe = self.match.other(me)                   # соперник рядом стреляет туда же — драка тяжелее
        if foe is not None and foe.dead_at is None and math.hypot(foe.x - me.x, foe.y - me.y) < BOT_DIST["foe_help"]:
            hurt += BOT_ODDS["foe_help"] * stat_of(foe, "damage") / max(0.05, stat_of(foe, "shot_cd"))
        return (me.hp / max(0.1, hurt)) / max(0.1, kill)

    def burning_ok(self, me):
        """Жжёт, а уходить не надо: тропа, твёрдая почва в арене; хард — так прокачан, что жжение ему нипочём."""
        if self.match.on_mob_land(me.x, me.y):          # стоит того (за пачкой, к мобу) — можно; иначе уходить, если есть куда
            return self.goal not in ("retreat", "home") and self.mob_land_worth(me, me.x, me.y) \
                or self.match.mob_land_everywhere()
        if "icewalk" in me.effects or ("firmground" in me.effects and zone_at(me.x, me.y) == "arena"):
            return True
        return self.shrugs_burn(me) if self.level == "hard" else self.land_tolerable(me)

    def shrugs_burn(self, me):
        """Полное «Жжение» (LAND_BURN_TIME с) отнимет меньше трети жизней — можно не бегать."""
        rate = FOE_LAND_DPS * LAND_DAMAGE * self.match.land_factor(me)
        return rate * LAND_BURN_TIME <= me.hp * BOT_HP["shrug_burn"]

    def land_open(self, me, zone):
        """Хард: на чужую землю — пока её «Жжение» на перезарядке (успеть туда и обратно) и жизней хватает."""
        if self.shrugs_burn(me):
            return True
        owners = [q for q in self.match.players if q.team == zone and q.dead_at is None]
        if any(q.land_burn > 0 for q in owners):
            return False
        return all(q.land_burn_cd >= BURN_RETURN for q in owners) and me.hp >= me.max_hp * BOT_HP["land_open"]

    def land_tolerable(self, me):
        """Прокачан: жжение чужой земли (ослабленное уровнем) терпимо — жизней хватит секунд на LAND_TOLERATE."""
        rate = FOE_LAND_DPS * LAND_DAMAGE * self.match.land_factor(me)
        return rate <= 0 or me.hp >= LAND_TOLERATE * rate

    def mob_land_depth(self, x, y):
        """Сколько идти от (x, y) до края земли мобов (по 8 лучам, шаг 16 пикс; дальше MOB_DEPTH_MAX — столько)."""
        key = (round(x / 16), round(y / 16), self.tick)
        got = self.__dict__.setdefault("_depth", {})
        if key in got:
            return got[key]
        if len(got) > 4000:
            got.clear()
        best = MOB_DEPTH_MAX
        for i in range(8):
            dx, dy = math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)
            d = 16
            while d < best and self.in_field_xy(x + dx * d, y + dy * d) and self.match.on_mob_land(x + dx * d, y + dy * d):
                d += 16
            best = min(best, d)
        got[key] = best
        return best

    def mob_land_worth(self, me, x, y):
        """Стоит ли заходить на землю мобов до (x, y): туда и обратно отнимет не больше MOB_LAND_SPEND запаса
        жизней и после останется не меньше MOB_LAND_KEEP (оценка по глубине и скорости мага)."""
        secs = 2 * self.mob_land_depth(x, y) / max(1.0, me.speed) + MOB_LAND_LINGER
        cost = secs * self.match.mob_land_rate() * me.max_hp
        return cost <= me.hp * MOB_LAND_SPEND and me.hp - cost >= me.max_hp * MOB_LAND_KEEP

    @staticmethod
    def in_field_xy(x, y):
        return F().left < x < F().right and TOP < y < F().bottom

    def safe_spot(self, me, x, y):
        """Можно ли туда идти: своя земля и нейтральная полоса — да; арена и чужая земля — только под защитой."""
        if self.match.on_mob_land(x, y):          # земля мобов жжёт всегда и всех — неглубоко зайти можно
            return self.mob_land_worth(me, x, y)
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
        home = self.home_point(me) if not self.match.danger(me)[0] else self.escape_point(me)
        if self.level != "hard" or me.hp >= me.max_hp * BOT_HP["fountain_retreat"]:
            return home
        spot = self.match.fountains().get(me.team)
        if spot is None:
            return home
        if math.hypot(spot[0] - me.x, spot[1] - me.y) <= math.hypot(home[0] - me.x, home[1] - me.y) + BOT_DIST["fountain_detour"]:
            return spot
        return home

    def escape_point(self, me):
        """Ближайшее место, где не жжёт (своя, нейтральная, общая земля; не земля мобов): кольца точек вокруг мага.
        Нет такого в пределах ESCAPE_REACH — середина своей земли."""
        for r in range(30, ESCAPE_REACH, 30):
            n = max(8, int(r / 12))
            spots = [(me.x + r * math.cos(2 * math.pi * i / n), me.y + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
            ok = [q for q in spots if self.in_field(me, *q) and not self.hot_for(me, *q) and not self.mixed_burns(me, *q)
                  and not self.match.on_mob_land(*q) and not self.match.on_mob_land(q[0] + 12, q[1] + 12)
                  and not self.match.on_mob_land(q[0] - 12, q[1] - 12)]
            if ok:
                home = self.home_point(me)                # из равных — ближе к дому
                return min(ok, key=lambda q: math.hypot(q[0] - home[0], q[1] - home[1]))
        return self.home_point(me)

    def mixed_burns(self, me, x, y):
        """Общая земля (центр) жжёт, пока соперник включил «Жжение»."""
        return zone_at(x, y) == "mixed" and any(t != me.team and self.match.land_burning(t)
                                                 for t in self.match.land_owners("mixed"))

    def home_point(self, me):
        """Безопасная точка: середина своей земли на своей высоте."""
        x = me.land[0] + (me.land[1] - me.land[0]) * (BOT_MOVE["home_share"] if me.dir > 0 else 1 - BOT_MOVE["home_share"])
        return self.match.off_mob_land(x, max(TOP + BOT_DIST["home_edge"], min(F().bottom - BOT_DIST["home_edge"], me.y)))

    def hot_for(self, me, x, y):
        """Жжёт ли там мага без «Ледяной тропы»: чужая земля, арена (если нет твёрдой почвы)."""
        z = zone_at(x, y)
        return (z == "arena" and "firmground" not in me.effects) or z not in (me.team, "neutral", "mixed", "arena")

    def wants_hot_ground(self, me, foe):
        """Есть ли зачем на жгучую землю: соперник, деньги или артефакт рядом."""
        if foe is not None and math.hypot(foe[0] - me.x, foe[1] - me.y) < BOT_DIST["hot_foe"] and self.hot_for(me, *foe):
            return True
        points = [(a.x, a.y) for a in self.match.artifacts]
        return any(self.hot_for(me, x, y) and math.hypot(x - me.x, y - me.y) < BOT_DIST["hot_loot"] for x, y in points)

    def shop_want(self, me, shop):
        """Что из этого магазина бот хочет и может купить прямо сейчас."""
        if me.money <= 0:
            return []
        have = {k for k in me.inventory.kinds() if k} | set(me.inventory.queue)
        out = []
        for kind in self.match.shop_stock(shop):
            # свой каст — следующий ранг (до высшего); прочее купленное — нет
            rank = me.inventory.rank(kind) if is_cast(kind) and kind in me.inventory.kinds() else 0
            if (kind in have and not rank) or rank >= CAST_RANK_MAX \
                    or (self.match.level_gate and me.level < need_level(kind, me.inventory.gear, rank)):
                continue
            if is_cast(kind) and not rank and self.match.team_has_cast(me, kind):
                continue                      # у напарника
            if is_cast(kind) and shop.kind in ("blue", "red") and shop.kind != me.team:
                continue                          # касты — только в своём магазине
            if kind == "heal" and me.max_hp - me.hp < BOT_HP["heal_lost"]:
                continue                          # расходники — когда нужны
            if kind == "mana" and me.mana > me.max_mana * BOT_SHOP["mana_above"]:
                continue
            if kind == "charges" and me.ammo >= BOT_SHOP["charges_above"]:
                continue
            if kind in GEAR_ITEMS:
                if me.inventory.gear.count(kind) >= GEAR_STACK:
                    continue
            elif not rank and not self.match.can_carry(me, kind):
                continue
            price = item_price(kind, me.inventory.gear, rank)
            if price is not None and price <= me.money:
                out.append(kind)
        return out

    @staticmethod
    def item_value(me, shop, kind):
        """Насколько боту нужен товар: своя земля важнее чужой, снаряжение — всегда полезно."""
        if kind in GEAR_ITEMS:
            return BOT_SHOP["gear"]
        if shop.kind == me.team:
            return BOT_SHOP["own"]
        if shop.kind in ("neutral_tl", "neutral_br"):
            return BOT_SHOP["neutral"]
        return BOT_SHOP["other"]

    def best_shop(self, me):
        """Лучший магазин, где есть желанный и доступный товар: (Shop, ценность) или (None, 0)."""
        best, best_score = None, 0.0
        for shop in self.match.shops:
            want = self.shop_want(me, shop)
            if not want:
                continue
            value = max(self.buy_value(me, shop, kind) for kind in want)
            d = math.hypot(shop.x - me.x, shop.y - me.y)
            score = value - d / BOT_SCORE["shop_fade"]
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
            taste[kind] = self.rng.random() * BOT_SHOP["taste"] if is_cast(kind) else 0.0
        return self.item_value(me, shop, kind) + taste[kind] + BOT_CAST_PREFER.get(me.hero, {}).get(kind, 0.0)

    def steal_target(self, me, foe):
        """Пачка на чужой земле у самой границы (не глубже STEAL_DEPTH), путь — не через арену, соперник не рядом,
        жизней хватает: её можно украсть. (x, y) или None."""
        if me.hp <= STEAL_HP:
            return None
        foe_zone = self.match.foe_zone_of(me)
        best = None
        for a in self.match.ammo_packs:
            if a.life <= BOT_MOVE["pack_life"] or zone_at(a.x, a.y) != foe_zone or getattr(a, "team", None) not in (None, me.team):
                continue
            depth = abs(a.x - F().arena[0]) - F().neutral_half
            if depth > STEAL_DEPTH or in_arena((a.x + me.x) / 2, (a.y + me.y) / 2, 0):
                continue
            if foe is not None and math.hypot(foe[0] - a.x, foe[1] - a.y) < BOT_DIST["steal_foe"]:
                continue
            d = math.hypot(a.x - me.x, a.y - me.y)
            if d < BOT_DIST["steal_reach"] and (best is None or d < best[0]):
                best = (d, (a.x, a.y))
        return best[1] if best else None

    def ambush_spot(self, me, foe):
        """У соперника кончаются патроны, а рядом с ним пачка — он пойдёт за ней: точка, куда стрелять."""
        if foe is None or self.foe().ammo >= AMBUSH_FOE_AMMO or me.ammo < LOW_AMMO:
            return None
        near = [a for a in self.match.ammo_packs if a.life > BOT_MOVE["pack_life"]
                and math.hypot(a.x - foe[0], a.y - foe[1]) < BOT_DIST["ambush"] and math.hypot(a.x - me.x, a.y - me.y) < FIRE_DIST]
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
            if s.timer <= travel + BOT_MOVE["supply_early"]:              # успеет к появлению — идти заранее
                out.append(SimpleNamespace(x=s.x, y=s.y, life=99.0))
        return out

    def nearest_safe(self, me, points, limit):
        ok = [p for p in points if self.safe_spot(me, *p) and math.hypot(p[0] - me.x, p[1] - me.y) < limit]
        return min(ok, key=lambda p: math.hypot(p[0] - me.x, p[1] - me.y)) if ok else None

    def thicket_exit(self, me, wall):
        """Направление (из 8) прочь от оси стены колючек — к ближней её стороне; стоит на самой оси — к дому."""
        cx, cy = wall.core(me.x, me.y)
        dx, dy = me.x - cx, me.y - cy
        if math.hypot(dx, dy) < 1:
            nx, ny = -math.sin(wall.angle), math.cos(wall.angle)
            hx, hy = self.home_point(me)
            side = 1 if (hx - me.x) * nx + (hy - me.y) * ny >= 0 else -1
            dx, dy = nx * side, ny * side
        best = max(DIRS, key=lambda d: (d[0] * dx + d[1] * dy) / math.hypot(*d))
        k = 0.7071 if best[0] and best[1] else 1.0
        if not self.in_field(me, me.x + best[0] * k * me.radius, me.y + best[1] * k * me.radius):
            best = max((d for d in DIRS if self.in_field(me, me.x + d[0] * me.radius, me.y + d[1] * me.radius)),
                       key=lambda d: (d[0] * dx + d[1] * dy) / math.hypot(*d), default=best)
        return best

    def thorny(self, me, x, y):
        """Стоял бы там в чужих колючках (туда не шагать: стена режет скорость и колется)."""
        return any(o.kind == "trees" and o.owner is not None and o.owner.team != me.team and o.overlaps(x, y, me.radius)
                   for o in self.match.obstacles)

    def step_toward(self, me, point, anywhere=False):
        """Из 8 направлений — ближайшее к цели, не ведущее на опасную землю (anywhere — любое, в пределах поля).
        Хард обходит спокойных мобов: шаг в их обзор — с штрафом (злить лагерь по дороге — гибель с хвостом)."""
        if not anywhere and not self.safe_spot(me, me.x, me.y):
            anywhere = True                           # уже стоит там, куда сам не пошёл бы: выйти — хоть по ней
        if not anywhere:
            point = self.land_route(me, point)
        around = self.route(me, point)                # обход камней не знает земель: ведёт на жгучую — не идти туда
        if anywhere or self.safe_spot(me, *around):
            point = around
        camps = self.calm_camps(me, point) if not self.match.danger(me)[0] else []   # жжёт — не до обходов
        here = self.camp_penalty(me.x, me.y, camps)
        best, best_d = (0, 0), math.hypot(point[0] - me.x, point[1] - me.y) + here
        look = self.look_step(me, point)
        for dx, dy in DIRS:
            k = 0.7071 if dx and dy else 1.0
            nx, ny = me.x + dx * k * look, me.y + dy * k * look
            if not (self.in_field(me, nx, ny) if anywhere else self.walkable(me, nx, ny)) or self.thorny(me, nx, ny):
                continue
            d = math.hypot(point[0] - nx, point[1] - ny) + self.camp_penalty(nx, ny, camps)
            if d < best_d - 1:
                best, best_d = (dx, dy), d
        if best == (0, 0) and camps:                  # обход упёрся (лагерь прямо на пути) — идти как есть
            return self.step_toward_plain(me, point, anywhere)
        return best

    def land_route(self, me, point):
        """Путь в обход жгучей земли: прямая к цели проходит по чужой земле или земле мобов — к середине следующей
        клетки поля (duel/field.py: клетки 7×5) на кратчайшем пути через клетки, где не жжёт. Обхода нет — в ту
        достижимую клетку, что ближе всех к цели (оттуда и стрелять); стоим в ней — прямо к цели."""
        if self.clear_line(me, me.x, me.y, *point):
            return point
        if config.BOT_TILE_ROUTES:
            return self.tile_route(me, point)
        f = F()
        start, goal = f.cell_at(me.x, me.y), f.cell_at(*point)
        cols = CELL_COLS
        ok = lambda n: n == goal or self.safe_spot(me, *f.cell_point(n))
        prev, todo = {start: None}, [start]
        for n in todo:                                    # поиск в ширину по соседним клеткам
            if n == goal:
                break
            c = (n - 1) % cols
            for k in (n - cols, n + cols, n - 1 if c > 0 else 0, n + 1 if c < cols - 1 else 0):
                if 1 <= k <= CELLS and k not in prev and ok(k):
                    prev[k] = n
                    todo.append(k)
        if goal not in prev:                              # к цели не пройти — в ближайшую к ней достижимую клетку
            near = min(prev, key=lambda n: math.dist(f.cell_point(n), point))
            if near == start:
                return point                              # ближе уже некуда: к цели, сколько пустит земля
            goal, point = near, f.cell_point(near)
        step = goal
        while prev[step] not in (start, None):
            step = prev[step]
        if step == goal and self.clear_line(me, me.x, me.y, *point):
            return point
        return self.cell_door(start, step)

    def tile_route(self, me, point):
        """Обход жгучей земли по маршруту тайлов (duel/routes.py): из найденных — самый безопасный (худший урон,
        потом время); маршрут к той же цели живёт BOT_ROUTE_KEEP секунд. Куда идти — первая точка маршрута
        дальше BOT_ROUTE_AHEAD пикс."""
        from . import routes
        now = self.match.match_time
        keep = self.__dict__.get("_tile_route")
        if keep is None or now - keep[0] > BOT_ROUTE_KEEP or math.dist(keep[1], point) > 40:
            found = routes.find(self.match, routes.Walker.of_player(self.match, me), (me.x, me.y), point, n=4)
            if not found:
                return point
            best = min(found, key=lambda r: (round(r.dmg_worst + r.dmg_now), r.time))
            keep = self._tile_route = (now, point, best.points)
        for p in keep[2]:
            if math.hypot(p[0] - me.x, p[1] - me.y) > BOT_ROUTE_AHEAD:
                return p
        return point

    @staticmethod
    def cell_door(a, b):
        """Куда идти из клетки a в соседнюю b: середина их общей стороны, на CELL_DOOR вглубь b."""
        f = F()
        ax, ay = f.cell_point(a)
        bx, by = f.cell_point(b)
        mx, my = (ax + bx) / 2, (ay + by) / 2
        d = math.hypot(bx - ax, by - ay) or 1.0
        return mx + (bx - ax) / d * CELL_DOOR, my + (by - ay) / d * CELL_DOOR

    def clear_line(self, me, x0, y0, x1, y1):
        """По отрезку нигде не жжёт (точки через 24 пикс; сама цель не в счёт — за ней и идём)."""
        n = int(math.hypot(x1 - x0, y1 - y0) / 24)
        return all(self.safe_spot(me, x0 + (x1 - x0) * i / (n + 1), y0 + (y1 - y0) * i / (n + 1)) for i in range(1, n + 1))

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

    @staticmethod
    def look_step(me, point):
        """Насколько вперёд примерять шаг: 40 пикс, но не дальше точки пути (иначе каждый шаг её перескакивает
        и бот стоит — у камня, к которому обход ведёт совсем рядом)."""
        return max(8.0, min(40.0, math.hypot(point[0] - me.x, point[1] - me.y)))

    def step_toward_plain(self, me, point, anywhere=False):
        best, best_d = (0, 0), math.hypot(point[0] - me.x, point[1] - me.y)
        look = self.look_step(me, point)
        for dx, dy in DIRS:
            k = 0.7071 if dx and dy else 1.0
            nx, ny = me.x + dx * k * look, me.y + dy * k * look
            if not (self.in_field(me, nx, ny) if anywhere else self.walkable(me, nx, ny)) or self.thorny(me, nx, ny):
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
            if math.hypot(x.x - point[0], x.y - point[1]) < BOT_DIST["camp_target"]:      # идём к самому мобу — не обходить
                continue
            if math.hypot(x.x - me.x, x.y - me.y) > BOT_DIST["camp_seen"]:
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
                pen += BOT_MOVE["camp_penalty"] + BOT_MOVE["camp_depth"] * (r - d)
        return pen

    def strafe_move(self, me, tx, ty):
        """Боком к цели (не стоять мишенью), в выбранную сторону; упёрся — в другую."""
        ax, ay = tx - me.x, ty - me.y
        d = math.hypot(ax, ay) or 1.0
        px, py = -ay / d * self.strafe, ax / d * self.strafe
        dx = 0 if abs(px) < BOT_MOVE["strafe_dead"] else (1 if px > 0 else -1)
        dy = 0 if abs(py) < BOT_MOVE["strafe_dead"] else (1 if py > 0 else -1)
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
        r = self.me().radius + BOT_DIST["threat_pad"]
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

    def best_dodge(self, me, threats, escape=None):
        """Куда шагнуть, чтобы угроз было меньше всего (через полсекунды пути), не на опасную землю.
        escape — стоим на жгучей земле: шагать только туда, где ближе к этой безопасной точке."""
        best, best_s = (0, 0), self.threat_score(me.x, me.y, threats) + (BOT_MOVE["dodge_stay"] if escape else 0.0)
        step = me.speed * BOT_MOVE["dodge_step"]
        far = math.hypot(escape[0] - me.x, escape[1] - me.y) if escape else 0.0
        for dx, dy in DIRS:
            k = 0.7071 if dx and dy else 1.0
            nx, ny = me.x + dx * k * step, me.y + dy * k * step
            if escape is not None:
                if not self.in_field(me, nx, ny) or math.hypot(escape[0] - nx, escape[1] - ny) >= far - step * BOT_MOVE["dodge_escape"]:
                    continue
            elif not self.walkable(me, nx, ny):
                continue
            if self.thorny(me, nx, ny):                # от пули — не в колючки
                continue
            s = self.threat_score(nx, ny, threats) + self.rng.random() * BOT_MOVE["dodge_noise"]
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
            moving = min(1.0, speed / BOT_MOVE["hand_speed"])
            self.jitter = self.rng.gauss(0, self.L["aim_sigma"] * (BOT_MOVE["hand_still"] + (1 - BOT_MOVE["hand_still"]) * moving))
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

    @staticmethod
    def style_reach(me):
        """Луч и картечь бьют недалеко: дальше этого бот не стреляет и не держится (пуля и стили-пули — копьё,
        камень, серп, сгусток — без предела)."""
        if stat_of(me, "attack") not in ("ray", "shotgun"):
            return math.inf
        return stat_of(me, "range") * BOT_STYLE_REACH

    def fire_dist(self, me):
        """Дальше этого не стреляет: патронов мало — подпускает ближе (издалека пуля — мимо: от неё уходят);
        по замороженному — с любой дистанции боя (он не увернётся)."""
        if "freeze" in self.foe().effects and self.target and self.target[0] == "foe":
            return min(FIRE_DIST, self.style_reach(me) / BOT_STYLE_REACH)
        return min(FIRE_DIST, FIRE_DIST_LOW + FIRE_PER_AMMO * me.ammo, self.style_reach(me) / BOT_STYLE_REACH)

    def melee_ready(self, me):
        """Вблизи — меч: соперник или злой моб у самого мага."""
        if me.melee_cd > 0:
            return False
        reach = me.radius + stat_of(me, "melee_range") + BOT_DIST["melee_pad"]
        foe = self.foe()
        if foe.dead_at is None and "invisible" not in foe.effects and \
                math.hypot(foe.x - me.x, foe.y - me.y) < reach + foe.radius:
            return True
        return any(x.alive and x.zombie_of is not me and math.hypot(x.x - me.x, x.y - me.y) < reach + x.radius
                   for x in self.match.mobs)

    # ------------------------------------------------------------------ артефакты

    def choose_item(self, me, foe):
        """Ячейка, которую применить сейчас (или None), и «до курсора» для заклинаний на область."""
        drink = self.potion_slot(me)
        if drink is not None:
            self.item_cd = BOT_MOVE["item_pause"]
            return drink, None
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
        fight = fd < BOT_CAST["*"]["fight"] or any(x.target is me for x in self.match.mobs if x.alive)
        bad = [e for e in me.effects if e in BAD_EFFECTS]
        angry = [x for x in self.match.mobs if x.alive and x.target is me and x.zombie_of is None]
        near_mobs = [x for x in self.match.mobs if x.alive and x.zombie_of is None
                     and math.hypot(x.x - me.x, x.y - me.y) < ZOMBIE_RADIUS]
        own_land = me.team in self.match.land_owners(zone_at(me.x, me.y))
        self.cast_at = {}                      # ячейка → точка каста по мобам (use_slot целится туда)
        mob_fight = bool(angry) and (len(angry) >= 2 or me.hp < me.max_hp * BOT_HP["mob_fight"]
                                      or self.mob_odds(me, angry) < BOT_ODDS["mob_fight"])
        for i, slot in enumerate(me.inventory.slots):
            kind = slot.kind
            if kind is None or me.inventory.cooldown(kind) > 0:
                continue
            jump = kind == "avatar" and self.match.avatar_of(me) is not None   # прыжок в аватар — без маны
            if is_cast(kind) and not jump:    # мана: хватает ли; вне своей земли — держать запас
                left = me.mana - mana_cost(kind, me.inventory.rank(kind))
                if left < 0 or (not own_land and left < BOT_MANA_RESERVE and fd > BOT_CAST["*"]["mana_near"]):
                    continue
            cast, _, _, interrupt, _ = cast_spec(kind)
            if cast > 0 and "damage" in interrupt and under_fire:
                continue                  # каст собьют пули — не начинать
            reach = None
            ok = False
            cfg = BOT_CAST.get(kind, {})          # числа этого каста (duel/config/bots.py)
            if kind == "heal":
                ok = me.max_hp - me.hp >= BOT_HP["heal_lost"]
            elif kind == "cleanse":
                ok = bool(bad)
            elif kind == "immune":
                ok = bool(bad) or (fight and fd < cfg["near"])
            elif kind == "mobpeace":
                ok = len(angry) >= 2
            elif kind == "mobswap":
                ok = len(angry) >= 1 and foe is not None
            elif kind == "zombies":
                ok = len(near_mobs) >= 1
            elif kind in ("firering", "acidrain"):
                ok = foe is not None and fd < (FIRE_RING_RANGE if kind == "firering" else ACID_RANGE) + cfg["extra"]
                reach = fd
            elif kind == "wall":
                ok = foe is not None and fd < cfg["near"] and self.threat_score(me.x, me.y, self.perceived()[2], 1.0) > 0
                reach = min(WALL_RANGE, max(cfg["min"], fd * cfg["share"]))
            elif kind == "firmground":            # «Твёрдая почва» — чтобы зайти на жгучую землю (как тропа)
                ok = self.wants_hot_ground(me, foe) and "firmground" not in me.effects
            elif kind == "icewalk":               # тропа — чтобы зайти туда, где жжёт: к сопернику или артефакту
                ok = self.wants_hot_ground(me, foe)
            elif kind == "foe_freeze":            # заморозка: добить самому, отдать мобам или остановить натиск
                foe_p = self.foe()
                mobs_on_foe = any(x.alive and x.target is foe_p and math.hypot(x.x - foe[0], x.y - foe[1]) < cfg["mobs_near"]
                                  for x in self.match.mobs) if foe else False
                ok = foe is not None and fd <= FREEZE_RANGE and \
                    ((fd < cfg["near"] and me.ammo >= cfg["ammo"]) or fd < cfg["close"] or
                     (fd < cfg["mobs"] and mobs_on_foe) or ("bear" in foe_p.effects and fd < cfg["bear"]))
                reach = fd                        # цель — под курсором: курсор на сопернике
            elif kind == "rocket":                # ракета — под соперника (летит к точке, не дальше ROCKET_RANGE)
                ok = foe is not None and fd < ROCKET_RANGE
                reach = fd
            elif kind == "smoke":                 # дым — на себя: побит или под огнём вблизи
                ok = fight and (me.hp <= me.max_hp * cfg["hp"] or (under_fire and fd < cfg["near"]))
                reach = 0
            elif kind == "ash":                   # «Из пепла» — когда почти убили
                ok = fight and me.hp <= me.max_hp * cfg["hp"]
            elif kind == "firewings":             # крылья: побит — улететь; цел и соперник рядом — пролететь сквозь
                ok = foe is not None and (me.hp <= me.max_hp * cfg["hp"] and fd < cfg["near"] or fd < cfg["through"])
            elif kind == "static":                # «Статика» — когда соперник рядом и стреляет
                ok = foe is not None and fd < cfg["near"] and (under_fire or fd < cfg["close"])
            elif kind == "trial":                 # «Испытание»: цел — рывок с ударом; побит — к мобу подальше от врага
                ok = (foe is not None and fd < TRIAL_RANGE - cfg["short"] and me.hp > me.max_hp * cfg["hp"]) or \
                    (me.hp <= me.max_hp * cfg["hp"] and self.trial_escape(me, foe) is not None)
                esc = None if me.hp > me.max_hp * cfg["hp"] else self.trial_escape(me, foe)
                reach = fd if esc is None else esc[1]            # «курсор» — на цели
            elif kind == "mirage":                # «Мираж» — в бою, когда достаётся
                ok = foe is not None and fd < cfg["near"]
            elif kind == "foe_noitems":           # «Обнуление» — соперник рядом, метки ещё нет
                ok = foe is not None and fd < cfg["near"] and "nullified" not in self.foe().effects
            elif kind == "bulletvortex":          # «Вихрь пуль» — в перестрелке: щит из своих пуль
                ok = fight and me.ammo >= cfg["ammo"] and (under_fire or fd < cfg["near"])
            elif kind == "haze":                  # «Попутный ветер» — на соперника: свои пули быстрее, его — вязнут
                ok = foe is not None and fd < cfg["near"]
            elif kind == "spellsteal":            # «Воровство» — есть что украсть
                ok = self.match.steal_kind(me) is not None
            elif kind == "hawk":                  # «Ястреб» — над соперником
                ok = foe is not None and fd < HAWK_RANGE and not any(
                    s.owner is me and s.kind == "hawk" for s in self.match.summons)
                reach = fd
            elif kind == "anchor":                # «Воздушная петля» — точка на соперника
                ok = foe is not None and fd < TETHER_RANGE
                reach = fd
            elif kind == "poison_flask":          # «Склянка с ядом» — в соперника
                ok = foe is not None and fd < ITEM_RANGE[kind] + cfg["extra"]
                reach = fd
            elif kind == "bone_cage":             # «Костяные руки» — кладбище на сопернике: руки держат его
                ok = foe is not None and fd < min(ITEM_RANGE[kind], cfg["near"])
                reach = fd
            elif kind == "avatar":                # «Ледяной аватар»: поставить позади себя, побит — прыгнуть в него
                if jump:
                    av = self.match.avatar_of(me)
                    ok = foe is not None and fd < cfg["near"] and me.hp <= me.max_hp * cfg["hp"] \
                        and math.hypot(av.x - foe[0], av.y - foe[1]) > fd
                else:
                    ok = fight and foe is not None and fd < cfg["near"]
                    if ok:
                        away = math.atan2(me.y - foe[1], me.x - foe[0])
                        far = scaling.of("AVATAR_RANGE", me) * cfg["share"]
                        self.cast_at[i] = self.match.safe_spot(me.x + math.cos(away) * far,
                                                               me.y + math.sin(away) * far, me.radius)
            elif kind == "napalm":                # Напалм — когда в арене есть мобы
                ok = any(x.alive for x in self.match.mobs) and me.level >= cfg["level"]
            elif kind in ARTIFACTS and ARTIFACTS[kind].bot == "farm":
                ok = any(x.alive for x in self.match.mobs)
            elif kind == "landswap":              # без «Жжения» обмен бесполезен: только когда оно горит или готово
                burn_ok = me.land_burn > 0 or me.land_burn_cd <= 0
                ok = burn_ok and foe is not None and zone_at(*foe) == self.foe().team   # соперник у себя — земля станет чужой
            elif kind in FOE_TARGETED:
                ok = foe is not None and fd < BOT_CAST["*"]["foe_targeted"]
            elif kind in SELF_COMBAT:
                ok = fight and (kind != "bear" or fd < BOT_CAST["bear"]["near"])
            elif ITEMS.get(kind, ("self",))[0] == "gear":
                ok = False
            else:
                ok = fight
            if not ok and mob_fight and kind in MOB_CASTS:   # нет повода по сопернику — по мобам, что гонятся
                spot = self.mob_cast_spot(me, kind, angry)
                if spot is not None:
                    ok, reach = True, math.hypot(spot[0] - me.x, spot[1] - me.y)
                    self.cast_at[i] = spot
            if ok and kind in RANGED_FOE:          # целевые по врагу: курсор на сопернике и только на дальность
                ok, reach = fd <= ITEM_RANGE[kind], fd
            if ok:
                ready.append((i, reach))
        if "nullified" in me.effects and ready:   # «Обнуление» на нас: сбросить самый дешёвый каст
            kinds = me.inventory.slots
            ready = [min(ready, key=lambda r: mana_cost(kinds[r[0]].kind) if is_cast(kinds[r[0]].kind) else 0)]
        return ready

    def mob_cast_spot(self, me, kind, angry):
        """Куда колдовать по мобам, что гонятся: круг и кислота — в середину пачки, ракета и ястреб —
        в ближайшего, заморозка — в ближайшего из погони. None — некуда."""
        if kind == "foe_freeze":                  # заморозка — в ближайшего из погони, если достаёт
            near = [x for x in angry if math.hypot(x.x - me.x, x.y - me.y) < FREEZE_RANGE]
            return (lambda x: (x.x, x.y))(min(near, key=lambda x: math.hypot(x.x - me.x, x.y - me.y))) if near else None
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
                and (not is_cast(slot.kind) or me.mana >= mana_cost(slot.kind, me.inventory.rank(slot.kind)))]

    def potion_slot(self, me):
        """Банка (ячейка 4 — лечение, 5 — мана): пить, когда не под пулями (попадание собьёт) и есть что
        восстанавливать; уже действует — не пить вторую."""
        inv = me.inventory
        if self.item_cd > 0 or "noitems" in me.effects or me.stunned:
            return None
        if any(b.alive and b.owner.team != me.team and math.hypot(b.x - me.x, b.y - me.y) < CAST_DANGER
               for b in self.match.bullets):
            return None
        base = len(inv)
        for i, kind in enumerate(POTIONS):
            if inv.potions.get(kind, 0) <= 0 or kind in me.effects or inv.cooldown(kind) > 0:
                continue
            if kind == "heal_potion" and me.max_hp - me.hp >= BOT_HP["heal_lost"]:
                return base + i
            if kind == "mana_potion" and me.mana < me.max_mana * 0.4:
                return base + i
        return None

    def use_slot(self, me, foe, slot, reach=None):
        """Применить ячейку: пауза перед следующим (как человек); заклинание на область — «до курсора» в соперника."""
        self.item_cd = BOT_MOVE["item_pause"]
        kind = me.inventory.slots[slot].kind
        spot = getattr(self, "cast_at", {}).get(slot)
        if spot is not None:                      # каст по мобам — туда, куда выбрал ready_items
            self.aim = me.aim = math.atan2(spot[1] - me.y, spot[0] - me.x)
            return slot, math.hypot(spot[0] - me.x, spot[1] - me.y)
        if reach is None:
            reach = self.item_reach(kind, me, foe)
        if reach is not None and foe is not None:
            self.aim = math.atan2(foe[1] - me.y, foe[0] - me.x)
        if kind == "trial" and me.hp <= me.max_hp * BOT_CAST["trial"]["hp"]:     # побит — рывок к мобу прочь от соперника
            esc = self.trial_escape(me, foe)
            if esc is not None:
                self.aim = me.aim = esc[0]
                me.reach = esc[1]
        elif kind == "trial" and foe is not None:
            self.aim = me.aim = math.atan2(foe[1] - me.y, foe[0] - me.x)
            me.reach = math.hypot(foe[0] - me.x, foe[1] - me.y)
        if kind == "firewings" and foe is not None:   # полёт — по прицелу: побит — от соперника, иначе — сквозь него
            to_foe = math.atan2(foe[1] - me.y, foe[0] - me.x)
            self.aim = to_foe + math.pi if me.hp <= me.max_hp * BOT_CAST["firewings"]["hp"] else to_foe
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
            return min(WALL_RANGE, max(BOT_CAST["wall"]["min"], fd * BOT_CAST["wall"]["share"]))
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
