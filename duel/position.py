"""Положение для оценщика (duel/position_net.py): «медленное» состояние обоих магов и общее — то, что ход может
изменить и что можно предсказать на конец хода. Пуль и точных позиций тут нет (ими занимается сеть выбора).

Маг — MageView: копия его ресурсов (жизни, мана, патроны, деньги, опыт, ячейки, «Жжение», эффекты, грубая позиция).
Копию можно менять (предсказание «после хода» — project ниже) и считать по ней признаки, не трогая матч.
Общее — SharedView: время, земля, кемпы по полосам поля, злые мобы; хранится глазами синего, для красного
отражается (shared_feats(..., team)).

    me, foe, sh = MageView.of(m, m.blue), MageView.of(m, m.red), SharedView.of(m)
    a = side_feats(me) + side_feats(foe) + shared_feats(sh, "blue")      # вход сети глазами синего
"""
import copy
import math

from . import config
from .ai_features import (EFFECT_NAMES, GEARS, MAX_LEVEL, SLOTS, ZONES, Feats, clip, effects_desc, hero_desc, item_desc,
                          level_progress, mob_props, wealth)
from .config import GEAR_STACK, HP_UNIT, LAND_BURN_COOLDOWN, LAND_BURN_TIME
from .entities import zone_at

HP_SCALE = 150 * HP_UNIT                         # «много жизней» (как у сети выбора)


class _InvView:
    """То, что описателю ячейки (ai_features.item_desc) нужно от инвентаря: виды, кулдауны, заряды."""

    def __init__(self, kinds, cooldowns, charges, gear):
        self._kinds, self.cooldowns, self._charges, self.gear = kinds, cooldowns, charges, gear

    def kinds(self):
        return list(self._kinds)

    def cooldown(self, kind):
        return self.cooldowns.get(kind, 0.0) if kind else 0.0

    def charge(self, slot):
        return self._charges[slot] if 0 <= slot < len(self._charges) else 0


class MageView:
    """Ресурсы мага — копия, которую можно менять (project). Поля названы как у мага, чтобы работали описатели
    ai_features (item_desc, effects_desc, level_progress)."""

    @classmethod
    def of(cls, m, p):
        v = cls()
        foe = m.other(p)
        v.team, v.hero, v.level, v.xp = p.team, p.hero, p.level, p.xp
        v.hp, v.max_hp = float(p.hp), float(p.max_hp)
        v.shield_hits = float(getattr(p, "shield_hits", 0))
        v.mana, v.max_mana = float(getattr(p, "mana", 0)), float(getattr(p, "max_mana", 0))
        v.ammo, v.money = float(p.ammo), float(p.money)
        v.wealth = float(wealth(p))
        v.land_burn, v.land_burn_cd = float(p.land_burn), float(p.land_burn_cd)
        v.effects = dict(p.effects)
        v.dead = p.dead_at is not None
        v.lives = float(getattr(p, "lives", 1) or 0)
        v.zone = _zone_kind(m, p)
        spot = m.fountains().get(p.team, (p.x, p.y))
        v.d_fountain = math.hypot(p.x - spot[0], p.y - spot[1])
        v.d_foe = math.hypot(p.x - foe.x, p.y - foe.y)
        v.in_fountain = bool(m.in_fountain(p))
        inv = p.inventory
        kinds = list(inv.kinds())[:SLOTS]
        v.inventory = _InvView(kinds, dict(inv.cooldowns), [inv.charge(i) for i in range(len(kinds))],
                               list(inv.gear))
        return v

    def copy(self):
        v = copy.copy(self)
        v.effects = dict(self.effects)
        inv = self.inventory
        v.inventory = _InvView(list(inv._kinds), dict(inv.cooldowns), list(inv._charges), list(inv.gear))
        return v


def _zone_kind(m, p):
    zone = zone_at(p.x, p.y)
    z = m.zone_of(p.x, p.y)
    if z == "mobs":
        return "mobs"
    owners = m.land_owners(z)
    if p.team in owners:
        return "own" if len(owners) == 1 else "mixed"
    return zone if zone in ("neutral", "arena") else "foe"


class SharedView:
    """Общее — глазами синего: время, земля (синего, красного, мобов), темп наступления мобов, спокойные мобы по
    полосам поля от синего фонтана к красному (POSITION_SIDE_ZONES), злые мобы на каждого мага."""

    @classmethod
    def of(cls, m):
        from .ai_features import land_control
        s = cls()
        blue, red = m.player("blue"), m.player("red")
        s.time = m.match_time
        s.land_blue, s.land_red, s.land_mobs = land_control(m, blue, red)
        s.mob_rate = m.mob_land_rate()
        n = config.POSITION_SIDE_ZONES
        s.bands = [{"count": 0.0, "money": 0.0, "xp": 0.0, "hp": 0.0} for _ in range(n)]
        s.angry = {"blue": [0.0, 0.0], "red": [0.0, 0.0]}            # [число, урон в секунду]
        fb, fr = m.fountains()["blue"], m.fountains()["red"]
        dx, dy = fr[0] - fb[0], fr[1] - fb[1]
        dd = dx * dx + dy * dy or 1.0
        for x in m.mobs:
            if not x.alive or x.zombie_of is not None:
                continue
            props = mob_props(x)
            if x.target is not None:
                who = getattr(x.target, "team", None)
                if who in s.angry:
                    s.angry[who][0] += 1
                    s.angry[who][1] += props["dps"]
                continue
            k = ((x.x - fb[0]) * dx + (x.y - fb[1]) * dy) / dd       # 0 — у синего фонтана, 1 — у красного
            b = s.bands[min(n - 1, max(0, int(k * n)))]
            b["count"] += 1
            b["money"] += props["money"]
            b["xp"] += props["xp"]
            b["hp"] += x.hp
        return s

    def copy(self):
        s = copy.copy(self)
        s.bands = [dict(b) for b in self.bands]
        s.angry = {k: list(v) for k, v in self.angry.items()}
        return s


# ------------------------------------------------------------------ признаки

def side_feats(v, prefix="me", names=False):
    """Признаки мага (значения; с names=True — и имена: (значения, имена))."""
    fs = Feats(names)
    fs.add(f"{prefix}.hp", clip(v.hp / max(1.0, v.max_hp), 0.0) if not v.dead else 0.0)
    fs.add(f"{prefix}.hp_abs", clip(v.hp / HP_SCALE, 0.0) if not v.dead else 0.0)
    fs.add(f"{prefix}.max_hp", clip(v.max_hp / HP_SCALE, 0.0))
    fs.add(f"{prefix}.shield", clip(v.shield_hits / (10 * HP_UNIT), 0.0))
    fs.add(f"{prefix}.ammo", clip(v.ammo / 60, 0.0, 3.0))
    fs.add(f"{prefix}.ammo_low", clip(v.ammo / 10, 0.0))          # мало или нет — отдельно (10 и 110 — разница)
    fs.add(f"{prefix}.mana", clip(v.mana / max(1.0, v.max_mana), 0.0))
    fs.add(f"{prefix}.mana_abs", clip(v.mana / 200, 0.0))
    fs.add(f"{prefix}.money", clip(v.money / 300, 0.0, 3.0))
    fs.add(f"{prefix}.wealth", clip(v.wealth / config.WEALTH_NORM, 0.0, 3.0))
    fs.add(f"{prefix}.level", level_progress(v) / MAX_LEVEL)
    fs.add(f"{prefix}.dead", 1.0 if v.dead else 0.0)
    fs.add(f"{prefix}.lives", clip(v.lives / 3, 0.0))
    fs.add(f"{prefix}.burn.on", 1.0 if v.land_burn > 0 else 0.0)
    fs.add(f"{prefix}.burn.left", clip(v.land_burn / LAND_BURN_TIME, 0.0))
    fs.add(f"{prefix}.burn.cd", clip(v.land_burn_cd / LAND_BURN_COOLDOWN, 0.0))
    fs.flags(f"{prefix}.zone", v.zone, ZONES)
    fs.add(f"{prefix}.in_fountain", 1.0 if v.in_fountain else 0.0)
    fs.add(f"{prefix}.d_fountain", clip(v.d_fountain / 1000, 0.0, 2.0))
    fs.add(f"{prefix}.d_foe", clip(v.d_foe / 1000, 0.0, 2.0))
    kinds = v.inventory.kinds()[:SLOTS]
    kinds += [None] * (SLOTS - len(kinds))
    for i, kind in enumerate(kinds):
        item_desc(fs, f"{prefix}.slot{i}", kind, v, kinds=False)   # вид — свойствами (флаги всех видов — сотни входов)
    for g in GEARS:
        fs.add(f"{prefix}.gear.{g}", v.inventory.gear.count(g) / GEAR_STACK)
    effects_desc(fs, prefix, v)
    hero_desc(fs, f"{prefix}.hero", v.hero, v.level)
    return (fs.vals, fs.names) if names else fs.vals


def shared_feats(s, team, names=False):
    """Общие признаки глазами team: «моё» и «его» — от его стороны, полосы — от его фонтана."""
    fs = Feats(names)
    red = team == "red"
    fs.add("time", clip(s.time / 600, 0.0, 3.0))
    fs.add("land.mine", s.land_red if red else s.land_blue)
    fs.add("land.foe", s.land_blue if red else s.land_red)
    fs.add("land.mobs", s.land_mobs)
    fs.add("land.mob_rate", clip(s.mob_rate * 20, 0.0))
    bands = list(reversed(s.bands)) if red else s.bands
    for i, b in enumerate(bands):
        fs.add(f"camps{i}.count", clip(b["count"] / 10, 0.0))
        fs.add(f"camps{i}.money", clip(b["money"] / 300, 0.0))
        fs.add(f"camps{i}.xp", clip(b["xp"] / 30, 0.0))
        fs.add(f"camps{i}.hp", clip(b["hp"] / (300 * HP_UNIT), 0.0))
    me, foe = ("red", "blue") if red else ("blue", "red")
    fs.add("angry.me", clip(s.angry[me][0] / 6, 0.0))
    fs.add("angry.me_dps", clip(s.angry[me][1] / (10 * HP_UNIT), 0.0))
    fs.add("angry.foe", clip(s.angry[foe][0] / 6, 0.0))
    fs.add("angry.foe_dps", clip(s.angry[foe][1] / (10 * HP_UNIT), 0.0))
    return (fs.vals, fs.names) if names else fs.vals


def pair_inputs(me, foe, s):
    """Входы оценщика для пары: (глазами me, глазами foe) — сеть считает σ(g(первое) − g(второе))."""
    a_me, a_foe = side_feats(me), side_feats(foe)
    return (a_me + a_foe + shared_feats(s, me.team), a_foe + a_me + shared_feats(s, foe.team))


_names = {}


def input_names():
    """Имена входов оценщика (по пробной партии; кешируются): маг, соперник, общее."""
    if "v" not in _names:
        from .match import Match
        m = Match(seed=1)
        me, foe, s = MageView.of(m, m.blue), MageView.of(m, m.red), SharedView.of(m)
        _names["v"] = (side_feats(me, "me", True)[1] + side_feats(foe, "foe", True)[1]
                       + shared_feats(s, "blue", True)[1])
    return _names["v"]


# ------------------------------------------------------------------ после хода

def age(v, dt):
    """Маг через dt секунд «как есть»: кулдауны, «Жжение» и эффекты убывают."""
    inv = v.inventory
    inv.cooldowns = {k: c - dt for k, c in inv.cooldowns.items() if c - dt > 0}
    v.land_burn = max(0.0, v.land_burn - dt)
    v.land_burn_cd = max(0.0, v.land_burn_cd - dt)
    v.effects = {k: e - dt for k, e in v.effects.items() if not isinstance(e, (int, float)) or e - dt > 0}
    return v


def gain(v, money=0.0, xp=0.0):
    """Деньги и опыт магу (уровень — по опыту, как в игре: duel/heroes.level_for)."""
    from .heroes import level_for
    v.money += money
    v.wealth += money
    v.xp += xp
    lv = level_for(v.xp)
    if lv > v.level:                             # новый уровень: жизни растут на прирост героя (и запас, и сами)
        from .heroes import stat_at
        grow = stat_at(v.hero, "hp", lv) - stat_at(v.hero, "hp", v.level)
        v.max_hp += grow
        v.hp += grow
        v.level = lv
    return v


def project(m, me, foe, sh, opt, obj, foe_rate, point_zone, duel_hits=(0.0, 0.0)):
    """Положение на конец хода: me, foe, sh (копии) меняются по цели варианта.
    obj — что даёт и чего стоит цель (duel/options.objective: деньги, опыт, доли жизней, патронов, маны, время,
    урон долей жизней); foe_rate — (деньги/с, опыт/с) соперника; point_zone — чья земля в точке хода;
    duel_hits — урон (мне, ему) в бою за ход. Возвращает (me, foe, sh)."""
    from .config import AMMO_PLENTY
    dt = obj["time"]
    hp0 = me.hp
    age(me, dt)
    gain(me, obj["money"], obj["xp"])
    me.hp = min(me.max_hp, me.hp + obj["heal"] * me.max_hp) - obj["dmg"] * hp0 - duel_hits[0]
    if me.hp <= 0:
        me.hp, me.dead = 0.0, True
    me.ammo = max(0.0, me.ammo + obj["ammo"] * AMMO_PLENTY - obj.get("shots", 0.0))
    me.mana = min(me.max_mana, me.mana + obj["mana"] * me.max_mana)
    px, py = opt.point
    spot = m.fountains().get(me.team, (px, py))
    me.d_fountain = math.hypot(px - spot[0], py - spot[1])
    me.in_fountain = opt.kind == "heal"
    me.zone = "own" if me.in_fountain else point_zone
    # соперник — своим темпом (сколько набирал, пока бот его видел), его кулдауны тоже идут
    age(foe, dt)
    gain(foe, foe_rate[0] * dt, foe_rate[1] * dt)
    foe.hp -= duel_hits[1]
    if foe.hp <= 0:
        foe.hp, foe.dead = 0.0, True
    me.d_foe = foe.d_foe = math.hypot(px - foe_pos(m, me)[0], py - foe_pos(m, me)[1])
    # общее: время идёт; кемп убит — его награда уходит из полосы
    sh.time += dt
    if opt.camp:
        fb, fr = m.fountains()["blue"], m.fountains()["red"]
        dx, dy = fr[0] - fb[0], fr[1] - fb[1]
        dd = dx * dx + dy * dy or 1.0
        n = len(sh.bands)
        for x in opt.camp:
            k = ((x.x - fb[0]) * dx + (x.y - fb[1]) * dy) / dd
            b = sh.bands[min(n - 1, max(0, int(k * n)))]
            props = mob_props(x)
            b["count"] = max(0.0, b["count"] - 1)
            b["money"] = max(0.0, b["money"] - props["money"])
            b["xp"] = max(0.0, b["xp"] - props["xp"])
            b["hp"] = max(0.0, b["hp"] - x.hp)
    return me, foe, sh


def foe_pos(m, me):
    foe = m.other(me)
    return foe.x, foe.y


class FoeMemory:
    """Соперник глазами бота (туман): последнее увиденное — его MageView, кулдауны и эффекты убывают на прошедшее
    время; темп (деньги и опыт в секунду) — по тому, что бот видел за последние FOE_RATE_WINDOW секунд."""

    def __init__(self):
        self.view, self.at = None, None
        self.seen = []                           # [(время, деньги и вещи, опыт)]

    def update(self, m, me, visible):
        foe = m.other(me)
        now = m.match_time
        if visible or self.view is None:
            self.view, self.at = MageView.of(m, foe), now
            self.seen.append((now, wealth(foe), float(foe.xp)))
            while self.seen and now - self.seen[0][0] > config.FOE_RATE_WINDOW:
                self.seen.pop(0)

    def current(self, m):
        """Видимый соперник сейчас: последнее увиденное, «состаренное» до сейчас (копия)."""
        v = self.view.copy()
        return age(v, max(0.0, m.match_time - self.at))

    def rate(self):
        if len(self.seen) < 2:
            return 0.0, 0.0
        (t0, w0, x0), (t1, w1, x1) = self.seen[0], self.seen[-1]
        dt = max(1.0, t1 - t0)
        return max(0.0, (w1 - w0) / dt), max(0.0, (x1 - x0) / dt)


__all__ = ["MageView", "SharedView", "side_feats", "shared_feats", "pair_inputs", "input_names", "EFFECT_NAMES", "project", "age",
           "gain", "FoeMemory"]
