"""Артефакты: применение из ячейки, эффекты, двойники, зомби, медведь.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from ..field import F
from ..config import (
    CHARGE_ITEMS,
    PEACE_FX,
    CLEANSE_FX,
    CLEAR_FX,
    GEAR_FX,
    HEAL_FX,
    LASSO_SPEED,
    LASSO_R,
    BEAR_HP,
    MOB_HIT_COOLDOWN,
    MOB_REACH_EXTRA,
    MOB_SPEED,
    MOB_WINDUP,
    ZOMBIE_LEASH,
    ZOMBIE_MAX,
    ZOMBIE_RADIUS,
    CLONE_SCATTER,
    ZOMBIE_RISE,
    ZOMBIE_TIME,
    ARTIFACT_R,
    CLONE_COUNT,
    CLONE_EFFECTS,
    CLONE_TIME,
    HEAL_AMOUNT,
    MAX_CLONES,
    EXPOSE_CAST,
    GEAR_HP,
    GEAR_STACK,
    GEAR_ITEMS,
    MOB_SWING_TIME,
    TOP,
)
from ..entities import AcidRain, Beam, Clone, FireRing, Mob, Sentry, TreeWall, Wall, in_arena, zone_at
from ..items import BAD_EFFECTS, ITEMS



class ItemsRules:
    def use_item(self, p, slot):
        kind = p.items[slot]
        if kind is None:
            return
        if "noitems" in p.effects and kind != "cleanse":
            return                            # запрет артефактов: ячейка не тратится
        if p.stunned:
            return                            # «Толчки»: пока земля уходит из-под ног — не колдует
        max_charges = CHARGE_ITEMS.get(kind)
        if max_charges is not None:           # зарядный артефакт: каст не тратит предмет целиком
            if kind == "watertrio" and p.cooldown > 0:
                return
            left = p.item_charges.get(slot, max_charges)
            if left <= 0:
                return
            p.item_charges[slot] = left - 1
            self.apply_item(p, kind)
            used = self.stats[p.id]["used"]
            used[kind] = used.get(kind, 0) + 1
            p.expose(EXPOSE_CAST)
            if left <= 1:
                p.take_item(slot)
                p.item_charges.pop(slot, None)
            return
        self.apply_item(p, p.take_item(slot))
        used = self.stats[p.id]["used"]
        used[kind] = used.get(kind, 0) + 1
        if kind != "invisible":
            p.expose(EXPOSE_CAST)             # каст выдаёт невидимку, пока колдует

    def clones_of(self, p):
        return [c for c in self.clones if c.owner is p]

    def give(self, p, effect):
        """Эффект игроку и, если положено, его двойникам."""
        p.apply(effect)
        if effect in CLONE_EFFECTS:
            for c in self.clones_of(p):
                c.apply(effect)

    def take_gear(self, p, kind):
        """Снаряжение — в свою ячейку до конца партии, складывается до GEAR_STACK раз; больше — ничего
        (артефакт просто пропадает)."""
        if p.gear.count(kind) >= GEAR_STACK:
            return
        p.gear.append(kind)
        p.gear_fx, p.gear_fx_kind = GEAR_FX, kind
        if kind == "armor":                   # броня: запас жизней больше, и сразу столько же жизней
            p.max_hp += GEAR_HP
            if p.bear_saved is not None:
                p.bear_saved += GEAR_HP       # медведь: прибавка — жизням мага (вернутся после)
            else:
                p.hp += GEAR_HP

    def apply_item(self, p, kind):
        """Применить артефакт kind магом p. Снаряжение надевается; «на соперника» мимо «Дубовой коры» не проходит;
        остальное — обработчик из таблицы ITEM_HANDLERS (нет в таблице: foe_X — эффект X сопернику, иначе —
        эффект kind самому магу)."""
        if kind in GEAR_ITEMS:                # снаряжение не применяется — надевается
            self.take_gear(p, kind)
            return
        foe = self.target_enemy(p)            # 1×1 — соперник; 2×2 — враг ближе к курсору (прицелу)
        if ITEMS[kind][0] == "foe" and "immune" in foe.effects:
            self.emit("immune", foe.id, kind)     # «Дубовая кора»: на Природу не действует
            self.deflects.append([kind, p.x, p.y, foe, 0.0])   # заклинание летит и отскакивает от коры
            return
        handler = ITEM_HANDLERS.get(kind)
        if handler is not None:
            handler(self, p, foe)
        elif kind.startswith("foe_"):
            self.give(foe, kind[4:])          # foe_freeze -> freeze и т.д.
        else:
            self.give(p, kind)
        target = foe if ITEMS[kind][0] == "foe" else p
        self.emit("used", target.id, kind)

    # ------------------------------------------------------------------ обработчики артефактов (ITEM_HANDLERS)

    def use_heal(self, p, foe):           # себя или союзника под курсором (свой зомби, двойник)
        u = self.ally_at_cursor(p) or p
        u.hp = min(u.max_hp, u.hp + HEAL_AMOUNT)
        u.heal_fx = HEAL_FX                   # анимация лечения

    def use_wall(self, p, foe):           # зеркало — под курсор, лицом от мага
        self.walls.append(Wall(p, self.wall_spot(p)))

    def use_clearfoe(self, p, foe):       # пули соперника пропадают (волна)
        p.clear_fx = CLEAR_FX
        for b in self.bullets:
            if b.owner is foe:
                b.alive = False

    def use_clones(self, p, foe):         # повтор: новые двойники до лимита, а живущим — ещё столько же жизни
        mine = self.clones_of(p)
        for c in mine:
            c.life += CLONE_TIME
        born = [Clone(p) for _ in range(max(0, min(CLONE_COUNT, MAX_CLONES - len(mine))))]
        if born:
            self.clone_cluster(p, born)
            self.clones.extend(born)

    def chasers_of(self, p):
        """Мобы, что идут на мага p или его двойников."""
        mine = [p] + self.clones_of(p)
        return [m for m in self.mobs if m.target in mine]

    def use_invisible(self, p, foe):      # мобы, что шли на тебя (и двойников), теряют тебя из виду
        self.give(p, "invisible")
        for m in self.chasers_of(p):
            m.target = None

    def use_mobpeace(self, p, foe):       # мобы, что шли на тебя (и двойников), успокаиваются
        self.give(p, "mobpeace")
        for m in self.chasers_of(p):
            m.target = None
            m.peace = PEACE_FX                # белый флажок над мобом

    def use_speedsteal(self, p, foe):     # «Кража скорости»: соперник медленнее, Земля быстрее
        self.give(p, "quickstep")
        self.give(foe, "sapped")

    def use_quake(self, p, foe):          # «Толчки»: соперник трижды замирает
        self.give(foe, "quake")

    def use_mobswap(self, p, foe):        # мобы, что шли на тебя (и двойников), — на соперника
        for m in self.chasers_of(p):
            m.redirect(p, None if "mobpeace" in foe.effects else foe)

    def use_bear(self, p, foe):           # маг — медведь; жизни мага сохраняются
        if p.bear_saved is None:
            p.bear_saved = p.hp
            p.bear_at = (p.x, p.y)            # маг вернётся сюда
        p.hp = BEAR_HP
        self.give(p, "bear")

    def drop_bad_effects(self, p):
        """Снять дебаффы с мага и его двойников."""
        for u in [p] + self.clones_of(p):
            for e in BAD_EFFECTS:
                u.effects.pop(e, None)

    def use_immune(self, p, foe):         # дубовая кора: долой дебаффы, артефакты соперника не действуют
        self.drop_bad_effects(p)
        self.give(p, "immune")

    def use_cleanse(self, p, foe):
        p.cleanse_fx = CLEANSE_FX             # анимация очищения
        self.drop_bad_effects(p)

    def use_sentries(self, p, foe):       # один страж в выбранную точку; зарядов три
        self.sentries.append(Sentry(p, *self.sentry_spot(p)))

    def use_firering(self, p, foe):       # огненное кольцо — по прицелу, под курсор (не дальше дальности)
        self.rings.append(FireRing(p, self.ring_spot(p), self.players))

    def use_zombies(self, p, foe):        # мобы рядом — зомби мага
        self.raise_zombies(p)

    def use_trees(self, p, foe):          # стена деревьев по прицелу
        self.trees.append(TreeWall(p))

    def use_lasso(self, p, foe):          # огненное лассо — в область: все враги в ней
        x, y = self.lasso_spot(p)
        for enemy in self.enemies(p):
            if enemy.dead_at is not None or getattr(enemy, "out", False):
                continue
            if math.hypot(enemy.x - x, enemy.y - y) <= LASSO_R + enemy.radius:
                self.give(enemy, "lassoed")
                enemy.lasso_by = p
            for clone in self.clones_of(enemy):
                if math.hypot(clone.x - x, clone.y - y) <= LASSO_R + clone.radius:
                    clone.apply("lassoed")
                    clone.lasso_by = p

    def use_watertrio(self, p, foe):      # прямой каст (сценки/тесты): один водяной выстрел
        self.water_fire(p)

    def use_acidrain(self, p, foe):       # кислотный дождь: облако, которое капает и жжёт всех под ним
        x, y = self.acid_spot(p)
        self.acid.append(AcidRain(p, x, y))

    def use_landswap(self, p, foe):       # обмен земель: уже лежащие лужи становятся землёй Земли
        for w in self.water:
            if not w.earth:
                w.earth = True
                w.owner = p
        self.give(p, "landswap")

    def use_beam(self, p, foe):           # летящий луч по прицелу
        self.beams.append(Beam(p))

    def use_foe_grow(self, p, foe):
        self.give(foe, "grow2")

    def zombies_of(self, p):
        return [m for m in self.mobs if m.alive and m.zombie_of is p]

    def end_bear(self, p):
        """Конец превращения — по времени или медведя убили: маг там, где превратился, с жизнями, что были
        до него (лишний урон по медведю магу не переходит)."""
        p.hp = p.bear_saved
        if p.bear_at:
            p.x, p.y = p.bear_at
        p.bear_saved = p.bear_at = None
        p.effects.pop("bear", None)
        self.emit("bear_end", p.id)

    def update_clones(self, dt):
        """Двойники бродят и стреляют; деревья и огненная стена их разворачивают; подбирают артефакты хозяину."""
        for c in self.clones:
            x0, y0 = c.x, c.y
            shots = c.update(dt, self.other(c.owner))
            if not self.bullets_held(c.owner):            # двойники тоже не стреляют под «Остановкой пуль»
                self.bullets.extend(shots)
            if "lassoed" in c.effects:                # двойника поймали лассо — тянет к тому, кто бросил
                puller = getattr(c, "lasso_by", None) or self.other(c.owner)
                dx, dy = puller.x - c.x, puller.y - c.y
                d = math.hypot(dx, dy)
                room = d - c.radius - puller.radius
                if room > 0:
                    step = min(LASSO_SPEED * dt, room)
                    c.x += dx / d * step
                    c.y += dy / d * step
            if self.blocked(c.x, c.y, c.radius) or any(r.stops(x0, y0, c.x, c.y) or r.stops(c.x, c.y, x0, y0)
                                                      for r in self.rings):
                c.x, c.y = x0, y0                     # деревья и огненная стена — назад и в другую сторону
                c.turn()
            for a in self.artifacts:              # двойник подбирает артефакт хозяину
                if c.alive and not a.taken and math.hypot(a.x - c.x, a.y - c.y) < c.radius + ARTIFACT_R \
                        and self.can_carry(c.owner, a.kind):
                    self.take_artifact(c.owner, a)
                    self.emit("pickup_at", c.owner.id, c.x, c.y, a.kind)    # надпись над двойником
        self.artifacts = [a for a in self.artifacts if not a.taken]
        self.clones = [c for c in self.clones if c.alive]

    def clone_cluster(self, p, born):
        """Двойники появляются кучкой там, где маг, — в магическом шуме; маг встаёт на случайное место
        в этой кучке, чтобы соперник не уследил, где настоящий."""
        n = len(born) + 1
        gap = p.radius * 2.4
        x0, y0 = p.x, p.y
        spots = []
        for k in range(n):
            a = -math.pi / 2 + k * 2 * math.pi / n
            x, y = x0 + math.cos(a) * gap, y0 + math.sin(a) * gap
            off = not (F().left + p.radius < x < F().right - p.radius and TOP + p.radius < y < F().bottom - p.radius)
            if off or zone_at(x, y) == p.foe_zone or self.blocked(x, y, p.radius) or in_arena(x, y, p.radius):
                x, y = x0, y0                         # нет места — прямо там, где маг
            spots.append((x, y))
        self.rng.shuffle(spots)
        p.x, p.y = spots[0]
        self.constrain(p)
        for c, (x, y) in zip(born, spots[1:]):
            c.x, c.y = x, y
            c.turn_timer = CLONE_SCATTER          # сначала стоят кучкой, потом разбредаются
        self.give(p, "cloning")

    def raise_zombies(self, p):
        """«Восставшие мертвецы»: до ZOMBIE_MAX ближайших мобов в радиусе — зомби мага p."""
        self.give(p, "raising")
        near = [m for m in self.mobs if m.alive and m.zombie_of is None
                and math.hypot(m.x - p.x, m.y - p.y) <= ZOMBIE_RADIUS + m.radius]
        near.sort(key=lambda m: math.hypot(m.x - p.x, m.y - p.y))
        for m in near[:ZOMBIE_MAX]:
            m.zombie_of, m.zombie_life = p, ZOMBIE_TIME
            m.target, m.windup, m.detour = None, 0.0, None

    def zombie_follow(self, m, owner, dt):
        """Зомби идёт к хозяину и держится в паре шагов от него."""
        d = math.hypot(owner.x - m.x, owner.y - m.y)
        gap = m.radius + owner.radius + 30
        if d > gap:
            step = min(MOB_SPEED * dt, d - gap)
            m.move_around((owner.x - m.x) / d * step, (owner.y - m.y) / d * step, self.walls)
            m.facing = 1 if owner.x >= m.x else -1

    def leash(self, m):
        """Зомби не дальше ZOMBIE_LEASH от хозяина."""
        o = m.zombie_of
        d = math.hypot(m.x - o.x, m.y - o.y)
        if d > ZOMBIE_LEASH:
            m.x, m.y = o.x + (m.x - o.x) / d * ZOMBIE_LEASH, o.y + (m.y - o.y) / d * ZOMBIE_LEASH

    def update_zombie(self, m, dt):
        """Зомби защищает хозяина: бьёт мобов, которые злы на него (или его двойников) и в радиусе ZOMBIE_LEASH
        вокруг хозяина; а нет таких — соперника, если тот в этом радиусе. Посторонних мобов не трогает."""
        m.zombie_life -= dt
        m.flash = max(0.0, m.flash - dt)
        m.heal_fx = max(0.0, m.heal_fx - dt)
        m.hit_cd = max(0.0, m.hit_cd - dt)
        m.swing = max(0.0, m.swing - dt)
        if m.zombie_life <= 0:
            m.alive = False
            return
        if ZOMBIE_TIME - m.zombie_life < ZOMBIE_RISE:   # ещё встаёт из-под земли
            return
        owner = m.zombie_of
        near = lambda u: math.hypot(u.x - owner.x, u.y - owner.y) <= ZOMBIE_LEASH     # noqa: E731
        mine = [owner] + self.clones_of(owner)
        attackers = [x for x in self.mobs if x.alive and x.zombie_of is None and x.target in mine and near(x)]
        foe = self.other(owner)
        target = (min(attackers, key=lambda x: math.hypot(x.x - m.x, x.y - m.y)) if attackers
                  else foe if near(foe) and not self.hidden(foe) and not foe.offstage else None)
        if target is None:                    # целей рядом нет — к хозяину
            m.windup = 0.0
            self.zombie_follow(m, owner, dt)
            return
        reach = m.radius + target.radius
        dist = math.hypot(target.x - m.x, target.y - m.y)
        m.facing = 1 if target.x >= m.x else -1
        if m.windup > 0:                      # замах — потом удар, если цель ещё рядом
            m.windup = max(0.0, m.windup - dt)
            if m.windup > 0:
                return
            m.hit_cd, m.swing = MOB_HIT_COOLDOWN, MOB_SWING_TIME
            m.swing_dir = math.atan2(target.y - m.y, target.x - m.x)
            m.swing_hit = dist <= reach + MOB_REACH_EXTRA
            if m.swing_hit:
                if isinstance(target, Mob):
                    target.hurt(owner)
                elif not target.shield_absorb(m.damage):
                    self.hurt_player(target, m.damage)
            return
        if dist > reach:
            step = min(MOB_SPEED * dt, dist - reach)
            m.move_around((target.x - m.x) / dist * step, (target.y - m.y) / dist * step, self.walls)
        elif m.hit_cd == 0:
            m.windup = MOB_WINDUP


# Артефакт -> обработчик (метод ItemsRules). Нет здесь — foe_X: эффект X сопернику; иначе — эффект самому магу
# (landswap, firmground, icewalk, shield, rapid… — просто give).
ITEM_HANDLERS = {
    "heal": ItemsRules.use_heal, "wall": ItemsRules.use_wall, "clearfoe": ItemsRules.use_clearfoe,
    "clones": ItemsRules.use_clones, "invisible": ItemsRules.use_invisible, "mobpeace": ItemsRules.use_mobpeace,
    "speedsteal": ItemsRules.use_speedsteal, "quake": ItemsRules.use_quake, "mobswap": ItemsRules.use_mobswap,
    "bear": ItemsRules.use_bear, "immune": ItemsRules.use_immune, "cleanse": ItemsRules.use_cleanse,
    "sentries": ItemsRules.use_sentries, "firering": ItemsRules.use_firering, "zombies": ItemsRules.use_zombies,
    "trees": ItemsRules.use_trees, "lasso": ItemsRules.use_lasso, "beam": ItemsRules.use_beam,
    "foe_grow": ItemsRules.use_foe_grow, "watertrio": ItemsRules.use_watertrio,
    "acidrain": ItemsRules.use_acidrain, "landswap": ItemsRules.use_landswap,
}
