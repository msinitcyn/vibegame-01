"""Варианты действий ИИ-бота: что можно сделать сейчас, по какому маршруту, и признаки каждого варианта.

Бот на правилах перечисляет варианты, сеть оценивает каждый по его признакам и выбирает (duel/ai_env.py),
бот исполняет выбранный до следующего решения (DECIDE_EVERY).

Варианты:
  * farm      — кемп × точка выстрела (на дальности пули, с разных сторон) × маршрут × способ начать:
                выстрелом (shoot), заклинанием и подходом (cast), вплотную (melee);
  * close     — сблизиться с соперником (бой вплотную);
  * hold      — бой на своей дистанции;
  * bait      — байт: встать на своей земле чуть дальше досягаемости соперника и ждать, что он полезет;
  * stay      — отдохнуть на месте (реген вне боя) — только вне базы; выгода маленькая — выбирать, только когда
                любая другая цель — верная смерть. «Стоять на базе» — не цель;
  * heal      — лечиться: к своему фонтану и стоять, пока жизни и мана не полные (есть, только если не полные);
  * defend    — бить мобов, злых на меня, и мобов на своей базе (расчистить её);
  * pickup, ammo, money, shop, steal, punish — дела бота на правилах, но с маршрутами.
У каждого варианта — цель: что даёт (деньги, опыт, жизни, патроны, мана, магазин) и чего стоит (время, урон);
признаки obj.* (objective). Цена хода — по оценщику положения (duel/position.py, duel/position_net.py):
pos.delta = шанс победы на конец хода минус сейчас (у бота нет оценщика — ноль); pos.now — шанс сейчас.
Отсечения — OPTION_CAMPS, OPTION_SPOTS, OPTION_ROUTES, OPTION_MAX (duel/config/bots.py).

    opts = options(bot, me, foe_seen)            # [Option]
    vals, names = features(bot, me, opts, names=True)   # по варианту — список признаков (OPTION_FEATURES)
"""
import math

from . import damage, routes
from .ai_features import Feats, camp_center, camps, clip, mob_props
from .config import (AMMO_PACK, AMMO_PLENTY, BAIT_MARGIN, BASE_CLEAR_R, BASE_R, BOT_DIST, BULLET_RANGE, CALM_DELAY,
                     CALM_REGEN, CAST_BURST, FARM_SPOT_SHORT, FARM_SPOT_TURN, FOE_LAND_DPS, FOUNTAIN_MANA_REGEN,
                     FOUNTAIN_REGEN, HP_UNIT, LAND_DAMAGE, OBJ_DEATH_SPREAD, OBJ_MONEY_PICKUP, OBJ_REST_S, OBJ_PICKUP, POSITION_DUEL_S,
                     OPTION_CAMPS, OPTION_MAX, OPTION_ROUTES, OPTION_SPOTS)
from .field import F

OPTION_KINDS = ("farm", "close", "hold", "bait", "stay", "pickup", "ammo", "money", "shop", "steal", "heal",
                "defend", "punish")
STARTS = ("shoot", "cast", "melee")
# дело бота на правилах -> вариант (для подражания и для исполнения у цели)
GOAL_KIND = {"duel": "hold", "farm": "farm", "defend": "defend", "pickup": "pickup", "ammo": "ammo",
             "steal": "steal", "home": "heal", "punish": "punish", "money": "money", "shop": "shop"}


class Option:
    """Вариант: вид, куда идти (point), маршрут, с чего начать, и данные для исполнения у цели."""

    __slots__ = ("kind", "point", "route", "start", "slot", "camp", "data", "goal")

    def __init__(self, kind, point, route=None, start=None, slot=None, camp=None, data=None, goal=None):
        self.kind, self.point, self.route, self.start = kind, point, route, start
        self.slot, self.camp, self.data, self.goal = slot, camp, data, goal

    def __repr__(self):
        r = f", {self.route.time:.1f} с" if self.route is not None else ""
        return f"Option({self.kind}{'/' + self.start if self.start else ''} → ({self.point[0]:.0f}, {self.point[1]:.0f}){r})"


# ------------------------------------------------------------------ перечисление

def _in_field(x, y, pad=20):
    f = F()
    return f.left + pad <= x <= f.right - pad and f.top + pad <= y <= f.bottom - pad


def farm_spots(bot, me, group):
    """Точки выстрела по кемпу: от направления «кемп → мой дом» с поворотами FARM_SPOT_TURN, на дальности, с которой
    бот стреляет (от дома, а не от мага — иначе точки уезжали бы вместе с ним). Только открытые тайлы в поле."""
    cx, cy = camp_center(group)
    dist = min(BOT_DIST["farm_range"], BULLET_RANGE * FARM_SPOT_SHORT, bot.style_reach(me))   # луч и картечь — ближе
    hx, hy = bot.home_point(me)
    base = math.atan2(hy - cy, hx - cx)
    tm = routes.tile_map(bot.match)
    out = []
    for turn in FARM_SPOT_TURN:
        a = base + turn
        x, y = cx + math.cos(a) * dist, cy + math.sin(a) * dist
        if _in_field(x, y) and tm.open[tm.tile_of(x, y)]:
            out.append((x, y))
    return out


def best_cast(me, kind_ok=lambda k: True):
    """Готовое заклинание с уроном или контролем (CAST_BURST), на которое хватает маны: (ячейка, вид) или None."""
    best = None
    for i, slot in enumerate(me.inventory.slots):
        k = slot.kind
        if k is None or k not in CAST_BURST or CAST_BURST[k][0] in ("absorb", "weapon") or not kind_ok(k):
            continue
        if me.inventory.cooldown(k) > 0 or me.mana < (damage.mana_cost(k, me.inventory.rank(k)) if damage.is_cast(k) else 0):
            continue
        best = best or (i, k)
    return best


def home_spot(m, me):
    """Своя база — свой фонтан (лечение, патроны, мана; рядом — магазин базы)."""
    spot = m.fountains().get(me.team)
    return spot if spot is not None else (me.x, me.y)


def needs_heal(me):
    """Есть что лечить у фонтана: жизни или мана не полные."""
    return me.hp < me.max_hp or getattr(me, "mana", 0) < getattr(me, "max_mana", 0)


def at_base(m, me):
    hx, hy = home_spot(m, me)
    return math.hypot(me.x - hx, me.y - hy) <= BASE_R


def options(bot, me, foe_seen):
    """Все варианты-цели сейчас (не больше OPTION_MAX). Вне базы первый — «отдохнуть»; «лечиться» — пока жизни
    или мана не полные. Стоять на базе просто так — не вариант: на базе всегда надо куда-то идти."""
    m = bot.match
    costs = routes.Costs(m, routes.Walker.of_player(m, me))
    wants = []                                   # (вид, точка, start, slot, camp, data, goal)
    home = home_spot(m, me)
    from .position import FoeMemory
    if getattr(bot, "foe_memory", None) is None:
        bot.foe_memory = FoeMemory()
    bot.foe_memory.update(m, me, foe_seen is not None)     # соперник глазами бота — для оценщика положения
    if not at_base(m, me):
        wants.append(("stay", (me.x, me.y), None, None, None, None, None))
    if needs_heal(me):
        wants.append(("heal", home, None, None, None, home, "home"))
    # дела бота на правилах: лут, патроны, деньги, магазин, кража, оборона, добить («лечиться» — уже есть)
    for _, goal, data in bot.goal_options(me, foe_seen):
        kind = GOAL_KIND.get(goal)
        if kind in (None, "farm", "hold", "heal"):
            continue
        point = _goal_point(goal, data)
        if point is not None:
            wants.append((kind, point, None, None, None, data, goal))
    # расчистить базу: мобы у своего фонтана (не зомби — свои или чужие), даже не злые
    blockers = [x for x in m.mobs if x.alive and getattr(x, "zombie_of", None) is None
                and math.hypot(x.x - home[0], x.y - home[1]) <= BASE_CLEAR_R]
    if blockers and not any(w[0] == "defend" for w in wants):
        mob = min(blockers, key=lambda x: math.hypot(x.x - me.x, x.y - me.y))
        wants.append(("defend", (mob.x, mob.y), None, None, None, mob, "defend"))
    # фарм: кемпы × точки × способ начать
    groups = sorted(camps(m), key=lambda g: math.hypot(camp_center(g)[0] - me.x, camp_center(g)[1] - me.y))
    cast = best_cast(me)
    for g in groups[:OPTION_CAMPS]:
        spots = farm_spots(bot, me, g)
        spots.sort(key=lambda p: math.hypot(p[0] - me.x, p[1] - me.y))
        for spot in spots[:OPTION_SPOTS]:
            if me.ammo > 0:                      # без патронов «начать выстрелом» — не вариант
                wants.append(("farm", spot, "shoot", None, g, g[0], "farm"))
            if cast is not None:
                wants.append(("farm", spot, "cast", cast[0], g, g[0], "farm"))
        near = min(g, key=lambda x: math.hypot(x.x - me.x, x.y - me.y))
        wants.append(("farm", (near.x, near.y), "melee", None, g, near, "farm"))
    # бой с соперником: вплотную, на своей дистанции, байт
    if foe_seen is not None:
        fx, fy = foe_seen
        wants.append(("close", (fx, fy), None, None, None, foe_seen, "duel"))
        rng = bot.style(me)["range"]
        d = math.hypot(me.x - fx, me.y - fy) or 1.0
        hx, hy = fx + (me.x - fx) / d * rng, fy + (me.y - fy) / d * rng
        if _in_field(hx, hy):
            wants.append(("hold", (hx, hy), None, None, None, foe_seen, "duel"))
        bait = bait_point(bot, me, foe_seen)
        if bait is not None:
            wants.append(("bait", bait, None, None, None, foe_seen, "duel"))
    if not wants:                                # на базе, здоров, ни кемпов, ни соперника — хоть подождать
        wants.append(("stay", (me.x, me.y), None, None, None, None, None))
    # маршруты — к каждой точке, одним поиском на всех
    ends = [w[1] for w in wants]
    found = routes.find_many(m, costs.walker, (me.x, me.y), ends, n=max(OPTION_ROUTES, 2), costs=costs)
    out = []
    for w, rs in zip(wants, found):
        kind, point, start, slot, camp, data, goal = w
        if kind == "stay" or not rs:
            out.append(Option(kind, point, None, start, slot, camp, data, goal))
            continue
        picked = [rs[0]]
        safest = min(rs, key=lambda r: (r.dmg_worst, r.time))
        if OPTION_ROUTES > 1 and safest is not rs[0]:
            picked.append(safest)
        for r in picked[:OPTION_ROUTES]:
            out.append(Option(kind, point, r, start, slot, camp, data, goal))
    return out[:OPTION_MAX], costs


def _goal_point(goal, data):
    if goal == "shop":
        shop = data[0]
        return (shop.x, shop.y)
    if goal in ("defend", "farm"):
        return (data.x, data.y)
    if isinstance(data, tuple) and len(data) >= 2 and isinstance(data[0], (int, float)):
        return (float(data[0]), float(data[1]))
    if hasattr(data, "x"):
        return (data.x, data.y)
    return None


def bait_point(bot, me, foe_seen):
    """Байт: точка на своей земле между мной и соперником, на BAIT_MARGIN дальше его досягаемости (пули)."""
    m = bot.match
    fx, fy = foe_seen
    reach = BULLET_RANGE + BAIT_MARGIN
    d = math.hypot(me.x - fx, me.y - fy) or 1.0
    ux, uy = (me.x - fx) / d, (me.y - fy) / d
    for k in (1.0, 1.15, 1.3):
        x, y = fx + ux * reach * k, fy + uy * reach * k
        if _in_field(x, y) and me.team in m.land_owners(m.zone_of(x, y)):
            return (x, y)
    return None


# ------------------------------------------------------------------ урон от кемпа (4.2)

def farm_damage(match, me, group, spot, my_dps=None):
    """Сколько урона кемп нанесёт, пока я бью его с точки spot: мобы умирают по очереди (слабые первыми); моб бьёт,
    пока жив, — дальний, если достаёт до точки (или дойдёт до дальности), ближний — если догонит (маг медленнее
    его или стоит вплотную). Без кастов, по пулям."""
    from .ai_features import _plain_dps
    dps = my_dps or _plain_dps(me)
    order = sorted(group, key=lambda x: x.hp)
    t, total = 0.0, 0.0
    for x in order:
        p = mob_props(x)
        t += x.hp / max(0.1, dps)                    # к этому времени умрёт
        d = math.hypot(x.x - spot[0], x.y - spot[1])
        if p["ranged"]:
            reach_t = max(0.0, d - p["reach"]) / max(1.0, p["speed"])
        else:
            gap = d - p["reach"] - me.radius
            if gap <= 0:
                reach_t = 0.0
            elif me.speed > p["speed"]:
                reach_t = math.inf                   # кайтим: ближний не догонит
            else:
                reach_t = gap / max(1.0, p["speed"] - 0.0)
        total += p["dps"] * max(0.0, t - reach_t)
    return total, t


# ------------------------------------------------------------------ признаки варианта

def _zone_kind(m, me, x, y):
    z = m.zone_of(x, y)
    if z == "mobs":
        return "mobs"
    owners = m.land_owners(z)
    if me.team in owners and len(owners) == 1:
        return "own"
    if me.team in owners:
        return "mixed"
    return "foe" if owners else "neutral"


def _route_feats(fs, opt, me, m):
    r = opt.route
    fs.add("route.none", 1.0 if r is None else 0.0)
    if r is None:
        for k in ("time", "dmg_now", "dmg_worst", "foe_land_s", "reach_s", "mobs", "mob_dps", "length"):
            fs.add(f"route.{k}", 0.0)
        return
    by_id = {x.id: x for x in m.mobs}
    aggro = [by_id[i] for i in r.mobs if i in by_id]
    fs.add("route.time", clip(r.time / 30, 0.0))
    fs.add("route.dmg_now", clip(r.dmg_now / max(1, me.hp), 0.0, 2.0))
    fs.add("route.dmg_worst", clip(r.dmg_worst / max(1, me.hp), 0.0, 2.0))
    fs.add("route.foe_land_s", clip(r.foe_land_s / 10, 0.0))
    fs.add("route.reach_s", clip(r.reach_s / 10, 0.0))
    fs.add("route.mobs", clip(len(aggro) / 4, 0.0))
    fs.add("route.mob_dps", clip(sum(mob_props(x)["dps"] for x in aggro) / (10 * HP_UNIT), 0.0))
    fs.add("route.length", clip(r.length / 2000, 0.0))


def option_features(fs, bot, me, foe_p, opt, ctx):
    """Признаки одного варианта (OPTION_FEATURES — их имена по порядку)."""
    m = bot.match
    px, py = opt.point
    fs.flags("kind", opt.kind, OPTION_KINDS)
    fs.flags("start", opt.start, STARTS)
    prev = getattr(bot, "option", None)
    same = prev is not None and prev.kind == opt.kind and math.hypot(prev.point[0] - px, prev.point[1] - py) < 60
    fs.add("current", 1.0 if same else 0.0)
    _route_feats(fs, opt, me, m)
    fs.add("dist", clip(math.hypot(px - me.x, py - me.y) / 1000, 0.0))
    fs.flags("zone", _zone_kind(m, me, px, py), ("own", "mixed", "foe", "neutral", "mobs"))
    foe_d = math.hypot(px - foe_p.x, py - foe_p.y)
    fs.add("foe_dist", clip(foe_d / 1000, 0.0))
    my_t = opt.route.time if opt.route is not None else 0.0
    fs.add("foe_first", 1.0 if foe_d / max(1.0, foe_p.speed) < my_t else 0.0)
    # бёрст в точке: его по мне и мой по нему, если я буду стоять там
    his = damage.burst(m, foe_p, me, 2.0, dist=foe_d).total
    mine = damage.burst(m, me, foe_p, 2.0, dist=foe_d).total
    fs.add("burst.foe_at", clip(his / max(1, me.hp), 0.0, 3.0))
    fs.add("burst.my_at", clip(mine / max(1, foe_p.hp), 0.0, 3.0))
    fs.add("lethal.foe_at", 1.0 if his >= damage.ehp(me) else 0.0)
    fs.add("lethal.my_at", 1.0 if mine >= damage.ehp(foe_p) else 0.0)
    # фарм
    g = opt.camp
    if g:
        hp = sum(x.hp for x in g)
        taken, kill_t = farm_damage(m, me, g, opt.point, ctx["my_dps"])
        props = [mob_props(x) for x in g]
        cx, cy = camp_center(g)
        fs.add("camp.hp", clip(hp / (100 * HP_UNIT), 0.0))
        fs.add("camp.count", clip(len(g) / 6, 0.0))
        fs.add("camp.kill_s", clip(kill_t / 60, 0.0))
        fs.add("camp.taken", clip(taken / max(1, me.hp), 0.0, 3.0))
        fs.add("camp.money", clip(sum(p["money"] for p in props) / 150, 0.0))
        fs.add("camp.xp", clip(sum(p["xp"] for p in props) / 15, 0.0))
        fs.add("camp.ranged", sum(p["ranged"] for p in props) / len(props))
        fs.add("camp.mob_land", 1.0 if m.on_mob_land(cx, cy) else 0.0)
        fs.add("camp.foe_side", 1.0 if math.hypot(cx - foe_p.x, cy - foe_p.y) < math.hypot(cx - me.x, cy - me.y) else 0.0)
        fs.add("camp.spot_dist", clip(math.hypot(cx - px, cy - py) / 500, 0.0))
    else:
        for k in ("hp", "count", "kill_s", "taken", "money", "xp", "ranged", "mob_land", "foe_side", "spot_dist"):
            fs.add(f"camp.{k}", 0.0)
    if opt.start == "cast" and opt.slot is not None:
        kind = me.inventory.slots[opt.slot].kind
        v = damage.cast_damage(kind, me.level, 3.0) if kind in CAST_BURST else 0.0
        fs.add("cast.damage", clip(v / max(1, sum(x.hp for x in g) if g else 1), 0.0, 2.0))
    else:
        fs.add("cast.damage", 0.0)
    # бой
    duel = opt.kind in ("close", "hold", "bait", "punish")
    fs.add("duel.trade", clip(math.log2(max(0.01, ctx["trade"].worst)) / 4) if duel else 0.0)
    fs.add("duel.foe_low", clip(1.0 - foe_p.hp / max(1, foe_p.max_hp), 0.0) if duel else 0.0)
    fs.add("duel.foe_on_my_land", 1.0 if duel and me.team in m.land_owners(m.zone_of(foe_p.x, foe_p.y)) else 0.0)
    # остальные дела
    data = opt.data
    fs.add("shop.value", clip(data[1] / 3, 0.0) if opt.kind == "shop" and isinstance(data, tuple) else 0.0)
    fs.add("ammo.need", clip(1.0 - me.ammo / 30, 0.0) if opt.kind in ("ammo", "steal") else 0.0)
    fs.add("heal.hurt", clip(1.0 - me.hp / max(1, me.max_hp), 0.0) if opt.kind == "heal" else 0.0)
    fs.add("defend.angry", clip(sum(1 for x in m.mobs if x.alive and x.target is me) / 4, 0.0) if opt.kind == "defend" else 0.0)
    # цель: что даёт и чего стоит (objective) — и выгода в общих очках, всего и в секунду
    o = ctx["obj"].get(id(opt)) or objective(bot, me, opt, ctx)
    fs.add("obj.money", clip(o["money"] / 150, 0.0))
    fs.add("obj.xp", clip(o["xp"] / 15, 0.0))
    fs.add("obj.heal", clip(o["heal"], 0.0))
    fs.add("obj.ammo", clip(o["ammo"], 0.0))
    fs.add("obj.mana", clip(o["mana"], 0.0))
    fs.add("obj.shop", clip(o["shop"] / 3, 0.0))
    fs.add("obj.time", clip(o["time"] / 60, 0.0))
    fs.add("obj.dmg", clip(o["dmg"], 0.0, 2.0))
    fs.add("obj.death", o["death"])
    # оценщик положения: насколько ход меняет шанс победы (на конец хода, соперник — своим темпом)
    fs.add("pos.delta", clip(ctx["pos"].get(id(opt), 0.0) * 5))
    fs.add("pos.now", ctx["pos_now"])


def objective(bot, me, opt, ctx):
    """Цель варианта: что даёт — деньги, опыт, доли недостающих жизней, патронов (до AMMO_PLENTY) и маны, ценность
    покупки — и чего стоит: время (дорога + само дело) и урон (худший по дороге + у цели) долей жизней.
    death — вероятность умереть по дороге или у цели; shots — сколько патронов уйдёт (фарм выстрелами).
    Весов выгоды здесь нет: цену хода даёт оценщик положения (position_deltas)."""
    m = bot.match
    r = opt.route
    t = r.time if r is not None else 0.0
    dmg = r.dmg_worst if r is not None else 0.0
    out = {"money": 0.0, "xp": 0.0, "heal": 0.0, "ammo": 0.0, "mana": 0.0, "shop": 0.0, "shots": 0.0}
    miss_hp = max(0.0, me.max_hp - me.hp)
    need_ammo = max(0.0, AMMO_PLENTY - me.ammo)
    miss_mana = max(0.0, getattr(me, "max_mana", 0) - getattr(me, "mana", 0))
    k = opt.kind
    if k == "stay":                              # отдохнуть: реген вне боя (после паузы без урона); на чужой — жжёт
        rest = OBJ_REST_S
        calm = max(0.0, rest - max(0.0, CALM_DELAY - getattr(me, "calm_t", 0.0)))
        zone = _zone_kind(m, me, me.x, me.y)
        if zone == "foe":
            dmg += FOE_LAND_DPS * LAND_DAMAGE * rest
        else:
            out["heal"] = min(miss_hp, CALM_REGEN * calm) / max(1, me.max_hp)
        t += rest
    elif k == "heal":                            # лечиться у фонтана до полных жизней и маны
        out["heal"] = miss_hp / max(1, me.max_hp)
        out["mana"] = miss_mana / max(1, getattr(me, "max_mana", 1))
        t += max(miss_hp / FOUNTAIN_REGEN, miss_mana / FOUNTAIN_MANA_REGEN)
    elif opt.camp:                               # фарм: деньги и опыт пачки, время на убийство, её урон
        props = [mob_props(x) for x in opt.camp]
        taken, kill_t = farm_damage(m, me, opt.camp, opt.point, ctx["my_dps"])
        out["money"] = sum(p["money"] for p in props)
        out["xp"] = sum(p["xp"] for p in props)
        t += kill_t
        dmg += taken
        if opt.start != "melee":
            out["shots"] = sum(x.hp for x in opt.camp) / max(1e-6, _bullet_damage(me))
    elif k == "defend" and hasattr(opt.data, "hp"):
        p = mob_props(opt.data)
        taken, kill_t = farm_damage(m, me, [opt.data], opt.point, ctx["my_dps"])
        out["money"], out["xp"] = p["money"], p["xp"]
        t += kill_t
        dmg += taken
    elif k in ("ammo", "steal"):
        out["ammo"] = min(need_ammo, AMMO_PACK) / AMMO_PLENTY
    elif k == "money":
        out["money"] = OBJ_MONEY_PICKUP
    elif k == "pickup":
        out["money"] = OBJ_PICKUP
    elif k == "shop" and isinstance(opt.data, tuple):
        out["shop"] = float(opt.data[1])
    dmg_share = dmg / max(1, me.hp)
    # вероятность умереть: худший урон против моих жизней — плавная ступенька у «урон = жизни»
    death = 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, (dmg_share - 1.0) / OBJ_DEATH_SPREAD))))
    return {**out, "time": t, "dmg": dmg_share, "death": death}


def _bullet_damage(me):
    from .heroes import stat_of
    return stat_of(me, "damage")


def position_deltas(bot, me, opts, ctx):
    """Оценщик положения по всем вариантам разом: ({id варианта: шанс после − шанс сейчас}, шанс сейчас).
    Нет оценщика у бота (bot.position_net) — ({}, 0.5). Соперник — как его видит бот (bot.foe_memory)."""
    net = getattr(bot, "position_net", None)
    if net is None or not opts:
        return {}, 0.5
    import numpy as np
    from .position import FoeMemory, MageView, SharedView, pair_inputs, project
    m = bot.match
    foe_p = m.other(me)
    mem = getattr(bot, "foe_memory", None) or FoeMemory()
    if mem.view is None:
        mem.update(m, me, True)
    me_v, foe_v, sh = MageView.of(m, me), mem.current(m), SharedView.of(m)
    rate = mem.rate()
    a0, b0 = pair_inputs(me_v, foe_v, sh)
    A, B = [a0], [b0]
    hits = None
    for opt in opts:
        o = ctx["obj"][id(opt)]
        duel = (0.0, 0.0)
        if opt.kind in ("close", "hold", "bait", "punish"):
            if hits is None:                    # бой за ход: бёрст в обе стороны за POSITION_DUEL_S
                hits = (damage.burst(m, foe_p, me, POSITION_DUEL_S).total, damage.burst(m, me, foe_p, POSITION_DUEL_S).total)
            duel = hits
            o = {**o, "time": o["time"] + POSITION_DUEL_S}
        px, py = opt.point
        after = project(m, me_v.copy(), foe_v.copy(), sh.copy(), opt, o, rate, _zone_kind(m, me, px, py), duel)
        a, b = pair_inputs(*after)
        A.append(a)
        B.append(b)
    p = net.win(np.asarray(A, dtype=np.float32), np.asarray(B, dtype=np.float32))
    now = float(p[0])
    return {id(opt): float(p[i + 1]) - now for i, opt in enumerate(opts)}, now


def features(bot, me, opts, names=False):
    """Признаки всех вариантов: (список списков значений, имена или None)."""
    m = bot.match
    foe_p = m.other(me)
    from .ai_features import _plain_dps
    ctx = {"my_dps": _plain_dps(me), "trade": damage.trade(m, me, foe_p)}
    ctx["obj"] = {id(o): objective(bot, me, o, ctx) for o in opts}
    ctx["pos"], ctx["pos_now"] = position_deltas(bot, me, opts, ctx)
    rows, out_names = [], None
    for i, opt in enumerate(opts):
        fs = Feats(names and i == 0)
        option_features(fs, bot, me, foe_p, opt, ctx)
        rows.append(fs.vals)
        if i == 0:
            out_names = fs.names
    return rows, out_names


_names = {}


def option_names():
    """Имена признаков варианта (OPTION_FEATURES) — по пробной партии."""
    if "v" not in _names:
        from .ai_env import AiBot
        from .match import Match
        m = Match(seed=1)
        b = AiBot(m, "blue")
        opts, _ = options(b, m.blue, (m.red.x, m.red.y))
        _names["v"] = features(b, m.blue, opts[:1], names=True)[1]
    return _names["v"]


def nearest_option(opts, goal, data):
    """Вариант, ближайший к выбору бота на правилах (дело и цель): того же вида, ближе всех к его точке. Подражание."""
    kind = GOAL_KIND.get(goal, "stay")
    point = _goal_point(goal, data) if data is not None else None
    same = [i for i, o in enumerate(opts) if o.kind == kind]
    if not same and kind == "heal":             # «домой» бота на правилах без ран — за патронами (пачка у фонтана)
        same = [i for i, o in enumerate(opts) if o.kind == "ammo"]
    if kind == "farm":
        same = [i for i in same if opts[i].start == "shoot" and opts[i].camp and data in opts[i].camp] or same
    if not same:
        return 0
    if point is None:
        return same[0]
    if kind == "farm":                          # у кемпа — ближайшая ко мне точка выстрела (так ходит хард)
        return same[0]
    return min(same, key=lambda i: math.hypot(opts[i].point[0] - point[0], opts[i].point[1] - point[1]))

