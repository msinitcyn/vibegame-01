"""Мобы: волны по слотам колец арены, ходьба и удары, снаряды, смерть.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from .. import field
from ..field import F
from ..config import (
    XP_MOB,
    SENTRY_DAMAGE,
    FAST_BULLET_FACTOR,
    MONEY_DROP,
    MOB_EVERY,
    MOB_HOME_REGEN,
    MOB_RADIUS,
    MOB_SPEED,
    MOB_RANGED_EVERY,
    MOB_RING_RADIUS,
    MOB_RING_SLOTS,
    MOB_SHOT_R,
    MOB_SWING_TIME,
    MOB_TIERS,
    MOB_WAVE_PLAN,
    SHIELD_GAP,
    TOP,
    PULL_TIME,
    SLOW_BULLET_FACTOR,
    MISS_CHANCE,
)
from ..entities import Bullet, Mob
from ..entities.mobs import mob_behavior, mob_fight_range



class MobsRules:
    def bury_mobs(self):
        """Погибшие мобы: обычный оставляет деньги, зомби — нет; мёртвые и пули — с поля."""
        for m in self.mobs:
            if not m.alive:
                for p in self.players:
                    if "harvest" in p.effects and math.hypot(m.x - p.x, m.y - p.y) <= 260:
                        p.hp = min(p.max_hp, p.hp + 4)
                if m.zombie_of is None:
                    self.drop_money(m)
                    killer = getattr(m, "last_attacker", None)
                    if killer in self.players:          # опыт — магу, добившему моба (двойник — хозяину)
                        self.gain_xp(killer, XP_MOB.get(m.tier, 1))
                else:
                    self.emit("mob_dead", m.x, m.y)   # зомби деньги не роняет
        self.mobs = [m for m in self.mobs if m.alive]
        self.bullets = [b for b in self.bullets if b.alive]

    def chaser_speed(self, target):
        """Множитель скорости моба (и его снаряда), идущего на target: быстрее, если у соперника
        target «быстрые пули»; вдвое медленнее, если у target «пули соперника замирают»."""
        k = FAST_BULLET_FACTOR if "fastshots" in self.other(self.hero_of(target)).effects else 1.0
        if "slowfoe" in target.effects:
            k *= SLOW_BULLET_FACTOR
        return k

    def update_zones(self, dt):
        """Ауры: эффект своим/врагам и урон/лечение в радиусе каждый такт."""
        for z in self.zones:
            if not z.alive:
                continue
            z.life -= dt
            if z.follow:
                z.x, z.y = z.owner.x, z.owner.y
            for q in list(self.players) + list(self.clones):
                if getattr(q, "dead_at", None) is not None:
                    continue
                if math.hypot(q.x - z.x, q.y - z.y) > z.radius + q.radius:
                    continue
                team = getattr(q, "team", None) or getattr(getattr(q, "owner", None), "team", None)
                effect = z.ally if team == z.owner.team else z.enemy
                if effect and effect not in q.effects:
                    q.apply(effect)
                if z.dps:
                    if team == z.owner.team:
                        q.hp = min(q.max_hp, q.hp + z.dps * dt)
                    elif not q.shield_absorb(z.dps * dt):
                        self.hurt_player(q, z.dps * dt)
            if z.dps:
                for mob in self.mobs:
                    if mob.alive and math.hypot(mob.x - z.x, mob.y - z.y) <= z.radius + mob.radius:
                        mob.hurt(z.owner, z.dps * dt)
            if z.life <= 0:
                z.alive = False
        self.zones = [z for z in self.zones if z.alive]

    def update_pull_zones(self, dt):
        """Зоны притяжения/отталкивания: каждый такт тянут врагов к центру или от него."""
        for z in self.pull_zones:
            if not z.alive:
                continue
            z.life -= dt
            for q in self.enemies(z.owner):
                d = math.hypot(q.x - z.x, q.y - z.y)
                if q.dead_at is None and 0 < d <= z.radius:
                    step = min(z.force * dt / PULL_TIME, d)
                    sign = 1 if z.push else -1
                    q.x += (q.x - z.x) / d * sign * step
                    q.y += (q.y - z.y) / d * sign * step
                    self.constrain(q)
            if z.life <= 0:
                z.alive = False
        self.pull_zones = [z for z in self.pull_zones if z.alive]

    def update_summons(self, dt):
        """Общие призывы: время жизни, погоня/выстрелы, исчезновение."""
        for s in self.summons:
            if not s.alive:
                continue
            s.life -= dt
            s.flash = max(0.0, s.flash - dt)
            if s.life <= 0 or getattr(s.owner, "dead_at", None) is not None:
                s.alive = False
                continue
            foes = [q for q in self.enemies(s.owner) if q.dead_at is None and not q.offstage]
            if not foes:
                continue
            target = min(foes, key=lambda q: math.hypot(q.x - s.x, q.y - s.y))
            d = math.hypot(target.x - s.x, target.y - s.y)
            s.facing = 1 if target.x >= s.x else -1
            s.cooldown = max(0.0, s.cooldown - dt)
            if s.behavior == "chase":
                reach = s.radius + target.radius + 8
                if d > reach:
                    step = min(s.speed * dt, d - reach)
                    s.x += (target.x - s.x) / d * step
                    s.y += (target.y - s.y) / d * step
                elif s.cooldown <= 0:
                    s.cooldown = s.every
                    if not target.shield_absorb(s.damage):
                        self.hurt_player(target, s.damage)
            elif s.behavior == "tornado":
                if d > 1:
                    step = min(120 * dt, d)
                    s.x += (target.x - s.x) / d * step
                    s.y += (target.y - s.y) / d * step
                for q in foes:
                    if math.hypot(q.x - s.x, q.y - s.y) <= s.radius + q.radius + 20:
                        q.x += (target.x - q.x) * 0.04
                        q.y += (target.y - q.y) * 0.04
                        self.constrain(q)
            elif s.behavior == "block":
                for m in self.mobs:
                    if m.alive and math.hypot(m.x - s.x, m.y - s.y) <= s.radius + m.radius + 4:
                        s.hurt(m.damage)
            elif s.behavior == "mine" and d <= s.range:
                for q in foes:
                    if math.hypot(q.x - s.x, q.y - s.y) <= s.range:
                        if not q.shield_absorb(s.damage):
                            self.hurt_player(q, s.damage)
                s.alive = False
            elif s.behavior == "turret" and d <= s.range and s.cooldown <= 0:
                s.cooldown = s.every
                dx, dy = (target.x - s.x) / (d or 1), (target.y - s.y) / (d or 1)
                b = Bullet(s.x, s.y, dx * 400, dy * 400, s.owner)
                b.damage, b.range, b.splash = s.damage, s.range, 0
                self.bullets.append(b)
            if s.speed:                       # ходячие призывы — сквозь препятствия нельзя
                self.push_body(s)
            s.x = max(F().left + s.radius, min(F().right - s.radius, s.x))
            s.y = max(TOP + s.radius, min(F().bottom - s.radius, s.y))
        self.summons = [s for s in self.summons if s.alive]

    def update_mobs(self, dt):
        """Мобы: волнами в середину поля, идут на обидчика, бьют при касании."""
        self.update_summons(dt)
        self.update_pull_zones(dt)
        self.update_zones(dt)
        self.match_time += dt
        self.update_mob_flow()
        for m in self.mobs:
            if not m.alive:
                continue                      # добит ударом между тактами — уберётся ниже
            if m.target is None:
                for p in self.players:
                    if "alpha" in p.effects and math.hypot(m.x - p.x, m.y - p.y) < 260:
                        m.target = self.other(p)
            for p in self.players:
                if "pelts" in p.effects and math.hypot(m.x - p.x, m.y - p.y) < 260:
                    m.armor = 0.5
            if m.zombie_of is not None:       # зомби Тьмы — своя логика
                self.update_zombie(m, dt)
                if m.alive:
                    self.leash(m)
                p = None
            else:
                if m.target is not None and (self.mob_hidden(m.target) or not getattr(m.target, "alive", True)
                                             or getattr(m.target, "dead_at", None) is not None):
                    m.target = None           # невидимку не видно, двойник исчез — моб теряет цель
                self.mob_aggro(m, dt)
                m.blind = m.target is not None and not self.sees(m, m.target)
                if m.target is None:
                    m.seen_at = None
                elif not m.blind:
                    m.seen_at = (m.target.x, m.target.y)
                m.aim = math.atan2(m.target.y - m.y, m.target.x - m.x) \
                    if m.ranged and m.target is not None and not m.blind else None
                m.nav = self.nav_point                # обход препятствий — только на время шага
                p = m.update(dt, self.chaser_speed(m.target) if m.target else 1.0, self.walls)
                if p is not None and m.blind:     # сквозь стенку удар не проходит
                    p, m.swing_hit = None, False
                if m.target is None:
                    self.mob_go_home(m, dt)
                m.nav = None
            self.mob_bash(m, self.push_body(m), dt)   # сквозь препятствия не пройти; упёрся в стенку — бьёт её
            if m.swing == MOB_SWING_TIME:     # удар только что случился (попал или мимо) — звук
                self.emit("mob_swing", m.x, m.y, m.swing_hit)
            if p and not p.shield_absorb(m.damage):   # щит гасит и удар моба; сильные бьют больнее
                self.hurt_unit(p, m.damage)
            shot = m.shoot(dt) if m.zombie_of is None else None
            if shot and m.blind:              # цель не видна — не стреляет (выстрел не потрачен)
                shot, m.shot_cd = None, 0.0
            if shot:
                self.mob_shots.append(shot)
        for st in self.sentries:              # лесные стражи стреляют по сопернику хозяина (невидимку не видят)
            foe = self.other(st.owner)
            shot = st.update(dt, foe)
            if shot and not self.mob_hidden(foe) and self.sees(st, foe):
                self.mob_shots.append(shot)
        self.sentries = [st for st in self.sentries if st.alive]
        self.update_mob_shots(dt)
        self.update_beams(dt)

    def update_mob_shots(self, dt):
        """Снаряды мобов: скорость — как у движения мобов на эту цель; попадают в любого мага."""
        for s in self.mob_shots:
            if not s.alive:
                continue                      # сбит (лучом)
            prev_x, prev_y = s.x, s.y
            s.update(dt, self.chaser_speed(s.target))
            if s.alive:
                self.shot_vs_obstacles(s, prev_x, prev_y, MOB_SHOT_R, getattr(s, "damage", 0))
            if s.alive and self.ring_stops(prev_x, prev_y, s.x, s.y):
                s.alive = False                   # огненная стена (изнутри) гасит снаряд
            for w in self.walls:              # зеркало отражает снаряд — он становится пулей хозяина
                b = w.reflect_shot(s, (prev_x, prev_y)) if s.alive else None
                if b:
                    self.bullets.append(b)
            if not s.alive:
                continue
            for p in list(self.players) + self.clones:     # и двойников: моб мог злиться на двойника
                if (s.owner is not None and self.hero_of(p).team == s.owner.team) or not getattr(p, "alive", True) \
                        or getattr(p, "offstage", False):     # свои снаряды (лесные стражи Природы) не ранят ни хозяина, ни союзника
                    continue                  # семя стража не ранит Природу и её двойников; «за кадром» — тоже
                guard = SHIELD_GAP if "shield" in p.effects else 0
                if math.hypot(s.x - p.x, s.y - p.y) < p.radius + guard + MOB_SHOT_R:
                    s.alive = False
                    if "evasion" in getattr(p, "effects", {}) and getattr(p, "rng", None) is not None \
                            and p.rng.random() < MISS_CHANCE:
                        p.evade_flash = 0.45       # «Промахи» работают и против выстрелов мобов
                        break
                    dmg = SENTRY_DAMAGE if s.owner is not None else s.damage   # семя стража — заклинание, снаряд крипа — свой урон
                    if not p.shield_absorb(dmg):
                        self.hurt_unit(p, dmg)
                    break
        self.mob_shots = [s for s in self.mob_shots if s.alive]

    def mob_slot_counts(self):
        """Слотов в кольцах: в 2×2 арена больше — слотов в 1.5 раза больше."""
        scale = field.FIELD_2V2 if self.mode == "2v2" else 1.0
        return {ring: max(1, round(n * scale)) for ring, n in MOB_RING_SLOTS.items()}

    def mob_ring_point(self, ring, i, n):
        """Точка слота i из n на кольце (радиус — доля ARENA_R)."""
        radius = MOB_RING_RADIUS[ring] * F().arena_r
        offset = 0.0 if ring == "outer" else math.pi / n      # среднее и внутреннее — в шахматку
        angle = offset + 2 * math.pi * i / n
        return F().arena[0] + radius * math.cos(angle), F().arena[1] + radius * math.sin(angle)

    def mob_sees(self, m, p):
        """Моб видит мага: тот жив, не невидимка, без «Мира с мобами», в радиусе обзора (стрелок видит дальше)
        и не за непрозрачным препятствием."""
        b = mob_behavior(m.behavior)
        sight = b["sight_ranged"] if m.ranged else b["sight"]
        return (getattr(p, "dead_at", None) is None and "mobpeace" not in p.effects and not self.mob_hidden(p)
                and math.hypot(p.x - m.x, p.y - m.y) <= sight + p.radius and self.sees(m, p))

    def mob_calm(self, m):
        """Остыл: бросает цель и идёт домой."""
        m.target = None
        m.windup = 0.0
        m.aggro_t = 0.0
        m.returning = True

    def mob_aggro(self, m, dt):
        """Агр моба волны (у кого есть своё место). Увидел мага (обзор) или получил урон — злится. Пока цель в радиусе
        боя (достаёт ударом/выстрелом + запас) — не отстаёт; вне его — гонится, пока не кончится терпение (без урона).
        Урон даёт агр не меньше времени бега до обидчика (Mob.hurt). Остыл — идёт домой, по дороге никого не замечает
        (урон — замечает). Поводок профиля — дальше от дома бросает цель. Перенаправленный Тьмой гонится, пока не
        потеряет цель."""
        if m.home is None:
            return
        if m.target is not None:
            m.returning = False
            if m.unleashed:
                return
            b = mob_behavior(m.behavior)
            if b["leash"] and math.hypot(m.x - m.home[0], m.y - m.home[1]) > b["leash"]:
                self.mob_calm(m)
                return
            t = m.target
            fight = mob_fight_range(m.ranged, m.radius, getattr(t, "radius", 0), b)
            if math.hypot(t.x - m.x, t.y - m.y) <= fight and self.sees(m, t):   # за стенкой — терпение тает
                m.aggro_t = max(m.aggro_t, b["patience"] if b["patience"] is not None else math.inf)
                return
            m.aggro_t -= dt
            if m.aggro_t <= 0:
                self.mob_calm(m)
            return
        m.unleashed = False
        if m.returning:                           # идёт домой — смотрит под ноги
            return
        near = [p for p in self.players if self.mob_sees(m, p)]
        if near:
            m.target = min(near, key=lambda p: math.hypot(p.x - m.x, p.y - m.y))
            patience = mob_behavior(m.behavior)["patience"]
            m.aggro_t = patience if patience is not None else math.inf
            m.returning = False

    def mob_go_home(self, m, dt):
        """Моб без цели идёт на своё место; стоит на месте — восстанавливает жизни и снова сторожит."""
        if m.home is None:
            return
        hx, hy = m.home
        dx, dy = hx - m.x, hy - m.y
        dist = math.hypot(dx, dy)
        if dist <= 1.0:
            m.x, m.y = hx, hy
            m.returning = False
            if m.hp < m.max_hp and MOB_HOME_REGEN > 0:    # по целой жизни раз в 1/MOB_HOME_REGEN с
                m.regen_t += dt
                while m.regen_t >= 1.0 / MOB_HOME_REGEN and m.hp < m.max_hp:
                    m.regen_t -= 1.0 / MOB_HOME_REGEN
                    m.hp = min(m.max_hp, m.hp + 1)
            else:
                m.regen_t = 0.0
            return
        m.regen_t = 0.0
        wx, wy = self.nav_point(m, hx, hy)
        wdx, wdy = wx - m.x, wy - m.y
        wd = math.hypot(wdx, wdy)
        if wd < 1e-9:
            return
        step = min(MOB_SPEED * dt, wd)
        m.move_around(wdx / wd * step, wdy / wd * step, self.walls)
        if dx:
            m.facing = 1 if dx > 0 else -1

    def mob_slot_free(self, ring, i, x, y):
        """Слот свободен, если он не чьё-то место (моб держит его до смерти, даже когда гонится) и рядом нет колонны."""
        if any(m.alive and m.ring == ring and m.slot == i for m in self.mobs):
            return False
        return self.free_spot(x, y, MOB_RADIUS + 4)

    # ------------------------------------------------------------------ поток по дорожкам

    def lane_gate(self, lane):
        """Начало дорожки: 0 — у верхнего края поля, 1 — у нижнего; x — середина арены."""
        y = TOP + MOB_RADIUS + 2 if lane == 0 else F().bottom - MOB_RADIUS - 2
        return F().arena[0], y

    def plan_mob_wave(self):
        """План выхода волны mob_wave: её состав (как раньше) по одному, равномерно от сейчас до next_wave,
        дорожки по очереди. Порядок тиров — случайный."""
        k = self.mob_wave
        counts = self.wave_composition(k)
        items = [(tier, (j + 1) % MOB_RANGED_EVERY == 0)
                 for tier in ("weak", "medium", "strong") for j in range(counts[tier])]
        self.rng.shuffle(items)
        start, end = self.match_time, max(self.match_time, self.next_wave)
        n = len(items)
        self.mob_plan = [(start + (i + 0.5) * (end - start) / n, tier, ranged, (i + k) % 2)
                         for i, (tier, ranged) in enumerate(items)]
        self.mob_plan_wave = k
        self.mob_plan_out = 0
        self.mob_plan_counts = counts

    def update_mob_flow(self):
        """Мобы выходят по дорожкам по плану; в момент волны — все оставшиеся и событие «wave»."""
        if self.mob_plan_wave != self.mob_wave:
            self.plan_mob_wave()
        due = self.match_time >= self.next_wave
        while self.mob_plan and (due or self.mob_plan[0][0] <= self.match_time):
            _, tier, ranged, lane = self.mob_plan.pop(0)
            if self.spawn_tier_mob(tier, ranged, gate=self.lane_gate(lane)):
                self.mob_plan_out += 1
        if due:
            k = self.mob_wave
            self.mob_wave += 1
            self.next_wave += MOB_EVERY       # интервал постоянный, волны не ускоряются
            counts = getattr(self, "mob_plan_counts", None) or self.wave_composition(k)
            hps = [MOB_TIERS[t]["hp"] for t, c in counts.items() if c]
            self.emit("wave", k + 1, self.mob_plan_out, min(hps or [0]), max(hps or [0]))

    def spawn_tier_mob(self, tier, ranged=False, gate=None):
        """Моб tier в свободный слот своего кольца. Нет свободного слота (или мобов уже по числу слотов) — не
        спавним. gate — выходит там (начало дорожки) и идёт на слот, иначе — сразу на слоте."""
        if gate is not None and sum(1 for m in self.mobs if m.alive and m.home is not None) \
                >= sum(self.mob_slot_counts().values()):
            return False
        ring = MOB_TIERS[tier]["ring"]
        n = self.mob_slot_counts()[ring]
        free = []
        for i in range(n):
            x, y = self.mob_ring_point(ring, i, n)
            if self.mob_slot_free(ring, i, x, y):
                free.append((i, x, y))
        if not free:
            return False
        i, x, y = self.rng.choice(free)
        j = 5.0
        x += self.rng.uniform(-j, j)
        y += self.rng.uniform(-j, j)
        data = MOB_TIERS[tier]
        money = max(1, round(MONEY_DROP * data["money_mult"]))
        m = Mob(*(gate or (x, y)), hp=data["hp"], ranged=ranged, tier=tier, money=money, damage=data["damage"])
        m.ring, m.slot = ring, i
        m.home = (x, y)
        if gate is not None:
            m.x += self.rng.uniform(-4, 4)
            m.returning = True                # идёт на место: увиденных не замечает, урон — замечает
        self.mobs.append(m)
        return True

    def wave_composition(self, k):
        """(слабые, средние, сильные) для волны k (с нуля). После таблицы — +1 в каждое кольцо."""
        crowd = 2 if self.mode == "2v2" else 1
        if k < len(MOB_WAVE_PLAN):
            weak, medium, strong = MOB_WAVE_PLAN[k]
        else:
            extra = (k - len(MOB_WAVE_PLAN)) // 2 + 1      # прирост раз в две волны
            weak, medium, strong = 3 + extra, 7 + extra, 6 + extra
        caps = self.mob_slot_counts()
        return {"weak": min(caps["outer"], weak * crowd),
                "medium": min(caps["middle"], medium * crowd),
                "strong": min(caps["inner"], strong * crowd)}

    def spawn_mob_wave(self):
        """Волна k: состав из MOB_WAVE_PLAN, дальше +1 моб в каждое кольцо за волну до слотов."""
        k = self.mob_wave
        self.mob_wave += 1
        counts = self.wave_composition(k)
        total_cap = sum(self.mob_slot_counts().values())
        spawned = 0
        for tier in ("weak", "medium", "strong"):
            for j in range(counts[tier]):
                if len(self.mobs) >= total_cap:
                    break
                if self.spawn_tier_mob(tier, ranged=(j + 1) % MOB_RANGED_EVERY == 0):
                    spawned += 1
        hps = [MOB_TIERS[t]["hp"] for t, c in counts.items() if c]
        self.emit("wave", k + 1, spawned, min(hps or [0]), max(hps or [0]))
        return spawned

    def free_mob_spot(self):
        """Случайное место в круглой арене: не на другом мобе и не поверх колонны."""
        r = MOB_RADIUS
        for _ in range(80):
            a = self.rng.uniform(0, 2 * math.pi)
            d = (F().arena_r - r - 4) * math.sqrt(self.rng.random())    # равномерно по площади круга
            x, y = F().arena[0] + d * math.cos(a), F().arena[1] + d * math.sin(a)
            if any(math.hypot(x - m.x, y - m.y) <= 2 * r + 6 for m in self.mobs):
                continue
            if not self.free_spot(x, y, r + 4):
                continue
            return x, y
        return F().arena                                     # запасное место в центре — колонн там нет
