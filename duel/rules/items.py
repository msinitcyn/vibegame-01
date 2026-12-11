"""Артефакты: применение из ячейки, эффекты, двойники, зомби, медведь.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from .. import scaling
from ..field import F
from .. import config as _config
from ..config import (
    SMOKE_RANGE,
    ROCKET_RANGE,
    AMMO_PACK,
    CAST_BREAK_COOLDOWN,
    CAST_COOLDOWN,
    DURATION,
    MANA_FLASK,
    WALL_PACK_LEN,
    WALL_RANGE,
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
    TRIAL_RANGE,
    HEAL_AMOUNT,
    MAX_CLONES,
    EXPOSE_CAST,
    GEAR_HP,
    GEAR_STACK,
    GEAR_ITEMS,
    MOB_SWING_TIME,
    TOP,
)
from ..entities import AcidRain, Beam, Rocket, Smoke, Clone, FireRing, Mob, Sentry, Summon, Wall, in_arena, zone_at
from ..entities.zones import tree_line
from ..items import ARTIFACTS, BAD_EFFECTS, cast_spec, is_cast, mana_cost

FIRE_FX_TIME = 0.8                # сколько живёт метка срабатывания артефакта (анимация)



# туман войны: заклинания «на врага» на любое расстояние — только по видимому врагу (герои 6 основных и общие)
SIGHT_ITEMS = ("foe_grow", "foe_freeze", "foe_nofire", "foe_invert", "foe_noitems", "speedsteal", "quake")

class ItemsRules:
    def use_item(self, p, slot):
        inv = p.inventory
        kind = inv.slots[slot].kind
        if kind is None:
            return
        if "noitems" in p.effects and kind != "cleanse":
            return                            # запрет артефактов: ячейка не тратится
        if p.stunned:
            return                            # «Толчки»: пока земля уходит из-под ног — не колдует
        if p.busy or inv.cooldown(kind) > 0:
            return                            # кастует другое или у вида кулдаун — ячейка не тратится
        if kind == "trial" and self.trial_target(p) is None:
            self.emit("no_target", p.id, kind)    # «Испытание»: рвануть не к кому — каст не тратится
            return
        if self.fog and kind in SIGHT_ITEMS and not any(
                self.sees_player(p.team, q) for q in self.enemies(p) if q.dead_at is None):
            self.emit("no_sight", p.id, kind)     # туман: заклинание на врага — только на видимого
            return
        if is_cast(kind):                     # каст навсегда: тратит ману, ячейка остаётся
            cost = mana_cost(kind)
            if p.mana < cost:
                self.emit("no_mana", p.id, kind)
                return
            p.mana -= cost
            if kind != "mirage":
                p.effects.pop("mirage", None)     # каст выдаёт «Мираж»: копия пропадает, маг снова виден
            if "nullified" in p.effects:          # «Обнуление»: этот каст — впустую (мана сгорела, полная перезарядка)
                self.fizzle(p, kind)
                return
            self.begin_cast(p, kind)
            inv.set_cooldown(kind, max(inv.cooldown(kind), CAST_COOLDOWN + DURATION.get(kind, 0.0)))
            used = self.stats[p.id]["used"]
            used[kind] = used.get(kind, 0) + 1
            if kind != "invisible":
                p.expose(EXPOSE_CAST)
            return
        max_charges = CHARGE_ITEMS.get(kind)
        if max_charges is not None:           # зарядный артефакт: каст не тратит предмет целиком
            if kind == "watertrio" and p.cooldown > 0:
                return
            left = inv.charge(slot)
            if left <= 0:
                return
            inv.set_charge(slot, left - 1)
            self.begin_cast(p, kind)
            used = self.stats[p.id]["used"]
            used[kind] = used.get(kind, 0) + 1
            p.expose(EXPOSE_CAST)
            if left <= 1:
                inv.take(slot)
            return
        self.begin_cast(p, inv.take(slot))
        used = self.stats[p.id]["used"]
        used[kind] = used.get(kind, 0) + 1
        if kind != "invisible":
            p.expose(EXPOSE_CAST)             # каст выдаёт невидимку, пока колдует

    # ------------------------------------------------------------------ каст

    def fizzle(self, p, kind):
        """Каст под «Обнулением»: метка снята, мана потрачена, перезарядка — как после настоящего каста."""
        del p.effects["nullified"]
        cooldown = cast_spec(kind)[2]
        p.inventory.set_cooldown(kind, max(p.inventory.cooldown(kind), cooldown, CAST_COOLDOWN + DURATION.get(kind, 0.0)))
        p.fire_fx = {"kind": "nullified", "t": 0.0, "x": p.x, "y": p.y, "item": kind}
        self.emit("nullified", p.id, kind)

    def begin_cast(self, p, kind):
        """Артефакт уже потрачен: кулдаун вида — с начала каста; каст 0 — действие сразу (как раньше), иначе маг
        кастует (ничего больше не делает), действие срабатывает в свой момент (update_casts)."""
        cast, release, cooldown, interrupt, bound = cast_spec(kind)
        if cooldown > 0:
            p.inventory.set_cooldown(kind, cooldown)
        if cast <= 0:
            self.apply_marked(p, kind)
            return
        p.casting = {"kind": kind, "t": 0.0, "cast": cast, "release": release, "fired": False,
                     "interrupt": interrupt, "bound": bound, "effects": ()}
        self.emit("cast_start", p.id, kind)
        if release <= 0:
            self.fire_cast(p)

    def fire_cast(self, p):
        """Момент срабатывания: действие артефакта; запомнить, какие эффекты на маге оно дало (их конец — конец каста)."""
        c = p.casting
        before = set(p.effects)
        self.apply_marked(p, c["kind"])
        c["fired"] = True
        c["effects"] = tuple(e for e in p.effects if e not in before or e == c["kind"])
        self.emit("cast_fire", p.id, c["kind"])

    def apply_marked(self, p, kind):
        """Действие артефакта + метка для анимации срабатывания: откуда маг колдовал и что добыл (кража)."""
        inv = p.inventory
        x, y, had = p.x, p.y, inv.all_kinds()
        self.apply_item(p, kind)
        got = inv.all_kinds()
        for k in had:
            if k in got:
                got.remove(k)
        got = [k for k in got if k]
        p.fire_fx = {"kind": kind, "t": 0.0, "x": x, "y": y, "item": got[0] if got else None}

    def update_casts(self, dt):
        """Шаг кастов: кулдауны тикают; каст идёт — срабатывает в свой момент и кончается в конце или вместе
        с действием (эффекты, что он дал магу, все спали)."""
        for p in self.players:
            if p.fire_fx is not None:
                p.fire_fx["t"] += dt
                if p.fire_fx["t"] > FIRE_FX_TIME:
                    p.fire_fx = None
            p.inventory.tick_cooldowns(dt)
            c = p.casting
            if c is None:
                continue
            if p.dead_at is not None:
                p.casting = None
                continue
            c["t"] += dt
            if not c["fired"] and c["t"] >= c["release"] - 1e-9:
                self.fire_cast(p)
            ended = c["fired"] and c["effects"] and not any(e in p.effects for e in c["effects"])
            if c["t"] >= c["cast"] - 1e-9 or ended:
                p.casting = None
                self.emit("cast_end", p.id, c["kind"])

    def interrupt_cast(self, p, cause):
        """Сбить каст причиной cause ("damage" — попадание, "burn" — горение земли), если артефакт ею сбивается.
        Артефакт уже потрачен; начавшееся действие обрывается, только если оно связано с кастом (bound)."""
        c = p.casting
        if c is None or cause not in c["interrupt"]:
            return
        p.casting = None
        if not c["fired"] and is_cast(c["kind"]):  # сбили до срабатывания: мана пропала, но каст — снова скоро
            p.inventory.set_cooldown(c["kind"], CAST_BREAK_COOLDOWN)
        if c["bound"] and c["fired"]:
            for e in c["effects"]:
                p.effects.pop(e, None)
        self.emit("cast_break", p.id, c["kind"])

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
        if p.inventory.gear.count(kind) >= GEAR_STACK:
            return
        p.inventory.gear.append(kind)
        p.gear_fx, p.gear_fx_kind = GEAR_FX, kind
        if kind == "armor":                   # броня: запас жизней больше, и сразу столько же жизней
            p.max_hp += GEAR_HP
            if p.bear_saved is not None:
                p.bear_saved += GEAR_HP       # медведь: прибавка — жизням мага (вернутся после)
            else:
                p.hp += GEAR_HP

    def apply_item(self, p, kind):
        """Применить артефакт kind магом p: шаги из ARTIFACTS по порядку."""
        if kind in GEAR_ITEMS:                # снаряжение не применяется — надевается
            self.take_gear(p, kind)
            return
        if getattr(p, "evil_eye", False):
            p.evil_eye = False
            self.apply_item(p, kind)          # следующее заклинание — на себя
            return
        art = ARTIFACTS[kind]
        foe = self.target_enemy(p)            # 1×1 — соперник; 2×2 — враг ближе к курсору (прицелу)
        if art.target == "foe" and "immune" in foe.effects:
            self.emit("immune", foe.id, kind)     # «Дубовая кора»: на Природу не действует
            self.deflects.append([kind, p.x, p.y, foe, 0.0])   # заклинание летит и отскакивает от коры
            return
        for step in art.steps:
            self.apply_step(p, foe, step)
        target = foe if art.target == "foe" else p
        self.emit("used", target.id, kind)

    def safe_spot(self, x, y, r=0):
        """Ближайшая точка внутри поля и не в дереве (для рывка/телепорта)."""
        x = max(F().left + r, min(F().right - r, x))
        y = max(TOP + r, min(F().bottom - r, y))
        if not self.blocked(x, y, r):
            return x, y
        for step in (r * 2, r * 3, r * 4):
            for a in range(0, 360, 30):
                nx = max(F().left + r, min(F().right - r, x + math.cos(math.radians(a)) * step))
                ny = max(TOP + r, min(F().bottom - r, y + math.sin(math.radians(a)) * step))
                if not self.blocked(nx, ny, r):
                    return nx, ny
        return x, y

    def _num(self, value):
        """Число шага: имя константы — с ростом от уровня того, кто применяет (duel/scaling.py)."""
        if isinstance(value, str) and hasattr(_config, value):
            return scaling.of(value, getattr(self, "_step_owner", None))
        return value

    def apply_step(self, p, foe, step):
        """Один шаг описания артефакта."""
        self._step_owner = p
        kind = step[0]
        if kind == "give":
            self.give(p if step[1] == "self" else foe, step[2])
        elif kind == "custom":
            getattr(self, "use_" + step[1])(p, foe)
        elif kind == "damage":
            target = p if step[1] == "self" else foe
            n = self._num(step[2])
            if not target.shield_absorb(n):
                self.hurt_unit(target, n)
        elif kind == "heal":
            target = p if step[1] == "self" else foe
            target.hp = min(target.max_hp, target.hp + self._num(step[2]))
        elif kind == "damage_area":
            who, where, radius, n = step[1], step[2], self._num(step[3]), self._num(step[4])
            cx, cy = (F().arena if where == "arena" else
                      (foe.x, foe.y) if where == "foe" else (p.x, p.y))
            units = (self.mobs if who == "mobs" else
                     list(self.players) + list(self.clones) + (list(self.mobs) if who == "all" else []))
            for u in units:
                if not getattr(u, "alive", True) or getattr(u, "dead_at", None) is not None:
                    continue
                if math.hypot(u.x - cx, u.y - cy) <= radius + u.radius:
                    if who == "mobs" or not hasattr(u, "shield_absorb"):
                        u.hurt(p, n)
                    elif not u.shield_absorb(n):
                        self.hurt_unit(u, n)
        elif kind == "steal":
            self.give(p, step[1])
            self.give(foe, step[2])
        elif kind == "steal_ammo":
            n = min(foe.ammo, self._num(step[1]))
            foe.ammo -= n
            p.ammo += n
        elif kind == "zone":
            vals = step[1:8]
            if len(vals) == 6:
                vals = ("self",) + tuple(vals)
            where, radius, life, ally, enemy, dps, follow = vals
            x, y = (foe.x, foe.y) if where == "foe" else (F().arena[0], p.y) if where == "neutral" else (p.x, p.y)
            from ..entities import Zone
            self.zones.append(Zone(p, x, y, self._num(radius), self._num(life), ally, enemy,
                                   self._num(dps), follow))
        elif kind == "damage_line":
            length, width, n = self._num(step[1]), self._num(step[2]), self._num(step[3])
            x2, y2 = p.x + math.cos(p.aim) * length, p.y + math.sin(p.aim) * length
            for q in self.enemies(p):
                if q.dead_at is not None:
                    continue
                vx, vy = x2 - p.x, y2 - p.y
                t = max(0.0, min(1.0, ((q.x - p.x) * vx + (q.y - p.y) * vy) / (vx * vx + vy * vy or 1)))
                px, py = p.x + vx * t, p.y + vy * t
                if math.hypot(q.x - px, q.y - py) <= width + q.radius and not q.shield_absorb(n):
                    self.hurt_player(q, n)
        elif kind in ("pull", "push"):
            radius, force = self._num(step[1]), self._num(step[2])
            from ..entities import PullZone
            self.pull_zones.append(PullZone(p, p.x, p.y, radius, force, push=(kind == "push")))
        elif kind == "teleport":
            self.release_lasso(p)
            if step[1] == "behind":
                x = foe.x - foe.dir * (foe.radius + p.radius + 12)
                y = foe.y
            elif step[1] == "aim":
                x = p.x + math.cos(p.aim) * _config.TELEPORT_DIST
                y = p.y + math.sin(p.aim) * _config.TELEPORT_DIST
            else:
                x, y = foe.x, foe.y
            p.x, p.y = self.safe_spot(x, y, p.radius)
        elif kind == "dash":
            self.release_lasso(p)
            p.x, p.y = self.safe_spot(p.x + math.cos(p.aim) * self._num(step[1]),
                                      p.y + math.sin(p.aim) * self._num(step[1]), p.radius)
        elif kind == "clear_bullets":
            for b in self.bullets:
                if b.owner is foe:
                    b.alive = False
        elif kind == "wave":
            length, width, n = self._num(step[1]), self._num(step[2]), self._num(step[3])
            x2, y2 = p.x + math.cos(p.aim) * length, p.y + math.sin(p.aim) * length
            for q in self.enemies(p):
                if q.dead_at is not None:
                    continue
                vx, vy = x2 - p.x, y2 - p.y
                t = max(0.0, min(1.0, ((q.x - p.x) * vx + (q.y - p.y) * vy) / (vx * vx + vy * vy or 1)))
                if math.hypot(q.x - (p.x + vx * t), q.y - (p.y + vy * t)) <= width + q.radius:
                    if not q.shield_absorb(n):
                        self.hurt_player(q, n)
            for m in self.mobs:                # мобы в полосе волны: урон и толчок (свои прирученные — нет)
                if not m.alive or (m.zombie_of is not None and m.zombie_of.team == p.team):
                    continue
                vx, vy = x2 - p.x, y2 - p.y
                t = max(0.0, min(1.0, ((m.x - p.x) * vx + (m.y - p.y) * vy) / (vx * vx + vy * vy or 1)))
                if math.hypot(m.x - (p.x + vx * t), m.y - (p.y + vy * t)) <= width + m.radius:
                    m.hurt(p, n)
                    m.x += math.cos(p.aim) * 40
                    m.y += math.sin(p.aim) * 40
        elif kind == "chain":
            radius, n = self._num(step[1]), self._num(step[2])
            if foe.dead_at is None and not foe.shield_absorb(n):
                self.hurt_player(foe, n)
            for m in self.mobs:
                if m.alive and math.hypot(m.x - foe.x, m.y - foe.y) <= radius:
                    m.hurt(p, n)
        elif kind == "summon":
            behavior = step[2] if len(step) > 2 else "chase"
            x, y = self.safe_spot(p.x + math.cos(p.aim) * 50, p.y + math.sin(p.aim) * 50, 16)
            self.summons.append(Summon(p, step[1], x, y, behavior))

    # ------------------------------------------------------------------ обработчики артефактов (ITEM_HANDLERS)

    def use_firewings(self, p, foe):      # полёт — по прицелу (Match.fly); лассо отпускает пойманного
        self.release_lasso(p)
        p.wings_dir = p.aim
        p.wings_run = 0.0
        p.wings_left = _config.FIREWINGS_DIST         # сколько ещё лететь (скорость — FIREWINGS_SPEED)

    def release_lasso(self, p):
        """Хозяин лассо рванул (рывок, телепорт, полёт) — лассо рвётся: пойманные свободны."""
        for u in list(self.players) + list(self.clones):
            if getattr(u, "lasso_by", None) is p and "lassoed" in u.effects:
                u.effects.pop("lassoed", None)
                u.lasso_by = None
                self.emit("lasso_break", u.id if hasattr(u, "id") else None)

    def use_smoke(self, p, foe):          # облако пепла — в точку прицела (не дальше SMOKE_RANGE)
        d = SMOKE_RANGE if p.reach is None else min(SMOKE_RANGE, p.reach)
        f = F()
        x = max(f.left + 20, min(f.right - 20, p.x + math.cos(p.aim) * d))
        y = max(TOP + 20, min(f.bottom - 20, p.y + math.sin(p.aim) * d))
        self.smokes.append(Smoke(p, x, y))

    def use_rocket(self, p, foe):         # ракета — к точке прицела (не дальше ROCKET_RANGE), летит по дуге
        d = ROCKET_RANGE if p.reach is None else min(ROCKET_RANGE, p.reach)
        f = F()
        tx = max(f.left + 10, min(f.right - 10, p.x + math.cos(p.aim) * d))
        ty = max(TOP + 10, min(f.bottom - 10, p.y + math.sin(p.aim) * d))
        self.rockets.append(Rocket(p, p.x, p.y, tx, ty))

    def use_heal(self, p, foe):           # себя или союзника под курсором (свой зомби, двойник)
        u = self.ally_at_cursor(p) or p
        u.hp = min(u.max_hp, u.hp + HEAL_AMOUNT)
        u.heal_fx = HEAL_FX                   # анимация лечения

    def use_wall(self, p, foe):           # зеркало — под курсор, лицом от мага
        self.walls.append(Wall(p, self.wall_spot(p)))

    def use_mana(self, p, foe):           # банка маны из магазина
        p.mana = min(p.max_mana, p.mana + MANA_FLASK)

    def use_charges(self, p, foe):        # заряды посоха из магазина
        p.ammo += AMMO_PACK
        self.emit("ammo", p.id, AMMO_PACK)

    def use_walls(self, p, foe):          # «Стенки»: заряд — стенка у курсора, поперёк прицела
        cx, cy = self.target_center(p, "walls")
        d = math.hypot(cx - p.x, cy - p.y)
        if d > WALL_RANGE:                    # не дальше дальности зеркала
            cx, cy = p.x + (cx - p.x) / d * WALL_RANGE, p.y + (cy - p.y) / d * WALL_RANGE
        angle = p.aim + math.pi / 2
        half = WALL_PACK_LEN / 2
        cx = max(F().left, min(F().right, cx))
        cy = max(TOP, min(F().bottom, cy))
        self.add_obstacle("wall_block", cx - math.cos(angle) * half, cy - math.sin(angle) * half, angle,
                          WALL_PACK_LEN, owner=p)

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
        x, y, angle, length = tree_line(p)
        self.add_obstacle("trees", x, y, angle, length, owner=p)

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

    # --- уникальные обработчики из закрытого списка design.md faction-artifacts ---
    def use_ash(self, p, foe):
        p.ash_until = self.match_time + _config.ASH_TIME
        p.ash_hp_share = _config.ASH_HP_SHARE

    def use_redemption(self, p, foe):
        p.redemption_damage = 0

    def use_spellsteal(self, p, foe):
        for i, slot in enumerate(foe.inventory.slots):
            if slot.kind is not None:
                kind = slot.kind
                foe.inventory.set_kind(i, None)
                p.inventory.add(kind)
                return

    def use_shopsteal(self, p, foe):
        from ..items import shop_items
        stock = shop_items(foe.hero)["land"] or shop_items(foe.hero)["neutral"]
        if stock:
            p.inventory.add(self.rng.choice(list(stock)))

    def use_evil_eye(self, p, foe):
        foe.evil_eye = True

    def use_mirage(self, p, foe):
        """«Мираж»: соперник видит копию, что ходит зеркально (центр — точка каста), стреляет и бьёт она;
        сам маг для соперника невидим, попадание проявляет его на MIRAGE_REVEAL."""
        p.mirage_x, p.mirage_y = p.x, p.y
        p.mirage_s = [-1.0, -1.0]                 # знак по осям: −1 — зеркально; отскок от препятствия меняет
        p.mirage_reveal = -1.0
        p.mirage_start = self.match_time
        self.give(p, "mirage")

    def move_mirage(self, p, dx, dy):
        """Копия «Миража» за такт: шаг мага зеркально; упёрлась (край, камень) — по этой оси отскок."""
        r = p.radius
        for axis, d in ((0, dx), (1, dy)):
            if not d:
                continue
            for _ in range(2):
                x = p.mirage_x + (p.mirage_s[0] * d if axis == 0 else 0.0)
                y = p.mirage_y + (p.mirage_s[1] * d if axis == 1 else 0.0)
                inside = F().left + r <= x <= F().right - r and TOP + r <= y <= F().bottom - r
                if inside and not self.blocked(x, y, r):
                    p.mirage_x, p.mirage_y = x, y
                    break
                p.mirage_s[axis] = -p.mirage_s[axis]

    def mirage_shown(self, p):
        """Где мага p видит соперник: «Мираж» — копия (если только что не попали); иначе — сам маг."""
        if "mirage" in p.effects and self.match_time >= getattr(p, "mirage_reveal", -1.0) + _config.MIRAGE_REVEAL:
            return p.mirage_x, p.mirage_y
        return p.x, p.y

    def trial_target(self, p):
        """«Испытание»: цель под курсором (маг, двойник, моб соперника — как у целевых артефактов, ITEM_TARGETS),
        не дальше TRIAL_RANGE; нет — None."""
        u = self.find_target(p, "trial")
        if u is None or isinstance(u, tuple) or math.hypot(u.x - p.x, u.y - p.y) > TRIAL_RANGE + u.radius:
            return None
        return u

    def use_trial(self, p, foe):
        """«Испытание»: рывок к цели и удар мечом — TRIAL_DAMAGE (щит гасит). Цель — и моб: так и уходят."""
        u = self.trial_target(p)
        if u is None:
            return
        self.release_lasso(p)
        x0, y0 = p.x, p.y
        dx, dy = u.x - p.x, u.y - p.y
        d = math.hypot(dx, dy)
        stop = max(0.0, d - (u.radius + p.radius + 4))
        p.x, p.y = self.safe_spot(p.x + dx / d * stop, p.y + dy / d * stop, p.radius)
        p.aim = math.atan2(u.y - p.y, u.x - p.x)
        p.trial_from = (x0, y0)
        self.give(p, "trial")
        if isinstance(u, Mob):
            u.hurt(p, scaling.of("TRIAL_DAMAGE", p))
            self.hit_at(u, "mob", u, p)
        elif isinstance(u, Clone):
            u.hurt(scaling.of("TRIAL_DAMAGE", p))
            self.hit_at(u, "mage", u, p)
        elif u.shield_absorb(scaling.of("TRIAL_DAMAGE", p)):
            self.hit_at(u, "shield", u, p)
        else:
            self.hurt_player(u, scaling.of("TRIAL_DAMAGE", p))
            self.hit_at(u, "mage", u, p)
        self.emit("trial_hit", p.id)
