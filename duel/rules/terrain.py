"""Земля под ногами: чужая земля и арена (урон, замедление), следы, препятствия, рамки поля.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from ..field import F
from ..config import (DEFLECT_FX, ICE_STEP, ARENA_DPS, ARENA_SLOW, FOE_LAND_SLOW, FOE_LAND_DPS, TOP,
                      WATER_DPS, ACID_DAMAGE, ACID_TICK)
from ..entities import IceTrail, in_arena, zone_at



class TerrainRules:
    def on_trail(self, p, owner):
        """Маг p стоит на ледяном следе хозяина owner."""
        return any(t.owner.team == owner.team and t.under(p.x, p.y) for t in self.ice)   # след — земля команды

    def lands_swapped(self):
        """«Смена земель» действует (у кого-то из магов): земли сторон поменялись хозяевами."""
        return any("landswap" in q.effects for q in self.players)

    def foe_zone_of(self, p):
        """Чья земля сейчас чужая для мага p: обычно — соперника, при «Смене земель» — своя."""
        own = "blue" if p.dir > 0 else "red"
        return own if self.lands_swapped() else p.foe_zone

    def water_at(self, p):
        """Лужа под магом p (своя или врага) или None."""
        return next((w for w in self.water if w.under(p.x, p.y)), None)

    def enemy_water(self, p):
        """Лужа врага под магом p (вода или уже превращённая Землёй) или None."""
        return next((w for w in self.water if w.owner.team != p.team and w.under(p.x, p.y)), None)

    def ground_slow(self, p):
        """Замедление земли под магом. «Ледяная тропа» — земля Холода на время: на чужой тропе — как на чужой
        земле (медленнее, и жжёт — см. danger); с действующей тропой или на своём следе чужая земля не
        замедляет. «Твёрдая почва» Земли снимает замедление чужой земли (и чужой тропы) и арены мобов. Иначе арена замедляет всегда."""
        firm = "firmground" in p.effects
        if self.on_trail(p, self.other(p)):
            return 1.0 if firm else FOE_LAND_SLOW
        water = self.water_at(p)
        if water is not None:
            if water.owner.team == p.team:
                return 1.0                    # своя лужа — своя земля
            if not (firm or "icewalk" in p.effects or self.on_trail(p, p)):
                return FOE_LAND_SLOW          # лужа Воды — чужая земля: замедляет
        zone = zone_at(p.x, p.y)
        if zone == self.foe_zone_of(p):
            return 1.0 if (firm or "icewalk" in p.effects or self.on_trail(p, p)) else FOE_LAND_SLOW
        ice = "icewalk" in p.effects or self.on_trail(p, p)         # тропа — земля Холода: и в арене как дома
        return ARENA_SLOW if zone == "arena" and not (firm or ice) else 1.0

    def danger(self, p):
        """Опасная земля под магом: (жизней в секунду, чья стихия жжёт — герой или "arena") или (0, None).
        Чужая земля и след соперника — FOE_LAND_DPS, арена мобов — ARENA_DPS; «Ледяная тропа» и свой
        след спасают от чужой земли и арены (не от следа соперника)."""
        foe = self.other(p)
        if self.on_trail(p, foe):
            return FOE_LAND_DPS, foe.hero
        if "icewalk" in p.effects or self.on_trail(p, p):
            return 0, None
        water = self.water_at(p)
        if water is not None:
            if water.owner.team == p.team:
                return 0, None                # своя лужа перекрывает чужую землю под ней
            if "firmground" not in p.effects:
                return (FOE_LAND_DPS if water.earth else WATER_DPS), ("earth" if water.earth else "water")
        if zone_at(p.x, p.y) == self.foe_zone_of(p):
            return FOE_LAND_DPS, foe.hero
        if in_arena(p.x, p.y) and "firmground" not in p.effects:      # «Твёрдая почва»: арена не жжёт
            return ARENA_DPS, "arena"
        return 0, None

    def in_danger(self, p):
        return self.danger(p)[0] > 0

    def ring_stops(self, x0, y0, x1, y1):
        return any(r.stops(x0, y0, x1, y1) for r in self.rings)

    def blocked(self, x, y, r):
        """Круг (x, y, r) физической природы упирается в препятствие (duel/rules/obstacles.py)."""
        return self.blocked_at(x, y, r) is not None

    def constrain(self, p):
        """Маг: в пределах поля, не в препятствиях, не сквозь огненную стену."""
        r = p.radius
        p.x = max(F().left + r, min(F().right - r, p.x))
        p.y = max(TOP + r, min(F().bottom - r, p.y))
        self.push_body(p)                     # препятствия держат всех — и своих
        p.x = max(F().left + r, min(F().right - r, p.x))
        p.y = max(TOP + r, min(F().bottom - r, p.y))
        for ring in self.rings:               # огненную стену не пересечь
            ring.keep(p)

    def update_ice(self, p):
        """Под «Ледяной тропой» за магом остаётся след — кусок каждые ICE_STEP пикселей."""
        if "icewalk" not in p.effects:
            self.trail_last.pop(p, None)
            return
        last = self.trail_last.get(p)
        if last is None or math.hypot(p.x - last[0], p.y - last[1]) >= ICE_STEP:
            self.ice.append(IceTrail(p.x, p.y, p))
            self.trail_last[p] = (p.x, p.y)

    def acid_damage(self, rain):
        """Один тик кислоты: всем героям, двойникам и мобам под облаком."""
        for q in list(self.players) + list(self.clones):
            if getattr(q, "dead_at", None) is not None or getattr(q, "out", False):
                continue
            if math.hypot(q.x - rain.x, q.y - rain.y) <= rain.r + q.radius:
                if not q.shield_absorb(ACID_DAMAGE):
                    self.hurt_unit(q, ACID_DAMAGE)
        for m in self.mobs:
            if m.alive and math.hypot(m.x - rain.x, m.y - rain.y) <= rain.r + m.radius:
                m.hurt(rain.owner, ACID_DAMAGE)

    def age_terrain(self, dt):
        """Лёд тает, огненные круги догорают (стена деревьев — препятствие, age_obstacles)."""
        for t in self.ice:
            t.life -= dt
        self.ice = [t for t in self.ice if t.life > 0]
        for ring in self.rings:
            ring.life -= dt
        self.rings = [r for r in self.rings if r.life > 0]
        for w in self.water:
            w.life -= dt
        self.water = [w for w in self.water if w.life > 0]
        for a in self.acid:
            a.life -= dt
            a.tick -= dt
            if a.life > 0 and a.tick <= 0:
                a.tick += ACID_TICK
                self.acid_damage(a)
        self.acid = [a for a in self.acid if a.life > 0]
        for d in self.deflects:
            d[4] += dt
        self.deflects = [d for d in self.deflects if d[4] < DEFLECT_FX]
