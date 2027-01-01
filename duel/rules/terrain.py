"""Земля под ногами: чужая земля и арена (урон, замедление), следы, препятствия, рамки поля.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from ..field import F
from ..roads import on_road
from ..config import (
    ADVENTURE_CELL, OWN_LAND_CALM_MULT, OWN_LAND_SPEED,
    CALM_DELAY, CALM_REGEN, FOUNTAIN_POS, FOUNTAIN_R, FOUNTAIN_REGEN,
    MANA_REGEN, FOUNTAIN_MANA_REGEN, INCOME, HEAL_FX, DEFLECT_FX, ICE_STEP, ARENA_DPS, ARENA_SLOW, FOE_LAND_SLOW, FOE_LAND_DPS, TOP, LAND_IMMUNE_LEVEL,
                      WATER_DPS, ACID_TICK, LAND_BURN_TIME, LAND_BURN_COOLDOWN, LAND_DAMAGE,
                      MOB_BURN_HIT_AGGRO, LAND_BURN_REGEN, ROCKET_FIRE_DPS, POTION_HEAL, POTION_MANA, POTION_TIME,
)
from .. import scaling
from ..entities import Blast, IceTrail, in_arena, zone_at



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
        if self.on_trail(p, self.other(p)):           # ранг V тропы: ещё и вязнет (ICE_TRAIL_SLOW)
            return 1.0 if firm else self.land_slow(p) * (1.0 - scaling.of("ICE_TRAIL_SLOW", self.other(p)))
        water = self.water_at(p)
        if water is not None:
            if water.owner.team == p.team:
                return 1.0                    # своя лужа — своя земля
            if not (firm or "icewalk" in p.effects or self.on_trail(p, p)):
                return self.land_slow(p)          # лужа Воды — чужая земля: замедляет
        zone = self.zone_of(p.x, p.y)
        if zone == self.foe_zone_of(p):
            return 1.0 if (firm or "icewalk" in p.effects or self.on_trail(p, p)) else self.land_slow(p)
        ice = "icewalk" in p.effects or self.on_trail(p, p)         # тропа — земля Холода: и в арене как дома
        if self.__dict__.get("adventure") is not None and p.team in self.land_owners(zone):
            return OWN_LAND_SPEED             # приключение: по своей земле — быстрее
        return ARENA_SLOW if zone == "arena" and not (firm or ice) else 1.0

    def zone_of(self, x, y):
        """Зона в точке с учётом земли мобов ("mobs" — ничья: ману не копит, «Жжение» хозяина её не касается).
        Приключение: своя клетка мага (level.own) — земля его команды (земля мобов — поверх)."""
        if self.on_mob_land(x, y):
            return "mobs"
        lv = self.__dict__.get("adventure")
        if lv is not None and lv.own and \
                (int(x // ADVENTURE_CELL), int((y - TOP) // ADVENTURE_CELL)) in lv.own:
            return self.blue.team
        return zone_at(x, y)

    def land_owner(self, zone):
        """Чья команда хозяйка земли zone ("blue"/"red"; арена и нейтральная — ничья). «Смена земель» меняет хозяев."""
        if zone not in ("blue", "red"):
            return None
        if self.lands_swapped():
            return "red" if zone == "blue" else "blue"
        return zone

    def land_owners(self, zone):
        """Команды-хозяйки земли zone: своя земля — одна, смешанный круг в центре — обе, остальное — никто."""
        if zone == "mixed":
            return ("blue", "red")
        owner = self.land_owner(zone)
        return (owner,) if owner else ()

    def land_burning(self, team):
        """У команды team включено «Жжение земли» (у кого-то из её магов)."""
        return any(q.team == team and q.land_burn > 0 for q in self.players)

    def toggle_land_burn(self, p):
        """Кнопка «Жжение земли»: своя земля жжёт LAND_BURN_TIME, потом перезарядка LAND_BURN_COOLDOWN."""
        if p.land_burn > 0 or p.land_burn_cd > 0:
            return False
        p.land_burn = LAND_BURN_TIME
        self.emit("land_burn", p.id)
        return True

    def age_land_burn(self, p, dt):
        if p.land_burn > 0:
            p.land_burn -= dt
            if p.land_burn <= 0:
                p.land_burn = 0.0
                p.land_burn_cd = LAND_BURN_COOLDOWN
        elif p.land_burn_cd > 0:
            p.land_burn_cd = max(0.0, p.land_burn_cd - dt * self.land_burn_rate(p))

    def land_burn_rate(self, p):
        """Как быстро у мага откатывается «Жжение земли»: «Смена земель» (по рангу) ускоряет откат своей команде
        (LANDSWAP_CD_MINE) и замедляет соперникам (LANDSWAP_CD_FOE)."""
        k = 1.0
        for q in self.players:
            if "landswap" in q.effects and q.dead_at is None:
                rank = q.effect_ranks.get("landswap", 1)
                k *= scaling.scaled("LANDSWAP_CD_MINE" if q.team == p.team else "LANDSWAP_CD_FOE", rank)
        return k

    def fountains(self):
        """{команда: (x, y)} — свой фонтан: синий в левом верхнем углу поля, красный — поворот на 180°."""
        f = F()
        x, y = f.left + FOUNTAIN_POS[0], f.top + FOUNTAIN_POS[1]
        cx, cy = f.arena
        return {"blue": (x, y), "red": (2 * cx - x, 2 * cy - y)}

    def foe_fountain_at(self, p):
        """Хозяин чужого фонтана, в котором стоит маг p, или None."""
        for team, (x, y) in self.fountains().items():
            if team != p.team and math.hypot(p.x - x, p.y - y) <= FOUNTAIN_R:
                return next((q for q in self.players if q.team == team), None)
        return None

    def in_fountain(self, p):
        spot = self.fountains().get(p.team)
        return spot is not None and math.hypot(p.x - spot[0], p.y - spot[1]) <= FOUNTAIN_R

    def hp_regen(self, dt):
        """Жизни магов: в своём фонтане — FOUNTAIN_REGEN/с; не получал урона CALM_DELAY с — CALM_REGEN/с;
        своя горящая земля — LAND_BURN_REGEN/с. Из нескольких — самое быстрое."""
        burn = FOE_LAND_DPS * LAND_DAMAGE if LAND_BURN_REGEN is None else LAND_BURN_REGEN
        for p in self.players:
            if p.dead_at is not None or getattr(p, "out", False):
                p.calm_t = 0.0
                continue
            if p.hp < getattr(p, "hp_seen", p.hp):
                p.calm_t = 0.0                    # получил урон — восстановление вне боя заново
            else:
                p.calm_t = getattr(p, "calm_t", 0.0) + dt
            rate = 0.0
            own = p.team in self.land_owners(self.zone_of(p.x, p.y))
            if self.in_fountain(p):
                rate = FOUNTAIN_REGEN
            if burn > 0 and own and self.land_burning(p.team):
                rate = max(rate, burn)
            loud = rate                           # фонтан и горящая земля — со вспышкой
            if p.calm_t >= CALM_DELAY:            # вне боя; на своей земле — быстрее (тихо, без вспышки)
                rate = max(rate, CALM_REGEN * (OWN_LAND_CALM_MULT if own else 1.0))
            if "heal_potion" in p.effects:        # банка — поверх всего остального
                rate += POTION_HEAL / POTION_TIME
            if rate <= 0 or p.hp >= p.max_hp:
                p.land_regen_t = 0.0
            else:
                p.land_regen_t = getattr(p, "land_regen_t", 0.0) + dt
                while p.land_regen_t >= 1 / rate and p.hp < p.max_hp:
                    p.land_regen_t -= 1 / rate
                    p.hp = min(p.max_hp, p.hp + 1)
                    if loud > CALM_REGEN and p.heal_fx <= 0:
                        p.heal_fx = HEAL_FX   # фонтан и земля — со вспышкой; тихое восстановление — без
            p.hp_seen = p.hp

    def land_regen(self, dt):
        """Жгущая земля лечит своих: магов её команды и их прирученных мобов — LAND_BURN_REGEN жизней в секунду
        (None — столько же, сколько она жжёт чужих)."""
        self.hp_regen(dt)
        rate = FOE_LAND_DPS * LAND_DAMAGE if LAND_BURN_REGEN is None else LAND_BURN_REGEN
        if rate <= 0:
            return
        for m in self.mobs:
            if not m.alive or m.zombie_of is None:
                continue
            team = m.zombie_of.team
            if team not in self.land_owners(self.zone_of(m.x, m.y)) or not self.land_burning(team) or m.hp >= m.max_hp:
                m.land_regen_t = 0.0
                continue
            m.land_regen_t = getattr(m, "land_regen_t", 0.0) + dt
            while m.land_regen_t >= 1 / rate and m.hp < m.max_hp:
                m.land_regen_t -= 1 / rate
                m.hp = min(m.max_hp, m.hp + 1)

    def mana_regen(self, dt):
        """Мана копится на своей земле и в смешанном центре (MANA_REGEN в секунду); на чужой и нейтральной — нет.
        Здесь же родной каст героя возвращается в ячейку (новый герой после гибели, сценки)."""
        for p in self.players:
            self.ensure_native(p)
            if INCOME > 0 and self.started and p.dead_at is None and not getattr(p, "out", False):
                p.income_t = getattr(p, "income_t", 0.0) + dt     # пассивный доход: монета раз в 1/INCOME с
                while p.income_t >= 1 / INCOME:
                    p.income_t -= 1 / INCOME
                    p.money += 1
            if p.dead_at is not None or getattr(p, "out", False) or p.mana >= p.max_mana:
                continue
            if "mana_potion" in p.effects:        # банка — где угодно, поверх земли
                p.mana = min(p.max_mana, p.mana + POTION_MANA / POTION_TIME * dt)
            if p.team in self.land_owners(self.zone_of(p.x, p.y)) and "drained" not in p.effects:
                rate = max(MANA_REGEN, FOUNTAIN_MANA_REGEN) if self.in_fountain(p) else MANA_REGEN
                p.mana = min(p.max_mana, p.mana + rate * dt)      # свой фонтан восстанавливает и ману

    def burn_mobs(self, dt):
        """Жгущая земля жжёт и мобов (кроме прирученных хозяевами земли). Удар землёй не злит моба: он уходит
        домой; если его недавно били (MOB_BURN_HIT_AGGRO) — гонится за обидчиком дальше."""
        for m in self.mobs:
            owners = [t for t in self.land_owners(self.zone_of(m.x, m.y)) if self.land_burning(t)
                      and not (m.zombie_of is not None and m.zombie_of.team == t)]
            owner = owners[0] if owners else None
            tame = False
            m.burning = owner is not None and not tame and self.land_burning(owner) and m.alive
            if not m.burning:
                m.land_t = 0.0
                continue
            m.land_t += dt
            burner = next((q for q in self.players if q.team == owner and q.land_burn > 0), None)
            while m.land_t >= 1 / FOE_LAND_DPS and m.alive:
                m.land_t -= 1 / FOE_LAND_DPS
                m.hp -= LAND_DAMAGE * m.armor
                m.flash = 0.12
                m.last_attacker = burner
                if m.hp <= 0:
                    if m.immortal and m.zombie_of is None:
                        m.hp = m.max_hp
                    else:
                        m.alive = False
            if m.alive and m.zombie_of is None and m.home is not None and m.hit_ago > MOB_BURN_HIT_AGGRO \
                    and (m.target is not None or not m.returning):
                self.mob_calm(m)              # горит — уходит с этой земли домой

    def land_factor(self, p):
        """Насколько чужая земля действует на мага: 1 на 1-м уровне, линейно до 0 на LAND_IMMUNE_LEVEL."""
        top = LAND_IMMUNE_LEVEL - 1
        return max(0.0, 1.0 - (getattr(p, "level", 1) - 1) / top) if top > 0 else 1.0

    def land_slow(self, p):
        """Замедление чужой земли с поправкой на уровень мага."""
        return 1.0 - (1.0 - FOE_LAND_SLOW) * self.land_factor(p)

    def danger(self, p):
        """С поправкой на уровень (land_factor): прокачанный маг чужую землю почти не замечает. Земля мобов —
        без поправки (её урон — burn_on_mob_land, здесь число для ботов и снимка)."""
        if self.on_mob_land(p.x, p.y):
            return self.mob_land_rate() * p.max_hp / LAND_DAMAGE, "arena"
        dps, owner = self.raw_danger(p)
        if not dps:
            return dps, owner
        dps *= self.land_factor(p)
        return (dps, owner) if dps > 0 else (0, None)

    def raw_danger(self, p):
        """Опасная земля под магом: (жизней в секунду, чья стихия жжёт — герой или "arena") или (0, None).
        Чужая земля и след соперника — FOE_LAND_DPS, арена мобов — ARENA_DPS; «Ледяная тропа» и свой
        след спасают от чужой земли и арены (не от следа соперника)."""
        foe = self.other(p)
        if self.on_trail(p, foe) and foe.land_burn > 0:     # тропа — земля Холода: жжёт, пока он включил «Жжение»
            return FOE_LAND_DPS, foe.hero
        burner = next((t.owner for t in self.fire_trail if t.owner.team != p.team and t.under(p.x, p.y)), None)
        if burner is not None:                # горящий след «Огненных крыльев» врага
            return FOE_LAND_DPS, burner.hero
        owner = self.foe_fountain_at(p)
        if owner is not None:                 # чужой фонтан жжёт всегда — без «Жжения», и тропа не спасает
            return FOE_LAND_DPS, owner.hero
        if "icewalk" in p.effects or self.on_trail(p, p):
            return 0, None
        water = self.water_at(p)
        if water is not None:
            if water.owner.team == p.team:
                return 0, None                # своя лужа перекрывает чужую землю под ней
            if "firmground" not in p.effects:
                return (FOE_LAND_DPS if water.earth else WATER_DPS), ("earth" if water.earth else "water")
        if on_road(p.x, p.y):                 # брусчатка не жжёт — ни чужая земля под ней, ни арена
            return 0, None
        zone = self.zone_of(p.x, p.y)
        if zone == "mixed":                   # центр — земля обоих: жжёт, пока соперник включил «Жжение»
            foe_team = next((t for t in self.land_owners(zone) if t != p.team and self.land_burning(t)), None)
            if foe_team is not None:
                burner = next(q for q in self.players if q.team == foe_team and q.land_burn > 0)
                return FOE_LAND_DPS, burner.hero
            return 0, None
        if zone == self.foe_zone_of(p):       # чужая земля жжёт, только пока её хозяева включили «Жжение земли»
            owner = self.land_owner(zone)
            if owner is not None and owner != p.team and self.land_burning(owner):
                burner = next(q for q in self.players if q.team == owner and q.land_burn > 0)
                return FOE_LAND_DPS, burner.hero
            return 0, None
        if ARENA_DPS and in_arena(p.x, p.y) and "firmground" not in p.effects:      # «Твёрдая почва»: арена не жжёт
            return ARENA_DPS, "arena"
        return 0, None

    def in_danger(self, p):
        return self.danger(p)[0] > 0

    def ring_stops(self, x0, y0, x1, y1):
        return any(r.stops(x0, y0, x1, y1) for r in self.rings)

    def blocked(self, x, y, r):
        """Круг (x, y, r) физической природы упирается в препятствие (duel/rules/obstacles.py)."""
        return self.blocked_at(x, y, r) is not None

    def constrain(self, p, flying=False):
        """Маг: в пределах поля, не в препятствиях, не сквозь огненную стену. Летящий — только в пределах поля."""
        r = p.radius
        p.x = max(F().left + r, min(F().right - r, p.x))
        p.y = max(TOP + r, min(F().bottom - r, p.y))
        if flying:
            return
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

    def burn_mobs_on_trail(self, dt):
        """Горящий след «Огненных крыльев» жжёт и мобов — как магов: FOE_LAND_DPS ударов в секунду по
        LAND_DAMAGE (кроме зомби команды хозяина следа). Удар злит моба на хозяина, как любой урон."""
        if not self.fire_trail:
            self.fire_trail_tick = 0.0
            return
        self.fire_trail_tick = getattr(self, "fire_trail_tick", 0.0) + dt
        if self.fire_trail_tick < 1.0 / FOE_LAND_DPS:
            return
        self.fire_trail_tick -= 1.0 / FOE_LAND_DPS
        for m in self.mobs:
            if not m.alive:
                continue
            ft = next((t for t in self.fire_trail if t.under(m.x, m.y)
                       and not (m.zombie_of is not None and m.zombie_of.team == t.owner.team)), None)
            if ft is not None:
                m.hurt(ft.owner, LAND_DAMAGE)

    def acid_damage(self, rain):
        """Один тик кислоты: врагам, их двойникам и мобам под облаком (своих — хозяина, союзника,
        своих двойников и прирученных мобов — не трогает)."""
        team = rain.owner.team
        for q in list(self.players) + list(self.clones):
            if getattr(q, "dead_at", None) is not None or getattr(q, "out", False):
                continue
            if getattr(q, "team", None) == team or getattr(getattr(q, "owner", None), "team", None) == team:
                continue
            if math.hypot(q.x - rain.x, q.y - rain.y) <= rain.r + q.radius:
                dmg = scaling.of("ACID_DAMAGE", rain.owner)
                if not q.shield_absorb(dmg):
                    self.hurt_unit(q, dmg, by=rain.owner)
                    if q in self.players:
                        self.give(q, "chilled", by=rain.owner)          # град студит — шаг медленнее, пока под тучей
        for m in self.mobs:
            if m.zombie_of is not None and m.zombie_of.team == team:
                continue
            if m.alive and math.hypot(m.x - rain.x, m.y - rain.y) <= rain.r + m.radius:
                m.hurt(rain.owner, scaling.of("ACID_DAMAGE", rain.owner))

    def rocket_blast(self, rk):
        """Ракета упала: урон всем врагам в круге (магам, двойникам, мобам); дальше там горит огонь (burn_blasts)."""
        team = rk.owner.team
        x, y, r = rk.tx, rk.ty, rk.r
        for q in list(self.players) + list(self.clones):
            if getattr(q, "dead_at", None) is not None or getattr(q, "out", False):
                continue
            if getattr(q, "team", None) == team or getattr(getattr(q, "owner", None), "team", None) == team:
                continue
            dmg = scaling.of("ROCKET_DAMAGE", rk.owner)
            if math.hypot(q.x - x, q.y - y) <= r + q.radius and not q.shield_absorb(dmg):
                self.hurt_unit(q, dmg, by=rk.owner)
        for m in self.mobs:
            if not m.alive or (m.zombie_of is not None and m.zombie_of.team == team):
                continue
            if math.hypot(m.x - x, m.y - y) <= r + m.radius:
                m.hurt(rk.owner, scaling.of("ROCKET_DAMAGE", rk.owner))
        self.blasts.append(Blast(rk.owner, x, y, r))
        self.emit("rocket_blast", rk.owner.id)

    def burn_blasts(self, dt):
        """Пока горит огонь ракеты (Blast, ROCKET_FIRE_TIME), он жжёт врагов хозяина в круге: магов, двойников, мобов —
        ROCKET_FIRE_DPS жизней в секунду, целыми (остаток копится у каждого огня); щит гасит."""
        for b in self.blasts:
            team = b.owner.team
            b.acc += ROCKET_FIRE_DPS * dt
            if b.acc < 1:
                continue
            dmg = int(b.acc)
            b.acc -= dmg
            for q in list(self.players) + list(self.clones):
                if getattr(q, "dead_at", None) is not None or getattr(q, "out", False):
                    continue
                if getattr(q, "team", None) == team or getattr(getattr(q, "owner", None), "team", None) == team:
                    continue
                if math.hypot(q.x - b.x, q.y - b.y) <= b.r + q.radius and not q.shield_absorb(dmg):
                    self.hurt_unit(q, dmg, by=b.owner)
            for m in self.mobs:
                if m.alive and not (m.zombie_of is not None and m.zombie_of.team == team) \
                        and math.hypot(m.x - b.x, m.y - b.y) <= b.r + m.radius:
                    m.hurt(b.owner, dmg)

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
        for rk in self.rockets:
            rk.t += dt
            if rk.t >= rk.flight:
                self.rocket_blast(rk)
        self.rockets = [rk for rk in self.rockets if rk.t < rk.flight]
        for ft in self.fire_trail:
            ft.life -= dt
        self.fire_trail = [ft for ft in self.fire_trail if ft.life > 0]
        self.burn_mobs_on_trail(dt)
        for sm in self.smokes:
            sm.life -= dt
        self.smokes = [sm for sm in self.smokes if sm.life > 0]
        for w in self.winds:
            w.life -= dt
        self.winds = [w for w in self.winds if w.life > 0]
        self.update_lanes(dt)
        self.update_surges(dt)
        self.update_holes(dt)
        self.update_flasks(dt)
        self.update_hands(dt)
        for b in self.blasts:
            b.life -= dt
        self.burn_blasts(dt)
        self.blasts = [b for b in self.blasts if b.life > 0]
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
