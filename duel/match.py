"""Матч — правила и состояние одной партии, без окна, звука, событий pygame и меню.

    events = match.step(dt, {"blue": Command(...), "red": Command(...)})

Вся случайность партии — из `match.rng` (зерно `seed`): одно зерно и одни и те же
команды дают одну и ту же партию. У каждого объекта постоянный номер `id`
(маги — "blue" / "red", остальные — числа из счётчика матча).

Один шаг получает команды игроков и возвращает события (что произошло: выстрел, подбор,
волна…). Приложение превращает события в звук и надписи на языке игрока; сервер
сетевой версии будет отправлять их клиентам.

События — кортежи с ключом первым элементом:
    ("shot", pid)                 маг выстрелил
    ("melee", pid)                маг ударил
    ("no_ammo", pid)              пытался стрелять без патронов (не чаще раза в секунду)
    ("pickup", pid, kind)         подобрал артефакт
    ("used", target_pid, kind)    артефакт подействовал на target
    ("ammo", pid, n)              подобрал пачку патронов
    ("money", pid, n)             подобрал денежную награду
    ("buy", pid, kind)            купил артефакт в магазине
    ("mob_dead", x, y)            моб погиб
    ("wave", n, count, hp_min, hp_max)   пришла волна мобов (count — сколько новых, hp — диапазон жизней)
"""
import math
import random

from . import field
from .commands import Command
from .field import F
from .config import (
    DEATH_BONUS,
    ITEM_PRICES,
    SELL_SHARE,
    LAND_DAMAGE,
    RESPAWN_TIME,
    TEAM_LIVES,
    DEATH_TIME,
    AMMO_SPAWN,
    LASSO_SPEED,
    FIRE_RING_DPS,
    BLUE,
    DEFAULT_HERO,
    HEROES,
    SHOP_RADIUS,
    ASH_HP_SHARE,
    JUDGEMENT_DPS,
    SHOP_SPRITE_SIZE,
    SHOP_X,
    MOB_DELAY,
    MOB_EVERY,
    RED,
    TOP,
)
from .entities import Clone, Guardian, Player, Shop
from .effects import has_flag, mult

from .heroes import level_for, stat, stat_of
from .rules.combat import CombatRules
from .rules import common
from .rules.economy import EconomyRules
from .rules.items import ItemsRules
from .rules.mobs import MobsRules
from .rules.terrain import TerrainRules


STEP, NO_AMMO_EVERY, ALLY_PICK = common.STEP, common.NO_AMMO_EVERY, common.ALLY_PICK   # duel.match.STEP — как раньше


class Match(CombatRules, ItemsRules, TerrainRules, EconomyRules, MobsRules):
    """Партия: состояние и шаг. Правила по системам — в примесях duel/rules/ (бой, артефакты, земля,
    экономика, мобы); здесь — создание партии, игроки и команды, шаг и его порядок, возрождения, итог."""
    def __init__(self, hp=None, seed=None, heroes=None, mode="1v1", lives=1, factions=None):
        """mode: "1v1" — синий против красного; "2v2" — команды blue1, blue2 против red1, red2 на поле в 1,5 раза
        больше (duel/field.py), у команды TEAM_LIVES возрождений. heroes: сторона -> герой или тройка героев
        (порядок выхода); lives — жизней у игрока в 1×1; factions — порядок фракций по жизням."""
        self.mode = mode
        self.lives = lives if mode == "1v1" else 1
        self.field = field.for_mode(mode)     # своё поле партии: правила берут размеры через F()
        with field.use(self.field):
            self._init(hp, seed, heroes, factions)

    def _init(self, hp, seed, heroes, factions=None):
        self.start_hp = hp                    # жизни, заданные партии (тесты, сцены); None — жизни героя
        self.level_gate = True                # артефакт продают герою не ниже need_level (сцены и тесты магазина — без)
        self.seed = random.randrange(2 ** 32) if seed is None else seed
        self.rng = random.Random(self.seed)
        self.last_id = 0
        if self.mode == "2v2":
            mid, dy = (TOP + F().bottom) / 2, (F().bottom - TOP) * 0.2
            self.players = (Player("blue", F().left + 60, BLUE, 1, F().blue_land, "blue", mid - dy),
                            Player("blue2", F().left + 60, BLUE, 1, F().blue_land, "blue", mid + dy),
                            Player("red", F().right - 60, RED, -1, F().red_land, "red", mid - dy),
                            Player("red2", F().right - 60, RED, -1, F().red_land, "red", mid + dy))
            self.blue, self.red = self.players[0], self.players[2]     # «первый» мага команды (старые места)
            self.team_lives = {"blue": TEAM_LIVES, "red": TEAM_LIVES}
        else:
            self.blue = Player("blue", F().left + 60, BLUE, 1, F().blue_land)
            self.red = Player("red", F().right - 60, RED, -1, F().red_land)
            self.players = (self.blue, self.red)
            self.team_lives = None
        self.by_id = {p.id: p for p in self.players}
        # пять магазинов: два боковых, два в нейтральной полосе (верх-лево и низ-право)
        # и один в центре арены мобов
        side_y = (TOP + F().bottom) / 2
        edge = SHOP_SPRITE_SIZE // 2 + 4
        self.shops = [
            Shop("blue", SHOP_X, side_y),
            Shop("red", F().width - SHOP_X, side_y),
            Shop("neutral_tl", F().arena[0] - F().neutral_half + edge, TOP + edge),
            Shop("neutral_br", F().arena[0] + F().neutral_half - edge, F().bottom - SHOP_RADIUS),
            Shop("arena", F().arena[0], F().arena[1]),
        ]
        self.set_heroes(heroes, factions)
        for p in self.players:
            p.rng = self.rng
            p.reset(hp)
            p.lives = self.lives
            p.picking = False
            p.pick_until = None
            p.next_hero = None
        self.bullets = []
        self.artifacts = []
        self.money = []               # денежные награды на поле (подбираются касанием)
        self.walls = []               # стены могут стоять одновременно, у каждой свой таймер
        self.clones = []
        self.ammo_packs = []
        self.ammo_timer = {p: self.rng.uniform(*AMMO_SPAWN) for p in self.players}
        self.no_ammo_at = {p: -10.0 for p in self.players}
        self.mobs = []
        self.mob_shots = []           # снаряды дальнобойных мобов
        self.beams = []               # «Луч света»
        self.ice = []                 # «Ледяная тропа»: куски следа
        self.water = []               # «Водяной залп»: лужи Воды
        self.summons = []             # общие призывы (волк, туча…)
        self.pull_zones = []          # зоны притяжения/отталкивания
        self.zones = []               # ауры и области земли
        self.acid = []                # «Кислотный дождь»: облака/анимации
        self.hits = []                # попадания пуль для анимации: [x, y, чья пуля, во что, сколько прошло]
        self.deflects = []            # «Дубовая кора» отбила: [артефакт, откуда x, y, в кого, сколько прошло] (картинка)
        self.trees = []               # «Стена деревьев»
        self.rings = []               # «Огненный круг»
        self.sentries = []            # «Лесные стражи»
        self.guardians = [Guardian(side, kind) for side in ("blue", "red") for kind in ("ranged", "melee")]
        self.trail_last = {}          # маг под «Ледяной тропой» -> где положен последний кусок следа
        self.match_time = 0.0         # секунд с начала партии
        self.mob_wave = 0             # сколько волн мобов уже пришло
        self.next_wave = MOB_DELAY    # когда придёт следующая (секунды партии)
        self.wave_interval = MOB_EVERY
        self.winner = None                    # маг или "draw" (погибли оба)
        self.end_at = None                    # погиб маг: когда кончится анимация и будет итог
        self.drops = True             # мобы роняют артефакты (тестовая команда /drops off выключает)
        # статистика партии для баланса (logs/matches.jsonl, tools/balance.py): только счётчики, без случайностей
        self.stats = {p.id: {"picked": {}, "used": {}, "bought": {}, "spent": 0, "earned": 0,
                             "shots": 0, "damage_taken": 0} for p in self.players}
        self.events = []              # копятся до конца шага, step() их отдаёт

    # ------------------------------------------------------------------ общее

    def set_heroes(self, heroes=None, factions=None):
        """Герои и порядок фракций сторон. Без factions — классика: фракции по героям."""
        from .heroes import HERO_FACTION
        heroes, factions = heroes or {}, factions or {}
        for p in self.players:
            spec = heroes.get(p.id) or heroes.get(p.team)
            order = factions.get(p.id) or factions.get(p.team)
            if order:
                p.factions = tuple(order)
                hero = spec[0] if isinstance(spec, (list, tuple)) else spec
                if hero is None:
                    hero = next(h for h in HEROES if HERO_FACTION.get(h) == p.factions[0])
            else:
                lineup = list(spec) if isinstance(spec, (list, tuple)) else ([spec] if spec else [])
                if not lineup:
                    lineup = [DEFAULT_HERO[p.team]]
                p.factions = tuple(HERO_FACTION.get(h, DEFAULT_HERO[p.team]) for h in lineup)
                hero = lineup[0]
            p.lineup = [hero]                  # совместимость старых сцен и тестов; в снимок не идёт
            p.heroes_played = [hero]
            changed = getattr(p, "hero", None) != hero
            p.hero = hero
            if changed and hasattr(p, "hp") and not getattr(self, "match_time", 0):
                p.hp = p.max_hp = stat(hero, "hp") if self.start_hp is None else self.start_hp
                p.ammo = stat(hero, "ammo")

    def player(self, pid):
        """Маг по номеру; в 2×2 "blue"/"red" — первый маг команды (как в 1×1)."""
        return self.by_id.get(pid) or (self.blue if pid == "blue" else self.red)

    def team(self, t):
        return [p for p in self.players if p.team == t]

    def allies(self, p):
        """Союзники мага (без него самого)."""
        return [q for q in self.players if q.team == p.team and q is not p]

    def enemies(self, p):
        """Враги мага (маги другой команды)."""
        return [q for q in self.players if q.team != p.team]

    def other(self, p):
        """Соперник: в 1×1 — второй маг; в 2×2 — ближайший враг в игре (все выбыли — ближайший любой)."""
        if len(self.players) == 2:
            return self.red if p is self.blue else self.blue
        foes = self.enemies(p)
        live = [q for q in foes if q.dead_at is None and not getattr(q, "out", False)] or foes
        return min(live, key=lambda q: math.hypot(q.x - p.x, q.y - p.y))

    def emit(self, *event):
        self.events.append(event)

    def next_id(self):
        self.last_id += 1
        return self.last_id

    def objects(self):
        """Все объекты поля, кроме магов."""
        return (self.bullets + self.mobs + self.mob_shots + self.artifacts + self.ammo_packs + self.money
                + self.walls + self.clones + self.beams + self.ice + self.trees + self.rings + self.sentries
                + self.water + self.acid + self.summons + self.guardians + self.shops)

    def number_new(self):
        """Выдать номера объектам, появившимся за шаг (в порядке появления в списках)."""
        for o in self.objects():
            if o.id is None:
                o.id = self.next_id()

    def step(self, dt, commands=None):
        """Один такт: нажатия из команд, затем движение и все правила. Возвращает события.
        Геометрия поля — своя (2×2 — поле больше), на время шага."""
        with field.use(self.field):
            return self._step(dt, commands)

    def _step(self, dt, commands=None):
        commands = commands or {}
        if any(getattr(p, "picking", False) for p in self.players) and not self.winner:
            for p in self.players:
                if not getattr(p, "picking", False):
                    continue
                c = commands.get(p.id)
                if c is not None and getattr(c, "pick", None) in self.pick_candidates(p):
                    p.next_hero = c.pick
                if p.next_hero is not None:
                    self.next_life(p)
            self.number_new()
            events, self.events = self.events, []
            return events
        if not self.winner:
            # нажатия — раньше движения, как и раньше при обработке клавиш перед кадром
            for p in self.players:
                c = commands.get(p.id)
                if c is None or p.dead_at is not None:      # погибший больше ничего не делает
                    continue
                if c.aim is not None:     # прицел — до выстрела этого такта
                    p.aim = float(c.aim)
                if c.reach is not None:   # и до курсора (огненный круг встаёт там)
                    p.reach = max(0.0, float(c.reach))
                if c.fire:
                    self.fire(p)
                if c.melee:
                    self.melee(p)
                if c.use_slot is not None:
                    self.use_item(p, c.use_slot)
                if c.buy:                 # покупка в магазине (проверяет buy: ассортимент, цена, место)
                    self.buy(p, c.buy)
            self.update(dt, {p.id: commands.get(p.id, Command()).move for p in self.players})
            self.number_new()
        events, self.events = self.events, []
        return events

    # ------------------------------------------------------------------ действия игроков

    # ------------------------------------------------------------------ артефакты

    # ------------------------------------------------------------------ такт

    def summary(self):
        """Итог партии для статистики баланса: герои, победитель, длительность, жизни, снаряжение, счётчики."""
        w = self.winner
        return {"seed": self.seed, "time": round(self.match_time, 1), "wave": self.mob_wave,
                "heroes": {p.id: p.hero for p in self.players},
                "winner": getattr(w, "id", w),
                "hp": {p.id: p.hp for p in self.players}, "max_hp": {p.id: p.max_hp for p in self.players},
                "gear": {p.id: list(p.gear) for p in self.players}, "stats": self.stats}

    def hurt_player(self, p, n, hit=True):
        """Маг теряет n жизней (щит проверяется до этого). Пока у него есть зомби — урон
        получает зомби («Восставшие мертвецы»). hit — попадание (пуля, удар, снаряд), а не горение:
        попадания растапливают заморозку. Погибший больше урона не получает."""
        if p.dead_at is not None:
            return
        if has_flag(p, "invuln"):
            return
        taken = mult(p, "taken")
        if taken != 1.0:
            n *= taken
        if hit:
            p.struck(n)
        zombies = self.zombies_of(p)
        if zombies:
            z = zombies[0]
            z.hp -= n
            z.flash = 0.12
            if z.hp <= 0:
                z.alive = False
            return
        if "redemption" in p.effects:
            p.redemption_damage = getattr(p, "redemption_damage", 0) + n
        if "bloodrage" in p.effects:
            n = min(n, max(0, p.hp - 1))
        p.hp -= n
        p.hit_flash = 0.12
        self.stats[p.id]["damage_taken"] += n
        if p.bear_saved is not None and p.hp <= 0:
            self.end_bear(p)                  # медведя победили — превращение кончилось, маг жив

    def update(self, dt, moves):
        """Один такт правил — фазы по порядку (порядок важен: он входит в отпечаток правил)."""
        self.age_terrain(dt)
        for p in self.players:
            self.update_player(p, dt, moves.get(p.id, (0, 0)))
        self.update_specials(dt)
        self.update_mobs(dt)
        self.pick_artifacts(dt)
        self.pick_money(dt)
        self.update_ammo(dt)
        for w in self.walls:
            w.life -= dt
        self.walls = [w for w in self.walls if w.life > 0]
        self.update_clones(dt)
        self.update_bullets(dt)
        self.bury_mobs()
        if self.team_lives is not None:
            self.update_teams()
            return
        for p in self.players:                # погиб — звук и вылетающий дух; партия идёт, пока дух улетает
            if p.hp <= 0 and p.dead_at is None:
                p.dead_at = self.match_time
                if getattr(p, "ash_until", 0) > self.match_time:
                    p.ash_until = 0.0
                    p.hp = max(1, int(p.max_hp * ASH_HP_SHARE))
                    p.dead_at = None
                    self.emit("ash", p.id)
                    continue
                p.lives -= 1
                self.emit("dead", p.id)
                if p.lives > 0 and not self.winner:     # жизни остались: пауза и выбор нового героя
                    self.sell_out(p)
                    p.respawn_at = None
                    p.picking = True
                    p.pick_until = None
                    p.next_hero = None
                    p.last_killed_hero = p.hero
                    foe = self.other(p)
                    foe.x = foe.start_x
                    foe.y = foe.start_y if foe.start_y is not None else (TOP + F().bottom) / 2
                    self.constrain(foe)
            elif p.dead_at is not None and getattr(p, "picking", False) and p.next_hero is not None:
                self.next_life(p)
        dead = [p for p in self.players if p.dead_at is not None and p.lives <= 0]
        if dead and not self.winner:
            if self.end_at is None:
                self.end_at = self.match_time + DEATH_TIME
            if self.match_time >= self.end_at - 1e-9:      # анимация кончилась — итог
                alive = [p for p in self.players if p.lives > 0]
                self.winner = alive[0] if len(alive) == 1 else "draw"   # погибли оба последними жизнями — ничья

    def sell_out(self, p):
        """Гибель с запасом жизней: артефакты (ячейки, очередь) и снаряжение продаются за SELL_SHARE цены,
        плюс DEATH_BONUS; новый герой начинает без них. Деньги остаются у игрока."""
        kinds = [k for k in p.items if k] + list(p.queue) + list(p.gear)
        gain = sum(int(ITEM_PRICES.get(k, 0) * SELL_SHARE) for k in kinds) + DEATH_BONUS
        p.items = [None] * len(p.items)
        p.item_charges, p.queue, p.gear = {}, [], []
        p.money += gain
        self.emit("sold", p.id, gain)

    def faction_heroes(self, faction):
        """Герои фракции в порядке HEROES."""
        from .heroes import HERO_FACTION
        return [h for h in HEROES if HERO_FACTION.get(h) == faction]

    def pick_candidates(self, p):
        """Кого можно выбрать после гибели: не убитого и не фракцию живого соперника."""
        from .heroes import HERO_FACTION
        foe = self.other(p)
        killed = getattr(p, "last_killed_hero", None)
        foe_faction = HERO_FACTION.get(foe.hero)
        return [h for h in HEROES if h != killed and HERO_FACTION.get(h) != foe_faction]

    def next_life(self, p):
        """Новая жизнь после выбора: выбранный герой, уровень и опыт остаются."""
        hero = p.next_hero
        if hero not in self.pick_candidates(p):
            return False
        p.hero = hero
        p.heroes_played.append(p.hero)
        p.picking = False
        p.pick_until = None
        p.next_hero = None
        p.max_hp = stat_of(p, "hp") if self.start_hp is None else self.start_hp
        self.emit("hero", p.id, p.hero)
        self.respawn(p)
        p.ammo = stat_of(p, "ammo")
        return True

    def update_teams(self):
        """2×2: погиб — команда теряет возрождение, маг через RESPAWN_TIME появляется на своей земле с полными
        жизнями (артефакты и снаряжение при нём); возрождений нет — выбывает (out). Команда, у которой все
        выбыли, проиграла (обе — ничья), итог — после анимации гибели (DEATH_TIME)."""
        for p in self.players:
            if p.hp <= 0 and p.dead_at is None:
                p.dead_at = self.match_time
                self.emit("dead", p.id)
                if self.team_lives[p.team] > 0:
                    self.team_lives[p.team] -= 1
                    p.respawn_at = self.match_time + RESPAWN_TIME
                else:
                    p.out = True                  # выбыл: дух улетает, маг больше не играет
                    p.respawn_at = None
            elif p.dead_at is not None and getattr(p, "respawn_at", None) is not None \
                    and self.match_time >= p.respawn_at:
                self.respawn(p)
        if self.winner:
            return
        gone = [t for t in ("blue", "red") if all(getattr(p, "out", False) for p in self.team(t))]
        if gone:
            if self.end_at is None:
                self.end_at = self.match_time + DEATH_TIME
            if self.match_time >= self.end_at - 1e-9:
                self.winner = "draw" if len(gone) == 2 else ("red" if gone[0] == "blue" else "blue")

    def gain_xp(self, p, n):
        """Опыт магу; набрал на уровень — характеристики растут на прирост героя (жизни — и запас, и сами)."""
        p.xp += n
        level = level_for(p.xp)
        while p.level < level:
            before = stat_of(p, "hp")
            p.level += 1
            dhp = stat_of(p, "hp") - before
            p.max_hp += dhp
            if p.bear_saved is not None:
                p.bear_saved += dhp                # медведь: прибавка — магу, который вернётся
            else:
                p.hp += dhp
            self.emit("level", p.id, p.level)

    def respawn(self, p):
        """Возрождение (2×2): на своей земле, где появлялся, с полными жизнями, без эффектов и лассо."""
        p.x, p.y = p.start_x, p.start_y if p.start_y is not None else (TOP + F().bottom) / 2
        p.hp = p.max_hp
        p.dead_at = p.respawn_at = None
        p.bear_saved = p.bear_at = None
        p.reset_effects()
        p.lasso_by = None
        p.ammo = max(p.ammo, stat(p.hero, "ammo"))
        self.emit("respawn", p.id)

    def update_player(self, p, dt, move):
        """Маг за такт: движение, конец медведя, лассо, границы, ледяной след, урон земли и огня."""
        if p.dead_at is not None:             # погиб — лежит, пока улетает дух
            return
        p.ground_slow = self.ground_slow(p)
        p.update(dt, move)
        if p.bear_saved is not None and "bear" not in p.effects:
            self.end_bear(p)                  # время медведя вышло
        if "lassoed" in p.effects:            # «Огненное лассо»: тянет к сопернику быстрее бега
            foe = getattr(p, "lasso_by", None) or self.other(p)
            dx, dy = foe.x - p.x, foe.y - p.y
            d = math.hypot(dx, dy)
            room = d - p.radius - foe.radius
            if room > 0:
                step = min(LASSO_SPEED * dt, room)
                p.x += dx / d * step
                p.y += dy / d * step
        self.constrain(p)
        self.update_ice(p)
        # на опасной земле отнимаются жизни: столько-то в секунду; щит гасит каждый такой удар зарядом
        dps = self.danger(p)[0]
        if dps:
            p.foe_land_t += dt
            while p.foe_land_t >= 1 / dps:
                p.foe_land_t -= 1 / dps
                if not p.shield_absorb(LAND_DAMAGE):
                    self.hurt_player(p, LAND_DAMAGE, hit=False)
        else:
            p.foe_land_t = 0.0
        # у огненной стены соперника хозяина — FIRE_RING_DPS в секунду
        if any(r.owner.team != p.team and r.near_wall(p) for r in self.rings):   # свой круг не жжёт (и союзника)
            p.ring_t += dt
            while p.ring_t >= 1 / FIRE_RING_DPS:
                p.ring_t -= 1 / FIRE_RING_DPS
                self.hurt_player(p, LAND_DAMAGE, hit=False)
        else:
            p.ring_t = 0.0

    def hurt_unit(self, u, n):
        """Урон магу или двойнику (двойник теряет свои жизни)."""
        if isinstance(u, Clone):
            taken = mult(u, "taken")
            u.hurt(n * taken if taken != 1.0 else n)
        else:
            self.hurt_player(u, n)

    @staticmethod
    def hero_of(u):
        """Маг двойника (или сам маг)."""
        return u.owner if isinstance(u, Clone) else u

    # ------------------------------------------------------------------ мобы

    @staticmethod
    def hidden(p):
        """Маг невидим: мобы, зомби и лесные стражи его не замечают."""
        return bool({"invisible", "fog"} & set(getattr(p, "effects", {})))

    @staticmethod
    def mob_hidden(p):
        """Маг недосягаем для мобов: невидимость, туман или восходящий поток."""
        return bool({"invisible", "fog", "updraft"} & set(getattr(p, "effects", {})))

    def update_specials(self, dt):
        """Эффекты, которым нужен такт: правосудие, лечение мобов, жатва."""
        for p in self.players:
            if p.dead_at is not None:
                continue
            old = getattr(p, "_judge_pos", None)
            if "judgement" in p.effects:
                if old is not None and math.hypot(p.x - old[0], p.y - old[1]) > 0.5:
                    if not p.shield_absorb(JUDGEMENT_DPS * dt):
                        self.hurt_player(p, JUDGEMENT_DPS * dt)
            p._judge_pos = (p.x, p.y)
            if "heal_mobs" in p.effects:
                for m in self.mobs:
                    if m.alive and m.target is self.other(p) and math.hypot(m.x - p.x, m.y - p.y) < 260:
                        m.hp = min(m.max_hp, m.hp + 5 * dt)

