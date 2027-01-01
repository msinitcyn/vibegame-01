"""Мобы: волны по слотам колец арены, ходьба и удары, снаряды, смерть.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from .bosses import boss_tick
from .. import scaling
from .. import field
from ..field import F
from ..config import (
    MONEY_DROP,
    XP_MOB,
    MOB_BALL_DAMAGE,
    MOB_BALL_HP,
    MOB_BALL_SIZE,
    MOB_BALL_SPEED,
    MOB_ROLL_EVERY,
    MOB_STUN_EVERY,
    MOB_ROLL_FROM,
    MOB_BOMB_DAMAGE,
    MOB_BOMB_FUSE,
    MOB_BOMB_HP,
    MOB_BOMB_R,
    MOB_BOMB_SIZE,
    MOB_POISON_DPS,
    MOB_POISON_R,
    MOB_POISON_TIME,
    FAST_BULLET_FACTOR,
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
    MOB_RANGED_HP,
    MOB_HOME_NEAR,
    MOB_WAVE_PLAN,
    MOB_LOSE_TIME,
    CAMP_SLOTS,
    SHIELD_GAP,
    TOP,
    PULL_TIME,
    LAND_DAMAGE,
    HARVEST_HEAL,
    SLOW_BULLET_FACTOR,
    ZOMBIE_RISE,
    ZOMBIE_TIME,
)
from ..entities import Bullet, Clone, Mob
from ..entities.mobs import mob_behavior, mob_fight_range



class MobsRules:
    def bury_mobs(self):
        """Погибшие мобы: обычный оставляет деньги, зомби — нет; мёртвые и пули — с поля."""
        for m in self.mobs:
            if not m.alive:
                if m.bomb:
                    self.bomb_burst(m)
                for p in self.players:
                    if "harvest" in p.effects and math.hypot(m.x - p.x, m.y - p.y) <= 260:
                        p.hp = min(p.max_hp, p.hp + HARVEST_HEAL)
                if m.blame is not None:
                    pass                              # взорвался сам — ни денег, ни опыта
                elif m.zombie_of is None:
                    self.drop_money(m)
                    killer = getattr(m, "last_attacker", None)
                    if killer in self.players:          # опыт — магу, добившему моба (двойник — хозяину)
                        self.gain_xp(killer, getattr(m, "xp", None) or XP_MOB.get(m.tier, 1))   # босс — свой опыт
                else:
                    self.emit("mob_dead", m.x, m.y)   # зомби денег не даёт
        self.mobs = [m for m in self.mobs if m.alive]
        self.bullets = [b for b in self.bullets if b.alive]

    def chaser_speed(self, target):
        """Множитель скорости моба (и его снаряда), идущего на target: быстрее, если у соперника
        target «быстрые пули»; вдвое медленнее, если у target «пули соперника замирают». Цель-зомби — обычная."""
        if isinstance(target, Mob):
            return 1.0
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
                        if isinstance(q, Clone):
                            q.hurt(z.dps * dt)        # двойник — свои жизни, не как маг
                        else:
                            self.hurt_player(q, z.dps * dt, by=z.owner)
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
            mobs = [m for m in self.mobs if m.alive and m.zombie_of is not z.owner]
            for q in self.enemies(z.owner) + mobs:     # порыв расталкивает, водоворот тянет — и мобов тоже
                d = math.hypot(q.x - z.x, q.y - z.y)
                if getattr(q, "dead_at", None) is None and 0 < d <= z.radius:
                    step = min(z.force * dt / PULL_TIME, d)
                    sign = 1 if z.push else -1
                    q.x += (q.x - z.x) / d * sign * step
                    q.y += (q.y - z.y) / d * sign * step
                    if q in self.mobs:
                        self.push_body(q)
                        q.x = max(F().left + q.radius, min(F().right - q.radius, q.x))
                        q.y = max(TOP + q.radius, min(F().bottom - q.radius, q.y))
                    else:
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
            if s.behavior == "hawk":
                self.update_hawk(s, dt)
                continue
            foes = [q for q in self.enemies(s.owner) if q.dead_at is None and not q.offstage and not self.hidden(q)]
            if not foes:                      # невидимку призванные не видят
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
                        self.hurt_player(target, s.damage, by=s.owner)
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
                            self.hurt_player(q, s.damage, by=s.owner)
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
        for s in self.summons:
            if not s.alive and s.kind == "avatar":
                self.avatar_gone(s)
        self.summons = [s for s in self.summons if s.alive]

    def update_hawk(self, s, dt):
        """«Ястреб»: летит в точку, если послали; раз в HAWK_EVERY бьёт молнией ближайшего врага под собой —
        мага или двойника, а нет их — моба (не своего зомби; моб от молнии не злится)."""
        from .. import config as _config
        if s.dest is not None:
            dx, dy = s.dest[0] - s.x, s.dest[1] - s.y
            d = math.hypot(dx, dy)
            step = _config.HAWK_SPEED * dt
            if d <= step:
                s.x, s.y = s.dest
                s.dest = None
            else:
                s.x += dx / d * step
                s.y += dy / d * step
                s.facing = 1 if dx >= 0 else -1
        if s.zap is not None:
            s.zap = (s.zap[0] + dt,) + tuple(s.zap[1:])
        s.cooldown = max(0.0, s.cooldown - dt)
        if s.cooldown > 0:
            return
        r = scaling.of("HAWK_R", s.owner)
        hidden = lambda u: any(sm.under(u.x, u.y) for sm in self.smokes)   # ястреб над дымом — внутрь не видит
        mages = [q for q in self.enemies(s.owner) if q.dead_at is None and not q.offstage and not self.hidden(q)
                 and math.hypot(q.x - s.x, q.y - s.y) <= r + q.radius and not hidden(q)]
        mages += [c for c in self.clones if c.owner.team != s.owner.team and getattr(c, "alive", True)
                  and math.hypot(c.x - s.x, c.y - s.y) <= r + c.radius and not hidden(c)]
        mobs = [m for m in self.mobs if m.alive and m.zombie_of is not s.owner
                and math.hypot(m.x - s.x, m.y - s.y) <= r + m.radius and not hidden(m)]
        near = lambda u: math.hypot(u.x - s.x, u.y - s.y)
        pool = sorted(mages, key=near) + sorted(mobs, key=near)     # маги первыми, потом мобы
        if not pool:
            return
        dmg = scaling.of("HAWK_DAMAGE", s.owner)
        hit = pool[:max(1, int(scaling.of("HAWK_TARGETS", s.owner)))]   # ранг: молния ветвится на несколько целей
        for t in hit:
            if t in self.mobs:
                t.hurt(s.owner, dmg)          # злит на хозяина, если моб его находит (mob_locates)
            elif hasattr(t, "shield_absorb"):
                if not t.shield_absorb(dmg):
                    self.hurt_unit(t, dmg, by=s.owner)
            else:
                t.hurt(dmg)
        s.cooldown = s.every
        s.zap = (0.0,) + tuple(v for t in hit for v in (t.x, t.y))
        self.emit("hawk_zap", s.owner.id)

    def camp_pack_aggro(self):
        """Попал в моба лагеря — злится вся пачка (все мобы этого лагеря) на того же обидчика."""
        for m in self.mobs:
            if m.ring != "camp" or not m.alive or m.target is None or m.hit_ago > 0.05 or m.zombie_of is not None:
                continue                      # зомби (бывший моб лагеря) пачку не зовёт: он уже не её
            for mate in self.mobs:
                if mate is not m and mate.alive and mate.ring == "camp" and mate.slot[0] == m.slot[0] \
                        and mate.target is None and mate.zombie_of is None:
                    mate.target = m.target
                    mate.aggro_t = max(mate.aggro_t, m.aggro_t)
                    mate.returning = False
                    mate.seen_at = m.seen_at

    def bomb_burst(self, m):
        """Красный колобок взорвался (убит или догнал цель): урон магам в MOB_BOMB_R (мобам — нет) и капли яда в
        MOB_POISON_R от имени виновника — убийцы или, если взорвался сам, того, за кем гнался. Яд травит мобов
        (кроме зомби команды виновника) и магов его соперника; отравленные мобы злятся на виновника сами."""
        for p in self.players:
            if p.dead_at is None and math.hypot(p.x - m.x, p.y - m.y) <= MOB_BOMB_R + p.radius:
                self.hurt_player(p, max(1, round(m.damage * MOB_BOMB_DAMAGE)), by=None)
        killer = m.blame if m.blame is not None else getattr(m, "last_attacker", None)
        killer = getattr(killer, "owner", killer)             # двойник — от имени хозяина
        if killer not in self.players:
            killer = None
        self.emit("mob_bomb", round(m.x), round(m.y), MOB_POISON_R, MOB_BOMB_R)
        if killer is None:
            return
        for u in self.mobs:
            if u is m or not u.alive or math.hypot(u.x - m.x, u.y - m.y) > MOB_POISON_R + u.radius:
                continue
            if u.zombie_of is not None and u.zombie_of.team == killer.team:
                continue
            u.poison, u.poison_by = MOB_POISON_TIME, killer
            u.hurt(killer, 0)                 # злится на виновника сразу (как от удара), не дожидаясь урона яда
        for p in self.players:
            if p.team != killer.team and p.dead_at is None and math.hypot(p.x - m.x, p.y - m.y) <= MOB_POISON_R + p.radius:
                p.poison, p.poison_by = MOB_POISON_TIME, killer

    def tick_poison(self, u, dt):
        """Яд: урон MOB_POISON_DPS в секунду (целыми); моб от урона злится на отравителя, как от удара."""
        if getattr(u, "poison", 0.0) <= 0:
            return
        u.poison = max(0.0, u.poison - dt)
        u.poison_acc = getattr(u, "poison_acc", 0.0) + MOB_POISON_DPS * dt
        n = int(u.poison_acc)
        if n <= 0:
            return
        u.poison_acc -= n
        if u in self.players:
            self.hurt_player(u, n, hit=False, by=None)
        elif u.alive:
            u.hurt(u.poison_by, n)

    def update_mobs(self, dt):
        """Мобы: волнами в середину поля, идут на обидчика, бьют при касании."""
        self.camp_pack_aggro()
        self.update_summons(dt)
        self.update_pull_zones(dt)
        self.update_zones(dt)
        self.match_time += dt
        self.update_mob_land(dt)
        if not F().arena_on:
            self.warn_mob_cells()
        if self.match_time >= self.next_wave:
            self.spawn_mob_wave()
            self.next_wave += MOB_EVERY if F().arena_on else self.mob_pace(self.next_wave)[0]      # дальше — чаще
        for p in self.players:                # яд красного колобка на магах
            self.tick_poison(p, dt)
            self.tick_venom(p, dt)            # яд «Склянки» Тьмы
        for c in self.clones:                 # яд сгустка Тьмы — и на двойниках
            self.tick_venom(c, dt)
        for m in self.mobs:
            if not m.alive:
                continue                      # добит ударом между тактами — уберётся ниже
            self.ring_burn(m, dt)
            self.tick_poison(m, dt)
            self.tick_venom(m, dt)
            if m.frozen > 0 or m.gripped > 0:  # «Заморозка» / рука держит: ни шагу, ни удара, ни выстрела
                m.frozen = max(0.0, m.frozen - dt)
                m.gripped = max(0.0, m.gripped - dt)
                m.flash = max(0.0, m.flash - dt)
                m.hit_ago += dt
                continue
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
                if m.target is not None and (not getattr(m.target, "alive", True)
                                             or getattr(m.target, "dead_at", None) is not None):
                    m.target = None           # двойник исчез, маг погиб — моб теряет цель
                self.mob_track(m, dt)
                self.mob_aggro(m, dt)
                fooled = m.target if (m.target in self.players and "mirage" in m.target.effects) else None
                if fooled is not None:        # «Мираж»: моб видит копию — идёт и бьёт туда (настоящего не задевает)
                    real = fooled.x, fooled.y
                    fooled.x, fooled.y = self.mirage_shown(fooled)
                m.blind = m.target is not None and (not self.sees(m, m.target) or self.smoke_between(m, m.target))
                if m.target is None:
                    m.seen_at = None
                elif not m.blind or self.on_pack_land(m, m.target):   # на земле пачки — чует, где он, и за стеной
                    m.seen_at = (m.target.x, m.target.y)
                m.aim = math.atan2(m.target.y - m.y, m.target.x - m.x) \
                    if m.ranged and m.target is not None and not m.blind else None
                m.nav = self.nav_point                # обход препятствий — только на время шага
                if getattr(m, "boss", None) and boss_tick(self, m, dt):
                    p = None                  # босс занят суперсилой (замах, рывок): шаг и удар — её
                    m.flash = max(0.0, m.flash - dt)
                    m.hit_ago += dt
                else:
                    x0, y0 = m.x, m.y
                    p = m.update(dt, self.chaser_speed(m.target) if m.target else 1.0, self.walls)
                    self.keep_off_lava(m, x0, y0)
                if fooled is not None:
                    fooled.x, fooled.y = real
                    if p is fooled:
                        p, m.swing_hit = None, False      # ударил копию — мимо
                if p is not None and m.blind:     # сквозь стенку удар не проходит
                    p, m.swing_hit = None, False
                if m.target is None:
                    self.mob_go_home(m, dt)
                m.nav = None
            if m.bomb and m.fuse >= MOB_BOMB_FUSE and m.alive:   # фитиль догорел — взрыв (bury_mobs: bomb_burst)
                m.blame, m.alive = m.target, False
                continue
            self.mob_bash(m, self.push_body(m), dt)   # сквозь препятствия не пройти; упёрся в стенку — бьёт её
            m.x = max(F().left + m.radius, min(F().right - m.radius, m.x))   # за край поля не уходит (стрелок пятится)
            m.y = max(TOP + m.radius, min(F().bottom - m.radius, m.y))
            for ring in self.rings:           # огненную стену не пересечь и мобам (зомби хозяина — тоже)
                ring.keep(m)
            if m.swing == MOB_SWING_TIME:     # удар только что случился (попал или мимо) — звук
                self.emit("mob_swing", m.x, m.y, m.swing_hit)
            if isinstance(p, Mob):            # моб бьёт зомби (злится на него — mob_aggro, Mob.hurt)
                p.hurt(m, m.damage, anger=False)
            elif p and not p.shield_absorb(m.damage):   # щит гасит и удар моба; сильные бьют больнее
                self.hurt_unit(p, m.damage, by=None)
                m.hits += 1
                if m.trait == "stun" and m.hits % MOB_STUN_EVERY == 0 and p in self.players and p.dead_at is None:
                    p.apply("mob_stun")       # каждый MOB_STUN_EVERY-й удар сильного — оглушает
            shot = m.shoot(dt) if m.zombie_of is None else None
            if shot and m.blind:              # цель не видна — не стреляет (выстрел не потрачен)
                shot, m.shot_cd = None, 0.0
            if shot:
                self.mob_shots.append(shot)
                self.add_flash(m.x, m.y)      # в темноте выстрел выдаёт стрелка
        for st in self.sentries:              # лесные стражи: цель — sentry_target (невидимку не видят)
            shot = st.update(dt, self.sentry_target(st))
            if shot:
                self.mob_shots.append(shot)
        self.sentries = [st for st in self.sentries if st.alive]
        self.update_mob_shots(dt)
        self.update_beams(dt)

    def ring_burn(self, m, dt):
        """Огненная стена жжёт и мобов у себя (не зомби хозяина): FIRE_RING_DPS ударов в секунду."""
        burners = [r.owner for r in self.rings
                   if (m.zombie_of is None or m.zombie_of.team != r.owner.team) and r.near_wall(m)]
        if not burners:
            m.ring_t = 0.0
            return
        rate = max(scaling.of("FIRE_RING_DPS", o) for o in burners)
        m.ring_t += dt
        while m.ring_t >= 1 / rate and m.alive:
            m.ring_t -= 1 / rate
            m.hurt(burners[0], LAND_DAMAGE)

    def sentry_target(self, st):
        """Куда стреляет лесной страж: цель приказа; без приказа (или её не достать) — тот, кого бьёт хозяин
        (attack_target: моб, маг, двойник); иначе — ближайший маг соперника, его двойник или копия «Миража».
        Только в радиусе SENTRY_RANGE, на виду (не невидимка, не за камнем, не в дыму)."""
        owner = st.owner
        team = owner.team

        def aim(u):                           # маг в «Мираже» — виден только копией: стреляют в неё
            if u in self.players and "mirage" in u.effects:
                x, y = self.mirage_shown(u)
                return _Point(x, y, u)
            return u

        def ok(u):
            if u is None or not getattr(u, "alive", True) or getattr(u, "dead_at", None) is not None \
                    or getattr(u, "offstage", False):
                return False
            if u in self.mobs:
                if u.zombie_of is not None and u.zombie_of.team == team:
                    return False
            elif getattr(self.hero_of(u), "team", team) == team or self.mob_hidden(u):
                return False
            a = aim(u)
            return (math.hypot(a.x - st.x, a.y - st.y) <= scaling.of("SENTRY_RANGE", st.owner) + getattr(u, "radius", 0)
                    and self.sees(st, a) and not self.smoke_between(st, a))

        if st.order is not None:
            if ok(st.order):
                return aim(st.order)
            if not getattr(st.order, "alive", True) or getattr(st.order, "dead_at", None) is not None:
                st.order = None               # цель приказа погибла — снова сам
        at = getattr(owner, "attack_target", None)
        if ok(at):
            return aim(at)
        foes = [q for q in self.enemies(owner)] + [c for q in self.enemies(owner) for c in self.clones_of(q)]
        foes = [u for u in foes if ok(u)]
        if not foes:
            return None
        return aim(min(foes, key=lambda u: math.hypot(aim(u).x - st.x, aim(u).y - st.y)))

    def send_sentries(self, p, x, y):
        """Щелчок по своему стражу, потом по цели: маг (двойник, копия «Миража»), моб — все стражи бьют её, пока
        достают; щелчок мимо — приказ снят, стражи снова выбирают сами."""
        team = p.team
        cands = [u for u in self.enemies(p) if u.dead_at is None] + \
            [c for q in self.enemies(p) for c in self.clones_of(q)] + \
            [m for m in self.mobs if m.alive and not (m.zombie_of is not None and m.zombie_of.team == team)]

        def where(u):
            return self.mirage_shown(u) if u in self.players and "mirage" in u.effects else (u.x, u.y)
        hit = [u for u in cands if math.hypot(where(u)[0] - x, where(u)[1] - y) <= u.radius + 26]
        order = min(hit, key=lambda u: math.hypot(where(u)[0] - x, where(u)[1] - y)) if hit else None
        for st in self.sentries:
            if st.owner is p:
                st.order = order

    def update_mob_shots(self, dt):
        """Снаряды мобов: скорость — как у движения мобов на эту цель; попадают в любого мага."""
        for s in self.mob_shots:
            if not s.alive:
                continue                      # сбит (лучом)
            prev_x, prev_y = s.x, s.y
            target = getattr(s.target, "unit", s.target)          # копия «Миража» — по её магу
            k = self.chaser_speed(target) if target in self.players or target in self.clones else 1.0
            if self.winds:                    # «Попутный ветер»: по ветру быстрее, против — медленнее
                k *= self.wind_factor(s.x, s.y, s.dx, s.dy)
            s.update(dt, k)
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
                            and p.rng.random() < scaling.scaled("MISS_CHANCE", p.effect_ranks.get("evasion", 1)):
                        p.evade_flash = 0.45       # «Промахи» работают и против выстрелов мобов
                        break
                    dmg = scaling.of("SENTRY_DAMAGE", s.owner) if s.owner is not None else s.damage   # семя стража — заклинание, снаряд крипа — свой урон
                    if not p.shield_absorb(dmg):
                        back = self.static_share(p, dmg) if p in self.players and s.owner is None else 0.0
                        self.hurt_unit(p, dmg - back, by=s.owner)
                        if getattr(s, "slow", False) and p in self.players and p.dead_at is None:
                            p.apply("mob_slow")       # снаряд сильного стрелка замедляет
                        if back:
                            self.static_strike(p, getattr(s, "shooter", None), back)   # «Статика»: доля урона — в стрелка
                    break
            if s.alive and s.owner is None:       # снаряд моба — и в зомби (мобы на них злятся)
                for z in self.mobs:
                    if z.alive and z.zombie_of is not None and math.hypot(s.x - z.x, s.y - z.y) < z.radius + MOB_SHOT_R:
                        s.alive = False
                        z.hurt(s, s.damage, anger=False)
                        break
            if s.alive and s.owner is not None:   # семя стража бьёт и мобов (кроме зомби команды хозяина)
                for m in self.mobs:
                    if not m.alive or (m.zombie_of is not None and m.zombie_of.team == s.owner.team):
                        continue
                    if math.hypot(s.x - m.x, s.y - m.y) < m.radius + MOB_SHOT_R:
                        s.alive = False
                        m.hurt(s.owner, scaling.of("SENTRY_DAMAGE", s.owner))
                        break
        self.mob_shots = [s for s in self.mob_shots if s.alive]

    def mob_slot_counts(self):
        """Слотов в кольцах: в 2×2 арена больше — слотов в 1.5 раза больше."""
        scale = field.FIELD_2V2 if self.mode == "2v2" else 1.0
        return {ring: max(1, round(n * scale)) if n else 0 for ring, n in MOB_RING_SLOTS.items()}

    def mob_ring_point(self, ring, i, n):
        """Точка слота i из n на кольце (доля полуосей овала арены)."""
        radius = MOB_RING_RADIUS[ring] * F().arena_r
        squash = F().ry / F().arena_r
        offset = 0.0 if ring == "outer" else math.pi / n      # среднее и внутреннее — в шахматку
        angle = offset + 2 * math.pi * i / n
        return F().arena[0] + radius * math.cos(angle), F().arena[1] + radius * squash * math.sin(angle)

    def mob_sees(self, m, p):
        """Моб видит мага: тот жив, не невидимка, без «Мира с мобами», в радиусе обзора (стрелок видит дальше)
        и не за непрозрачным препятствием."""
        b = mob_behavior(m.behavior)
        sight = b["sight_ranged"] if m.ranged else b["sight"]
        return (getattr(p, "dead_at", None) is None and "mobpeace" not in p.effects and not self.mob_hidden(p)
                and not getattr(p, "offstage", False)
                and math.hypot(p.x - m.x, p.y - m.y) <= sight + p.radius and self.sees(m, p))

    def on_pack_land(self, m, t):
        """t — маг на земле пачки моба m (у пачки есть земля)."""
        return (t in self.players and m.ring == "camp" and bool(m.slot) and m.slot[0] in self.mob_blobs
                and self.mob_can_aggro(t) and m.slot[0] in self.mob_packs_at(t.x, t.y))

    def mob_can_aggro(self, p):
        """Маг может разозлить пачку, ступив на её землю: жив, не невидимка, без «Мира с мобами», не за кадром."""
        return (p.dead_at is None and "mobpeace" not in p.effects and not self.mob_hidden(p)
                and not getattr(p, "offstage", False))

    def mob_locates(self, m, u, notice=True):
        """Моб знает, где u: видит его (mob_sees) или u выдал себя выстрелом, ударом, кастом не дольше MOB_NOTICE
        назад (где бы ни стоял; notice=False — только глазами). Маг в «Мираже» — всегда: мобы видят его копию и
        бегут к ней."""
        if not getattr(u, "alive", True) or getattr(u, "dead_at", None) is not None:
            return False
        effects = getattr(u, "effects", {})
        if "mobpeace" in effects:
            return False
        if u in self.players:
            if "mirage" in effects:
                return True
            return (notice and getattr(u, "noticed", 0.0) > 0) or self.mob_sees(m, u)
        if notice and getattr(u, "noticed", 0.0) > 0:
            return True
        b = mob_behavior(m.behavior)
        sight = b["sight_ranged"] if m.ranged else b["sight"]
        return (not self.mob_hidden(u) and math.hypot(u.x - m.x, u.y - m.y) <= sight + getattr(u, "radius", 0)
                and self.sees(m, u))

    def mob_track(self, m, dt):
        """Злость по обзору. Урон от нового обидчика (Mob.hurt → aggro_check) злит, только если моб его находит
        (mob_locates); не находит — остаётся при прежней цели или стоит (бежать некуда). Цель пропала из виду и
        не выдаёт себя дольше MOB_LOSE_TIME — бросает её (ткнул и ушёл в невидимость — моб возвращается).
        Перенаправленный Тьмой («Перевод стрелок») и моб без своего места — по-старому: теряют цель, только когда
        её не видно вовсе."""
        chk, m.aggro_check = m.aggro_check, None
        if m.poison > 0 and m.target is not None and m.target is m.poison_by and not self.mob_hidden(m.target):
            m.lost_t = 0.0                    # отравлен красным колобком — чует отравителя, где бы тот ни был
            return
        if m.home is None:                    # моб без своего места (сцены, старая арена): возвращаться некуда —
            if m.target is not None and self.mob_hidden(m.target):   # гонится, пока цель не скроется вовсе
                m.target = None
            return
        if chk is not None and m.target is not None and not self.mob_locates(m, m.target):
            prev = chk[0]
            if prev is not None and self.mob_locates(m, prev):
                m.target = prev
            else:
                self.mob_calm(m)
        if m.target is None:
            m.lost_t = 0.0
            return
        if self.on_pack_land(m, m.target):    # стоит на земле пачки — чует, хоть и за стеной
            m.lost_t = 0.0
            return
        if m.unleashed:
            if self.mob_hidden(m.target):
                m.target = None
            return
        if self.mob_locates(m, m.target, notice=False):
            m.lost_t = 0.0
            return
        m.lost_t += dt                        # не видно глазами; выдал себя недавно — ещё помнит, где он
        if m.lost_t > MOB_LOSE_TIME and getattr(m.target, "noticed", 0.0) <= 0:
            self.mob_calm(m)
            m.lost_t = 0.0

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
            if self.on_pack_land(m, t) or (math.hypot(t.x - m.x, t.y - m.y) <= fight and self.sees(m, t)):
                # на земле пачки или в радиусе боя на виду — терпение полное; иначе (за стенкой) — тает
                m.aggro_t = max(m.aggro_t, b["patience"] if b["patience"] is not None else math.inf)
                return
            m.aggro_t -= dt
            if m.aggro_t <= 0:
                self.mob_calm(m)
            return
        m.unleashed = False
        if m.returning:                           # идёт домой — смотрит под ноги
            return
        if m.ring == "camp" and m.slot and m.slot[0] in self.mob_blobs:     # у пачки своя земля: злит тот, кто на неё
            near = [p for p in self.players if self.mob_can_aggro(p) and m.slot[0] in self.mob_packs_at(p.x, p.y)]
        else:                                     # моб без земли — по обзору
            near = [p for p in self.players if self.mob_sees(m, p)]
        near += [z for z in self.mobs if z is not m and z.alive and z.zombie_of is not None
                 and getattr(z, "zombie_total", ZOMBIE_TIME) - z.zombie_life >= ZOMBIE_RISE and self.mob_locates(m, z, notice=False)]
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
        if dist <= MOB_HOME_NEAR:                 # дома (место могло оказаться впритык к камню — не дотянуться)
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

    def spawn_tier_mob(self, tier, ranged=False):
        """Моб tier в свободный слот своего кольца. Нет свободного слота — не спавним."""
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
        hp = max(1, round(data["hp"] * MOB_RANGED_HP)) if ranged else data["hp"]
        money = max(1, round(MONEY_DROP * data["money_mult"]))
        m = Mob(x, y, hp=hp, ranged=ranged, tier=tier, money=money, damage=data["damage"])
        m.ring, m.slot = ring, i
        m.home = (x, y)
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
        return {tier: min(caps[MOB_TIERS[tier]["ring"]], n * crowd)
                for tier, n in (("weak", weak), ("medium", medium), ("strong", strong))}

    def spawn_cell_wave(self):
        """Волна k: на мигавших клетках (mob_next) встают кемпы, вокруг каждого — пятно земли мобов."""
        k = self.mob_wave
        self.mob_wave += 1
        _, _, tier, hp, damage = self.mob_pace(self.next_wave)
        data = dict(MOB_TIERS[tier])
        data["hp"] = round(data["hp"] * hp)
        data["damage"] = round(data["damage"] * damage)
        spawned = 0
        if self.next_wave < MOB_ROLL_FROM:            # колобки — не с начала партии
            self.roll_waves = 0
            roll = False
        else:                                         # с MOB_ROLL_FROM: первая волна — колобки, дальше через MOB_ROLL_EVERY
            n = self.roll_waves
            self.roll_waves = n + 1
            roll = MOB_ROLL_EVERY > 0 and n % MOB_ROLL_EVERY == 0
        for cell, _ in self.mob_next:
            self.grow_mob_blob(cell)
            spawned += self.spawn_cell_mobs(cell, tier, data, roll)
        self.mob_next = []
        self.emit("wave", k + 1, spawned, data["hp"], data["hp"])
        return spawned

    def spawn_cell_mobs(self, cell, tier, data, roll=False):
        """Пачка мобов на клетке: места CAMP_SLOTS от её середины (у красных — поворот); место занято — рядом.
        roll — лагерь колобков: на местах ближних — маленькие колобки, на месте стрелка — красный «крипер»."""
        cx, cy = F().cell_point(cell)
        sign = 1 if cx < F().arena[0] else -1
        return self.spawn_camp(cell, cx, cy, tier, data, roll, sign, lambda q: F().cell_at(*q) == cell)

    def spawn_camp(self, key, cx, cy, tier, data, roll=False, sign=1, inside=None):
        """Пачка мобов на местах CAMP_SLOTS от точки (cx, cy); key — метка кемпа (клетка поля или кемп
        приключения: по ней пятно земли мобов знает, жив ли кемп); inside — где местам можно стоять."""
        for j, (ox, oy) in enumerate(CAMP_SLOTS):
            x, y = cx + sign * ox, cy + sign * oy
            near = [(x, y)] + [(x + sign * d * math.cos(a), y + sign * d * math.sin(a))
                               for d in (14, 28, 42) for a in (i * math.pi / 4 for i in range(8))]
            x, y = next((q for q in near if (inside is None or inside(q)) and self.free_spot(*q, MOB_RADIUS + 4)),
                        (x, y))
            last = j == len(CAMP_SLOTS) - 1
            money = max(1, round(MONEY_DROP * data["money_mult"]))
            if roll:
                hp = max(1, round(data["hp"] * (MOB_BOMB_HP if last else MOB_BALL_HP)))
                damage = data["damage"] if last else max(1, round(data["damage"] * MOB_BALL_DAMAGE))
                m = Mob(x, y, hp=hp, ranged=False, tier=tier, money=money, damage=damage)
                m.roll = True
                if last:
                    m.bomb, m.radius = True, MOB_RADIUS * MOB_BOMB_SIZE
                else:
                    m.speed_k, m.radius = MOB_BALL_SPEED, MOB_RADIUS * MOB_BALL_SIZE
            else:
                hp = max(1, round(data["hp"] * MOB_RANGED_HP)) if last else data["hp"]
                m = Mob(x, y, hp=hp, ranged=last, tier=tier, money=money, damage=data["damage"])
            m.ring, m.slot = "camp", (key, j)
            m.home = (x, y)
            self.mobs.append(m)
        return len(CAMP_SLOTS)

    def spawn_mob_wave(self):
        """Волна k: состав из MOB_WAVE_PLAN, дальше +1 моб в каждое кольцо за волну до слотов."""
        if not F().arena_on:
            return self.spawn_cell_wave()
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


class _Point:
    """Точка-цель для снаряда стража: копия «Миража» (unit — её маг)."""
    def __init__(self, x, y, unit):
        self.x, self.y, self.unit = x, y, unit
        self.radius = getattr(unit, "radius", 0)
        self.effects = {}
