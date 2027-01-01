"""Артефакты: применение из ячейки, эффекты, двойники, зомби, медведь.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from .. import scaling
from ..field import F
from ..commands import REACH_FAR
from .. import config as _config
from ..config import FIRE_FX_TIME
from ..config import (
    SMOKE_RANGE,
    ROCKET_RANGE,
    AMMO_PACK,
    CAST_BREAK_COOLDOWN,
    CAST_BREAK_DAMAGE,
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
    MOB_HIT_COOLDOWN,
    MOB_REACH_EXTRA,
    MOB_SPEED,
    MOB_WINDUP,
    ZOMBIE_LEASH,
    CLONE_SCATTER,
    ZOMBIE_RISE,
    ZOMBIE_TIME,
    ARTIFACT_R,
    CLONE_EFFECTS,
    HEAL_AMOUNT,
    MAX_CLONES,
    EXPOSE_CAST,
    GEAR_HP,
    GEAR_STACK,
    GEAR_ITEMS,
    MOB_SWING_TIME,
    TOP,
)
from ..entities import AcidRain, Blast, Beam, Rocket, Smoke, Clone, FireRing, Mob, Player, BlackHole, BoneHands, Flask, PullZone, Sentry, Summon, Surge, Wall, WaterLane, Wind, in_arena, zone_at
from ..entities.zones import can_grab, tree_line
from ..items import ARTIFACTS, BAD_EFFECTS, ITEM_RANGE, cast_spec, is_cast, mana_of


def _effect_kind(effect):
    """Каст, чьим рангом меряется эффект, когда его длительность в CAST_RANKS не растёт: сначала по константам
    силы эффекта (EFFECTS: "hexed" — HEX_TAKEN — «Порча»), иначе — одноимённый каст."""
    from ..effects import EFFECTS
    e = EFFECTS.get(effect)
    for spec in (e.mods or {}).values() if e else ():
        kind = scaling.kind_of(spec[1])
        if kind:
            return kind
    return effect if effect in _config.CAST_RANKS else None

RANGED_FOE = ("foe_freeze", "manadrain", "hex", "judgement", "quake", "speedsteal")   # целевые по врагу: цель под
                                                # курсором и на дальность; нет — каст не колдуется (мана цела)
FOE_ONLY = ("hex", "judgement", "quake", "speedsteal")   # …из них — только по магу (не по двойнику и мобу)





class ItemsRules:
    def use_potion(self, p, i):
        """Банка из своей ячейки (i — 0 лечение, 1 мана): глоток — восстановление на время (эффект вида банки)."""
        if not 0 <= i < len(_config.POTIONS):
            return
        kind = _config.POTIONS[i]
        inv = p.inventory
        if inv.potions.get(kind, 0) <= 0 or "noitems" in p.effects or p.stunned or inv.cooldown(kind) > 0:
            return
        if (kind == "heal_potion" and p.hp >= p.max_hp) or (kind == "mana_potion" and p.mana >= p.max_mana):
            self.emit("full", p.id, kind)         # и так полон — банка остаётся
            return
        inv.potions[kind] -= 1
        self.begin_cast(p, kind)
        used = self.stats[p.id]["used"]
        used[kind] = used.get(kind, 0) + 1

    def use_item(self, p, slot):
        inv = p.inventory
        if slot >= len(inv):                  # ячейки после артефактов — банки
            self.use_potion(p, slot - len(inv))
            return
        kind = inv.slots[slot].kind
        if kind is None:
            return
        if "noitems" in p.effects and kind != "cleanse":
            return                            # запрет артефактов: ячейка не тратится
        if p.stunned:
            return                            # «Толчки»: пока земля уходит из-под ног — не колдует
        if kind == "avatar" and not p.busy and (avatar := self.avatar_of(p)) is not None:
            self.avatar_jump(p, avatar)       # «Ледяной аватар» стоит — второе применение: прыжок в него
            return
        if p.busy or inv.cooldown(kind) > 0:
            return                            # кастует другое или у вида кулдаун — ячейка не тратится
        if kind == "trial" and self.trial_target(p) is None:
            self.emit("no_target", p.id, kind)    # «Испытание»: рвануть не к кому — каст не тратится
            return
        if kind == "anchor" and not self.tether_targets(p):
            self.emit("no_target", p.id, kind)    # «Воздушная петля»: у точки никого — каст не тратится
            return
        if (kind == "heal_potion" and p.hp >= p.max_hp) or (kind == "mana_potion" and p.mana >= p.max_mana):
            self.emit("full", p.id, kind)         # банка впустую не пьётся: и так полон — остаётся в ячейке
            return
        if kind == "lasso" and p.reach is not None and p.reach < REACH_FAR \
                and p.reach > scaling.of("LASSO_RANGE", p) + scaling.of("LASSO_R", p):
            self.emit("no_target", p.id, kind)    # «Лассо»: курсор дальше дальности — не бросается, мана цела
            return
        if kind in RANGED_FOE and (self.ranged_target(p, kind) is None
                                   or (kind in FOE_ONLY and not isinstance(self.ranged_target(p, kind), Player))):
            self.emit("no_target", p.id, kind)    # целевой каст: под курсором на дальности никого — не тратится
            return
        if kind == "spellsteal" and self.steal_kind(p) is None:
            self.emit("no_target", p.id, kind)    # «Воровство»: соперник ещё ничего не колдовал
            return
        if is_cast(kind):                     # каст навсегда: тратит ману, ячейка остаётся
            cost = mana_of(p, kind)
            if p.mana < cost:
                self.emit("no_mana", p.id, kind)
                return
            charged = kind in CHARGE_ITEMS        # каст с зарядами: подряд без пауз, заряд возвращается сам
            if charged and (inv.charge(slot) <= 0 or (kind == "watertrio" and p.cooldown > 0)):
                return
            p.mana -= cost
            if kind != "mirage" and "mirage" in p.effects:
                if getattr(p, "mirage_keep", 0) > 0:
                    p.mirage_keep -= 1            # ранг IV+: этот каст «Мираж» не снимает
                else:
                    p.effects.pop("mirage", None)     # каст выдаёт «Мираж»: копия пропадает, маг снова виден
            if "nullified" in p.effects:          # «Обнуление»: этот каст — впустую (мана сгорела, полная перезарядка)
                self.fizzle(p, kind)
                return
            if kind == "spellsteal":
                p.steal_slot = slot               # украденное ляжет в эту же ячейку
            if charged:
                inv.spend_charge(slot)
                self.begin_cast(p, kind)
                inv._charge_cooldown(kind)        # без общей паузы каста: кулдаун только когда зарядов нет
            else:
                self.begin_cast(p, kind)
                inv.set_cooldown(kind, max(inv.cooldown(kind), CAST_COOLDOWN + DURATION.get(kind, 0.0)))
                if kind == "avatar" and self.avatar_of(p) is not None:
                    inv.cooldowns.pop(kind, None)     # аватар уже стоит — откат пойдёт, когда растает (avatar_gone)
            if kind != "spellsteal":
                if getattr(p, "last_cast", None) != kind:
                    p.prev_cast = getattr(p, "last_cast", None)   # «Воровство» ранга V берёт и предпоследний
                p.last_cast = kind                # «Воровство» соперника берёт последний каст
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
        p.null_left = getattr(p, "null_left", 1) - 1    # ранг «Обнуления»: гасит несколько кастов подряд
        if p.null_left <= 0:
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

    def interrupt_cast(self, p, cause, damage=None):
        """Сбить каст причиной cause ("damage" — попадание, "burn" — горение земли), если артефакт ею сбивается.
        damage — сколько урона пришло: каст сбивается, когда за время каста набралось CAST_BREAK_DAMAGE
        (None — сбить сразу). Артефакт уже потрачен; начавшееся действие обрывается, только если оно связано
        с кастом (bound)."""
        c = p.casting
        if c is None or cause not in c["interrupt"]:
            return
        if damage is not None:
            c["taken"] = c.get("taken", 0) + damage
            if c["taken"] < CAST_BREAK_DAMAGE:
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

    def give(self, p, effect, by=None):
        """Эффект игроку и, если положено, его двойникам. by — кто наложил: длительность и сила эффекта — по
        рангу его каста (CAST_RANKS: "DURATION.эффект" и константы силы в EFFECTS); нет — как на ранге I."""
        seconds, rank = None, 1
        if by is not None:
            name = "DURATION." + effect
            kind = scaling.kind_of(name) or _effect_kind(effect)
            if kind:
                rank = scaling.rank_of(kind, by)
                seconds = scaling.scaled(name, rank) if scaling.rule(name) else None
        p.apply(effect, seconds, rank)
        if effect == "invisible":             # первый выстрел из новой невидимости ещё не сделан
            p.ambush_used = False
        if effect == "nullified":             # «Обнуление»: сколько кастов погасит — по рангу
            p.null_left = scaling.scaled("NULLIFY_COUNT", rank)
        if effect in CLONE_EFFECTS:
            for c in self.clones_of(p):
                c.apply(effect, seconds, rank)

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
        if kind in RANGED_FOE:                # целевая по врагу: кора — у той цели, что под курсором
            u = self.ranged_target(p, kind)
            if isinstance(u, Player):
                foe = u
        if art.target == "foe" and "immune" in foe.effects and (not art.targets or kind in RANGED_FOE):
            self.emit("immune", foe.id, kind)     # «Дубовая кора»: на Природу не действует
            self.deflects.append([kind, p.x, p.y, foe, 0.0, self.next_id()])   # заклинание летит и отскакивает от коры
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
            self.give(p if step[1] == "self" else foe, step[2], by=p)
        elif kind == "custom":
            getattr(self, "use_" + step[1])(p, foe)
        elif kind == "damage":
            target = p if step[1] == "self" else foe
            n = self._num(step[2])
            if not target.shield_absorb(n):
                self.hurt_unit(target, n, by=p)
        elif kind == "heal":
            target = p if step[1] == "self" else foe
            target.hp = min(target.max_hp, target.hp + self._num(step[2]))
        elif kind == "damage_area":
            who, where, radius, n = step[1], step[2], self._num(step[3]), self._num(step[4])
            cx, cy = (F().arena if where == "arena" else
                      (foe.x, foe.y) if where == "foe" else (p.x, p.y))
            if who == "foes":                 # враги мага: их маги, двойники и мобы (не свои зомби)
                enemies = self.enemies(p)
                units = enemies + [c for c in self.clones if c.owner in enemies] + \
                    [x for x in self.mobs if not (x.zombie_of and x.zombie_of.team == p.team)]
            else:
                units = (self.mobs if who == "mobs" else
                         list(self.players) + list(self.clones) + (list(self.mobs) if who == "all" else []))
            for u in units:
                if not getattr(u, "alive", True) or getattr(u, "dead_at", None) is not None:
                    continue
                if math.hypot(u.x - cx, u.y - cy) <= radius + u.radius:
                    if who == "mobs" or not hasattr(u, "shield_absorb"):
                        u.hurt(p, n)
                    elif not u.shield_absorb(n):
                        self.hurt_unit(u, n, by=p)
        elif kind == "steal":
            self.give(p, step[1], by=p)
            self.give(foe, step[2], by=p)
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
                    self.hurt_player(q, n, by=p)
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
                dist = scaling.of("TELEPORT_DIST", p)       # по рангу; курсор ближе — к курсору
                if p.reach is not None:
                    dist = min(dist, p.reach)
                x = p.x + math.cos(p.aim) * dist
                y = p.y + math.sin(p.aim) * dist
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
                        self.hurt_player(q, n, by=p)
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
                self.hurt_player(foe, n, by=p)
            for m in self.mobs:
                if m.alive and math.hypot(m.x - foe.x, m.y - foe.y) <= radius:
                    m.hurt(p, n)
        elif kind == "summon":
            behavior = step[2] if len(step) > 2 else "chase"
            if step[1] == "cloud":                # тучу — под курсор, не дальше CLOUD_RANGE (дальше — на границе)
                x, y = self.safe_spot(*self.cursor_at(p, _config.CLOUD_RANGE), 16)
            else:
                x, y = self.safe_spot(p.x + math.cos(p.aim) * 50, p.y + math.sin(p.aim) * 50, 16)
            self.summons.append(Summon(p, step[1], x, y, behavior))

    # ------------------------------------------------------------------ обработчики артефактов (ITEM_HANDLERS)

    def use_firewings(self, p, foe):      # полёт — по прицелу (Match.fly); лассо отпускает пойманного
        self.release_lasso(p)
        p.wings_dir = p.aim
        p.wings_run = 0.0
        p.wings_left = scaling.of("FIREWINGS_DIST", p)   # сколько ещё лететь (по рангу) (скорость — FIREWINGS_SPEED)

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
        time = scaling.of("CLONE_TIME", p)           # число, жизни и срок — по рангу
        for c in mine:
            c.life += time
            c.total = getattr(c, "total", c.life - time) + time
        born = [Clone(p) for _ in range(max(0, min(int(scaling.of("CLONE_COUNT", p)), MAX_CLONES - len(mine))))]
        if born:
            self.clone_cluster(p, born)
            self.clones.extend(born)

    def chasers_of(self, p):
        """Мобы, что идут на мага p или его двойников."""
        mine = [p] + self.clones_of(p)
        return [m for m in self.mobs if m.target in mine]

    def use_invisible(self, p, foe):      # мобы, что шли на тебя (и двойников), теряют тебя из виду
        self.give(p, "invisible", by=p)
        for m in self.chasers_of(p):
            m.target = None

    def use_mobpeace(self, p, foe):       # мобы, что шли на тебя (и двойников), успокаиваются
        self.give(p, "mobpeace", by=p)
        turn = scaling.of("MOBPEACE_TURN", p) and foe is not None and foe.dead_at is None
        for m in self.chasers_of(p):
            m.target = foe if turn else None  # ранг V: успокоенные идут на соперника
            m.peace = PEACE_FX                # белый флажок над мобом

    def use_speedsteal(self, p, foe):     # «Кража скорости»: соперник медленнее, Земля быстрее
        self.give(p, "quickstep", by=p)
        self.give(foe, "sapped", by=p)

    def use_quake(self, p, foe):          # «Толчки»: соперник трижды замирает
        self.give(foe, "quake", by=p)

    def use_mobswap(self, p, foe):        # мобы, что шли на тебя (и двойников), — на соперника
        for m in self.chasers_of(p):
            m.redirect(p, None if "mobpeace" in foe.effects else foe)

    def use_bear(self, p, foe):           # маг — медведь; жизни мага сохраняются
        if p.bear_saved is None:
            p.bear_saved = p.hp
        if not p.bear_bonus:                  # медведь — BEAR_HP_SHARE максимальных жизней мага (растут с уровнем)
            p.bear_bonus = round(p.max_hp * (_config.BEAR_HP_SHARE - 1))
            p.max_hp += p.bear_bonus
        p.hp = p.max_hp
        self.give(p, "bear", by=p)

    def drop_bad_effects(self, p):
        """Снять дебаффы с мага и его двойников."""
        for u in [p] + self.clones_of(p):
            for e in BAD_EFFECTS:
                u.effects.pop(e, None)

    def use_immune(self, p, foe):         # дубовая кора: долой дебаффы, артефакты соперника не действуют
        bad = {e: p.effects[e] for e in BAD_EFFECTS if e in p.effects and e not in _config.IMMUNE_KEEP}
        self.drop_bad_effects(p)
        self.give(p, "immune", by=p)
        if scaling.of("IMMUNE_RETURN", p) and foe is not None and foe.dead_at is None \
                and "immune" not in foe.effects:      # ранг V: снятое проклятие уходит обратно сопернику
            for e, left in bad.items():
                foe.apply(e, left, p.effect_ranks.get(e, 1))
                if e == "nullified":
                    foe.null_left = getattr(p, "null_left", 1)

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
        o = self.add_obstacle("trees", x, y, angle, length, owner=p)
        o.life = o.time = scaling.of("TREE_TIME", p)   # стоит дольше — по рангу

    def use_lasso(self, p, foe):          # огненное лассо — в область: все враги в ней
        x, y = self.lasso_spot(p)
        r = scaling.of("LASSO_R", p)
        for enemy in self.enemies(p):
            if enemy.dead_at is not None or getattr(enemy, "out", False):
                continue
            if math.hypot(enemy.x - x, enemy.y - y) <= r + enemy.radius:
                self.give(enemy, "lassoed", by=p)
                enemy.lasso_by = p
                enemy.lasso_stun = scaling.of("LASSO_STUN", p)   # ранг V: дотянуло — оглушён
            for clone in self.clones_of(enemy):
                if math.hypot(clone.x - x, clone.y - y) <= r + clone.radius:
                    clone.apply("lassoed")
                    clone.lasso_by = p

    def use_watertrio(self, p, foe):      # прямой каст (сценки/тесты): один водяной выстрел
        self.water_fire(p)

    def use_avatar(self, p, foe):         # «Ледяной аватар»: копия под курсором (не дальше AVATAR_RANGE); прежняя — тает
        for s in self.summons:
            if s.alive and s.kind == "avatar" and s.owner is p:
                s.alive = False
        x, y = self.safe_spot(*self.cursor_at(p, scaling.of("AVATAR_RANGE", p)), p.radius)
        self.summons.append(Summon(p, "avatar", x, y, "turret"))
        p.inventory.cooldowns.pop("avatar", None)   # пока стоит — откат не идёт: прыжок всегда доступен

    def avatar_gone(self, s):
        """Аватар растаял (прыжок, сломан, вышло время): только теперь у хозяина начинается откат."""
        cooldown = cast_spec("avatar")[2]
        if cooldown > 0:
            s.owner.inventory.set_cooldown("avatar", cooldown)

    def avatar_of(self, p):
        return next((s for s in self.summons if s.alive and s.kind == "avatar" and s.owner is p), None)

    def avatar_jump(self, p, avatar):
        """Второе применение «Ледяного аватара», пока он цел: маг — на его место, аватар тает. Без маны и без
        кулдауна; откат начинается, когда аватар растаял (avatar_gone)."""
        self.release_lasso(p)
        x, y = p.x, p.y
        p.x, p.y = self.safe_spot(avatar.x, avatar.y, p.radius)
        avatar.alive = False
        p.fire_fx = {"kind": "avatar_jump", "t": 0.0, "x": x, "y": y, "item": None}
        used = self.stats[p.id]["used"]
        used["avatar_jump"] = used.get("avatar_jump", 0) + 1

    def use_acidrain(self, p, foe):       # кислотный дождь: облако, которое капает и жжёт всех под ним
        x, y = self.acid_spot(p)
        self.acid.append(AcidRain(p, x, y))

    def use_landswap(self, p, foe):       # обмен земель: уже лежащие лужи становятся землёй Земли
        for w in self.water:
            if not w.earth:
                w.earth = True
                w.owner = p
        self.give(p, "landswap", by=p)

    def use_beam(self, p, foe):           # летящий луч по прицелу
        self.beams.append(Beam(p))

    def use_foe_grow(self, p, foe):
        self.give(foe, "grow2", by=p)

    def zombies_of(self, p):
        return [m for m in self.mobs if m.alive and m.zombie_of is p]

    def end_bear(self, p):
        """Конец превращения — по времени или медведя убили: маг там, где кончился медведь, с жизнями, что были
        до него (лишний урон по медведю магу не переходит)."""
        p.max_hp -= p.bear_bonus   # прибавка медведя к максимуму — обратно
        p.bear_bonus = 0
        p.hp = min(p.bear_saved, p.max_hp)
        p.bear_saved = None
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
        self.give(p, "cloning", by=p)

    def raise_zombies(self, p):
        """«Восставшие мертвецы»: до ZOMBIE_MAX ближайших мобов в радиусе — зомби мага p."""
        self.give(p, "raising", by=p)
        reach = scaling.of("ZOMBIE_RADIUS", p)          # радиус, число и срок — по рангу
        near = [m for m in self.mobs if m.alive and m.zombie_of is None
                and math.hypot(m.x - p.x, m.y - p.y) <= reach + m.radius]
        near.sort(key=lambda m: math.hypot(m.x - p.x, m.y - p.y))
        room = max(0, int(scaling.of("ZOMBIE_MAX", p)) - len(self.zombies_of(p)))   # больше разом не бывает
        for m in near[:room]:
            m.zombie_of = p
            m.zombie_life = m.zombie_total = scaling.of("ZOMBIE_TIME", p)
            m.target, m.windup, m.detour = None, 0.0, None
            m.order = None                    # без приказа — охраняет хозяина

    def zombie_order_target(self, m):
        """Цель посланного зомби: «гнать» — до конца (цель погибла — стоит там и сторожит); «сторожить точку» —
        на любого врага или моба рядом, и уже не отпускает."""
        order = getattr(m, "order", None)
        if order is None:
            return None
        alive = lambda u: u is not None and getattr(u, "alive", True) and getattr(u, "dead_at", None) is None \
            and not getattr(u, "offstage", False) and not self.hidden(u)    # невидимку зомби теряют  # noqa: E731
        if order[0] == "chase":
            if alive(order[1]):
                return order[1]
            u = order[1]
            m.order = ("hold", (u.x, u.y), None)
            order = m.order
        held = order[2]
        if alive(held):
            return held
        px, py = order[1]
        team = m.zombie_of.team
        near = [u for u in self.enemies(m.zombie_of) if alive(u) and not self.hidden(u)] + \
            [c for q in self.enemies(m.zombie_of) for c in self.clones_of(q)] + \
            [x for x in self.mobs if x.alive and x is not m and not (x.zombie_of is not None and x.zombie_of.team == team)]
        near = [u for u in near if math.hypot(u.x - px, u.y - py) <= _config.ZOMBIE_GUARD_R]
        if not near:
            return None
        u = min(near, key=lambda u: math.hypot(u.x - m.x, u.y - m.y))
        m.order = ("hold", (px, py), u)
        return u

    def send_zombies(self, p, x, y):
        """Щелчок по своему зомби, потом по полю: в мага (или его двойника) — гнать его; в моба — бить его;
        в пустое место — стоять там и бросаться на всех."""
        team = p.team
        cands = [u for u in self.enemies(p) if u.dead_at is None] + \
            [c for q in self.enemies(p) for c in self.clones_of(q)] + \
            [m for m in self.mobs if m.alive and not (m.zombie_of is not None and m.zombie_of.team == team)]
        hit = [u for u in cands if math.hypot(u.x - x, u.y - y) <= u.radius + 26]
        order = ("chase", min(hit, key=lambda u: math.hypot(u.x - x, u.y - y))) if hit else ("hold", (x, y), None)
        for z in self.zombies_of(p):
            z.order = order
            z.windup = 0.0

    def zombie_follow(self, m, owner, dt):
        """Зомби идёт к хозяину и держится в паре шагов от него."""
        d = math.hypot(owner.x - m.x, owner.y - m.y)
        gap = m.radius + owner.radius + 30
        if d > gap:
            step = min(MOB_SPEED * dt, d - gap)
            m.move_around((owner.x - m.x) / d * step, (owner.y - m.y) / d * step, self.walls)
            m.facing = 1 if owner.x >= m.x else -1

    def leash(self, m):
        """Зомби не дальше ZOMBIE_LEASH от хозяина (посланный приказом — где угодно)."""
        if getattr(m, "order", None):
            return
        o = m.zombie_of
        d = math.hypot(m.x - o.x, m.y - o.y)
        if d > ZOMBIE_LEASH:
            m.x, m.y = o.x + (m.x - o.x) / d * ZOMBIE_LEASH, o.y + (m.y - o.y) / d * ZOMBIE_LEASH

    def zombie_default_target(self, m, owner):
        """Цель зомби без приказа: кого бьёт хозяин (последний, по кому он попал, — маг или моб), если тот жив,
        виден и в радиусе ZOMBIE_LEASH от хозяина; иначе — защита: мобы, злые на хозяина (или его двойников),
        и на его зомби, потом соперник рядом. Посторонних мобов не трогает."""
        near = lambda u: math.hypot(u.x - owner.x, u.y - owner.y) <= ZOMBIE_LEASH     # noqa: E731
        t = getattr(owner, "attack_target", None)
        if t is not None and t is not m and getattr(t, "alive", True) and getattr(t, "dead_at", None) is None \
                and not getattr(t, "offstage", False) and getattr(t, "zombie_of", None) is not owner \
                and not self.hidden(t) and near(t):
            return t
        mine = [owner] + self.clones_of(owner)
        attackers = [x for x in self.mobs if x.alive and x.zombie_of is None and near(x)
                     and (x.target in mine or getattr(x.target, "zombie_of", None) is owner)]   # и злых на своих зомби
        if attackers:
            return min(attackers, key=lambda x: math.hypot(x.x - m.x, x.y - m.y))
        foe = self.other(owner)
        return foe if near(foe) and not self.hidden(foe) and not foe.offstage else None

    def update_zombie(self, m, dt):
        """Зомби без приказа бьёт того, кого бьёт хозяин, а нет такого — защищает хозяина
        (zombie_default_target); с приказом — цель приказа (zombie_order_target)."""
        m.zombie_life -= dt
        m.flash = max(0.0, m.flash - dt)
        m.heal_fx = max(0.0, m.heal_fx - dt)
        m.hit_cd = max(0.0, m.hit_cd - dt)
        m.swing = max(0.0, m.swing - dt)
        if m.zombie_life <= 0:
            m.alive = False
            return
        if getattr(m, "zombie_total", ZOMBIE_TIME) - m.zombie_life < ZOMBIE_RISE:   # ещё встаёт из-под земли
            return
        owner = m.zombie_of
        target = self.zombie_order_target(m)
        if getattr(m, "order", None) is None:
            target = self.zombie_default_target(m, owner)
            if target is None:                # целей рядом нет — к хозяину
                m.windup = 0.0
                self.zombie_follow(m, owner, dt)
                return
        elif target is None:                  # приказ «стоять здесь»: идёт к точке и ждёт
            m.windup = 0.0
            px, py = m.order[1]
            d = math.hypot(px - m.x, py - m.y)
            if d > 6:
                step = min(MOB_SPEED * dt, d)
                m.move_around((px - m.x) / d * step, (py - m.y) / d * step, self.walls)
                m.facing = 1 if px >= m.x else -1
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
                    target.hurt(m, m.damage)      # моб злится на самого зомби (Mob.hurt), не на хозяина
                    self.vamp(m, m.damage)
                elif not target.shield_absorb(m.damage):
                    self.hurt_unit(target, m.damage, by=m.zombie_of)
                    self.vamp(m, m.damage)
            return
        if dist > reach + 2:
            step = min(MOB_SPEED * dt, dist - reach)
            m.move_around((target.x - m.x) / dist * step, (target.y - m.y) / dist * step, self.walls)
        elif m.hit_cd == 0:
            m.windup = MOB_WINDUP

    # --- уникальные обработчики из закрытого списка design.md faction-artifacts ---
    def use_ash(self, p, foe):
        p.ash_until = self.match_time + scaling.of("ASH_TIME", p)      # окно и жизни при возрождении — по рангу
        p.ash_hp_share = scaling.of("ASH_HP_SHARE", p)
        p.ash_blast = scaling.of("ASH_BLAST_DAMAGE", p)                  # ранг V: встал — взрыв вокруг

    def ash_blast(self, p):
        """«Из пепла» ранга V: возрождение взрывается — урон врагам вокруг и огонь, как после ракеты."""
        dmg = getattr(p, "ash_blast", 0)
        if dmg <= 0:
            return
        self.apply_step(p, self.other(p), ("damage_area", "foes", "self", _config.ASH_BLAST_R, dmg))
        self.blasts.append(Blast(p, p.x, p.y, _config.ASH_BLAST_R))

    def use_redemption(self, p, foe):
        p.redemption_damage = 0

    def steal_victim(self, p):
        """У кого крадёт «Воровство»: ближайший соперник, который уже колдовал (или None)."""
        foes = [q for q in self.enemies(p) if getattr(q, "last_cast", None)]
        if not foes:
            return None
        return min(foes, key=lambda q: math.hypot(q.x - p.x, q.y - p.y))

    def steal_kind(self, p):
        """Что украдёт «Воровство»: последний каст ближайшего соперника, который колдовал (или None)."""
        q = self.steal_victim(p)
        return q.last_cast if q is not None else None

    def use_spellsteal(self, p, foe):
        """«Воровство»: последний каст соперника ложится в ячейку «Воровства» на STEAL_TIME — колдуй сколько хватит маны."""
        kind = self.steal_kind(p)
        slot = getattr(p, "steal_slot", None)
        if kind is None or slot is None or p.inventory.slots[slot].kind != "spellsteal":
            return
        q = self.steal_victim(p)
        p.inventory.set_kind(slot, kind)
        p.stolen = kind
        p.stolen_until = self.match_time + scaling.of("STEAL_TIME", p)
        p.stolen_ranks = {}                       # ранги, что были у вора до кражи (вернуть, когда истечёт)
        p.stolen2_slot = None
        if scaling.of("STEAL_RANK", p):           # ранг III+: краденый каст — рангом соперника
            self._steal_rank(p, kind, q.inventory.rank(kind))
        second = getattr(q, "prev_cast", None)
        if scaling.of("STEAL_COUNT", p) > 1 and second and second != kind and is_cast(second) \
                and second not in p.inventory.kinds():   # ранг V: и предпоследний — в свободную ячейку
            free = next((i for i, k in enumerate(p.inventory.kinds()) if k is None), None)
            if free is not None:
                p.inventory.set_kind(free, second)
                p.stolen2_slot, p.stolen2 = free, second
                if scaling.of("STEAL_RANK", p):
                    self._steal_rank(p, second, q.inventory.rank(second))
        self.emit("stolen", p.id, kind)

    def _steal_rank(self, p, kind, rank):
        p.stolen_ranks[kind] = p.inventory.ranks.get(kind)
        p.inventory.ranks[kind] = rank

    def expire_steal(self, p):
        """Украденный каст держится STEAL_TIME: потом пропадает — ячейка снова «Воровство»."""
        kind = getattr(p, "stolen", None)
        if kind is None or self.match_time < getattr(p, "stolen_until", 0.0):
            return
        slot = getattr(p, "steal_slot", None)
        if slot is not None and p.inventory.slots[slot].kind == kind:
            p.inventory.set_kind(slot, "spellsteal")
        free = getattr(p, "stolen2_slot", None)
        if free is not None and p.inventory.slots[free].kind == getattr(p, "stolen2", None):
            p.inventory.set_kind(free, None)
        p.stolen2_slot = None
        for k, old in (getattr(p, "stolen_ranks", None) or {}).items():   # ранги — как были до кражи
            if old is None:
                p.inventory.ranks.pop(k, None)
            else:
                p.inventory.ranks[k] = old
        p.stolen_ranks = {}
        p.stolen = None

    # --- Ветер ---
    def cursor_at(self, p, limit):
        """Точка у курсора мага, не дальше limit (стик и клавиши — на всю дальность)."""
        d = limit if p.reach is None else min(limit, p.reach)
        f = F()
        return (max(f.left + 10, min(f.right - 10, p.x + math.cos(p.aim) * d)),
                max(TOP + 10, min(f.bottom - 10, p.y + math.sin(p.aim) * d)))

    # --- Тьма ---
    def vamp(self, by, n):
        """«Вампиризм»: ударивший (маг, его двойник или зомби) — хозяину VAMP_SHARE урона жизнями."""
        if by is None:
            return
        if by in self.players:
            owner = by
        elif getattr(by, "zombie_of", None) is not None:
            owner = by.zombie_of
        else:
            owner = getattr(by, "owner", None)
        if owner is None or n <= 0 or "vampire" not in owner.effects or owner.dead_at is not None:
            return
        share = scaling.scaled("VAMP_SHARE", owner.effect_ranks.get("vampire", 1))   # доля — по рангу
        owner.hp = min(owner.max_hp, owner.hp + n * share)

    def use_poison_flask(self, p, foe):
        x, y = self.cursor_at(p, scaling.of("FLASK_RANGE", p))
        self.flasks.append(Flask(p, x, y))

    def update_flasks(self, dt):
        """Склянка летит навесом (стенки и пули ей не мешают); долетела — облако: врагам и мобам удар и яд."""
        c = _config
        for f in self.flasks:
            f.t += dt
            if f.t < c.FLASK_FLY:
                continue
            owner = f.owner
            self.emit("flask_burst", round(f.x), round(f.y), round(f.r))
            for q in self.enemies(owner):
                if q.dead_at is None and not q.offstage and math.hypot(q.x - f.x, q.y - f.y) <= f.r + q.radius:
                    self.hurt_player(q, f.hit, by=owner)
                    self.poison_with(q, owner, f.tick)
            for m in self.mobs:
                if not m.alive or math.hypot(m.x - f.x, m.y - f.y) > f.r + m.radius:
                    continue
                if m.zombie_of is not None and m.zombie_of.team == owner.team:
                    continue
                m.hurt(owner, f.hit)                  # моб злится на кастера, как от удара
                self.poison_with(m, owner, f.tick)
        self.flasks = [f for f in self.flasks if f.t < _config.FLASK_FLY]

    @staticmethod
    def poison_with(u, owner, tick, time=None):
        """Яд склянки: time (FLASK_TIME), тик раз в FLASK_EVERY; повтор обновляет время (не короче оставшегося),
        урон тика — больший из двух (яды не складываются)."""
        fresh = getattr(u, "venom", 0.0) <= 0
        u.venom = max(getattr(u, "venom", 0.0), _config.FLASK_TIME if time is None else time)
        u.venom_by = owner
        u.venom_tick = tick if fresh else max(tick, getattr(u, "venom_tick", 0.0))
        if fresh:
            u.venom_next = _config.FLASK_EVERY

    def tick_venom(self, u, dt):
        """Тик яда склянки — как попадание: у мага сбивает банку и каст; моб злится на отравителя."""
        u.venom_fx = max(0.0, getattr(u, "venom_fx", 0.0) - dt)
        if getattr(u, "venom", 0.0) <= 0:
            return
        u.venom = max(0.0, u.venom - dt)
        u.venom_next -= dt
        if u.venom_next > 1e-9:
            return
        u.venom_next += _config.FLASK_EVERY
        u.venom_fx = _config.FLASK_FX
        n = u.venom_tick
        if u in self.players:
            self.hurt_player(u, n, by=u.venom_by)
        elif u in self.clones:
            if u.alive:
                u.hurt(n)
        elif u.alive:
            u.hurt(u.venom_by, n)

    def use_blackhole(self, p, foe):
        x, y = self.cursor_at(p, _config.HOLE_RANGE)
        self.holes.append(BlackHole(p, x, y))

    def update_holes(self, dt):
        """Тянет к центру: у края слабо (можно вырваться), у центра сильнее шага. Ядро жжёт и глотает пули."""
        c = _config
        for h in self.holes:
            h.life -= dt
            team = h.owner.team
            units = [q for q in self.enemies(h.owner) if q.dead_at is None and not q.offstage] + \
                [cl for q in self.enemies(h.owner) for cl in self.clones_of(q)] + \
                [m for m in self.mobs if m.alive and not (m.zombie_of is not None and m.zombie_of.team == team)]
            h.tick = getattr(h, "tick", 0.0) + dt
            burn = h.tick >= 0.5                  # ядро жжёт рывками раз в полсекунды (не мигает каждый такт)
            if burn:
                h.tick -= 0.5
            for u in units:
                d = math.hypot(u.x - h.x, u.y - h.y)
                if d >= h.r:
                    continue
                if d > 1:                         # тянет к центру и закручивает — пойманные кружат у ядра
                    v = c.HOLE_EDGE + (c.HOLE_CENTER - c.HOLE_EDGE) * (1 - d / h.r) ** 2
                    pull = min(v * dt, max(0.0, d - c.HOLE_CORE * 0.5))
                    ux, uy = (h.x - u.x) / d, (h.y - u.y) / d
                    spin = v * 0.6 * dt
                    u.x += ux * pull - uy * spin
                    u.y += uy * pull + ux * spin
                if u in self.players:
                    self.constrain(u)
                    if burn and d < c.HOLE_CORE:
                        self.hurt_player(u, scaling.of("HOLE_DPS", h.owner) * 0.5, hit=False, by=h.owner)
                elif isinstance(u, Mob):
                    self.push_body(u)
                    if burn and d < c.HOLE_CORE:
                        u.hurt(h.owner, scaling.of("HOLE_DPS", h.owner) * 0.5)
                elif burn and d < c.HOLE_CORE:
                    u.hurt(scaling.of("HOLE_DPS", h.owner) * 0.5)
            for b in self.bullets:
                if not b.alive or b.owner.team == team:
                    continue
                dx, dy = h.x - b.x, h.y - b.y
                d = math.hypot(dx, dy)
                if d >= h.r:
                    continue
                if d < c.HOLE_CORE * 0.6:
                    b.alive = False
                    continue
                speed = math.hypot(b.vx, b.vy)
                nx, ny = b.vx + dx / d * c.HOLE_BEND * dt, b.vy + dy / d * c.HOLE_BEND * dt
                k = speed / (math.hypot(nx, ny) or 1.0)
                b.vx, b.vy = nx * k, ny * k
        self.holes = [h for h in self.holes if h.life > 0]

    def use_hands(self, p, foe):
        x, y = self.cursor_at(p, _config.HANDS_RANGE)
        self.bone_hands.append(BoneHands(p, x, y))

    def update_hands(self, dt):
        """Рука хватает врага рядом — мага или моба (не своего зомби), держит HANDS_HOLD и отпускает; ту же цель
        эта рука снова хватает не раньше чем через HANDS_REGRAB (hand["used"]: цель -> когда можно). Моб злится."""
        c = _config
        now = self.match_time
        for f in self.bone_hands:
            f.life -= dt
            for hand in f.hands:
                q = hand["held"]
                if q is not None:
                    gone = q.dead_at is not None if hasattr(q, "dead_at") else not q.alive
                    if now >= hand["until"] or gone:
                        hand["used"][q] = now + c.HANDS_REGRAB
                        hand["held"] = None
                        hand["freed"] = now                 # клиент: рука уходит обратно в могилку
                        q.grip_free = now + 0.3     # миг свободы: успеть шагнуть
                    continue
                if f.life <= 0:
                    continue
                for q in self.enemies(f.owner) + self.hand_mobs(f.owner):
                    if now < hand["used"].get(q, 0.0) or now < getattr(q, "grip_free", 0.0) or self.gripped(q):
                        continue
                    if getattr(q, "dead_at", None) is not None or getattr(q, "offstage", False):
                        continue
                    if can_grab(hand, q):                   # в круге хватания, не под рукой
                        hand["held"], hand["until"] = q, now + c.HANDS_HOLD
                        hand["since"] = now
                        if hasattr(q, "dead_at"):           # маг — эффектом
                            self.give(q, "gripped", by=f.owner)
                        else:                               # моб — стоит, как во льду, и злится на хозяина рук
                            q.gripped = c.HANDS_HOLD
                            q.hurt(f.owner, 0)
                        self.emit("grip", q.id)
                        break
        self.bone_hands = [f for f in self.bone_hands if f.life > 0 or any(h["held"] for h in f.hands)]

    def hand_mobs(self, p):
        """Мобы, которых хватают руки мага p: живые, кроме зомби его команды."""
        return [m for m in self.mobs if m.alive and (m.zombie_of is None or m.zombie_of.team != p.team)]

    def gripped(self, q):
        return "gripped" in q.effects if hasattr(q, "dead_at") else getattr(q, "gripped", 0.0) > 0

    # --- Вода: «Откат» ---
    def record_past(self, p):
        """Следы мага за последние секунды (для «Отката»): раз в 0.1 с — время, место, жизни."""
        hist = getattr(p, "past", None)
        if hist is None:
            hist = p.past = []
        if not hist or self.match_time - hist[-1][0] >= 0.1:
            hist.append((self.match_time, p.x, p.y, p.hp, p.mana))
            while hist and self.match_time - hist[0][0] > scaling.of("REWIND_BACK", p) + 0.5:
                hist.pop(0)

    def past_of(self, p):
        """Где и с какими жизнями маг был REWIND_BACK назад (или самое раннее, что помним)."""
        hist = getattr(p, "past", None) or [(self.match_time, p.x, p.y, p.hp, p.mana)]
        want = self.match_time - scaling.of("REWIND_BACK", p)     # по рангу — дальше в прошлое
        best = hist[0]
        for e in hist:
            if e[0] <= want:
                best = e
        return best

    def use_rewind(self, p, foe):
        _, x, y, hp, mana = self.past_of(p)[:5]
        self.emit("rewind", p.id, p.x, p.y)
        p.x, p.y = x, y
        p.hp = max(p.hp, min(p.max_hp, hp))
        if scaling.of("REWIND_MANA", p):          # ранг IV+: и ману — как была
            p.mana = max(p.mana, min(p.max_mana, mana))
        self.constrain(p)
        p.past = []

    # --- Земля: «Высасывание маны» ---
    def use_manadrain(self, p, foe):
        """«Высасывание маны»: маг под курсором (не дальше DRAIN_RANGE) отдаёт DRAIN_MANA маны колдующему."""
        u = self.ranged_target(p, "manadrain")
        if not isinstance(u, Player) or u.dead_at is not None:
            return
        n = min(u.mana, scaling.of("DRAIN_MANA", p))      # по рангу
        u.mana -= n
        p.mana = min(p.max_mana, p.mana + n)
        self.emit("manadrain", u.id, p.id, round(n))      # клиент: струя маны от цели к магу и «+N»

    def use_whirlpool(self, p, foe):
        """«Водоворот»: воронка в точке у курсора тянет к центру врагов и мобов вокруг."""
        x, y = self.cursor_at(p, _config.WHIRL_RANGE)
        self.pull_zones.append(PullZone(p, x, y, self._num("PULL_RADIUS"), self._num("PULL_FORCE")))

    def use_surge(self, p, foe):
        """«Волна»: от мага по прицелу простилается полоса воды (чужие в ней вязнут), потом по ней одна за другой
        катятся волны — WAVE_COUNT через WAVE_GAP (по рангу); маг может уходить."""
        count, gap = int(scaling.of("WAVE_COUNT", p)), scaling.of("WAVE_GAP", p)
        lay = _config.WAVE_LENGTH / _config.WAVE_LANE_SPEED          # полоса простилается за столько
        start = min(lay, _config.WAVE_LANE_LEAD)                     # первая волна — когда полоса уже впереди
        life = start + (count - 1) * gap + _config.WAVE_LENGTH / _config.WAVE_SPEED
        self.lanes.append(WaterLane(p, p.x, p.y, p.aim, life))
        for i in range(count):
            self.surges.append(Surge(p, p.x, p.y, p.aim, start + i * gap))

    def update_lanes(self, dt):
        """Полосы «Волны»: растут, чужих в воде замедляют (эффект «soaked» — пока в воде), истекают."""
        for lane in self.lanes:
            lane.grow(dt)
            for q in list(self.players) + list(self.clones):
                if getattr(q, "dead_at", None) is not None or not getattr(q, "alive", True):
                    continue
                team = getattr(q, "team", None) or getattr(getattr(q, "owner", None), "team", None)
                if team != lane.team and lane.under(q.x, q.y, q.radius):
                    q.apply("soaked")
        self.lanes = [lane for lane in self.lanes if lane.life > 0]

    def update_surges(self, dt):
        """Фронты катятся сквозь всё; задетого (раз за волну) ранят и толкают по ходу."""
        for s in self.surges:
            if s.delay > 0:
                s.delay -= dt
                if s.delay <= 0:
                    self.emit("surge", s.owner.id)               # волна покатилась — всплеск (WAVE_SOUND)
                continue
            s.dist += _config.WAVE_SPEED * dt
            n = scaling.of("WAVE_DAMAGE", s.owner)
            for q in self.enemies(s.owner):
                if q in s.hit or q.dead_at is not None or q.offstage or not s.touches(q, q.radius):
                    continue
                s.hit.add(q)
                if not q.shield_absorb(n):
                    self.hurt_player(q, n, by=s.owner)
                self.constrain(q)
            for m in self.mobs:
                if m in s.hit or not m.alive or (m.zombie_of is not None and m.zombie_of.team == s.owner.team) \
                        or not s.touches(m, m.radius):
                    continue
                s.hit.add(m)
                m.hurt(s.owner, n)
                self.push_body(m)
            f = F()
            if s.dist >= _config.WAVE_LENGTH or not (f.left - 60 < s.x < f.right + 60 and TOP - 60 < s.y < f.bottom + 60):
                s.alive = False
        self.surges = [s for s in self.surges if s.alive]

    def use_tailwind(self, p, foe):
        """«Попутный ветер»: полоса от мага по прицелу."""
        self.winds.append(Wind(p, p.x, p.y, p.aim))

    def wind_factor(self, x, y, vx, vy, team=None):
        """Множитель скорости в потоках ветра; team — чья пуля/кто идёт: свои ветер не замечают."""
        k = 1.0
        for w in self.winds:
            if not w.ignores(team):
                k *= w.factor(x, y, vx, vy)
        return k

    def wind_drift(self, before, dt):
        """Маги и мобы в потоке: шаг этого такта по ветру длиннее, против — короче; и всех чуть сносит по ветру."""
        for u, (x0, y0) in before.items():
            if not getattr(u, "alive", True) or getattr(u, "dead_at", None) is not None:
                continue
            team = getattr(u, "team", None) or getattr(getattr(u, "zombie_of", None), "team", None)
            dx, dy = u.x - x0, u.y - y0
            if dx or dy:
                k = self.wind_factor(x0, y0, dx, dy, team)
                u.x += dx * (k - 1.0)
                u.y += dy * (k - 1.0)
            for w in self.winds:
                if w.under(u.x, u.y) and not w.ignores(team):     # чужих сносит по ветру (по рангу)
                    u.x += w.dx * w.carry * dt
                    u.y += w.dy * w.carry * dt
            if (u.x, u.y) == (x0 + dx, y0 + dy):
                continue
            if u in self.players:
                self.constrain(u)
            else:                         # моб: препятствия и края поля
                self.push_body(u)
                u.x = max(F().left + u.radius, min(F().right - u.radius, u.x))
                u.y = max(TOP + u.radius, min(F().bottom - u.radius, u.y))

    def tether_targets(self, p):
        """Кого поймает «Воздушная петля»: врагов в TETHER_R от точки у курсора."""
        x, y = self.cursor_at(p, _config.TETHER_RANGE)
        return [q for q in self.enemies(p) if q.dead_at is None and not q.offstage
                and math.hypot(q.x - x, q.y - y) <= scaling.of("TETHER_R", p)]

    def use_tether(self, p, foe):
        x, y = self.cursor_at(p, _config.TETHER_RANGE)
        for q in self.tether_targets(p):
            q.tether = (x, y, self.match_time)
            q.tether_size = (scaling.of("TETHER_R", p), scaling.of("TETHER_TIME", p))   # круг и время — по рангу
            self.give(q, "tethered", by=p)

    def tether_radius(self, q):
        x, y, t0 = q.tether
        r0, time = getattr(q, "tether_size", (_config.TETHER_R, _config.TETHER_TIME))
        k = min(1.0, (self.match_time - t0) / max(0.01, time))
        return r0 - (r0 - _config.TETHER_MIN) * k

    def hold_tether(self, q):
        """Поводок «Воздушной петли»: дальше сжимающегося радиуса от точки не уйти — тянет к ней."""
        if "tethered" not in q.effects or getattr(q, "tether", None) is None:
            return
        x, y, _ = q.tether
        r = self.tether_radius(q)
        d = math.hypot(q.x - x, q.y - y)
        if d > r:
            q.x = x + (q.x - x) / d * r
            q.y = y + (q.y - y) / d * r
            self.constrain(q)

    def ranged_target(self, p, kind):
        """Цель целевого каста kind под курсором (ITEM_TARGETS), не дальше его ITEM_RANGE; нет — None."""
        u = self.find_target(p, kind)
        reach = ITEM_RANGE[kind]
        for name in _config.CAST_RANKS.get(kind, {}):        # дальность растёт с рангом — если она в CAST_RANKS
            if name.endswith("_RANGE") and scaling.base(name) == reach:
                reach = scaling.of(name, p)
        if u is None or isinstance(u, tuple) or math.hypot(u.x - p.x, u.y - p.y) > reach + u.radius:
            return None
        return u

    def freeze_target(self, p):
        """«Заморозка»: маг, двойник или моб под курсором, не дальше FREEZE_RANGE; нет — None."""
        return self.ranged_target(p, "foe_freeze")

    def use_freeze(self, p, foe):
        """«Заморозка»: одна цель стоит во льду DURATION["freeze"] секунд (моб — не бьёт и не ходит)."""
        u = self.freeze_target(p)
        if u is None:
            return
        if isinstance(u, Mob):
            u.frozen = max(u.frozen, scaling.of("DURATION.freeze", p))
            u.windup = 0.0
        else:                                    # кору («Дубовая кора») проверил apply_item
            u.apply("freeze", scaling.of("DURATION.freeze", p), scaling.rank_of("foe_freeze", p))

    def use_hawk(self, p, foe):
        """«Ястреб»: встаёт в точку у курсора (свой прежний улетает); бьёт молнией врагов под собой."""
        for s in self.summons:
            if s.owner is p and s.kind == "hawk":
                s.alive = False
        x, y = self.cursor_at(p, _config.HAWK_RANGE)
        s = Summon(p, "hawk", x, y, "hawk")
        s.life = s.total = scaling.of("HAWK_TIME", p)
        s.every = _config.HAWK_EVERY
        s.cooldown = 0.6
        self.summons.append(s)

    def send_summon(self, p, to):
        """Щелчок по своему ястребу (или зомби), потом по полю: ястреб летит туда, зомби — по приказу.
        to = (x, y) или (x, y, 1) — 1 значит зомби, 2 — лесные стражи (rules/mobs.py: send_sentries)."""
        f = F()
        x, y = max(f.left + 10, min(f.right - 10, to[0])), max(TOP + 10, min(f.bottom - 10, to[1]))
        if len(to) > 2 and to[2] == 1:
            self.send_zombies(p, x, y)
            return
        if len(to) > 2 and to[2] == 2:
            self.send_sentries(p, x, y)
            return
        for s in self.summons:
            if s.alive and s.owner is p and s.kind == "hawk":
                s.dest = (x, y)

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
        p.mirage_keep = scaling.of("MIRAGE_KEEP", p)        # ранг IV+: столько кастов «Мираж» не снимают
        p.mirage_twins = scaling.of("MIRAGE_COPIES", p) > 1  # ранг V: вторая копия — отражение первой по горизонтали через мага
        self.give(p, "mirage", by=p)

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
        if u is None or isinstance(u, tuple) or math.hypot(u.x - p.x, u.y - p.y) > scaling.of("TRIAL_RANGE", p) + u.radius:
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
        self.give(p, "trial", by=p)
        if isinstance(u, Mob):
            u.hurt(p, scaling.of("TRIAL_DAMAGE", p))
            self.hit_at(u, "mob", u, p)
        elif isinstance(u, Clone):
            u.hurt(scaling.of("TRIAL_DAMAGE", p))
            self.hit_at(u, "mage", u, p)
        elif u.shield_absorb(scaling.of("TRIAL_DAMAGE", p)):
            self.hit_at(u, "shield", u, p)
        else:
            self.hurt_player(u, scaling.of("TRIAL_DAMAGE", p), by=p)
            self.hit_at(u, "mage", u, p)
        self.emit("trial_hit", p.id)
