"""Бой: выстрел, ближний удар, пули, луч, выбор цели заклинаний.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from .. import scaling
from .. import config as _config
from ..commands import REACH_FAR
from ..field import F
from ..effects import has_flag, mult
from ..heroes import stat_of
from ..config import (
    TARGET_RADIUS,
    GEAR_SWORD_DAMAGE,
    GEAR_SWORD_FROM,
    WALL_MIN,
    WALL_RANGE,
    BEAR_REACH,
    FIRE_RING_RANGE,
    ACID_RANGE,
    HIT_SHOW,
    BULLET_R,
    BULLET_SPEED,
    BLESSED_R,
    BLESSED_HEAL,
    BACKSTAB_FACTOR,
    SHOT_FLASH,
    WATER_RANGE,
    WATER_CAST_CD,
    SENTRY_R,
    SENTRY_PLACE_RANGE,
    FAST_BULLET_FACTOR,
    MELEE_FLASH,
    EXPOSE_SHOT,
    GEAR_REACH,
    MOB_SHOT_R,
    STATIC_STUN_EVERY,
    STATIC_STUN_GAP,
    STOP_BULLET_FACTOR,
    BULLET_DAMAGE,
    SHIELD_GAP,
    TOP,
    VORTEX_SEEK_TURN,
    HOMING_TURN,
)
from ..items import ALLY, FOE, ITEM_RANGE, ITEM_TARGETS, LAND, MOB
from ..entities import Bullet, WaterPuddle, make_bullets
from ..entities.projectiles import BULLET_STYLES

from .common import ALLY_PICK, NO_AMMO_EVERY


class CombatRules:
    def bullets_held(self, p):
        """Действует «Остановка пуль» врага (slowfoe Холода): пули мага висят — новые выпускать нельзя."""
        return any("slowfoe" in q.effects for q in self.enemies(p))

    def fire(self, p):
        if self.bullets_held(p):
            return
        if p.ammo <= 0 and p.can_fire:
            if self.match_time - self.no_ammo_at[p] >= NO_AMMO_EVERY:
                self.no_ammo_at[p] = self.match_time
                self.emit("no_ammo", p.id)
            return
        shots = p.shoot()
        if shots:
            self.stats[p.id]["shots"] += 1
            p.expose(EXPOSE_SHOT)             # невидимку выдаёт выстрел — ненадолго
            style = stat_of(p, "attack")      # у стилей — свои звуки: shot — только пуля (Огонь и прочие)
            self.emit({"shotgun": "pellets"}.get(style, style if style in BULLET_STYLES else "shot"), p.id)
            self.bullets.extend(shots)
            self.add_flash(p.x, p.y)
            if "vortex" in p.effects:         # «Вихрь пуль» по рангу: каждая пуля добавляет в вихрь ещё
                self.feed_vortex(p, shots)

    # ------------------------------------------------------------------ луч Света (стиль "ray")

    def update_rays(self, dt):
        """Непрерывный луч: пока маг держит атаку (p.ray_on) и есть патроны — отрезок от края мага по прицелу
        длиной его "range" до первой держащей пули преграды или первой цели; цели — RAY_DPS в секунду (×урон
        героя / BULLET_DAMAGE; дробная часть копится), патрон — за каждые RAY_AMMO_EVERY с. Конец луча —
        p.ray (x, y) для снимка; луча нет — None."""
        from ..config import RAY_AMMO_EVERY, RAY_DPS
        for p in self.players:
            on = getattr(p, "ray_on", False)
            p.ray_on = False
            if not on or p.dead_at is not None or p.offstage or p.busy or not p.can_fire or p.ammo <= 0 \
                    or self.bullets_held(p):
                if on and p.ammo <= 0 and p.can_fire and self.match_time - self.no_ammo_at[p] >= NO_AMMO_EVERY:
                    self.no_ammo_at[p] = self.match_time
                    self.emit("no_ammo", p.id)
                p.ray = None
                continue
            if p.ray is None:
                self.stats[p.id]["shots"] += 1
                self.emit("ray", p.id)        # луч включился (свой звук)
            p.expose(EXPOSE_SHOT)
            p.shot_flash = SHOT_FLASH
            p.ray_spent = getattr(p, "ray_spent", 0.0) + dt
            while p.ray_spent >= RAY_AMMO_EVERY and p.ammo > 0:
                p.ray_spent -= RAY_AMMO_EVERY
                p.ammo -= 1
            x1, y1, targets = self.ray_trace(p)
            p.ray = (x1, y1)
            if not targets:
                continue
            p.ray_dmg = getattr(p, "ray_dmg", 0.0) + RAY_DPS * dt * stat_of(p, "damage") / BULLET_DAMAGE
            n = int(p.ray_dmg)
            if n <= 0:
                continue
            p.ray_dmg -= n
            for u in targets:                 # насквозь: каждому задетому — полный урон
                self.ray_hurt(p, u, n)

    def ray_trace(self, p):
        """Куда дотянулся луч мага p: (x, y конца, [цели]). Луч идёт насквозь через мобов, врагов-магов, их
        двойников, стражей и призывы — ранит всех на пути; обрывает его первая держащая пули преграда (если она
        разрушаемая — и её ранит)."""
        dx, dy = math.cos(p.aim), math.sin(p.aim)
        x0, y0 = p.x + dx * (p.radius + 2), p.y + dy * (p.radius + 2)
        length = max(0.0, stat_of(p, "range"))
        x1, y1 = x0 + dx * length, y0 + dy * length
        best_t, wall = 1.0, None
        nature = Bullet.nature                                 # держит ли преграда луч — как пулю
        lx, hx, ly, hy = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        for o in self.obstacles:
            if o.shape == "circle":
                k = o.thick
                if o.x + k < lx or o.x - k > hx or o.y + k < ly or o.y - k > hy:
                    continue
            elif not o.solid:
                continue
            if not o.holds(nature):
                continue
            t = o.sweep(x0, y0, x1, y1, 1.0)
            if t is not None and t < best_t:
                best_t, wall = t, (o if o.hp is not None else None)

        def hit_t(u, r):
            fx, fy = u.x - x0, u.y - y0
            along = fx * dx + fy * dy
            if along < 0 or along > length:
                return None
            side = fx * dy - fy * dx
            if abs(side) >= r:
                return None
            return max(0.0, along - math.sqrt(r * r - side * side)) / length if length else 0.0

        units = [m for m in self.mobs if m.alive and m.zombie_of is not p]
        units += [st for st in self.sentries if st.alive and st.owner is not p]
        units += [sm for sm in self.summons if sm.alive and not sm.flying and sm.owner.team != p.team]
        for foe in self.enemies(p):
            if foe.dead_at is None and not foe.offstage:
                units.append(foe)
            units += [c for c in self.clones_of(foe)]
        hit = []
        for u in units:
            r = u.radius + (SHIELD_GAP if "shield" in getattr(u, "effects", {}) else 0)
            t = hit_t(u, r)
            if t is not None and t < best_t:
                hit.append(u)
        if wall is not None:
            hit.append(wall)
        return x0 + (x1 - x0) * best_t, y0 + (y1 - y0) * best_t, hit

    def ray_hurt(self, p, u, n):
        """Луч ранит цель u на n жизней (щит гасит, моб злится на мага)."""
        from ..entities.obstacles import Obstacle
        if isinstance(u, Obstacle):
            self.hurt_obstacle(u, n, "bullet")
        elif u in self.mobs:
            u.hurt(p, n)
            self.vamp(p, n)
        elif u in self.players:
            if not u.shield_absorb(n):
                p.attack_target = u           # зомби без приказа — за магом (как от пули)
                self.hurt_player(u, n, by=p)
                self.vamp(p, n)
        else:
            if "shield" in getattr(u, "effects", {}) and u.shield_absorb(n):
                return
            u.hurt(n)

    def feed_vortex(self, p, shots):
        """Каждая выпущенная в «Вихре» пуля даёт VORTEX_FEED пуль на орбите (по рангу), но всего — не больше
        VORTEX_MAX; добавки — копии пули, разнесённые по кругу."""
        import copy
        feed = int(scaling.of("VORTEX_FEED", p))
        room = int(scaling.of("VORTEX_MAX", p)) - sum(1 for b in self.bullets if b.alive and b.owner is p)
        for b in shots:
            for k in range(1, feed):
                if room <= 0:
                    return
                extra = copy.copy(b)
                extra.id = None
                extra.t = b.t + k * (2 * math.pi / 3) / feed     # угол на орбите — t × 3
                self.bullets.append(extra)
                room -= 1

    def water_fire(self, p):
        """ЛКМ в «Водяном залпе»: водяной выстрел к курсору, без патронов и без отскока."""
        p.cooldown = WATER_CAST_CD
        p.shot_flash = SHOT_FLASH
        p.expose(EXPOSE_SHOT)
        rng = WATER_RANGE if p.reach is None else min(WATER_RANGE, max(0.0, p.reach))
        dx, dy = math.cos(p.aim), math.sin(p.aim)
        start_x = p.x + dx * (p.radius + 2)
        start_y = p.y + dy * (p.radius + 2)
        b = Bullet(start_x, start_y, dx * BULLET_SPEED, dy * BULLET_SPEED, p)
        b.water = True
        b.water_range = rng
        self.bullets.append(b)
        self.stats[p.id]["shots"] += 1
        self.emit("water_shot", p.id)         # «Водяной залп» — свой звук, не выстрел Огня

    def melee(self, p):
        """Ближний удар; в «Мираже» бьёт копия — удар считается с её места (маг остаётся на своём)."""
        if "mirage" not in p.effects:
            return self.melee_here(p)
        real = p.x, p.y
        p.x, p.y = p.mirage_x, p.mirage_y
        try:
            return self.melee_here(p)
        finally:
            p.x, p.y = real

    def melee_here(self, p):
        """Ближний удар: MELEE_DAMAGE всем мобам и магу-сопернику рядом (щит гасит), двойники
        соперника рядом погибают. Пули не сбивает; патроны не тратит, работает и под заморозкой,
        «не стреляет», запретом артефактов."""
        if p.melee_cd > 0 or p.stunned:
            return
        if "nofire" in p.effects and scaling.scaled("JAM_MELEE", p.effect_ranks.get("nofire", 1)):
            return                            # «Глушащий шквал» ранга V глушит и меч
        p.melee_cd = stat_of(p, "melee_cd")
        p.melee_flash = MELEE_FLASH
        p.expose(EXPOSE_SHOT)
        self.emit("melee", p.id)
        bear = "bear" in p.effects            # медведь бьёт дальше и сильнее
        reach = stat_of(p, "melee_range") + (BEAR_REACH if bear else 0) + GEAR_REACH * p.inventory.gear.count("sword")
        swords = max(0, p.inventory.gear.count("sword") - GEAR_SWORD_FROM + 1) * GEAR_SWORD_DAMAGE   # меч: урон за стак
        damage = scaling.of("BEAR_MELEE_DAMAGE", p) if bear else stat_of(p, "melee_damage") + swords
        if "backstab" in p.effects:
            damage *= BACKSTAB_FACTOR
            del p.effects["backstab"]
        blessed = "blessed" in p.effects
        blessed_hits = 0
        landed = False                        # удар кого-то задел («Брызги» — только тогда)
        struck = set()                        # кого задел (капли летят сквозь них)
        self.melee_obstacles(p, reach, damage)        # стенки и прочее разрушаемое рядом
        for m in self.mobs:
            if m.zombie_of is p:
                continue                      # своих зомби не бьём
            if m.alive and math.hypot(m.x - p.x, m.y - p.y) <= p.radius + m.radius + reach:
                m.hurt(p, damage)             # злится на ударившего; смерть — общим порядком
                self.vamp(p, damage)
                blessed_hits += 1
                landed = True
                struck.add(m)
        for foe in self.enemies(p):           # враги (в 1×1 — один) и их двойники; своих не бьём
            if foe.dead_at is None and math.hypot(foe.x - p.x, foe.y - p.y) <= p.radius + foe.radius + reach:
                landed = True
                struck.add(foe)
                p.attack_target = getattr(foe, "owner", foe)     # зомби без приказа — за магом (rules/items.py)
                if not foe.shield_absorb(damage):      # щит гасит удар целиком
                    self.hurt_player(foe, damage, by=p)
                    self.vamp(p, damage)
                    blessed_hits += 1
                    reflect = mult(foe, "reflect")
                    if reflect != 1.0:
                        self.hurt_player(p, damage * (reflect - 1.0), by=foe)
            for c in self.clones_of(foe):
                if math.hypot(c.x - p.x, c.y - p.y) <= p.radius + c.radius + reach:
                    c.hurt(damage)
                    landed = True
            for st in self.sentries:
                if st.owner is foe and math.hypot(st.x - p.x, st.y - p.y) <= p.radius + st.radius + reach:
                    st.hurt(damage)
                    landed = True
            for sm in self.summons:
                if sm.alive and not sm.flying and sm.owner.team == foe.team and \
                        math.hypot(sm.x - p.x, sm.y - p.y) <= p.radius + sm.radius + reach:
                    sm.hurt(damage)
                    landed = True
        if landed and "splash" in p.effects:
            self.splash_drops(p, struck)
        if blessed:
            for u in list(self.players) + list(self.clones) + list(self.mobs):
                if u is p or getattr(u, "dead_at", None) is not None or not getattr(u, "alive", True):
                    continue
                if math.hypot(u.x - p.x, u.y - p.y) <= BLESSED_R + u.radius:
                    if getattr(u, "team", None) != p.team:
                        if hasattr(u, "shield_absorb"):
                            if not u.shield_absorb(damage):
                                self.hurt_unit(u, damage, by=p)
                        else:
                            u.hurt(p, damage)
                    else:
                        blessed_hits += 1
            if blessed_hits:
                p.hp = min(p.max_hp, p.hp + blessed_hits * BLESSED_HEAL)

    def splash_drops(self, p, struck=()):
        """«Брызги»: веер капель по прицелу — летят и бьют как пули, но короткие и слабые."""
        n = int(scaling.of("SPLASH_DROPS", p))          # по рангу
        offs = [(i - (n - 1) / 2) * _config.SPLASH_SPREAD / max(1, n - 1) for i in range(n)]
        for b in make_bullets(p, p.x, p.y, p.aim, p.radius, offs):
            b.damage = scaling.of("SPLASH_DAMAGE", p)
            b.range = _config.SPLASH_RANGE
            b.splash = 0
            b.drop = True
            b.skip = frozenset(struck)
            self.bullets.append(b)
        self.emit("splash", p.id)

    def update_bullets(self, dt):
        """Пули летят и попадают: препятствия (колонны, деревья, стенки) и огненная стена, зеркало, мобы, лесные стражи,
        щит и сам соперник, его двойники. Попадания — в hits (для картинки)."""
        for h in self.hits:
            h[4] += dt
        self.hits = [h for h in self.hits if h[4] < HIT_SHOW]
        for b in self.bullets:
            if not b.alive:
                continue                      # сбита (лучом) — уже не летит
            prev_x = b.x
            if "vortex" in b.owner.effects:   # «Вихрь пуль»: кружат вокруг мага и сбивают чужие пули
                b.orbit = True
                a = (b.t * 3.0) % (2 * math.pi)
                vr = scaling.of("VORTEX_R", b.owner)          # радиус орбиты — по рангу
                b.x = b.owner.x + math.cos(a) * vr
                b.y = b.owner.y + math.sin(a) * vr
                b.px, b.py = prev_x, b.y
                b.t += dt
                self.vortex_knock(b)
                continue
            if self.vortex_catch(b):          # долетела до чужого «Вихря» — сбита кружащей пулей
                continue
            if getattr(b, "orbit", False):    # вихрь кончился — оставшиеся пули летят к курсору
                b.orbit = False
                speed = math.hypot(b.vx, b.vy) or BULLET_SPEED
                o = b.owner                   # все сходятся в точку курсора (а не летят параллельно)
                reach = max(150.0, getattr(o, "reach", 0) or 0)
                tx, ty = o.x + math.cos(o.aim) * reach, o.y + math.sin(o.aim) * reach
                ang = math.atan2(ty - b.y, tx - b.x)
                b.vx, b.vy = math.cos(ang) * speed, math.sin(ang) * speed
                b.travelled = 0.0             # с орбиты — на полную дальность
                b.seek = self.vortex_target(o)    # враг у курсора (в дальности выстрела) — пуля доводится на него
            seek = getattr(b, "seek", None)
            if seek is not None:              # пуля «Вихря» с целью: доворачивает на неё, пока цель жива
                if not getattr(seek, "alive", True) or getattr(seek, "dead_at", None) is not None or self.hidden(seek):
                    b.seek = None                 # погибла или стала невидимой — летит как летела
                else:
                    want = math.atan2(seek.y - b.y, seek.x - b.x)
                    cur = math.atan2(b.vy, b.vx)
                    diff = (want - cur + math.pi) % (2 * math.pi) - math.pi
                    ang = cur + max(-VORTEX_SEEK_TURN * dt, min(VORTEX_SEEK_TURN * dt, diff))
                    speed = math.hypot(b.vx, b.vy)
                    b.vx, b.vy = math.cos(ang) * speed, math.sin(ang) * speed
            if has_flag(b.owner, "homing"):
                targets = [q for q in self.enemies(b.owner) if q.dead_at is None and not self.hidden(q)]   # невидимку не видит
                if targets:
                    q = min(targets, key=lambda u: math.hypot(u.x - b.x, u.y - b.y))
                    want = math.atan2(q.y - b.y, q.x - b.x)
                    cur = math.atan2(b.vy, b.vx)
                    diff = (want - cur + math.pi) % (2 * math.pi) - math.pi
                    ang = cur + max(-HOMING_TURN * dt, min(HOMING_TURN * dt, diff))
                    speed = math.hypot(b.vx, b.vy)
                    b.vx, b.vy = math.cos(ang) * speed, math.sin(ang) * speed
            # если у цели «пули соперника медленнее» — эта пуля тормозит; в потоке ветра — по ветру/против
            k = self.bullet_speed(b.owner)
            if self.winds:
                team = getattr(b.owner, "team", None)
                k *= self.wind_factor(b.x, b.y, b.vx, b.vy, team)
                for w in self.winds:          # чужую пулю в потоке сносит по ветру; свои летят как летели
                    if w.under(b.x, b.y) and not w.ignores(team):
                        b.vx, b.vy = w.bend(b.vx, b.vy, dt, b.x, b.y)
            b.update(dt * k)
            wall = self.shot_vs_obstacles(b, b.px, b.py, BULLET_R, b.damage)
            if wall is not None and b.alive:
                self.hit_at(b, "wall", None)  # отскочила (колонна и т. п.) — летит дальше
            if not b.alive or self.ring_stops(b.px, b.py, b.x, b.y):
                if "shards" in b.owner.effects and not getattr(b, "split", False) \
                        and getattr(b, "style", None) != "bounce":      # у прыгающего «Осколки» не действуют
                    self.split_bullet(b)
                b.alive = False                   # препятствие или огненная стена (изнутри) гасят пулю
                if wall is not None:
                    self.hit_at(b, "wall", None)
                self.land_water(b)
                continue
            for w in self.walls:
                if b.alive and w.hit(b, prev_x):
                    self.hit_at(b, "mirror", None, w.owner)   # вспышка на зеркале
            self.bullet_hits_units(b)
            if b.alive:
                self.bullet_hits_side(b)
            if not b.alive:
                self.land_water(b)
        self.clones = [c for c in self.clones if c.alive]

    def bullet_hits_units(self, b):
        """Пуля и всё, что не маг: мобы (свои зомби — насквозь), лесные стражи. Висящая под
        «Остановкой пуль» — никого не ранит: задели — пропала."""
        if self.bullets_held(b.owner):
            units = [m for m in self.mobs if m.alive and m.zombie_of is not b.owner] + \
                [st for st in self.sentries if st.alive and st.owner is not b.owner]
            if any(math.hypot(b.x - u.x, b.y - u.y) < u.radius + BULLET_R for u in units):
                b.alive = False
                self.hit_at(b, "knock", None)
            return
        skip = getattr(b, "skip", ())         # капли «Брызг» — сквозь тех, кого задел удар
        for m in self.mobs:
            if m.zombie_of is b.owner or m in skip:
                continue                      # свои пули сквозь своих зомби
            if b.alive and m.alive and math.hypot(b.x - m.x, b.y - m.y) < m.radius + BULLET_R:
                b.alive = False
                m.hurt(b.shooter, b.damage)   # моб злится на того, кто выстрелил (маг или двойник)
                self.vamp(b.owner, b.damage)
                self.hit_at(b, "zombie" if m.zombie_of else "mob", m)
                self.splash(b, m)
                self.style_hit(b, m)
        for st in self.sentries:          # пули соперника рубят стражей
            if b.alive and st.owner is not b.owner and st.alive and st not in skip and \
                    math.hypot(b.x - st.x, b.y - st.y) < st.radius + BULLET_R:
                b.alive = False
                st.hurt(b.damage)
                self.hit_at(b, "sentry", st)
                self.splash(b, st)
                self.style_hit(b, st)
        for sm in self.summons:           # призывы тоже можно убить пулями
            if b.alive and sm.alive and not sm.flying and sm.owner.team != b.owner.team and sm not in skip and \
                    math.hypot(b.x - sm.x, b.y - sm.y) < sm.radius + BULLET_R:
                if sm.kind == "biome" and any(math.hypot(b.x - hx, b.y - hy) < 12 for hx, hy in sm.holes):
                    continue
                b.alive = False
                sm.hurt(b.damage)
                if sm.kind == "biome":
                    sm.holes.append((b.x, b.y))
                self.hit_at(b, "sentry", sm)
                self.style_hit(b, sm)

    def split_bullet(self, b):
        """«Осколки»: пуля о препятствие делится на три."""
        from ..config import SHARDS_COUNT
        b.split = True
        base = math.atan2(b.vy, b.vx)
        for i in range(SHARDS_COUNT):
            ang = base + (i - (SHARDS_COUNT - 1) / 2) * 0.35
            nb = Bullet(b.x, b.y, math.cos(ang) * BULLET_SPEED, math.sin(ang) * BULLET_SPEED, b.owner)
            nb.damage, nb.range, nb.splash = b.damage, b.range * 0.5, b.splash
            nb.split = True
            self.bullets.append(nb)

    def splash(self, b, hit):
        """Сплеш (характеристика героя): попадание ранит ещё и врагов пули в радиусе b.splash от места
        попадания — мобов (кроме своих зомби), магов (щит гасит) и их двойников; hit уже ранен."""
        r = b.splash
        if not r:
            return
        near = lambda u: u is not hit and math.hypot(u.x - b.x, u.y - b.y) <= r + u.radius     # noqa: E731
        for m in self.mobs:
            if m.alive and m.zombie_of is not b.owner and near(m):
                m.hurt(b.shooter, b.damage)
        for foe in self.enemies(b.owner):
            if foe.dead_at is None and not foe.offstage and near(foe) and not foe.shield_absorb(b.damage):
                self.hurt_player(foe, b.damage, by=b.owner)
            for c in self.clones_of(foe):
                if near(c):
                    c.hurt(b.damage)

    def bullet_hits_side(self, b):
        """Пуля и враги её хозяина (хозяин мог смениться после зеркала): щит, маг, двойники. Своих не ранит.
        Пуля висит под «Остановкой пуль» — не ранит: задели — просто пропала."""
        if self.bullets_held(b.owner):
            for u in [q for q in self.enemies(b.owner) if q.dead_at is None and not q.offstage] + \
                    [c for q in self.enemies(b.owner) for c in self.clones_of(q)]:
                if math.hypot(b.x - u.x, b.y - u.y) < u.radius + BULLET_R:
                    b.alive = False
                    self.hit_at(b, "knock", None)
                    return
            return
        for target in self.enemies(b.owner):
            if self.bullet_hits_mage(b, target):
                return

    def bullet_hits_mage(self, b, target):
        """Пуля и один враг (и его двойники). True — пуля погасла."""
        if target.offstage or target.dead_at is not None or target in getattr(b, "skip", ()):
            return False                      # маг «за кадром» (сцены) или погибший: пули его не задевают
        if target.shield_blocks(b):
            b.alive = False                   # щит поглощает пулю
            self.hit_at(b, "shield")
            if getattr(b, "style", None) == "push":
                self.push_away(target, b.shooter)     # серп: щит гасит урон, не отброс
            return True
        if math.hypot(b.x - target.x, b.y - target.y) < target.radius + BULLET_R:
            b.alive = False
            rank = target.effect_ranks.get("evasion", 1)
            if "evasion" in target.effects and target.rng.random() < scaling.scaled("MISS_CHANCE", rank):
                target.evade_flash = 0.45     # «Промахи»: пуля дошла, но урона нет
                self.hit_at(b, "miss", target)
                if scaling.scaled("MISS_REFLECT", rank):      # ранг V: промахнувшаяся пуля летит обратно — уже его
                    d = math.hypot(b.vx, b.vy) or BULLET_SPEED
                    b.vx, b.vy = -b.vx, -b.vy
                    b.x = target.x + b.vx / d * (target.radius + BULLET_R + 2)
                    b.y = target.y + b.vy / d * (target.radius + BULLET_R + 2)
                    b.owner = b.shooter = target
                    b.travelled, b.seek, b.alive = 0.0, None, True
            else:
                b.owner.attack_target = target        # зомби без приказа — за магом (rules/items.py)
                back = self.static_share(target, b.damage)   # «Статика»: доля урона — молнией стрелку
                self.hurt_player(target, b.damage - back, by=b.owner)
                self.static_strike(target, b.owner, back)
                self.vamp(b.owner, b.damage)
                reflect = mult(target, "reflect")
                if reflect != 1.0 and not b.owner.shield_absorb(b.damage * (reflect - 1.0)):
                    self.hurt_player(b.owner, b.damage * (reflect - 1.0), by=target)
                self.hit_at(b, "mage", target)
                self.splash(b, target)
                self.style_hit(b, target)
            return not b.alive                # копьё летит дальше
        for c in self.clones:
            if not c.alive or c.owner is not target or c in getattr(b, "skip", ()):
                continue
            if c.shield_blocks(b):
                b.alive = False
                self.hit_at(b, "shield")
                if getattr(b, "style", None) == "push":
                    self.push_away(c, b.shooter)
                return True
            if math.hypot(b.x - c.x, b.y - c.y) < c.radius + BULLET_R:
                b.alive = False
                c.hurt(b.damage)
                self.hit_at(b, "mage", c)
                self.splash(b, c)
                self.style_hit(b, c)
                return not b.alive
        return False

    # ------------------------------------------------------------------ стили-пули (openspec hero-attack-styles, п. 6)

    def style_hit(self, b, hit):
        """Пуля стиля b.style попала в hit (урон уже нанесён): копьё — летит дальше и hit больше не задевает;
        камень — прыгает к следующему врагу; серп — отбрасывает; сгусток — отравляет. Обычная пуля — ничего."""
        style = getattr(b, "style", None)
        if style is None:
            return
        if style == "spear":
            b.alive = True
            b.skip = frozenset(getattr(b, "skip", ())) | {hit}
        elif style == "bounce":
            self.bounce_next(b, hit)
        elif style == "push":
            self.push_away(hit, b.shooter)
        elif style == "toxin":
            from ..config import FLASK_EVERY, TOXIN_DPS, TOXIN_TIME
            if hit in self.players or hit in self.mobs or hit in self.clones:
                self.poison_with(hit, b.owner, TOXIN_DPS * FLASK_EVERY, TOXIN_TIME)

    def bounce_targets(self, owner):
        """Враги хозяина, в которых может прыгнуть камень: мобы (кроме своих зомби), маги, двойники, стражи,
        наземные призывы; живые и не невидимые."""
        out = [m for m in self.mobs if m.alive and m.zombie_of is not owner]
        for foe in self.enemies(owner):
            if foe.dead_at is None and not foe.offstage and not self.hidden(foe):
                out.append(foe)
            out += [c for c in self.clones_of(foe) if c.alive]
        out += [st for st in self.sentries if st.alive and st.owner is not owner]
        out += [sm for sm in self.summons if sm.alive and not sm.flying and sm.owner.team != owner.team]
        return out

    def bounce_next(self, b, hit):
        """Камень попал в hit: к ближайшему видимому (линия взгляда от hit) врагу в BOUNCE_R, ещё не задетому этим
        камнем, летит новый камень; урон меньше на BOUNCE_FALLOFF; всего целей — не больше BOUNCE_COUNT."""
        from ..config import BOUNCE_COUNT, BOUNCE_FALLOFF, BOUNCE_R
        hops = getattr(b, "hops", 1)
        done = frozenset(getattr(b, "skip", ())) | {hit}
        if hops >= BOUNCE_COUNT:
            return
        best, best_d = None, BOUNCE_R
        for u in self.bounce_targets(b.owner):
            if u in done:
                continue
            d = math.hypot(u.x - hit.x, u.y - hit.y)
            if d <= best_d and self.sees(hit, u):
                best, best_d = u, d
        if best is None:
            return                            # рядом никого — камень падает
        ang = math.atan2(best.y - hit.y, best.x - hit.x)
        nb = Bullet(b.x, b.y, math.cos(ang) * BULLET_SPEED, math.sin(ang) * BULLET_SPEED, b.owner)
        nb.shooter = b.shooter
        nb.style, nb.hops, nb.skip = "bounce", hops + 1, done
        nb.damage = max(1, round(b.damage * (1 - BOUNCE_FALLOFF)))
        nb.range = best_d + getattr(best, "radius", 0) + BULLET_R
        nb.splash = b.splash
        nb.hop_from = (round(hit.x), round(hit.y))    # клиенту: дуга прыжка
        self.bullets.append(nb)

    def push_away(self, u, source):
        """Серп: u отлетает от source на PUSH_DIST по прямой; упирается в препятствия (шагами не длиннее радиуса)."""
        from ..config import PUSH_DIST
        if source is None or not getattr(u, "alive", True) or getattr(u, "dead_at", None) is not None:
            return
        if getattr(u, "kind", None) is not None and u in self.sentries:
            return                            # стражи стоят (корни)
        dx, dy = u.x - source.x, u.y - source.y
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        r = max(4.0, getattr(u, "radius", 10.0))
        left = PUSH_DIST
        while left > 1e-6:
            step = min(left, r * 0.8)
            u.x += ux * step
            u.y += uy * step
            left -= step
            if self.push_body(u) is not None:
                break                         # упёрся в стену
        from ..field import F
        f = F()                               # за край поля не улетает
        u.x = min(max(u.x, f.left + r), f.right - r)
        u.y = min(max(u.y, f.top + r), f.bottom - r)

    def static_share(self, victim, dmg):
        """Сколько из урона dmg издалека «Статика» victim отдаёт молнией стрелку (STATIC_SHARE по рангу); нет её — 0."""
        if "static" not in getattr(victim, "effects", {}):
            return 0.0
        return dmg * scaling.scaled("STATIC_SHARE", victim.effect_ranks.get("static", 1))

    def static_strike(self, victim, source, dmg):
        """«Статика» у victim: его ранили издалека (пуля мага, снаряд моба) — молния в того, кто стрелял:
        урон dmg (доля пришедшего, см. static_share); магу ещё микростан (не чаще STATIC_STUN_EVERY),
        мобу — без злости на victim. Молния — не пуля: зеркала её не отражают, «Промахи» не спасают."""
        if "static" not in victim.effects or source is None or not getattr(source, "alive", True) \
                or getattr(source, "dead_at", None) is not None:
            return
        if hasattr(source, "shield_absorb"):          # маг
            if not source.shield_absorb(dmg):
                self.hurt_player(source, dmg, by=victim)
            if self.match_time >= getattr(source, "static_next", 0.0):
                stun = scaling.of("STATIC_STUN", victim)          # по рангу «Статики»
                source.static_next = self.match_time + max(STATIC_STUN_EVERY, stun + STATIC_STUN_GAP)
                source.apply("shocked", stun)
        else:                                          # моб
            source.hurt(victim, dmg, anger=False)
        source.zap_at, source.zap_from = self.match_time, (victim.x, victim.y)
        self.emit("static_zap", source.id)

    def cursor_point(self, p):
        """Где курсор мага p (по прицелу и расстоянию до курсора); None — курсора нет (стик, бот)."""
        if p.reach is None or p.reach >= REACH_FAR:
            return None
        return p.x + math.cos(p.aim) * p.reach, p.y + math.sin(p.aim) * p.reach

    def target_center(self, p, kind):
        """Центр зоны целевого артефакта: курсор (без курсора — по прицелу на дальность или TARGET_RADIUS·3),
        не дальше ITEM_RANGE от мага."""
        rng = ITEM_RANGE.get(kind)
        at = self.cursor_point(p)
        d = math.hypot(at[0] - p.x, at[1] - p.y) if at else (rng or TARGET_RADIUS * 3)
        if rng is not None:
            d = min(d, rng)
        return p.x + math.cos(p.aim) * d, p.y + math.sin(p.aim) * d

    def find_target(self, p, kind):
        """Цель целевого артефакта kind (ITEM_TARGETS): видимая, ближайшая к центру зоны, в круге TARGET_RADIUS.
        Маг, двойник, моб или точка (на землю) — или None: в зоне нет подходящей цели."""
        flags = ITEM_TARGETS.get(kind, frozenset())
        cx, cy = self.target_center(p, kind)
        units = []
        if FOE in flags:
            for q in self.enemies(p):
                if q.dead_at is None and not getattr(q, "out", False) and not q.offstage and not self.hidden(q) \
                        and "mirage" not in q.effects:      # в «Мираже» настоящего не видно — не выбрать
                    units.append(q)
                units += [c for c in self.clones_of(q) if c.alive]
        if MOB in flags:
            units += [m for m in self.mobs if m.alive and not (m.zombie_of and m.zombie_of.team == p.team)]
        if ALLY in flags:
            for q in [p] + self.allies(p):
                if q.dead_at is None and not getattr(q, "out", False):
                    units.append(q)
                units += [c for c in self.clones_of(q) if c.alive]
            units += [m for m in self.mobs if m.alive and m.zombie_of and m.zombie_of.team == p.team]
        near = [u for u in units if math.hypot(u.x - cx, u.y - cy) <= TARGET_RADIUS + u.radius]
        if near:
            return min(near, key=lambda u: math.hypot(u.x - cx, u.y - cy))
        if self.cursor_point(p) is None and units:    # курсора нет (стик, бот, демо): ближайшая цель на луче прицела
            rng = ITEM_RANGE.get(kind) or TARGET_RADIUS * 3
            ax, ay = math.cos(p.aim), math.sin(p.aim)
            on_ray = []
            for u in units:
                along = (u.x - p.x) * ax + (u.y - p.y) * ay
                if 0 < along <= rng + u.radius and abs((u.x - p.x) * ay - (u.y - p.y) * ax) <= TARGET_RADIUS + u.radius:
                    on_ray.append((along, u))
            if on_ray:
                return min(on_ray, key=lambda t: t[0])[1]
        return (cx, cy) if LAND in flags else None

    def ally_at_cursor(self, p):
        """Союзник мага p под курсором — свой зомби или двойник (для лечения); None — курсор не на нём."""
        at = self.cursor_point(p)
        if at is None:
            return None
        allies = [m for m in self.mobs if m.alive and m.zombie_of is p] + self.clones_of(p)
        near = [u for u in allies if math.hypot(u.x - at[0], u.y - at[1]) <= u.radius + ALLY_PICK]
        return min(near, key=lambda u: math.hypot(u.x - at[0], u.y - at[1])) if near else None


    def target_enemy(self, p):
        """На кого действует артефакт «на соперника»: 1×1 — соперник; 2×2 — враг в игре, кто ближе к курсору
        (без курсора — к линии прицела)."""
        if len(self.players) == 2:
            return self.other(p)
        foes = [q for q in self.enemies(p) if q.dead_at is None and not getattr(q, "out", False)] or self.enemies(p)
        at = self.cursor_point(p)
        if at is not None:
            return min(foes, key=lambda u: math.hypot(u.x - at[0], u.y - at[1]))

        def off(u):
            a = math.atan2(u.y - p.y, u.x - p.x) - p.aim
            return abs((a + math.pi) % (2 * math.pi) - math.pi)
        return min(foes, key=off)

    def wall_spot(self, p):
        """Куда встанет зеркало мага p: по прицелу, под курсор, от WALL_MIN до WALL_RANGE от мага
        (курсора нет — на всю дальность)."""
        d = WALL_RANGE if p.reach is None else max(WALL_MIN, min(WALL_RANGE, p.reach))
        return p.x + math.cos(p.aim) * d, p.y + math.sin(p.aim) * d

    def ring_spot(self, p):
        """Куда встанет огненное кольцо мага p: по прицелу, под курсор — центр кольца там, где курсор; курсор
        дальше FIRE_RING_RANGE (или его нет — стик, бот) — на всю дальность. Не за краем поля."""
        d = FIRE_RING_RANGE if p.reach is None else min(FIRE_RING_RANGE, p.reach)
        r = scaling.of("FIRE_RING_R", p)
        x = max(F().left + r, min(F().right - r, p.x + math.cos(p.aim) * d))
        y = max(TOP + r, min(F().bottom - r, p.y + math.sin(p.aim) * d))
        return x, y

    def lasso_spot(self, p):
        """Куда падает лассо: по прицелу/курсору, не дальше LASSO_RANGE; центр не у края поля.
        Без курсора (стик, бот) — в ближайшего врага, чтобы зона вообще кого-то накрыла."""
        R, reach = scaling.of("LASSO_R", p), scaling.of("LASSO_RANGE", p)   # по рангу
        if p.reach is None:
            foes = [q for q in self.enemies(p) if q.dead_at is None and not getattr(q, "out", False)]
            if foes:
                def off(u):
                    a = math.atan2(u.y - p.y, u.x - p.x) - p.aim
                    return abs((a + math.pi) % (2 * math.pi) - math.pi)
                u = min(foes, key=off)
                return (max(F().left + R, min(F().right - R, u.x)),
                        max(TOP + R, min(F().bottom - R, u.y)))
        d = reach if p.reach is None else min(reach, p.reach)
        x = max(F().left + R, min(F().right - R, p.x + math.cos(p.aim) * d))
        y = max(TOP + R, min(F().bottom - R, p.y + math.sin(p.aim) * d))
        return x, y

    def sentry_spot(self, p):
        """Куда природный ставит лесного стража: под курсор, не дальше SENTRY_PLACE_RANGE."""
        d = SENTRY_PLACE_RANGE if p.reach is None else min(SENTRY_PLACE_RANGE, p.reach)
        x = max(F().left + SENTRY_R, min(F().right - SENTRY_R, p.x + math.cos(p.aim) * d))
        y = max(TOP + SENTRY_R, min(F().bottom - SENTRY_R, p.y + math.sin(p.aim) * d))
        return x, y

    def acid_spot(self, p):
        """Куда падает кислотный дождь: по прицелу/курсору, не дальше ACID_RANGE; центр не у края."""
        d = ACID_RANGE if p.reach is None else min(ACID_RANGE, p.reach)
        r = scaling.of("ACID_R", p)
        x = max(F().left + r, min(F().right - r, p.x + math.cos(p.aim) * d))
        y = max(TOP + r, min(F().bottom - r, p.y + math.sin(p.aim) * d))
        return x, y

    def land_water(self, b):
        """Водяной выстрел упал — оставить лужу один раз."""
        if not getattr(b, "water", False):
            return
        b.water = False
        self.water.append(WaterPuddle(b.x, b.y, b.owner))

    def hit_at(self, b, what, unit=None, owner=None):
        """Запомнить попадание для анимации (в правилах не участвует): рисуется на цели unit
        (её место — в снимке), а если цели нет — там, где была пуля."""
        self.hits.append([b.x, b.y, owner or b.owner, what, 0.0, unit, self.next_id(), getattr(b, "style", None)])
        if what == "mage":                    # попали в мага (или двойника — звучит так же) — звук
            self.emit("hit_mage", (owner or b.owner).id)

    def vortex_catch(self, o):
        """Чужая пуля дошла до орбиты «Вихря» врага: ближайшая кружащая пуля перехватывает её — обе гаснут."""
        for q in self.enemies(o.owner):
            if "vortex" not in q.effects or math.hypot(o.x - q.x, o.y - q.y) > scaling.of("VORTEX_R", q) + BULLET_R + 4:
                continue
            guards = [g for g in self.bullets if g.alive and g.owner is q and getattr(g, "orbit", False)]
            if not guards:
                continue
            g = min(guards, key=lambda g: math.hypot(g.x - o.x, g.y - o.y))
            g.x, g.y = o.x, o.y                   # кружащая пуля — в точку перехвата (для вспышки)
            o.alive = g.alive = False
            self.hit_at(o, "knock", None, q)
            return True
        return False

    def vortex_target(self, p):
        """Цель пуль «Вихря» мага p, когда он кончился: враг (маг, двойник, моб) у курсора — в круге TARGET_RADIUS,
        без курсора — на луче прицела; не дальше выстрела героя. Нет — None (летят в точку курсора)."""
        units = []
        for q in self.enemies(p):
            if q.dead_at is None and not getattr(q, "out", False) and not q.offstage and not self.hidden(q) \
                    and "mirage" not in q.effects:
                units.append(q)
            units += [c for c in self.clones_of(q) if c.alive]
        units += [m for m in self.mobs if m.alive and not (m.zombie_of and m.zombie_of.team == p.team)]
        reach = stat_of(p, "range")              # не дальше выстрела героя
        units = [u for u in units if math.hypot(u.x - p.x, u.y - p.y) <= reach]
        at = self.cursor_point(p)
        if at is not None:
            near = [u for u in units if math.hypot(u.x - at[0], u.y - at[1]) <= TARGET_RADIUS + u.radius]
            return min(near, key=lambda u: math.hypot(u.x - at[0], u.y - at[1])) if near else None
        ax, ay = math.cos(p.aim), math.sin(p.aim)
        ray = [((u.x - p.x) * ax + (u.y - p.y) * ay, u) for u in units
               if (u.x - p.x) * ax + (u.y - p.y) * ay > 0
               and abs((u.x - p.x) * ay - (u.y - p.y) * ax) <= TARGET_RADIUS + u.radius]
        return min(ray, key=lambda t: t[0])[1] if ray else None

    def vortex_knock(self, b):
        """Пуля «Вихря» на орбите сбивает снаряд моба, которого коснулась (и гаснет сама)."""
        for s in self.mob_shots:
            if s.alive and math.hypot(s.x - b.x, s.y - b.y) <= BULLET_R + MOB_SHOT_R + 2:
                s.alive = b.alive = False
                self.hit_at(s, "knock", None, b.owner)
                return

    def bullet_speed(self, owner):
        """Множитель скорости пуль owner: «быстрые пули» у него; «пули соперника замирают» у цели — стоят."""
        if any("slowfoe" in q.effects for q in self.enemies(owner)):
            return STOP_BULLET_FACTOR
        if any("haze" in q.effects for q in self.enemies(owner)):
            return 0.5
        return FAST_BULLET_FACTOR if "fastshots" in owner.effects else 1.0

    def update_beams(self, dt):
        """Лучи: летят насквозь; соперник, его двойники и мобы от касания теряют BEAM_DAMAGE
        жизней — по разу за каждый проход луча (отразился и задел снова — снова урон). Щит гасит проход одним зарядом. Чужие пули и снаряды мобов,
        которых луч коснулся, сбиты."""
        for beam in self.beams:
            beam.update(dt)
            owner = beam.owner
            for b in self.bullets:
                if b.alive and b.owner.team != owner.team and beam.touches(b.x, b.y, BULLET_R):
                    b.alive = False
                    self.hit_at(b, "knock", None, owner)
            for s in self.mob_shots:
                if s.alive and s.owner is not owner and beam.touches(s.x, s.y, MOB_SHOT_R):
                    s.alive = False
                    self.hit_at(s, "knock", None, owner)
            for foe in self.enemies(owner):  # враги (в 1×1 — один) и их двойники; своих луч не задевает
                dmg = scaling.of("BEAM_DAMAGE", owner)
                for _ in range(0 if foe.offstage else beam.tick(foe, beam.touches(foe.x, foe.y, foe.radius), dt)):
                    if foe.shield_absorb(dmg):
                        self.hit_at(beam.head(), "shield", foe, owner)
                    else:
                        self.hurt_player(foe, dmg, by=owner)
                        self.hit_at(beam.head(), "mage", foe, owner)
                for c in self.clones_of(foe):
                    for _ in range(beam.tick(c, beam.touches(c.x, c.y, c.radius), dt)):
                        c.hurt(scaling.of("BEAM_DAMAGE", owner))
                        self.hit_at(beam.head(), "mage", c, owner)
            for m in self.mobs:
                if m.zombie_of is owner:
                    continue                  # свои зомби
                for _ in range(beam.tick(m, beam.touches(m.x, m.y, m.radius), dt) if m.alive else 0):
                    m.hurt(owner, scaling.of("BEAM_DAMAGE", owner))    # злится на Свет (если нет «Мира с мобами»)
                    self.hit_at(beam.head(), "zombie" if m.zombie_of else "mob", m, owner)
        self.beams = [b for b in self.beams if b.alive]
