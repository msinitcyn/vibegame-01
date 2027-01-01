"""Маг и его двойник: эффекты, движение, стрельба, инвентарь."""

import math

from .. import rank_rules, scaling
from ..config import (
    BODY, MANA_START, REGEN_EFFECT, PHYSICAL,
    ARENA_SLOW,
    BASE_RADIUS,
    BULLET_R,
    CLONE_EFFECTS,
    CLONE_RADIUS,
    CLONE_SHOT_EVERY,
    CLONE_SPEED,
    CLONE_TURN_EVERY,
    DURATION,
    EXPOSE_SHOT,
    MOB_NOTICE,
    FOE_LAND_SLOW,
    GEAR_FIRE,
    GEAR_SPEED,
    MIN_SHOT_COOLDOWN,
    PRESSURE_HP,
    RAPID_FACTOR,
    REVEAL_TIME,
    SHIELD_FLASH,
    SHIELD_GAP,
    SHOT_FLASH,
    TOP,
    WEAPON_MAX,
)

from ..field import F

from ..items import WEAPON_ITEMS
from ..effects import EFFECTS, has_flag, mult
from ..heroes import stat, stat_of
from ..inventory import ChargesView, Inventory, ItemsView
from .common import in_arena, push_out_of_arena, zone_at
from .projectiles import make_bullets


__all__ = [
    "Unit",
    "Player",
    "Clone",
]


class Unit:
    """Общее для игрока и двойника: эффекты, веер, щит, размер."""
    nature = PHYSICAL | BODY          # природа тела: что его держит (duel/rules/obstacles.py)


    base_radius = BASE_RADIUS

    def reset_effects(self):
        self.effects = {}             # имя эффекта -> оставшееся время
        self.effect_ranks = {}        # имя эффекта -> ранг каста, которым его наложили (сила эффекта по CAST_RANKS)
        self.effect_full = {}         # имя эффекта -> на сколько его наложили в последний раз (полоска на клиенте)
        self.shield_hits = 0
        self.venom = self.venom_fx = 0.0   # яд «Склянки» Тьмы: сколько ещё секунд; пламя тика (rules/items.py)
        self.shield_flash = 0.0       # для анимации: щит только что погасил удар
        self.shield_break = 0.0       # для анимации: щит только что лопнул
        self.reveal = 0.0             # для анимации: невидимка только что проявился
        self.exposed = 0.0            # невидимка выстрелил или колдует — сколько ещё его видно
        self.noticed = 0.0            # выстрелил, ударил, колдует — сколько ещё мобы знают, где он (MOB_NOTICE)
        self.evade_flash = 0.0         # «Промахи»: только что увернулся — для анимации

    def expose(self, seconds):
        """Выстрел, удар или каст выдают невидимку на время (невидимость не кончается) — и выдают мага мобам
        на MOB_NOTICE секунд, кто бы он ни был и где бы ни стоял."""
        self.noticed = MOB_NOTICE
        if "invisible" in self.effects:
            self.exposed = max(self.exposed, seconds)

    @property
    def radius(self):
        # эффекты перемножаются в порядке таблицы: ×2 и уменьшение вместе дают обычный размер
        m = mult(self, "size")
        return self.base_radius * m if m != 1.0 else self.base_radius

    @property
    def speed_mult(self):
        return mult(self, "speed")

    @property
    def stunned(self):
        """«Толчки» Земли: в начале каждого толчка (QUAKE_PULSES раз через QUAKE_EVERY с) — QUAKE_STUN с
        ни ходить, ни стрелять, ни бить, ни применять артефакты."""
        if has_flag(self, "stun"):
            return True
        left = self.effects.get("quake")
        if left is None:
            return False
        return rank_rules.quake_stunned(self, left)

    @property
    def frozen(self):
        return has_flag(self, "frozen") or self.stunned

    @property
    def can_fire(self):
        return not has_flag(self, "nofire") and not self.stunned   # «не стреляет» и медведь — флаг таблицы

    def apply(self, effect, seconds=None, rank=1):
        """Эффекты складываются: разные действуют одновременно, повтор того же добавляет время. seconds —
        длительность (по рангу каста наложившего, см. Match.give), иначе DURATION; rank — ранг того каста: от него
        сила эффекта (замедление, «урон по нему»…), см. effects.mult. Улучшений оружия разом — не больше WEAPON_MAX."""
        if effect in WEAPON_ITEMS:
            active = [n for n in self.effects if n in WEAPON_ITEMS]
            if effect not in active and len(active) >= WEAPON_MAX:
                # новое улучшение вытесняет то, у которого меньше всего времени
                del self.effects[min(active, key=self.effects.get)]
        seconds = DURATION[effect] if seconds is None else seconds
        if EFFECTS[effect].stack == "reset":  # толчки не копятся — начинаются заново
            self.effects[effect] = seconds
        else:
            self.effects[effect] = self.effects.get(effect, 0) + seconds
        self.effect_ranks[effect] = rank
        self.effect_full[effect] = self.effects[effect]
        if effect == "pressure":
            base = getattr(self, "_pressure_base", self.max_hp)
            if base is None:                     # сцена/клон без героя: не роняем партию
                base = self.max_hp = stat(self.hero, "hp") or 1
            self._pressure_base = base
            self.max_hp = max(1, base - PRESSURE_HP)
            self.hp = min(self.hp, self.max_hp)
        if effect == "shield":
            self.shield_hits += scaling.of("SHIELD_HP", self)    # запас урона щита (имя поля — с тех пор, как считались пули)
        if effect == "freeze":                # новая заморозка — счёт попаданий заново
            self.freeze_hits = 0

    def struck(self, n=1):
        """Попадание на n урона (пуля, удар, снаряд — не горение земли): замороженный, получив
        FREEZE_BREAK_DAMAGE урона, оттаивает."""
        if "freeze" not in self.effects:
            return
        self.freeze_hits = getattr(self, "freeze_hits", 0) + n
        if self.freeze_hits >= scaling.scaled("FREEZE_BREAK_DAMAGE", self.effect_ranks.get("freeze", 1)):
            del self.effects["freeze"]
            self.freeze_hits = 0

    def tick_effects(self, dt):
        self.shield_flash = max(0.0, getattr(self, "shield_flash", 0.0) - dt)
        self.shield_break = max(0.0, getattr(self, "shield_break", 0.0) - dt)
        self.reveal = max(0.0, getattr(self, "reveal", 0.0) - dt)
        self.exposed = max(0.0, getattr(self, "exposed", 0.0) - dt)
        self.noticed = max(0.0, getattr(self, "noticed", 0.0) - dt)
        for name in list(self.effects):
            self.effects[name] -= dt
            if self.effects[name] <= 0:
                del self.effects[name]
                if name == "invisible":
                    self.reveal = REVEAL_TIME     # для анимации: невидимость кончилась — проявляется
                if name == "pressure":
                    self.max_hp = getattr(self, "_pressure_base", self.max_hp)
                    self._pressure_base = None
                if name == "redemption":
                    self.hp = min(self.max_hp, self.hp + getattr(self, "redemption_damage", 0))
                    self.redemption_damage = 0
        if "regen" in self.effects:
            self.hp = min(self.max_hp, self.hp + REGEN_EFFECT * dt)
        if "shield" not in self.effects:
            self.shield_hits = 0

    def shot_offsets(self):
        """Смещения пуль от прицела: веер — FAN_COUNT пуль (по рангу «Веера») на ±45°."""
        if "triple" in self.effects:
            return rank_rules.fan_offsets(self)
        return (0.0,)

    def shield_blocks(self, b):
        """Щит гасит пулю, если она в него попала. Возвращает True, если погасил."""
        if "shield" not in self.effects:
            return False
        if math.hypot(b.x - self.x, b.y - self.y) >= self.radius + SHIELD_GAP + BULLET_R:
            return False
        absorbed = self.shield_absorb(b.damage)
        rank_rules.shield_freeze(self, b, absorbed)     # ранг V: лопнувший щит морозит стрелявшего
        return absorbed

    def shield_absorb(self, n=1):
        """Щит гасит удар целиком и тратит на него n из запаса (SHIELD_HP). Возвращает True, если щит был."""
        if "shield" not in self.effects:
            return False
        self.shield_hits -= n
        self.shield_flash = SHIELD_FLASH
        if self.shield_hits <= 0:
            del self.effects["shield"]
            self.shield_hits = 0
            self.shield_break = SHIELD_FLASH * 1.5
        return True


class Player(Unit):
    def __init__(self, pid, x, color, direction, land, team=None, start_y=None):
        self.id = pid                 # постоянный номер: "blue" / "red" (2×2 — "blue", "blue2", "red", "red2")
        self.team = team or pid       # команда: "blue" (слева) / "red" (справа); земля — по команде
        self.start_y = start_y        # где появляется по высоте (None — посередине)
        self.rng = None               # генератор случайных чисел матча (ставит Match)
        self.start_x = x
        self.color = color
        self.hero = None              # герой (только вид): fire / frost / nature / dark / light
        self.foe_land_t = 0.0         # сколько стоит на чужой земле с последнего урона
        self.land = land              # (x_min, x_max) своей земли — дальше маг не заходит
        self.dir = direction          # +1 стреляет вправо, -1 влево
        self.reset()

    @property
    def busy(self):
        """Кастует — ничего больше не делает (не ходит, не стреляет, не бьёт, не применяет артефактов)."""
        return getattr(self, "casting", None) is not None

    def reset(self, hp=None):
        hp = stat(self.hero, "hp") if hp is None else hp     # по умолчанию — жизни героя (config в момент вызова)
        self.x = self.start_x
        self.y = (TOP + F().bottom) / 2 if self.start_y is None else self.start_y
        self.hp = self.max_hp = hp
        self.ammo = stat(self.hero, "ammo")
        self.level, self.xp = 1, 0    # уровень героя и опыт (за мобов)
        self.cooldown = 0.0
        self.melee_cd = 0.0           # перезарядка ближнего удара
        self.melee_flash = 0.0        # сколько ещё виден взмах
        self.shot_flash = 0.0         # сколько ещё видны отдача и вспышка выстрела
        # луч Света: конец (x, y) или None; атака зажата в этот такт; секунд с траты патрона; дробный урон
        self.ray, self.ray_on, self.ray_spent, self.ray_dmg = None, False, 0.0, 0.0
        self.bear_saved = None        # «Медведь»: жизни мага до превращения
        self.bear_bonus = 0           # …и сколько медведь прибавил к максимуму жизней (BEAR_HP_SHARE), вернуть после
        self.dead_at = None           # когда погиб (время партии); None — жив
        self.ring_t = 0.0             # сколько стоит у огненной стены с последнего урона
        self.land_burn = 0.0          # «Жжение земли»: сколько ещё жжёт своя земля
        self.land_burn_cd = 0.0       # …перезарядка после
        self.max_mana = stat(self.hero, "mana")    # мана: тратят касты, копится на своей земле (Match.mana_regen)
        self.mana = float(self.max_mana if MANA_START is None else MANA_START)
        self.reset_effects()
        self.money = 0                 # подобранные деньги — на покупки в магазине
        self.inventory = Inventory()   # ячейки, очередь, снаряжение, кулдауны (duel/inventory.py)
        self.casting = None            # идущий каст: {"kind", "t", "cast", "release", "fired", "effects", …}
        self.fire_fx = None            # только что сработал артефакт (для анимации): {"kind", "t", "x", "y", "item"}
        self.moving = 0               # -1 вверх, +1 вниз, 0 — по вертикали стоит
        self.aim = 0.0 if self.dir > 0 else math.pi    # прицел (радианы): сначала — на соперника
        self.reach = None             # до курсора, пикс (огненный круг — там); None — на всю дальность
        self.offstage = False         # сцены: маг «за кадром» — его не видно, пули и снаряды его не задевают
        self.moving_x = 0             # -1 влево, +1 вправо
        self.hit_flash = 0.0
        self.heal_fx = 0.0            # для анимации: только что вылечился
        self.charge_fx = 0.0          # для анимации: посох только что зарядился (старт)
        self.cleanse_fx = 0.0         # …только что очистился
        self.clear_fx = 0.0           # …только что убрал пули соперника
        self.gear_fx = 0.0            # …только что надел снаряжение
        self.gear_fx_kind = None

    # ------------------------------------------------------------------ инвентарь: старый интерфейс
    # Состояние живёт в Inventory; свойства и методы ниже — адаптеры для тестов, UI и внешнего кода.

    @property
    def items(self):
        """Виды в ячейках: чтение и запись идут в Inventory (старый `p.items`)."""
        return ItemsView(self.inventory)

    @items.setter
    def items(self, kinds):
        self.inventory.set_kinds(kinds)

    @property
    def item_counts(self):
        """Стопки по ячейкам {ячейка: сколько} — только чтение, как старый `p.item_counts`."""
        return {i: s.count for i, s in enumerate(self.inventory.slots) if s.kind is not None}

    @item_counts.setter
    def item_counts(self, counts):
        for i, s in enumerate(self.inventory.slots):
            s.count = 1 if s.kind is not None else 0
        for i, n in counts.items():
            self.inventory.slots[i].count = int(n)

    @property
    def item_charges(self):
        """Заряды по ячейкам {ячейка: осталось} — view в Inventory, запись идёт в слот."""
        return ChargesView(self.inventory)

    @item_charges.setter
    def item_charges(self, charges):
        for s in self.inventory.slots:
            s.charges = None
        for i, n in charges.items():
            self.inventory.slots[i].charges = int(n)

    @property
    def item_cd(self):
        """Кулдаун вида артефакта -> секунды (словарь Inventory, не копия)."""
        return self.inventory.cooldowns

    @item_cd.setter
    def item_cd(self, cooldowns):
        self.inventory.cooldowns.clear()
        self.inventory.cooldowns.update(cooldowns)

    @property
    def queue(self):
        """Собранные артефакты, ждущие свободной ячейки (список Inventory, не копия)."""
        return self.inventory.queue

    @queue.setter
    def queue(self, kinds):
        self.inventory.queue[:] = kinds

    @property
    def gear(self):
        """Снаряжение до конца партии (список Inventory, не копия)."""
        return self.inventory.gear

    @gear.setter
    def gear(self, kinds):
        self.inventory.gear[:] = kinds

    @property
    def speed(self):
        """Скорость с эффектами; на чужой земле и в арене — медленнее. ground_slow — замедление земли,
        которое посчитал матч (он видит ледяные тропы: тропа — земля Холода); None — только по зоне."""
        zone = zone_at(self.x, self.y)
        slow = getattr(self, "ground_slow", None)
        if slow is None:
            slow = FOE_LAND_SLOW if zone == self.foe_zone else ARENA_SLOW if zone == "arena" else 1.0
        boots = GEAR_SPEED * self.inventory.gear.count("boots")  # ботинки: + за каждый стак
        return (stat_of(self, "speed") + boots) * self.speed_mult * slow

    @property
    def foe_zone(self):
        return "red" if self.dir > 0 else "blue"

    def add_item(self, kind):
        """Подобранный артефакт: одинаковые стопкой в одной ячейке, иначе в свободную/очередь."""
        self.inventory.add(kind)


    def take_item(self, slot):
        """Достать артефакт; из стопки — одну штуку, иначе освободить ячейку очередью."""
        return self.inventory.take(slot)

    def update(self, dt, move):
        """move — (dx, dy) из команды игрока: каждое -1, 0 или 1."""
        self.tick_effects(dt)
        self.cooldown = max(0.0, self.cooldown - dt)
        self.hit_flash = max(0.0, self.hit_flash - dt)
        self.heal_fx = max(0.0, self.heal_fx - dt)
        self.charge_fx = max(0.0, self.charge_fx - dt)
        self.cleanse_fx = max(0.0, self.cleanse_fx - dt)
        self.clear_fx = max(0.0, self.clear_fx - dt)
        self.gear_fx = max(0.0, self.gear_fx - dt)
        self.melee_cd = max(0.0, self.melee_cd - dt)
        self.melee_flash = max(0.0, self.melee_flash - dt)
        self.shot_flash = max(0.0, self.shot_flash - dt)

        self.moving = self.moving_x = 0
        if not self.frozen:
            dx, dy = move
            if "invert" in self.effects:  # управление наоборот — по обеим осям
                dx, dy = -dx, -dy
            self.moving, self.moving_x = dy, dx
            k = self.speed * dt * (0.7071 if dx and dy else 1)    # по диагонали не быстрее
            self.x += dx * k
            self.y += dy * k
        r = self.radius
        self.x = max(F().left + r, min(F().right - r, self.x))  # по всему полю: чужая земля, полоса, арена
        self.y = max(TOP + r, min(F().bottom - r, self.y))

    def random_spot(self, margin):
        """Случайная точка на своей земле вне арены (для пачек патронов, лесных стражей)."""
        for _ in range(80):
            x = self.rng.uniform(self.land[0] + margin, self.land[1] - margin)
            y = self.rng.uniform(TOP + margin, F().bottom - margin)
            if not in_arena(x, y, margin) and zone_at(x, y) == ("blue" if self.dir > 0 else "red"):
                return x, y
        # запасной вариант — у своей стороны, но точно не в нейтральной полосе и не в арене
        side = "blue" if self.dir > 0 else "red"
        x = (self.land[0] + margin) if side == "blue" else (self.land[1] - margin)
        if side == "blue":
            x = min(x, F().arena[0] - F().neutral_half - margin)
        else:
            x = max(x, F().arena[0] + F().neutral_half + margin)
        y = (TOP + F().bottom) / 2
        return push_out_of_arena(x, y, margin)

    def on_foe_land(self):
        """Центр мага на земле соперника (не на нейтральной полосе и не в арене)."""
        return zone_at(self.x, self.y) == self.foe_zone

    def in_land(self, x, y):
        """Точка на своей земле (не на полосе и не в арене)."""
        return zone_at(x, y) == ("blue" if self.dir > 0 else "red")

    def shoot(self):
        # заморозка мешает только двигаться — стрелять можно
        if not self.can_fire or self.cooldown > 0 or self.ammo <= 0:
            return []
        self.ammo -= 1                # веер тоже тратит один патрон
        base = stat_of(self, "shot_cd") / (1 + GEAR_FIRE * self.inventory.gear.count("gun"))  # автомат: +% скорострельности
        self.cooldown = max(MIN_SHOT_COOLDOWN, base)
        self.shot_flash = SHOT_FLASH
        # пуля летит по прицелу; движение на направление не влияет; в «Мираже» — из копии
        x, y = (self.mirage_x, self.mirage_y) if "mirage" in self.effects else (self.x, self.y)
        return rank_rules.ambush(self, make_bullets(self, x, y, self.aim, self.radius, self.shot_offsets(),
                                                    "wavy" in self.effects, reach=getattr(self, "reach", None)))


class Clone(Unit):
    """Двойник: выглядит как маг, бродит по своей земле в любую сторону, целится в соперника и
    стреляет, CLONE_HP жизней, артефакты подбирает хозяину (это делает матч).

    Получает баффы и дебаффы хозяина из CLONE_EFFECTS (и веер) — и те, что уже были
    в момент появления, и те, что хозяину дали потом.
    """

    base_radius = CLONE_RADIUS

    def __init__(self, owner):
        self.id = None
        self.owner = owner
        self.reset_effects()
        for name, t in owner.effects.items():
            if name in CLONE_EFFECTS:
                self.effects[name] = t
                self.effect_full[name] = owner.effect_full.get(name, t)
        self.shield_hits = owner.shield_hits if "shield" in self.effects else 0
        self.x, self.y = owner.random_spot(self.radius + 4)      # на своей земле, мимо арены
        self.hp = self.max_hp = scaling.of("CLONE_HP", owner)    # растёт с уровнем хозяина, как пули соперника
        self.hit_flash = 0.0
        self.heal_fx = 0.0            # для анимации: только что вылечен
        self.shot_flash = 0.0
        self.aim = 0.0 if owner.dir > 0 else math.pi
        self.aim_jitter = 0.0
        self.heading = 0.0
        self.moving = 0                   # 1 — идёт по heading, 0 — стоит
        self.turn_timer = 0.0             # сразу выберет направление
        self.shot_timer = owner.rng.uniform(*CLONE_SHOT_EVERY)
        self.life = self.total = scaling.of("CLONE_TIME", owner)
        self.alive = True

    def turn(self):
        rng = self.owner.rng
        self.turn_timer = rng.uniform(*CLONE_TURN_EVERY)
        self.moving = 1 if rng.random() < 0.8 else 0
        self.heading = rng.uniform(-math.pi, math.pi)
        self.aim_jitter = rng.uniform(-0.35, 0.35)

    def hurt(self, n):
        self.hp -= n
        self.hit_flash = 0.12
        self.struck()
        if self.hp <= 0:
            self.alive = False

    def update(self, dt, foe):
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            return []
        self.tick_effects(dt)
        self.hit_flash = max(0.0, self.hit_flash - dt)
        self.heal_fx = max(0.0, self.heal_fx - dt)
        self.shot_flash = max(0.0, self.shot_flash - dt)
        self.turn_timer -= dt
        if self.turn_timer <= 0:
            self.turn()
        r = self.radius
        land = self.owner.land
        home = land[0] + r <= self.x <= land[1] - r
        if not home and self.moving:              # появился не на своей земле — идёт домой, без прыжков
            self.heading = math.atan2(0.0, (land[0] + land[1]) / 2 - self.x)
        if self.moving:
            k = CLONE_SPEED * self.speed_mult * dt
            x = self.x + math.cos(self.heading) * k
            y = self.y + math.sin(self.heading) * k
            cx = max(land[0] + r, min(land[1] - r, x)) if home else x
            cy = max(TOP + r, min(F().bottom - r, y))
            if (cx, cy) != (x, y) or in_arena(cx, cy, r):
                self.turn()                   # край земли или арена — в другую сторону
            self.x, self.y = push_out_of_arena(cx, cy, r, self.owner.dir)
        self.aim = math.atan2(foe.y - self.y, foe.x - self.x) + self.aim_jitter
        self.shot_timer -= dt
        if self.shot_timer <= 0:
            pause = self.owner.rng.uniform(*CLONE_SHOT_EVERY)
            self.shot_timer = pause * (RAPID_FACTOR if "rapid" in self.effects else 1)
            if self.can_fire:
                self.shot_flash = SHOT_FLASH
                self.expose(EXPOSE_SHOT)
                shots = make_bullets(self.owner, self.x, self.y, self.aim, r,
                                     self.shot_offsets(), "wavy" in self.effects)
                for b in shots:
                    b.shooter = self          # попал в моба — моб идёт на двойника
                return shots
        return []

    @property
    def dir(self):
        return self.owner.dir
