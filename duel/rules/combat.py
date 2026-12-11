"""Бой: выстрел, ближний удар, пули, луч, выбор цели заклинаний.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from .. import scaling
from ..commands import REACH_FAR
from ..field import F
from ..effects import has_flag, mult
from ..heroes import stat_of
from ..config import (
    TARGET_RADIUS,
    GEAR_SWORD_FROM,
    WALL_MIN,
    WALL_RANGE,
    BEAR_MELEE_DAMAGE,
    BEAR_REACH,
    FIRE_RING_R,
    FIRE_RING_RANGE,
    LASSO_R,
    LASSO_RANGE,
    ACID_R,
    ACID_RANGE,
    MISS_CHANCE,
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
    STOP_BULLET_FACTOR,
    TOP,
    VORTEX_R,
    HOMING_TURN,
)
from ..items import ALLY, FOE, ITEM_RANGE, ITEM_TARGETS, LAND, MOB
from ..entities import Bullet, WaterPuddle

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
            for q in self.enemies(p):         # «Статика» у врага: выстрел бьёт током — урон и микростан
                if "static" not in q.effects:
                    continue
                dmg = scaling.of("STATIC_DAMAGE", q)
                if not p.shield_absorb(dmg):
                    self.hurt_player(p, dmg)
                if self.match_time >= getattr(p, "static_next", 0.0):
                    p.static_next = self.match_time + STATIC_STUN_EVERY
                    p.apply("shocked")
                p.zap_at, p.zap_from = self.match_time, (q.x, q.y)
                self.emit("static_zap", p.id)
            self.stats[p.id]["shots"] += 1
            p.expose(EXPOSE_SHOT)             # невидимку выдаёт выстрел — ненадолго
            self.emit("shot", p.id)
            self.bullets.extend(shots)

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
        self.emit("shot", p.id)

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
        p.melee_cd = stat_of(p, "melee_cd")
        p.melee_flash = MELEE_FLASH
        p.expose(EXPOSE_SHOT)
        self.emit("melee", p.id)
        bear = "bear" in p.effects            # медведь бьёт дальше и сильнее
        reach = stat_of(p, "melee_range") + (BEAR_REACH if bear else 0) + GEAR_REACH * p.inventory.gear.count("sword")
        swords = max(0, p.inventory.gear.count("sword") - GEAR_SWORD_FROM + 1)   # меч с 3-го стака: +1 урона за стак
        damage = BEAR_MELEE_DAMAGE if bear else stat_of(p, "melee_damage") + swords
        if "backstab" in p.effects:
            damage *= BACKSTAB_FACTOR
            del p.effects["backstab"]
        blessed = "blessed" in p.effects
        blessed_hits = 0
        self.melee_obstacles(p, reach, damage)        # стенки и прочее разрушаемое рядом
        for m in self.mobs:
            if m.zombie_of is p:
                continue                      # своих зомби не бьём
            if m.alive and math.hypot(m.x - p.x, m.y - p.y) <= p.radius + m.radius + reach:
                m.hurt(p, damage)             # злится на ударившего; смерть — общим порядком
                blessed_hits += 1
        for foe in self.enemies(p):           # враги (в 1×1 — один) и их двойники; своих не бьём
            if foe.dead_at is None and math.hypot(foe.x - p.x, foe.y - p.y) <= p.radius + foe.radius + reach:
                if not foe.shield_absorb(damage):      # щит гасит удар целиком
                    self.hurt_player(foe, damage)
                    blessed_hits += 1
                    reflect = mult(foe, "reflect")
                    if reflect != 1.0:
                        self.hurt_player(p, damage * (reflect - 1.0))
            for c in self.clones_of(foe):
                if math.hypot(c.x - p.x, c.y - p.y) <= p.radius + c.radius + reach:
                    c.hurt(damage)
            for st in self.sentries:
                if st.owner is foe and math.hypot(st.x - p.x, st.y - p.y) <= p.radius + st.radius + reach:
                    st.hurt(damage)
            for sm in self.summons:
                if sm.alive and sm.owner.team == foe.team and \
                        math.hypot(sm.x - p.x, sm.y - p.y) <= p.radius + sm.radius + reach:
                    sm.hurt(damage)
        if blessed:
            for u in list(self.players) + list(self.clones) + list(self.mobs):
                if u is p or getattr(u, "dead_at", None) is not None or not getattr(u, "alive", True):
                    continue
                if math.hypot(u.x - p.x, u.y - p.y) <= BLESSED_R + u.radius:
                    if getattr(u, "team", None) != p.team:
                        if hasattr(u, "shield_absorb"):
                            if not u.shield_absorb(damage):
                                self.hurt_unit(u, damage)
                        else:
                            u.hurt(p, damage)
                    else:
                        blessed_hits += 1
            if blessed_hits:
                p.hp = min(p.max_hp, p.hp + blessed_hits * BLESSED_HEAL)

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
            if "vortex" in b.owner.effects:
                a = (b.t * 3.0) % (2 * math.pi)
                b.x = b.owner.x + math.cos(a) * VORTEX_R
                b.y = b.owner.y + math.sin(a) * VORTEX_R
                b.px, b.py = prev_x, b.y
                b.t += dt
                continue
            if has_flag(b.owner, "homing"):
                targets = [q for q in self.enemies(b.owner) if q.dead_at is None]
                if targets:
                    q = min(targets, key=lambda u: math.hypot(u.x - b.x, u.y - b.y))
                    want = math.atan2(q.y - b.y, q.x - b.x)
                    cur = math.atan2(b.vy, b.vx)
                    diff = (want - cur + math.pi) % (2 * math.pi) - math.pi
                    ang = cur + max(-HOMING_TURN * dt, min(HOMING_TURN * dt, diff))
                    speed = math.hypot(b.vx, b.vy)
                    b.vx, b.vy = math.cos(ang) * speed, math.sin(ang) * speed
            # если у цели «пули соперника медленнее» — эта пуля тормозит
            b.update(dt * self.bullet_speed(b.owner))
            wall = self.shot_vs_obstacles(b, b.px, b.py, BULLET_R, b.damage)
            if wall is not None and b.alive:
                self.hit_at(b, "wall", None)  # отскочила (колонна и т. п.) — летит дальше
            if not b.alive or self.ring_stops(b.px, b.py, b.x, b.y):
                if "shards" in b.owner.effects and not getattr(b, "split", False):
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
        for m in self.mobs:
            if m.zombie_of is b.owner:
                continue                      # свои пули сквозь своих зомби
            if b.alive and m.alive and math.hypot(b.x - m.x, b.y - m.y) < m.radius + BULLET_R:
                b.alive = False
                m.hurt(b.shooter, b.damage)   # моб злится на того, кто выстрелил (маг или двойник)
                self.hit_at(b, "zombie" if m.zombie_of else "mob", m)
                self.splash(b, m)
        for st in self.sentries:          # пули соперника рубят стражей
            if b.alive and st.owner is not b.owner and st.alive and \
                    math.hypot(b.x - st.x, b.y - st.y) < st.radius + BULLET_R:
                b.alive = False
                st.hurt(b.damage)
                self.hit_at(b, "sentry", st)
                self.splash(b, st)
        for sm in self.summons:           # призывы тоже можно убить пулями
            if b.alive and sm.alive and sm.owner.team != b.owner.team and \
                    math.hypot(b.x - sm.x, b.y - sm.y) < sm.radius + BULLET_R:
                if sm.kind == "biome" and any(math.hypot(b.x - hx, b.y - hy) < 12 for hx, hy in sm.holes):
                    continue
                b.alive = False
                sm.hurt(b.damage)
                if sm.kind == "biome":
                    sm.holes.append((b.x, b.y))
                self.hit_at(b, "sentry", sm)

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
                self.hurt_player(foe, b.damage)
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
        if target.offstage or target.dead_at is not None:
            return False                      # маг «за кадром» (сцены) или погибший: пули его не задевают
        if target.shield_blocks(b):
            b.alive = False                   # щит поглощает пулю
            self.hit_at(b, "shield")
            return True
        if math.hypot(b.x - target.x, b.y - target.y) < target.radius + BULLET_R:
            b.alive = False
            if "evasion" in target.effects and target.rng.random() < MISS_CHANCE:
                target.evade_flash = 0.45     # «Промахи»: пуля дошла, но урона нет
                self.hit_at(b, "miss", target)
            else:
                self.hurt_player(target, b.damage)
                reflect = mult(target, "reflect")
                if reflect != 1.0 and not b.owner.shield_absorb(b.damage * (reflect - 1.0)):
                    self.hurt_player(b.owner, b.damage * (reflect - 1.0))
                self.hit_at(b, "mage", target)
                self.splash(b, target)
            return True
        for c in self.clones:
            if not c.alive or c.owner is not target:
                continue
            if c.shield_blocks(b):
                b.alive = False
                self.hit_at(b, "shield")
                return True
            if math.hypot(b.x - c.x, b.y - c.y) < c.radius + BULLET_R:
                b.alive = False
                c.hurt(b.damage)
                self.hit_at(b, "mage", c)
                self.splash(b, c)
                return True
        return False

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
        if self.fog:                          # туман: только видимые враги (если такие есть)
            foes = [q for q in foes if self.sees_player(p.team, q)] or foes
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
        x = max(F().left + FIRE_RING_R, min(F().right - FIRE_RING_R, p.x + math.cos(p.aim) * d))
        y = max(TOP + FIRE_RING_R, min(F().bottom - FIRE_RING_R, p.y + math.sin(p.aim) * d))
        return x, y

    def lasso_spot(self, p):
        """Куда падает лассо: по прицелу/курсору, не дальше LASSO_RANGE; центр не у края поля.
        Без курсора (стик, бот) — в ближайшего врага, чтобы зона вообще кого-то накрыла."""
        if p.reach is None:
            foes = [q for q in self.enemies(p) if q.dead_at is None and not getattr(q, "out", False)]
            if foes:
                def off(u):
                    a = math.atan2(u.y - p.y, u.x - p.x) - p.aim
                    return abs((a + math.pi) % (2 * math.pi) - math.pi)
                u = min(foes, key=off)
                return (max(F().left + LASSO_R, min(F().right - LASSO_R, u.x)),
                        max(TOP + LASSO_R, min(F().bottom - LASSO_R, u.y)))
        d = LASSO_RANGE if p.reach is None else min(LASSO_RANGE, p.reach)
        x = max(F().left + LASSO_R, min(F().right - LASSO_R, p.x + math.cos(p.aim) * d))
        y = max(TOP + LASSO_R, min(F().bottom - LASSO_R, p.y + math.sin(p.aim) * d))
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
        x = max(F().left + ACID_R, min(F().right - ACID_R, p.x + math.cos(p.aim) * d))
        y = max(TOP + ACID_R, min(F().bottom - ACID_R, p.y + math.sin(p.aim) * d))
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
        self.hits.append([b.x, b.y, owner or b.owner, what, 0.0, unit])
        if what == "mage":                    # попали в мага (или двойника — звучит так же) — звук
            self.emit("hit_mage", (owner or b.owner).id)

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
                        self.hurt_player(foe, dmg)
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
