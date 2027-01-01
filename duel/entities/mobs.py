"""Мобы и их снаряды."""

import math

from ..config import (
    BODY,
    MOB_LEAP_RANGE,
    MOB_LEAP_TIME,
    MOB_BURST,
    MOB_BURST_GAP,
    MOB_DASH_EVERY,
    MOB_DASH_FAR,
    MOB_DASH_NEAR,
    MOB_DASH_SPEED,
    MOB_DASH_TIME,
    MOB_STRONG_SPEED,
    MOB_TRAITS,
    MISSILE,
    PHYSICAL,
    MOBSWAP_FX,
    MOB_AGGRO_R,
    MOB_AGGRO_R_RANGED,
    MOB_AGGRO_TIME,
    MOB_BEHAVIORS,
    MOB_BOMB_FUSE,
    MOB_BOMB_LEAP,
    MOB_BOMB_TRIGGER,
    MOB_CHASE_SLACK,
    MOB_FIGHT_PAD,
    MOB_FIGHT_PAD_RANGED,
    MOB_DAMAGE,
    MOB_HIT_COOLDOWN,
    MOB_HP,
    MOB_KEEP_DISTANCE,
    MOB_POKE_RETREAT,
    MOB_KITE_SPEED,
    MOB_RADIUS,
    MOB_RANGE,
    MOB_REACH_EXTRA,
    MOB_SHOT_COOLDOWN,
    MOB_SHOT_SPEED,
    MOB_SPEED,
    MOB_SWING_TIME,
    MOB_WINDUP,
    MONEY_DROP,
    TOP,
    WALL_W,
)

from ..field import F


__all__ = [
    "Mob",
    "MobShot",
]



def mob_behavior(name):
    """Профиль поведения моба: общие числа агра с поправками config.MOB_BEHAVIORS[name]."""
    b = {"sight": MOB_AGGRO_R, "sight_ranged": MOB_AGGRO_R_RANGED, "patience": MOB_AGGRO_TIME,
         "fight_pad": MOB_FIGHT_PAD, "fight_pad_ranged": MOB_FIGHT_PAD_RANGED, "chase_slack": MOB_CHASE_SLACK, "leash": 0}
    b.update(MOB_BEHAVIORS.get(name) or {})
    return b


def hit_aggro_time(m, attacker):
    """Агр от урона: не меньше терпения и не меньше, чем бежать до обидчика (расстояние + запас) — ударили через всё
    поле, значит, злится дольше."""
    b = mob_behavior(m.behavior)
    if b["patience"] is None:
        return math.inf
    d = math.hypot(attacker.x - m.x, attacker.y - m.y)
    return max(b["patience"], (d + b["chase_slack"]) / MOB_SPEED)


def mob_fight_range(ranged, radius, target_radius, behavior):
    """Радиус боя: от центра моба до центра цели, пока она в нём — моб не отстаёт."""
    reach = MOB_RANGE if ranged else radius + target_radius + MOB_REACH_EXTRA
    return reach + behavior["fight_pad_ranged" if ranged else "fight_pad"]

class Mob:
    """Моб в середине поля. Стоит на своём месте, пока к нему не подойдут или в него не попадут; потом идёт на того,
    кто подошёл или попал последним, и бьёт при касании; ушёл далеко от места — возвращается (rules/mobs.py). Дальнобойный (ranged) вместо этого держится
    на расстоянии и стреляет снарядами. Артефакты не берёт, эффекты на него не действуют."""
    nature = PHYSICAL | BODY          # природа тела: что его держит (duel/rules/obstacles.py)


    def __init__(self, x, y, hp=None, ranged=False, tier="weak", money=None, damage=None):
        hp = MOB_HP if hp is None else hp
        self.id = None
        self.x, self.y = x, y
        self.hp = self.max_hp = hp
        self.ranged = ranged
        self.tier = tier                 # weak / medium / strong — для цвета полоски и денег
        self.ring = None                 # кольцо спавна: outer / middle / inner
        self.slot = None                 # номер слота в кольце (для проверки занятости)
        self.home = None                 # своё место (x, y) — у мобов волны; None — без поводка (сцены, зомби)
        self.returning = False           # остыл и идёт домой — по пути не агрится на увиденных (урон — агрит)
        self.unleashed = False           # перенаправлен Тьмой — гонится без поводка, пока не потеряет цель
        self.regen_t = 0.0               # накопленное время восстановления жизней без цели
        self.aggro_check = None          # (прежняя цель,) — урон от нового обидчика: правила проверят, видит ли его
        self.lost_t = 0.0                # сколько цель не видна и не выдаёт себя (дольше MOB_NOTICE — бросает)
        self.aggro_t = 0.0               # терпение: сколько ещё гонится за целью вне радиуса боя без нового урона
        self.behavior = "default"        # профиль поведения (config.MOB_BEHAVIORS)
        self.money = MONEY_DROP if money is None else money
        self.damage = MOB_DAMAGE if damage is None else damage   # сильные бьют больнее
        self.last_attacker = None     # кто нанёс последний удар (для правила «на чужой земле не роняет»)
        self.land_t = 0.0             # жжение земли: время с последнего удара землёй
        self.hit_ago = 1e9            # сколько секунд назад его били (не землёй): горящий бежит домой, битый — на обидчика
        self.burning = False          # горит на жгущей земле (для картинки)
        self.shot_cd = 0.0               # первый выстрел — сразу, как разозлился
        self.detour = None            # обход стены: (стена, высота торца, куда проходить)
        self.radius = MOB_RADIUS
        self.roll = False                # колобок (лагерь колобков): катится, лист mob_roll
        self.bomb = False                # красный колобок-«крипер»: не бьёт, у цели взрывается (rules/mobs.py: bomb_burst)
        self.fuse = -1.0                 # …фитиль: сколько горит (−1 — не подожжён)
        self.blame = None                # …взорвался сам — от чьего имени яд (за кем гнался)
        self.speed_k = 1.0               # своя скорость (маленькие колобки быстрее)
        self.poison = 0.0                # отравлен: сколько ещё секунд
        self.poison_by = None            # …кем (маг, добивший красного колобка)
        self.poison_acc = 0.0            # …накопленный урон яда (отнимается целыми)
        self.venom = self.venom_fx = 0.0  # яд «Склянки» Тьмы и пламя его тика (rules/items.py)
        self.dash_cd = MOB_DASH_EVERY / 2   # рывок (особенность dash): до следующего
        self.dash_t = 0.0                # …сколько ещё бежит рывком
        self.burst_left = 0              # очередь (burst): сколько ещё снарядов
        self.burst_t = 0.0               # …до следующего в очереди
        self.leap = -1.0                 # маленький колобок: прыжок в цель — доля 0..1 (−1 — не прыгает)
        self.leap_from = self.leap_to = None   # …откуда прыгнул (туда и вернётся) и куда
        self.leap_hit = False            # …удар этого прыжка уже был
        self.hits = 0                    # попавших ударов (stun: каждый MOB_STUN_EVERY-й оглушает)
        self.target = None            # игрок, на которого злится
        self.hit_cd = 0.0
        self.windup = 0.0             # замах: сколько секунд до удара (0 — не замахивается)
        self.swing = 0.0              # сколько ещё видна дуга удара
        self.swing_dir = 0.0          # куда бил (радианы)
        self.swing_hit = False        # удар попал (иначе — промах)
        self.blind = False            # цель за непрозрачным препятствием (ставят правила): идёт туда, где видел
        self.seen_at = None           # где последний раз видел цель (ставят правила)
        self.aim = None               # стрелок, видящий цель: угол на неё (картинка — лицом туда, куда стреляет)
        self.bash = None              # препятствие, по которому замахнулся (duel/rules/obstacles.py)
        self.bash_t = 0.0             # сколько ещё замах по препятствию
        self.flash = 0.0
        self.facing = 1
        self.alive = True
        self.armor = 1.0              # «Шкуры»: мобы, бьющие соперника, получают броню
        self.zombie_of = None         # «Восставшие мертвецы»: маг-хозяин зомби
        self.zombie_life = 0.0
        self.swap = 0.0               # «Мобы на соперника»: сколько ещё видна анимация перенаправления
        self.swap_by = None           # кто перенаправил (цвет)
        self.frozen = 0.0             # «Заморозка»: сколько ещё стоит во льду (ни шагу, ни удара, ни выстрела)
        self.gripped = 0.0            # «Костяные руки»: сколько ещё держит рука (стоит, как во льду, без льда)
        self.ring_t = 0.0             # у огненной стены: накопленное время до следующего ожога
        self.peace = 0.0              # «Мир с мобами» успокоил: сколько ещё виден белый флажок
        self.zap_at, self.zap_from = -9.0, None   # «Статика»: когда и откуда ударила молния (видно 0,3 с)
        self.swap_dir = None          # куда теперь идёт (радианы) или None — успокоился
        self.immortal = False         # сцены «Обучения» и роликов: жизни кончились — снова полные (не гибнет)
        self.heal_fx = 0.0            # для анимации: зомби вылечили
        self.nav = None               # правила на время шага: (моб, x, y) -> следующая точка пути (rules/nav.py)
        self.nav_path = None          # найденный путь (клетки сетки) или None — прямо
        self.nav_goal = None
        self.nav_sig = None
        self.nav_at = -1e9

    @property
    def kind(self):
        """Вид моба: roll / bomb (колобки), zombie, иначе «тир_ближний|стрелок» (как листы mob_<вид>)."""
        if self.zombie_of is not None:
            return "zombie"
        if self.roll:
            return "bomb" if self.bomb else "roll"
        return f"{self.tier}_{'ranged' if self.ranged else 'melee'}"

    @property
    def trait(self):
        """Особенность вида (config.MOB_TRAITS): dash / burst / stun / slow или None."""
        return MOB_TRAITS.get(self.kind)

    def redirect(self, caster, target):
        """Тьма перенаправила моба на target (None — на него «Мир с мобами»: просто успокоился)."""
        self.target = target
        self.unleashed = target is not None
        self.swap, self.swap_by = MOBSWAP_FX, caster
        self.swap_dir = None if target is None else math.atan2(target.y - self.y, target.x - self.x)

    def hurt(self, attacker, damage=1, anger=True):
        """Попадание: моб злится на того, кто ударил (маг или двойник), — если видит его или тот выдал себя
        выстрелом, ударом, кастом не дольше MOB_NOTICE назад (проверяют правила: rules/mobs.py, aggro_check).
        anger=False — урон без злости."""
        if self.armor != 1.0:
            damage *= self.armor
        self.hp -= damage
        self.flash = 0.12
        self.hit_ago = 0.0
        hero = getattr(attacker, "owner", attacker)
        if getattr(attacker, "zombie_of", None) is not None:   # бьёт зомби: моб злится на зомби, не на мага
            hero = attacker.zombie_of
        self.last_attacker = hero
        prev = self.target
        if anger:
            hero.attack_target = self         # кого бьёт маг — туда идут его зомби без приказа (rules/items.py)
        if not anger:
            pass
        elif "mobpeace" in hero.effects:        # «Мир с мобами» хозяина: не злит
            if self.target is attacker:
                self.target = None
        elif "firmground" in hero.effects:    # «Твёрдая почва»: Земля напала на моба — почва слетает, моб злится
            del hero.effects["firmground"]
            self.target = attacker
        else:
            self.target = attacker
        if self.target is attacker and prev is not attacker:
            self.aggro_check = (prev,)        # на нового обидчика — если моб его видит или тот себя выдал (rules/mobs.py)
        if self.target is not None:           # урон — злится заново (rules/mobs.py: mob_aggro)
            self.aggro_t = max(self.aggro_t, hit_aggro_time(self, attacker))
            self.returning = False
            self.seen_at = (attacker.x, attacker.y)   # урон выдаёт, откуда стреляли (даже из-за стены)
        if self.hp <= 0:
            if self.immortal and self.zombie_of is None:
                self.hp = self.max_hp             # бессмертный (сцена): снова полные жизни
            else:
                self.alive = False

    def update(self, dt, speed=1.0, walls=()):
        """Двигается к цели (speed — множитель скорости от «быстрых пуль»/«замедления»).
        Ближний моб, дойдя до мага, замахивается и бьёт. Возвращает игрока, которого ударил
        в этом кадре, иначе None (промах виден по swing и swing_hit)."""
        speed *= self.speed_k
        trait = self.trait
        if trait == "stun":                   # сильный ближний — тяжёлый, медленнее
            speed *= MOB_STRONG_SPEED
        elif trait == "dash":
            self.dash_cd = max(0.0, self.dash_cd - dt)
            if self.dash_t > 0:
                self.dash_t = max(0.0, self.dash_t - dt)
                speed *= MOB_DASH_SPEED
            elif self.dash_cd == 0 and self.target is not None and not self.blind and self.windup == 0 \
                    and MOB_DASH_NEAR <= math.hypot(self.target.x - self.x, self.target.y - self.y) <= MOB_DASH_FAR:
                self.dash_t, self.dash_cd = MOB_DASH_TIME, MOB_DASH_EVERY     # рывок к цели
                speed *= MOB_DASH_SPEED
        self.flash = max(0.0, self.flash - dt)
        self.hit_ago += dt
        self.hit_cd = max(0.0, self.hit_cd - dt)
        self.swing = max(0.0, self.swing - dt)
        self.swap = max(0.0, self.swap - dt)
        self.peace = max(0.0, self.peace - dt)
        if self.fuse >= 0:                    # красный колобок: фитиль горит — трясётся, в конце прыгает (взрыв — в правилах)
            self.fuse += dt
            jump = self.fuse - (MOB_BOMB_FUSE - MOB_BOMB_LEAP)
            if jump >= 0:
                p = self.target
                if self.leap < 0:             # прыжок: в касание к цели, где она сейчас (не догоняет в воздухе)
                    self.leap_from = (self.x, self.y)
                    tx, ty = (p.x, p.y) if p is not None else (self.x, self.y)
                    d = math.hypot(tx - self.x, ty - self.y)
                    near = (p.radius + self.radius) * 0.6 if p is not None else 0.0
                    k = max(0.0, d - near) / d if d > 1e-6 else 0.0
                    self.leap_to = (self.x + (tx - self.x) * k, self.y + (ty - self.y) * k)
                self.leap = min(1.0, jump / MOB_BOMB_LEAP)          # туда — и взрыв на приземлении
                (ox, oy), (tx, ty) = self.leap_from, self.leap_to
                self.x, self.y = ox + (tx - ox) * self.leap, oy + (ty - oy) * self.leap
            return None
        p = self.target
        if p is None:
            self.windup = 0.0
            return None
        reach = p.radius + self.radius
        if self.bash_t > 0:                   # замах по препятствию — стоит (удар — в правилах)
            return None
        if self.blind:                        # цель не видна — идёт туда, где видел последний раз, и не бьёт
            self.windup = 0.0
            gx, gy = self.seen_at or (self.x, self.y)
            if math.hypot(gx - self.x, gy - self.y) > 1.0:
                gx, gy = self.via(gx, gy)
            dx, dy = gx - self.x, gy - self.y
            dist = math.hypot(dx, dy)
            if dist > 1.0:
                step = min(MOB_SPEED * speed * dt, dist)
                self.move_around(dx / dist * step, dy / dist * step, walls)
            return None
        if self.kind == "roll":               # маленький колобок: прыжок в цель и назад, на место прыжка
            hit = self.leap_step(p, reach, dt)
            if hit is not False:
                return hit
        if self.windup > 0:                   # замах: стоит, а потом бьёт — попал или нет
            self.windup = max(0.0, self.windup - dt)
            if self.windup > 0:
                return None
            self.hit_cd = MOB_HIT_COOLDOWN
            self.swing = MOB_SWING_TIME
            self.swing_dir = math.atan2(p.y - self.y, p.x - self.x)
            self.swing_hit = math.hypot(p.x - self.x, p.y - self.y) <= reach + MOB_REACH_EXTRA
            return p if self.swing_hit else None
        if self.ranged:
            # дальнобойный «ткнул и убежал»: выстрелил — отходит, пока перезаряжается; готов — идёт на выстрел
            dx, dy = p.x - self.x, p.y - self.y
            if self.burst_left > 0:           # очередь не допущена — стоит лицом к цели
                self.facing = 1 if p.x >= self.x else -1
                return None
            if self.shot_cd > 0 and math.hypot(dx, dy) < MOB_RANGE * MOB_POKE_RETREAT:
                self.kite(p, MOB_SPEED * MOB_KITE_SPEED * speed * dt, walls)
                self.facing = 1 if p.x >= self.x else -1      # пятится, но лицом к магу
                return None
            dist = max(0.0, math.hypot(dx, dy) - MOB_RANGE * MOB_KEEP_DISTANCE)
            if dist > 0:
                wx, wy = self.via(p.x, p.y)
                dx, dy = wx - self.x, wy - self.y
                dist = min(dist, math.hypot(dx, dy))
        else:
            # Встаёт прямо перед игроком, со стороны поля, а не на него: игрок стреляет вперёд,
            # и моб, «севший» сверху или снизу, был бы неуязвим.
            spot_x = p.x + getattr(p, "dir", 1 if self.x >= p.x else -1) * (reach - 4)   # цель-зомби — со своей стороны
            wx, wy = self.via(spot_x, p.y)
            dx, dy = wx - self.x, wy - self.y
            dist = math.hypot(dx, dy)
        if dist > 0:
            step = min(MOB_SPEED * speed * dt, dist)
            norm = math.hypot(dx, dy)
            self.move_around(dx / norm * step, dy / norm * step, walls)
        self.facing = 1 if p.x >= self.x else -1      # лицом к цели
        # дальнобойный вблизи не бьёт; ближний, дойдя до мага, начинает замах
        if self.bomb:                         # красный не бьёт: у цели поджигает фитиль
            if not self.blind and math.hypot(p.x - self.x, p.y - self.y) <= reach + MOB_BOMB_TRIGGER:   # издалека
                self.fuse = 0.0
            return None
        if not self.ranged and not self.blind and math.hypot(p.x - self.x, p.y - self.y) <= reach + 1 \
                and self.hit_cd == 0 and self.kind != "roll":
            self.windup = MOB_WINDUP
        return None

    def leap_step(self, p, reach, dt):
        """Прыжок маленького колобка. Летит — двигает его (туда до касания, на середине — удар, потом назад на
        место прыжка) и возвращает цель, если удар попал, иначе None; не прыгает и не начал — False (идёт как все)."""
        if self.leap < 0:
            gap = math.hypot(p.x - self.x, p.y - self.y) - reach
            if self.blind or gap > MOB_LEAP_RANGE:
                return False
            if self.hit_cd > 0:               # отпрыгнул — ждёт на месте прыжка, лицом к цели
                self.facing = 1 if p.x >= self.x else -1
                return None
            d = max(1e-6, gap + reach)
            ux, uy = (p.x - self.x) / d, (p.y - self.y) / d
            self.leap, self.leap_hit = 0.0, False
            self.leap_from = (self.x, self.y)
            self.leap_to = (p.x - ux * reach * 0.8, p.y - uy * reach * 0.8)    # в касание (чуть внахлёст)
            self.facing = 1 if p.x >= self.x else -1
        self.leap = min(1.0, self.leap + dt / MOB_LEAP_TIME)
        f = self.leap * 2 if self.leap < 0.5 else 2 - self.leap * 2           # туда и обратно
        (ox, oy), (tx, ty) = self.leap_from, self.leap_to
        self.x, self.y = ox + (tx - ox) * f, oy + (ty - oy) * f
        out = None
        if self.leap >= 0.5 and not self.leap_hit:
            self.leap_hit = True
            self.swing = MOB_SWING_TIME
            self.swing_dir = math.atan2(p.y - self.y, p.x - self.x)
            self.swing_hit = math.hypot(p.x - self.x, p.y - self.y) <= reach + MOB_REACH_EXTRA
            out = p if self.swing_hit else None
        if self.leap >= 1.0:
            self.leap = -1.0
            self.hit_cd = MOB_HIT_COOLDOWN
        return out

    def via(self, gx, gy):
        """Следующая точка пути к (gx, gy): обход препятствий (rules/nav.py), без правил — прямо."""
        return self.nav(self, gx, gy) if self.nav else (gx, gy)

    def kite(self, p, step, walls):
        """Отход стрелка от мага p на step: к своему месту (home), если оно не в сторону мага, иначе прямо от мага."""
        ax, ay = self.x - p.x, self.y - p.y
        a = math.hypot(ax, ay)
        ax, ay = (ax / a, ay / a) if a > 1e-9 else (-p.dir, 0.0)
        dx, dy = ax, ay
        if self.home is not None:
            hx, hy = self.home[0] - self.x, self.home[1] - self.y
            h = math.hypot(hx, hy)
            if h > 1.0 and hx * ax + hy * ay > 0:
                dx, dy = hx / h, hy / h
                step = min(step, h)
        self.move_around(dx * step, dy * step, walls)

    def move_around(self, dx, dy, walls):
        """Шаг (dx, dy), но сквозь стены нельзя. Упёрся под углом — скользит вдоль стены;
        упёрся лбом — обходит: вдоль стены до ближнего торца, потом мимо неё, и снова к цели."""
        r = self.radius
        step = math.hypot(dx, dy)
        if self.detour:
            w, end, side = self.detour
            if w not in walls:
                self.detour = None            # стена исчезла — обход больше не нужен
            elif abs(self.y - end) > 0.5:
                self.y += max(-step, min(step, end - self.y))      # к торцу
                return
            else:
                self.x += side * step         # мимо торца
                if (self.x - w.x) * side > WALL_W / 2 + r:
                    self.detour = None
                return
        nx, ny = self.x + dx, self.y + dy
        blocking = [w for w in walls if w.blocks(nx, ny, r) and not w.blocks(self.x, self.y, r)]
        if not blocking:
            self.x, self.y = nx, ny           # свободно (или стену поставили прямо на моба — выходит)
            return
        if dx and not any(w.blocks(nx, self.y, r) for w in walls):
            self.x = nx                       # скольжение по горизонтали
            return
        if abs(dy) > 0.3 * step and not any(w.blocks(self.x, ny, r) for w in walls):
            self.y = ny                       # скольжение по вертикали (если движется вдоль стены)
            return
        w = blocking[0]                       # упёрся лбом — обход через ближний торец
        ends = [e for e in (w.y1 - r - 1, w.y2 + r + 1) if TOP + r <= e <= F().bottom - r]
        if not ends:                          # стена во всю высоту — обойти нельзя, стоим
            return
        end = min(ends, key=lambda e: abs(self.y - e))   # ближний торец, до которого можно дойти
        self.detour = (w, end, 1 if w.x > self.x else -1)

    def shoot(self, dt):
        """Дальнобойный злой моб: снаряд в цель, если она не дальше MOB_RANGE и прошла
        перезарядка. Возвращает MobShot или None."""
        self.shot_cd = max(0.0, self.shot_cd - dt)
        p = self.target
        if not self.ranged or p is None:
            return None
        if self.burst_left > 0:               # очередь (burst): следующие снаряды — через MOB_BURST_GAP
            self.burst_t -= dt
            if self.burst_t > 0:
                return None
            self.burst_left -= 1
            self.burst_t = MOB_BURST_GAP
            return self._shot(p)
        if self.shot_cd > 0 or math.hypot(p.x - self.x, p.y - self.y) > MOB_RANGE:
            return None
        self.shot_cd = MOB_SHOT_COOLDOWN
        if self.trait == "burst":
            self.burst_left, self.burst_t = MOB_BURST - 1, MOB_BURST_GAP
        return self._shot(p)

    def _shot(self, p):
        shot = MobShot(self.x, self.y, p, damage=self.damage)
        shot.shooter = self               # кто выстрелил («Статика» бьёт в ответ его)
        shot.slow = self.trait == "slow"  # снаряд сильного стрелка замедляет
        return shot


class MobShot:
    """Снаряд дальнобойного моба: летит прямо в точку, где была цель в момент выстрела,
    исчезает, пролетев MOB_RANGE или у края поля. Препятствия его держат (duel/rules/obstacles.py)."""
    nature = PHYSICAL | MISSILE                 # природа тела: что его держит (duel/rules/obstacles.py)

    def __init__(self, x, y, target, owner=None, damage=MOB_DAMAGE, reach=None):
        self.id = None
        self.reach = MOB_RANGE if reach is None else reach     # сколько пролетает (семя стража — дальше)
        self.x, self.y = x, y
        self.target = target
        self.owner = owner            # маг, чей это снаряд (страж Природы), — его не ранит
        self.shooter = None           # моб, что выстрелил (у семени стража — нет)
        self.damage = damage          # урон снаряда моба (у сильных — больше)
        d = math.hypot(target.x - x, target.y - y) or 1.0
        self.dx, self.dy = (target.x - x) / d, (target.y - y) / d
        self.travelled = 0.0
        self.alive = True

    def update(self, dt, speed=1.0):
        step = MOB_SHOT_SPEED * speed * dt
        self.x += self.dx * step
        self.y += self.dy * step
        self.travelled += step
        if self.travelled >= self.reach or not (F().left <= self.x <= F().right and TOP <= self.y <= F().bottom):
            self.alive = False
