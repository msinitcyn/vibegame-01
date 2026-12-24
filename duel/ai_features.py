"""Входы сети ИИ-бота — по именам.

Каждый вход — (имя, значение) примерно в [-1, 1]. Сеть хранит список имён, на которых училась (`inputs`), и при
загрузке сопоставляет по ним: нового входа у старой сети нет — он ей 0, пропавший — сеть его не получает.
Поэтому входы можно добавлять куда угодно и сколько угодно — обученное не ломается (дообучение даёт новым
входам веса с нуля).

Два набора:
  * общие (common) — положение в партии: я, соперник, ячейки обоих (описателями из таблиц игры), эффекты
    (модификаторами и флагами), герои (свойствами), «Жжение» обоих, бёрст и размен (duel/damage.py), мобы и
    кемпы свойствами, лут, магазины, контроль поля;
  * признаки варианта (option) — у каждого варианта действия свои (duel/options.py, OPTION_FEATURES).

Поле — глазами синих: у красных всё повёрнуто на 180° (карта так устроена), и одна сеть играет за обе стороны.

    vals, names = common(bot, me, foe_seen, threats, names=True)
"""
import math

from . import config, damage
from .config import (BURST_WINDOWS, CAST_BURST, CAST_STATS, CHARGE_ITEMS, DURATION, GEAR_ITEMS, GEAR_STACK, HEIGHT, HEROES,
                     HP_UNIT, LAND_BURN_COOLDOWN, LAND_BURN_TIME, MOB_HIT_COOLDOWN, MOB_RANGE, MOB_REACH_EXTRA,
                     MOB_SHOT_COOLDOWN, MOB_SPEED, NEAR_CAMPS_FEATS, NEAR_MOBS_FEATS, TOP, XP_LEVELS,
                     XP_MOB)
from .effects import EFFECTS as EFFECT_TABLE
from .effects import mult as effect_mult
from .entities import zone_at
from .entities.mobs import mob_behavior
from .field import F
from .heroes import STATS, stat_at
from .items import SHELVED_ITEMS as RETIRED_ITEMS
from .items import ITEM_RANGE, ITEM_TARGETS, ITEMS, cast_spec, is_cast, item_level, item_price, mana_cost

MAX_LEVEL = len(XP_LEVELS)
SLOT_KINDS = tuple(sorted(k for k in ITEMS if k not in GEAR_ITEMS and k not in RETIRED_ITEMS))
EFFECT_NAMES = tuple(sorted(k for k in DURATION if k not in RETIRED_ITEMS))
EFFECT_MODS = tuple(sorted({m for e in EFFECT_TABLE.values() for m in (e.mods or {})}))
EFFECT_FLAGS = tuple(sorted({f for e in EFFECT_TABLE.values() for f in e.flags}))
GEARS = tuple(GEAR_ITEMS)
ZONES = ("own", "neutral", "arena", "foe", "mixed", "mobs")
SLOTS = 4                                    # ячеек у мага (в наблюдении)
# Нормировки характеристик кастов (CAST_STATS): значение / число ≈ [0, 1]
CAST_STAT_SCALE = {"damage": 10 * HP_UNIT, "dps": 5 * HP_UNIT, "radius": 300, "range": 1000, "time": 10, "stun": 3,
                   "heal": 5 * HP_UNIT, "length": 800, "boost": 2, "count": 10, "absorb": 10 * HP_UNIT, "miss": 1,
                   "hp": 20 * HP_UNIT, "taken": 2, "vamp": 1, "drain": 100, "slow": 1, "speed": 300}
CAST_STAT_KEYS = tuple(sorted(CAST_STAT_SCALE))
BURST_MODES = ("once", "dps", "every", "count", "onhit", "weapon", "control", "amp", "absorb")
HERO_STAT_SCALE = {"speed": 300, "hp": 60 * HP_UNIT, "ammo": 60, "range": 800, "shot_cd": 1.0, "damage": 5 * HP_UNIT,
                   "splash": 100, "melee_damage": 10 * HP_UNIT, "melee_range": 60, "melee_cd": 1.5, "mana": 200}
HP_SCALE = 150 * HP_UNIT                    # «много жизней»


def clip(v, lo=-1.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


class Feats:
    """Собирает входы: значения всегда, имена — только когда просят (первый раз)."""

    __slots__ = ("vals", "names")

    def __init__(self, names=False):
        self.vals = []
        self.names = [] if names else None

    def add(self, name, v):
        self.vals.append(float(v))
        if self.names is not None:
            self.names.append(name)

    def flags(self, prefix, value, options):
        for o in options:
            self.add(f"{prefix}.{o}", 1.0 if value == o else 0.0)


# ------------------------------------------------------------------ описатели

def item_desc(fs, prefix, kind, owner, kinds=True):
    """Описатель артефакта из таблиц игры: что делает, сколько стоит, чем бьёт (так сеть понимает и новые)."""
    level = getattr(owner, "level", 1) if owner is not None else 1
    has = kind is not None
    art = ITEMS.get(kind) if has else None
    fs.add(f"{prefix}.has", 1.0 if has else 0.0)
    cd = owner.inventory.cooldown(kind) if has and owner is not None else 0.0
    fs.add(f"{prefix}.cd", clip(cd / 10, 0.0))
    fs.add(f"{prefix}.ready", 1.0 if has and cd <= 0 else 0.0)
    full_of = getattr(getattr(owner, "inventory", None), "max_charges", None)
    full = (full_of(kind) if full_of else CHARGE_ITEMS.get(kind, 0)) if has else 0
    if owner is not None and full:
        idx = next((i for i, k in enumerate(owner.inventory.kinds()) if k == kind), None)
        left = owner.inventory.charge(idx) if idx is not None else 0
    else:
        left = 0
    fs.add(f"{prefix}.charges", left / full if full else 0.0)
    cost = mana_cost(kind) if has and is_cast(kind) else 0
    fs.add(f"{prefix}.cast", 1.0 if has and is_cast(kind) else 0.0)
    fs.add(f"{prefix}.mana_cost", clip(cost / 100, 0.0))
    fs.add(f"{prefix}.mana_ok", 1.0 if has and getattr(owner, "mana", 0) >= cost else 0.0)
    fs.add(f"{prefix}.level", item_level(kind) / 4 if has else 0.0)
    fs.add(f"{prefix}.price", clip((item_price(kind) or 0) / 300, 0.0) if has else 0.0)
    targets = ITEM_TARGETS.get(kind, frozenset()) if has else frozenset()
    for t in ("foe", "mob", "ally", "land"):
        fs.add(f"{prefix}.target.{t}", 1.0 if t in targets else 0.0)
    for t in ("self", "foe", "land"):
        fs.add(f"{prefix}.kind.{t}", 1.0 if art is not None and art[0] == t else 0.0)
    fs.add(f"{prefix}.reach", clip((ITEM_RANGE.get(kind) or 0) / 1000, 0.0) if has else 0.0)
    if has:
        cast, _, cooldown, _, _ = cast_spec(kind)
    else:
        cast = cooldown = 0.0
    fs.add(f"{prefix}.cast_time", clip(cast / 2, 0.0))
    fs.add(f"{prefix}.cooldown", clip(cooldown / 30, 0.0))
    stats = dict(CAST_STATS.get(kind, ())) if has else {}
    for key in CAST_STAT_KEYS:
        v = damage.value(stats[key], level) if key in stats else 0.0
        fs.add(f"{prefix}.stat.{key}", clip(v / CAST_STAT_SCALE[key], 0.0, 2.0))
    spec = CAST_BURST.get(kind) if has else None
    fs.flags(f"{prefix}.burst", spec[0] if spec else None, BURST_MODES)
    if kinds:
        fs.flags(f"{prefix}.is", kind, SLOT_KINDS)


def effects_desc(fs, prefix, u):
    """Эффекты на маге: каждый по имени (сколько осталось), плюс суммарно — модификаторы и флаги (новые эффекты
    сеть понимает по ним, не зная имени)."""
    eff = u.effects
    for e in EFFECT_NAMES:
        fs.add(f"{prefix}.effect.{e}", clip(eff.get(e, 0.0) / 8, 0.0))
    for m in EFFECT_MODS:
        fs.add(f"{prefix}.mod.{m}", clip(effect_mult(u, m) - 1.0))
    active = [EFFECT_TABLE[e] for e in eff if e in EFFECT_TABLE]
    for f in EFFECT_FLAGS:
        fs.add(f"{prefix}.flag.{f}", 1.0 if any(f in e.flags for e in active) else 0.0)
    fs.add(f"{prefix}.bad_effects", clip(sum(1 for e in active if e.bad) / 4, 0.0))
    fs.add(f"{prefix}.good_effects", clip(sum(1 for e in active if not e.bad) / 4, 0.0))


def hero_desc(fs, prefix, hero, level):
    """Герой свойствами (на его уровне) и по имени."""
    for name in STATS:
        fs.add(f"{prefix}.stat.{name}", clip(stat_at(hero, name, level) / HERO_STAT_SCALE.get(name, 1.0), -2.0, 2.0))
    fs.flags(f"{prefix}.is", hero, HEROES)


def mob_props(x):
    """Свойства моба для сети — из конфига и самого моба (новые мобы описываются этими же полями):
    жизни, скорость, урон, дальность, частота атаки, агр, тянет ли соседей, аура, призыв, награда."""
    b = mob_behavior(getattr(x, "behavior", "default"))
    ranged = bool(getattr(x, "ranged", False))
    reach = MOB_RANGE if ranged else getattr(x, "radius", 16) + 16 + MOB_REACH_EXTRA
    rate = 1.0 / (MOB_SHOT_COOLDOWN if ranged else MOB_HIT_COOLDOWN)
    return {
        "hp": x.hp, "max_hp": x.max_hp, "speed": getattr(x, "speed", MOB_SPEED), "damage": x.damage,
        "reach": reach, "rate": rate, "dps": x.damage * rate,
        "aggro": (b["sight_ranged"] if ranged else b["sight"]) + getattr(x, "radius", 16),
        "patience": b["patience"] or 0.0, "pull": float(b.get("pull", 0.0)),
        "aura_r": float(b.get("aura_r", 0.0)), "aura_power": float(b.get("aura_power", 0.0)),
        "summon": float(b.get("summon", 0.0)),
        "money": getattr(x, "money", 0), "xp": XP_MOB.get(getattr(x, "tier", "weak"), 1), "ranged": ranged,
    }


MOB_PROP_SCALE = {"hp": 30 * HP_UNIT, "max_hp": 30 * HP_UNIT, "speed": 300, "damage": 5 * HP_UNIT, "reach": 300,
                  "rate": 2.0, "dps": 5 * HP_UNIT, "aggro": 200, "patience": 10, "pull": 1, "aura_r": 300,
                  "aura_power": 2, "summon": 3, "money": 50, "xp": 5, "ranged": 1}


def mob_desc(fs, prefix, x, me, foe_p, flip):
    props = mob_props(x) if x is not None else None
    fs.add(f"{prefix}.has", 1.0 if x is not None else 0.0)
    for k, scale in MOB_PROP_SCALE.items():
        fs.add(f"{prefix}.{k}", clip(float(props[k]) / scale, 0.0, 2.0) if props else 0.0)
    if x is None:
        for k in ("dx", "dy", "dist", "angry_me", "angry_foe", "calm", "foe_dist"):
            fs.add(f"{prefix}.{k}", 0.0)
        return
    fs.add(f"{prefix}.dx", clip(flip * (x.x - me.x) / F().width))
    fs.add(f"{prefix}.dy", clip(flip * (x.y - me.y) / HEIGHT))
    fs.add(f"{prefix}.dist", clip(math.hypot(x.x - me.x, x.y - me.y) / 1000, 0.0))
    fs.add(f"{prefix}.angry_me", 1.0 if x.target is me else 0.0)
    fs.add(f"{prefix}.angry_foe", 1.0 if x.target is foe_p else 0.0)
    fs.add(f"{prefix}.calm", 1.0 if x.target is None else 0.0)
    fs.add(f"{prefix}.foe_dist", clip(math.hypot(x.x - foe_p.x, x.y - foe_p.y) / 1000, 0.0))


# ------------------------------------------------------------------ кемпы

def camps(match):
    """Спокойные мобы, сгруппированные в кемпы (ближе CAMP_JOIN — один кемп): [[моб, ...], ...]."""
    calm = [x for x in match.mobs if x.alive and x.zombie_of is None and x.target is None]
    groups = []
    for x in calm:
        for g in groups:
            if any(math.hypot(x.x - y.x, x.y - y.y) < config.CAMP_JOIN for y in g):
                g.append(x)
                break
        else:
            groups.append([x])
    return groups


def camp_center(group):
    return sum(x.x for x in group) / len(group), sum(x.y for x in group) / len(group)


def camp_desc(fs, prefix, group, me, foe_p, flip, match):
    fs.add(f"{prefix}.has", 1.0 if group else 0.0)
    if not group:
        for k in ("count", "hp", "dps", "money", "xp", "ranged", "dx", "dy", "dist", "foe_dist", "on_mob_land",
                  "zone_own", "zone_foe", "kill_s"):
            fs.add(f"{prefix}.{k}", 0.0)
        return
    props = [mob_props(x) for x in group]
    cx, cy = camp_center(group)
    hp = sum(p["hp"] for p in props)
    fs.add(f"{prefix}.count", clip(len(group) / 6, 0.0))
    fs.add(f"{prefix}.hp", clip(hp / (100 * HP_UNIT), 0.0))
    fs.add(f"{prefix}.dps", clip(sum(p["dps"] for p in props) / (10 * HP_UNIT), 0.0))
    fs.add(f"{prefix}.money", clip(sum(p["money"] for p in props) / 150, 0.0))
    fs.add(f"{prefix}.xp", clip(sum(p["xp"] for p in props) / 15, 0.0))
    fs.add(f"{prefix}.ranged", sum(p["ranged"] for p in props) / len(props))
    fs.add(f"{prefix}.dx", clip(flip * (cx - me.x) / F().width))
    fs.add(f"{prefix}.dy", clip(flip * (cy - me.y) / HEIGHT))
    fs.add(f"{prefix}.dist", clip(math.hypot(cx - me.x, cy - me.y) / 1000, 0.0))
    fs.add(f"{prefix}.foe_dist", clip(math.hypot(cx - foe_p.x, cy - foe_p.y) / 1000, 0.0))
    fs.add(f"{prefix}.on_mob_land", 1.0 if match.on_mob_land(cx, cy) else 0.0)
    owners = match.land_owners(match.zone_of(cx, cy))
    fs.add(f"{prefix}.zone_own", 1.0 if me.team in owners else 0.0)
    fs.add(f"{prefix}.zone_foe", 1.0 if foe_p.team in owners else 0.0)
    my_dps = _plain_dps(me)
    fs.add(f"{prefix}.kill_s", clip(hp / max(0.1, my_dps) / 60, 0.0))


def _plain_dps(p):
    """Урон пулями в секунду (без кастов) — для «сколько бить кемп»."""
    from .heroes import stat_of
    return stat_of(p, "damage") / max(0.05, stat_of(p, "shot_cd"))


# ------------------------------------------------------------------ контроль поля

def land_control(match, me, foe_p):
    """Доли поля (по центрам тайлов): моя земля, его земля, земля мобов. Без «Жжения» и т. п. — только владение."""
    from .routes import tile_zones
    zones = tile_zones(match)
    mine = his = mobs = 0
    for zone, owners in zones:
        if zone == "mobs":
            mobs += 1
            continue
        mine += me.team in owners
        his += foe_p.team in owners
    n = len(zones)
    return mine / n, his / n, mobs / n


# ------------------------------------------------------------------ общие входы

def wealth(p):
    """Деньги и вещи мага (вещи — по цене)."""
    kinds = [s.kind for s in p.inventory.slots if s.kind is not None for _ in range(s.count)]
    kinds += list(p.inventory.queue) + list(p.inventory.gear)
    return p.money + sum(item_price(k) or 0 for k in kinds)


def level_progress(p):
    """Уровень с долей до следующего (1.0 … MAX_LEVEL)."""
    lv = p.level
    if lv >= MAX_LEVEL:
        return float(lv)
    lo, hi = XP_LEVELS[lv - 1], XP_LEVELS[lv]
    return lv + clip((p.xp - lo) / max(1, hi - lo), 0.0, 1.0)


def _burn(fs, prefix, p):
    fs.add(f"{prefix}.burn.on", 1.0 if p.land_burn > 0 else 0.0)
    fs.add(f"{prefix}.burn.left", clip(p.land_burn / LAND_BURN_TIME, 0.0))
    fs.add(f"{prefix}.burn.cd", clip(p.land_burn_cd / LAND_BURN_COOLDOWN, 0.0))
    fs.add(f"{prefix}.burn.ready", 1.0 if p.land_burn <= 0 and p.land_burn_cd <= 0 else 0.0)


def _player(fs, prefix, p, m, flip, me):
    zone = zone_at(p.x, p.y)
    z = m.zone_of(p.x, p.y)
    owners = m.land_owners(z if z != "mobs" else zone)
    kind = "mobs" if z == "mobs" else "own" if owners == {p.team} or owners == (p.team,) else \
        "mixed" if p.team in owners else zone if zone in ("neutral", "arena") else "foe"
    fs.add(f"{prefix}.hp", clip(p.hp / max(1, p.max_hp), 0.0))
    fs.add(f"{prefix}.hp_abs", clip(p.hp / HP_SCALE, 0.0))
    fs.add(f"{prefix}.max_hp", clip(p.max_hp / HP_SCALE, 0.0))
    fs.add(f"{prefix}.shield", clip(getattr(p, "shield_hits", 0) / (10 * HP_UNIT), 0.0))
    fs.add(f"{prefix}.ammo", clip(p.ammo / 60, 0.0))
    fs.add(f"{prefix}.mana", clip(getattr(p, "mana", 0) / max(1, getattr(p, "max_mana", 1)), 0.0))
    fs.add(f"{prefix}.mana_abs", clip(getattr(p, "mana", 0) / 200, 0.0))
    fs.add(f"{prefix}.money", clip(p.money / 300, 0.0, 3.0))
    fs.add(f"{prefix}.wealth", clip(wealth(p) / config.WEALTH_NORM, 0.0, 3.0))
    fs.add(f"{prefix}.level", level_progress(p) / MAX_LEVEL)
    fs.add(f"{prefix}.speed", clip(p.speed / 300, 0.0))
    fs.add(f"{prefix}.x", flip * (p.x / F().width * 2 - 1))
    fs.add(f"{prefix}.y", flip * ((p.y - TOP) / (F().bottom - TOP) * 2 - 1))
    fs.add(f"{prefix}.dead", 1.0 if p.dead_at is not None else 0.0)
    fs.add(f"{prefix}.land_factor", clip(m.land_factor(p), 0.0))
    fs.add(f"{prefix}.cooldown", clip(p.cooldown / 1.0, 0.0))
    fs.flags(f"{prefix}.zone", kind, ZONES)
    fs.add(f"{prefix}.danger", 1.0 if m.danger(p)[0] > 0 else 0.0)
    fs.add(f"{prefix}.in_fountain", 1.0 if m.in_fountain(p) else 0.0)
    _burn(fs, prefix, p)
    kinds = list(p.inventory.kinds())[:SLOTS]
    kinds += [None] * (SLOTS - len(kinds))
    for i, kind in enumerate(kinds):
        item_desc(fs, f"{prefix}.slot{i}", kind, p)
    for g in GEARS:
        fs.add(f"{prefix}.gear.{g}", p.inventory.gear.count(g) / GEAR_STACK)
    effects_desc(fs, prefix, p)
    hero_desc(fs, f"{prefix}.hero", p.hero, p.level)


def _fight(fs, m, me, foe_p):
    """Бёрст и размен (duel/damage.py): мой по нему и его по мне — за окна, сейчас и после перезарядок."""
    for w in BURST_WINDOWS:
        mine = damage.burst(m, me, foe_p, w)
        his = damage.burst(m, foe_p, me, w)
        fs.add(f"burst.my.{w:g}", clip(mine.total / max(1, foe_p.max_hp), 0.0, 3.0))
        fs.add(f"burst.foe.{w:g}", clip(his.total / max(1, me.max_hp), 0.0, 3.0))
    ehp_me, ehp_foe = damage.ehp(me), damage.ehp(foe_p)
    for w in (2.0, 5.0):
        mine = damage.burst(m, me, foe_p, w).total
        his = damage.burst(m, foe_p, me, w).total
        fs.add(f"lethal.my.{w:g}", 1.0 if mine >= ehp_foe else 0.0)
        fs.add(f"lethal.foe.{w:g}", 1.0 if his >= ehp_me else 0.0)
        fs.add(f"margin.my.{w:g}", clip((mine - ehp_foe) / max(1, foe_p.max_hp)))
        fs.add(f"margin.foe.{w:g}", clip((his - ehp_me) / max(1, me.max_hp)))
        later_mine = damage.burst(m, me, foe_p, w, delay=5.0).total
        later_his = damage.burst(m, foe_p, me, w, delay=5.0).total
        fs.add(f"deferred.my.{w:g}", clip(later_mine / max(1, foe_p.max_hp), 0.0, 3.0))
        fs.add(f"deferred.foe.{w:g}", clip(later_his / max(1, me.max_hp), 0.0, 3.0))
    t = damage.trade(m, me, foe_p)
    fs.add("trade.my_ttk", clip(t.my_ttk / 30, 0.0))
    fs.add("trade.foe_ttk", clip(t.foe_ttk / 30, 0.0))
    fs.add("trade.worst", clip(math.log2(max(0.01, t.worst)) / 4))
    fs.add("ehp.me", clip(ehp_me / HP_SCALE, 0.0))
    fs.add("ehp.foe", clip(ehp_foe / HP_SCALE, 0.0))


def common(bot, me, foe_seen, threats, names=False):
    """Общие входы: (значения, имена или None)."""
    m = bot.match
    foe_p = m.other(me)
    flip = -1.0 if me.team == "red" else 1.0
    fs = Feats(names)
    fs.add("bias", 1.0)
    fs.add("time", clip(m.match_time / 600, 0.0, 2.0))
    _player(fs, "me", me, m, flip, me)
    _player(fs, "foe", foe_p, m, flip, me)
    if foe_seen is not None:
        dx, dy = foe_seen[0] - me.x, foe_seen[1] - me.y
        fs.add("seen.visible", 1.0)
        fs.add("seen.dx", clip(flip * dx / F().width))
        fs.add("seen.dy", clip(flip * dy / HEIGHT))
        fs.add("seen.dist", clip(math.hypot(dx, dy) / 1000, 0.0))
    else:
        for k in ("visible", "dx", "dy", "dist"):
            fs.add(f"seen.{k}", 0.0)
    fs.add("threat", clip(bot.threat_score(me.x, me.y, threats)))
    fs.add("item_cd", 1.0 if bot.item_cd > 0 else 0.0)
    _fight(fs, m, me, foe_p)
    mine, his, mobs = land_control(m, me, foe_p)
    fs.add("land.mine", mine)
    fs.add("land.foe", his)
    fs.add("land.mobs", mobs)
    fs.add("land.mob_rate", clip(m.mob_land_rate() * 20, 0.0))
    # мобы и кемпы — свойствами
    alive = sorted((x for x in m.mobs if x.alive and x.zombie_of is None),
                   key=lambda x: math.hypot(x.x - me.x, x.y - me.y))
    for i in range(NEAR_MOBS_FEATS):
        mob_desc(fs, f"mob{i}", alive[i] if i < len(alive) else None, me, foe_p, flip)
    angry = [x for x in alive if x.target is me]
    fs.add("mobs.angry_me", clip(len(angry) / 6, 0.0))
    fs.add("mobs.angry_dps", clip(sum(mob_props(x)["dps"] for x in angry) / (10 * HP_UNIT), 0.0))
    fs.add("mobs.angry_foe", clip(sum(1 for x in alive if x.target is foe_p) / 6, 0.0))
    fs.add("mobs.count", clip(len(alive) / 15, 0.0))
    groups = sorted(camps(m), key=lambda g: math.hypot(camp_center(g)[0] - me.x, camp_center(g)[1] - me.y))
    for i in range(NEAR_CAMPS_FEATS):
        camp_desc(fs, f"camp{i}", groups[i] if i < len(groups) else None, me, foe_p, flip, m)
    # лут и снабжение: ближайшие
    _near_points(fs, "art", [(a.x, a.y, item_level(a.kind) / 4) for a in m.artifacts], me, flip, 3)
    packs = [(a.x, a.y, clip(a.life / 10, 0.0)) for a in m.ammo_packs if a.life > 0
             and getattr(a, "kind", "ammo") == "ammo" and getattr(a, "team", None) in (None, me.team)]
    _near_points(fs, "pack", packs, me, flip, 2)
    _near_points(fs, "coin", [(c.x, c.y, clip(c.amount / 20, 0.0)) for c in m.money if c.life > 0], me, flip, 3)
    at = m.shop_for(me)
    shops = sorted(m.shops, key=lambda s: math.hypot(s.x - me.x, s.y - me.y))[:2]
    for i in range(2):
        s = shops[i] if i < len(shops) else None
        want = bot.shop_want(me, s) if s is not None else []
        fs.add(f"shop{i}.has", 1.0 if s is not None else 0.0)
        fs.add(f"shop{i}.dist", clip(math.hypot(s.x - me.x, s.y - me.y) / 1000, 0.0) if s else 0.0)
        fs.add(f"shop{i}.at", 1.0 if s is not None and s is at else 0.0)
        fs.add(f"shop{i}.want", clip(len(want) / 7, 0.0))
    return fs.vals, fs.names


def _near_points(fs, prefix, pts, me, flip, n):
    pts = sorted(pts, key=lambda p: math.hypot(p[0] - me.x, p[1] - me.y))[:n]
    for i in range(n):
        if i < len(pts):
            x, y, v = pts[i]
            fs.add(f"{prefix}{i}.has", 1.0)
            fs.add(f"{prefix}{i}.dx", clip(flip * (x - me.x) / F().width))
            fs.add(f"{prefix}{i}.dy", clip(flip * (y - me.y) / HEIGHT))
            fs.add(f"{prefix}{i}.dist", clip(math.hypot(x - me.x, y - me.y) / 1000, 0.0))
            fs.add(f"{prefix}{i}.value", v)
        else:
            for k in ("has", "dx", "dy", "dist", "value"):
                fs.add(f"{prefix}{i}.{k}", 0.0)


_names_cache = {}


def common_names():
    """Имена общих входов (по пробной партии; кешируются)."""
    if "common" not in _names_cache:
        from .ai_env import AiBot
        from .match import Match
        m = Match(seed=1)
        b = AiBot(m, "blue")
        _names_cache["common"] = common(b, m.blue, (m.red.x, m.red.y), [], names=True)[1]
    return _names_cache["common"]
