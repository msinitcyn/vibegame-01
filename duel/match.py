"""Матч — правила и состояние одной партии, без окна, звука, событий pygame и меню.

    events = match.step(dt, {"blue": Command(...), "red": Command(...)})

Вся случайность партии — из `match.rng` (зерно `seed`): одно зерно и одни и те же
команды дают одну и ту же партию. У каждого объекта постоянный номер `id`
(маги — "blue" / "red", остальные — числа из счётчика матча).

Один шаг получает команды игроков и возвращает события (что произошло: выстрел, подбор,
волна…). Приложение превращает события в звук и надписи на языке игрока; сервер
сетевой версии будет отправлять их клиентам.

События — кортежи с ключом первым элементом:
    ("shot", pid)                 маг выстрелил пулей (звук выстрела)
    ("pellets", pid)              маг выстрелил картечью (стиль shotgun)
    ("ray", pid)                  у мага включился луч (стиль ray)
    ("water_shot", pid)           водяной выстрел «Водяного залпа»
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

from . import scaling
from . import config, field
from .commands import Command
from .field import F
from .config import (
    CHARGE_FX,
    START_MONEY,
    LAND_DAMAGE,
    HEAL_MOBS_REGEN,
    TEAM_LIVES,
    AMMO_SPAWN,
    FIREWINGS_DIST,
    FIREWINGS_SPEED,
    FIRE_TRAIL_STEP,
    LASSO_SPEED,
    BLUE,
    DEFAULT_HERO,
    SHOP_POS,
    MOB_DELAY,
    MOB_EVERY,
    RED,
    TOP,
)
from .entities import FireTrail, Clone, Player, Shop
from .effects import has_flag, mult
from .flow import MatchFlow
from .protocols import LifeProvider as LifeProviderProtocol

from .heroes import level_for, stat, stat_of
from .rules.combat import CombatRules
from .rules import common
from .rules.economy import EconomyRules
from .rules.items import ItemsRules
from .rules.hazards import HazardsRules
from .rules.mobs import MobsRules
from .rules.nav import NavMixin
from .rules.obstacles import ObstaclesRules
from .rules.forest import ForestRules
from .rules.mobland import MobLandRules
from .rules.terrain import TerrainRules
from .rules.vision import VisionRules


STEP, NO_AMMO_EVERY, ALLY_PICK = common.STEP, common.NO_AMMO_EVERY, common.ALLY_PICK   # duel.match.STEP — как раньше



ENEMIES = "enemies"              # hurt_player(by=ENEMIES): урон от врагов p без одного источника — заслуга им поровну

class Match(CombatRules, ItemsRules, TerrainRules, MobLandRules, VisionRules, EconomyRules, MobsRules, ObstaclesRules, ForestRules, HazardsRules, NavMixin):
    """Партия: состояние и шаг. Правила по системам — в примесях duel/rules/ (бой, артефакты, земля,
    экономика, мобы); здесь — создание партии, игроки и команды, шаг и его порядок, возрождения, итог."""
    def __init__(self, hp=None, seed=None, heroes=None, mode="1v1", lives=1, hero_pool=None,
                 life_provider: LifeProviderProtocol | None = None, field_=None):
        """mode: "1v1" — синий против красного; "2v2" — команды blue1, blue2 против red1, red2 на поле в 1,5 раза
        больше (duel/field.py), у команды TEAM_LIVES возрождений. heroes: сторона -> герой (список — берётся
        первый); lives — жизней у игрока в 1×1: после гибели — пауза и выбор нового героя (pick_candidates).
        field_ — своё поле вместо поля режима."""
        from .heroes import PLAYABLE_HEROES
        from .lives import LifeProvider
        self.hero_pool = tuple(hero_pool or PLAYABLE_HEROES)
        self.life_provider = life_provider or LifeProvider(self.hero_pool, lives)
        self.mode = mode
        self.lives = self.life_provider.initial_lives(mode)
        self.field = field_ or field.for_mode(mode)     # своё поле партии: правила берут размеры через F()
        with field.use(self.field):
            self._init(hp, seed, heroes)
        self.number_new()                     # номера камням и магазинам сразу: сервер шлёт статику до первого такта
        self.flow = MatchFlow(self, self.life_provider)   # гибель/выбор/итог — в duel/flow.py

    def _init(self, hp, seed, heroes):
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
        # три магазина: два героев — в самых углах, за своим фонтаном (SHOP_POS) и один в центре арены мобов; на нейтральных землях —
        # не магазины, а точки снабжения (supply_points)
        self.shops = [
            Shop("blue", F().left + SHOP_POS[0], TOP + SHOP_POS[1]),
            Shop("red", F().right - SHOP_POS[0], F().bottom - SHOP_POS[1]),
            Shop("arena", F().arena[0], F().arena[1]),
        ]
        self.set_heroes(heroes)
        for p in self.players:
            p.rng = self.rng
            p.reset(hp)
            p.lives = self.lives
            p.picking = False
            p.next_hero = None
        self.bullets = []
        self.artifacts = []
        self.walls = []               # стены могут стоять одновременно, у каждой свой таймер
        self.clones = []
        self.ammo_packs = []
        self.chests = []              # сундуки приключения (duel/adventure.py)
        self.ammo_timer = {p: self.rng.uniform(*AMMO_SPAWN) for p in self.players}
        self.supply = self.supply_points()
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
        self.rockets = []             # «Ракета»: в полёте
        self.blasts = []              # её взрывы (анимация)
        self.smokes = []              # «Дым»: облака (кто внутри — не виден снаружи)
        self.winds = []               # «Попутный ветер»: полосы потока
        self.surges = []              # «Волна»: катящиеся фронты
        self.lanes = []               # «Волна»: полосы воды, по которым они катятся
        self.holes = []               # «Чёрная дыра»
        self.flasks = []              # «Склянка с ядом»: летят
        self.bone_hands = []          # «Костяные руки»
        self.fire_trail = []          # горящий след «Огненных крыльев»
        self.fire_trail_tick = 0.0    # часы ударов следа по мобам (rules/terrain.py: burn_mobs_on_trail)
        self.hits = []                # попадания пуль для анимации: [x, y, чья пуля, во что, сколько прошло]
        self.deflects = []            # «Дубовая кора» отбила: [артефакт, откуда x, y, в кого, сколько прошло] (картинка)
        self.rings = []               # «Огненный круг»
        self.sentries = []            # «Лесные стражи»
        self.lava = []                # ручьи лавы (duel/rules/hazards.py); в арене — пусто
        self.traps = []               # ловушки: шипы, огненная полоса, турель
        self.lights = []              # статичные светы (x, y, r): факелы, лава — для темноты
        self.flashes = []             # временные светы [x, y, r, до]: вспышки выстрелов (только в темноте)
        self.light_grid = None        # сетка освещённости статичными светами (build_light_grid)
        self.sight_dark = False       # темнота: игроку видно только освещённое (приключение)
        self.on_obstacle_gone = None  # кому сказать, что препятствие сломано (уровень: треснувшая стена — проход)
        self.obstacles = []           # препятствия (duel/rules/obstacles.py): колонны, деревья, стенки
        self.obstacles_version = 0    # растёт, когда препятствия появились или исчезли (сетка обхода)
        self.stumps = []              # пни срубленных деревьев: отрастают (duel/rules/forest.py)
        if config.FOREST:             # читается при создании партии: тесты механик выключают лес
            self.plant_forest()
        # колонн в арене больше нет (arena_columns — для сцен и проверок)
        self.trail_last = {}          # маг под «Ледяной тропой» -> где положен последний кусок следа
        self.match_time = 0.0         # секунд с начала партии
        self.mob_wave = 0             # сколько волн мобов уже пришло
        self.reset_mob_land()
        self.next_wave = MOB_DELAY    # когда придёт следующая (секунды партии)
        self.roll_waves = 0          # волн колобков с MOB_ROLL_FROM (каждая MOB_ROLL_EVERY-я — колобки)
        self.start_at = MOB_DELAY     # старт: первая волна и заряды посоха (до него — только деньги)
        self.started = False
        for p in self.players:        # до старта — без зарядов, с деньгами
            p.ammo = 0
            p.money = START_MONEY
        self.wave_interval = MOB_EVERY
        self.winner = None                    # маг или "draw" (погибли оба)
        self.end_at = None                    # погиб маг: когда кончится анимация и будет итог
        self.drops = True             # мобы дают деньги за добивание (тестовая команда /drops off выключает)
        # касты, которые своя лавка продаёт команде: {команда: набор}; None — всё как обычно. Обучение ИИ
        # (учебный план) фиксирует арты обоих, чтобы учиться позиционной игре без выбора покупок
        self.cast_pool = None
        # статистика партии для баланса (logs/matches.jsonl, tools/balance.py): только счётчики, без случайностей
        self.stats = {p.id: {"picked": {}, "used": {}, "bought": {}, "spent": 0, "earned": 0,
                             "shots": 0, "damage_taken": 0} for p in self.players}
        self.events = []              # копятся до конца шага, step() их отдаёт

    # ------------------------------------------------------------------ общее

    def set_heroes(self, heroes=None):
        """Герои сторон до партии (сторона -> герой; список — берётся первый, как в старых сценах и тестах)."""
        heroes = heroes or {}
        for p in self.players:
            spec = heroes.get(p.id) or heroes.get(p.team)
            hero = (spec[0] if spec else None) if isinstance(spec, (list, tuple)) else spec
            hero = hero or DEFAULT_HERO[p.team]
            p.heroes_played = [hero]
            changed = getattr(p, "hero", None) != hero
            p.hero = hero
            if changed and hasattr(p, "hp") and not getattr(self, "match_time", 0):
                p.hp = p.max_hp = stat(hero, "hp") if self.start_hp is None else self.start_hp
                p.ammo = stat(hero, "ammo") if getattr(self, "started", False) else 0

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
        return (self.bullets + self.mobs + self.mob_shots + self.artifacts + self.ammo_packs
                + self.walls + self.clones + self.beams + self.ice + self.rings + self.sentries
                + self.water + self.acid + self.rockets + self.blasts + self.smokes + self.winds + self.lanes + self.surges + self.holes + self.flasks + self.bone_hands + self.fire_trail + self.summons + self.obstacles + self.shops
                + self.zones + self.pull_zones + self.lava + self.traps + self.chests)

    def number_new(self):
        """Выдать номера объектам, появившимся за шаг (в порядке появления в списках)."""
        for o in self.objects():
            if o.id is None:
                o.id = self.next_id()

    def aim_to(self, p, at):
        """Прицел мага — на точку поля: угол и «до курсора» от его настоящего места (у «Миража» — от копии)."""
        ox, oy = (p.mirage_x, p.mirage_y) if "mirage" in p.effects else (p.x, p.y)
        dx, dy = at[0] - ox, at[1] - oy
        if dx or dy:
            p.aim = math.atan2(dy, dx)
        p.reach = max(0.0, math.hypot(dx, dy))

    def step(self, dt, commands=None):
        """Один такт: нажатия из команд, затем движение и все правила. Возвращает события.
        Геометрия поля — своя (2×2 — поле больше), на время шага."""
        with field.use(self.field):
            return self._step(dt, commands)

    def _step(self, dt, commands=None):
        commands = commands or {}
        if self.flow.is_waiting():
            self.flow.on_pick(commands)
            self.number_new()
            events, self.events = self.events, []
            return events
        if not self.winner:
            # нажатия — раньше движения, как и раньше при обработке клавиш перед кадром
            for p in self.players:
                c = commands.get(p.id)
                if c is None or p.dead_at is not None:      # погибший больше ничего не делает
                    continue
                if c.aim_at is not None:  # курсор-прицел: от настоящего места мага (или копии «Миража»)
                    self.aim_to(p, c.aim_at)
                if p.busy:                # кастует — ничего больше (прицел только помнит; покупки — тоже нет)
                    if c.aim is not None and c.aim_at is None:
                        p.aim = float(c.aim)
                    continue
                if c.aim is not None and c.aim_at is None:     # прицел — до выстрела этого такта
                    p.aim = float(c.aim)
                if c.reach is not None and c.aim_at is None:   # и до курсора (огненный круг встаёт там)
                    p.reach = max(0.0, float(c.reach))
                if stat_of(p, "attack") == "ray":     # луч держится, пока атака зажата (или нажата в этот такт)
                    p.ray_on = bool(c.fire or c.hold)
                elif c.fire:
                    self.fire(p)
                if c.melee:
                    self.melee(p)
                if c.burn:
                    self.toggle_land_burn(p)
                if c.swap:
                    p.inventory.swap(*c.swap)
                if c.summon_to:           # один приказ (x, y[, кому]) или несколько разом (выделение рамкой)
                    for order in (c.summon_to if isinstance(c.summon_to[0], (tuple, list)) else (c.summon_to,)):
                        self.send_summon(p, order)
                if c.use_slot is not None:
                    self.use_item(p, c.use_slot)
                if c.buy:                 # покупка в магазине (проверяет buy: ассортимент, цена, место)
                    self.buy(p, c.buy)
            self.update(dt, {p.id: (0, 0) if p.busy else commands.get(p.id, Command()).move for p in self.players})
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
                "gear": {p.id: list(p.inventory.gear) for p in self.players}, "stats": self.stats}

    def hurt_player(self, p, n, hit=True, by=ENEMIES):
        """Маг теряет n жизней (щит проверяется до этого). hit — попадание (пуля, удар, снаряд), а не горение:
        попадания растапливают заморозку. Погибший больше урона не получает.
        by — чей урон: маг, двойник, зомби или призванный (за них — хозяин); None — ничей (мобы, земля мобов);
        ENEMIES — враги p (источник не один: чужая земля, «Суд»). Каждый вызов в duel/ передаёт by явно (тест
        tests/test_damage_source.py): на нём можно строить награды и статистику за урон."""
        if p.dead_at is not None or getattr(p, "offstage", False):
            return                            # «за кадром» (второй маг приключения) — урона нет ни от чего
        if has_flag(p, "invuln"):
            return
        if n > 0:
            self.interrupt_cast(p, "damage" if hit else "burn", n)    # попадания или горение земли сбивают каст
            if hit:
                for k in config.POTIONS:      # попадание сбивает и банку
                    if p.effects.pop(k, None) is not None:
                        self.emit("potion_broken", p.id, k)
            if "mirage" in p.effects and hit:
                p.mirage_reveal = self.match_time     # «Мираж»: попали в настоящего — на миг проявился
        taken = mult(p, "taken")
        if taken != 1.0:
            n *= taken
        if hit:
            p.struck(n)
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
        self.fell_trees()
        self.age_obstacles(dt)
        self.regrow_trees(dt)
        self.update_casts(dt)
        before = {u: (u.x, u.y) for u in list(self.players) + list(self.mobs)} if self.winds else None
        for p in self.players:
            self.age_land_burn(p, dt)
            self.update_player(p, dt, moves.get(p.id, (0, 0)))
            self.hold_tether(p)
            self.expire_steal(p)
            self.record_past(p)
        self.update_specials(dt)
        self.update_mobs(dt)
        if before:
            self.wind_drift(before, dt)
        self.burn_mobs(dt)
        self.land_regen(dt)
        self.mana_regen(dt)
        if not self.started and self.match_time >= self.start_at:
            self.start()
        self.pick_artifacts(dt)
        self.update_ammo(dt)
        self.update_chests()
        for w in self.walls:
            w.life -= dt
        self.walls = [w for w in self.walls if w.life > 0]
        self.update_clones(dt)
        self.update_bullets(dt)
        self.update_rays(dt)
        self.update_hazards(dt)
        self.bury_mobs()
        self.flow.on_tick()               # гибель, «Из пепла», выбор, новая жизнь, итог

    def start(self):
        """Старт партии (вместе с первой волной): посохи заряжаются — заряды героя каждому живому магу."""
        self.started = True
        for p in self.players:
            if p.dead_at is None:
                p.ammo += stat_of(p, "ammo")
                p.charge_fx = CHARGE_FX
                self.emit("charged", p.id, stat_of(p, "ammo"))

    def sell_out(self, p):
        """Совместимость: продажа при гибели живёт в `MatchFlow`."""
        return self.flow.sell_out(p)

    def pick_candidates(self, p):
        """Кого можно выбрать после гибели: решает провайдер жизней."""
        return self.flow.pick_candidates(p)

    def next_life(self, p):
        """Совместимость: новая жизнь после выбора живёт в `MatchFlow`."""
        return self.flow.next_life(p)

    def update_teams(self):
        """Совместимость: возрождения 2×2 живут в `MatchFlow`."""
        return self.flow.update_teams()

    def gain_xp(self, p, n):
        """Опыт магу; набрал на уровень — характеристики растут на прирост героя (жизни — и запас, и сами)."""
        p.xp += n
        level = level_for(p.xp)
        while p.level < level:
            before = stat_of(p, "hp")
            p.level += 1
            dhp = stat_of(p, "hp") - before
            p.max_hp += dhp
            p.max_mana = stat_of(p, "mana")        # запас маны растёт с уровнем (сама мана — нет)
            if p.bear_saved is not None:
                p.bear_saved += dhp                # медведь: прибавка — магу, который вернётся
            else:
                p.hp += dhp
            self.emit("level", p.id, p.level)

    def respawn(self, p):
        """Совместимость: возрождение живёт в `MatchFlow`."""
        return self.flow.respawn(p)

    def update_player(self, p, dt, move):
        """Маг за такт: движение, конец медведя, лассо, границы, ледяной след, урон земли и огня."""
        if p.dead_at is not None:             # погиб — лежит, пока улетает дух
            return
        p.ground_slow = self.ground_slow(p)
        if self.thicket_of(p) is not None:     # во вражеской «Стене деревьев» — еле ползёт
            p.ground_slow *= config.TREE_SLOW
        flying = getattr(p, "wings_dir", None) is not None and (  # полёт; кончился над камнем — долетает до земли
            "firewings" in p.effects or self.blocked(p.x, p.y, p.radius))
        if not flying:
            p.wings_dir = None
        x0, y0 = p.x, p.y
        p.update(dt, (0, 0) if flying else move)
        if flying:
            self.fly(p, dt)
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
            elif getattr(p, "lasso_stun", 0) > 0:     # ранг V лассо: дотянуло — короткое оглушение
                p.apply("shocked", p.lasso_stun)
                p.lasso_stun = 0
        self.constrain(p, flying)
        if "mirage" in p.effects:             # «Мираж»: копия повторяет шаг зеркально
            self.move_mirage(p, p.x - x0, p.y - y0)
        self.update_ice(p)
        # на опасной земле отнимаются жизни: столько-то в секунду; щит гасит каждый такой удар зарядом
        self.burn_on_mob_land(p, dt)
        dps = 0 if self.on_mob_land(p.x, p.y) else self.danger(p)[0]
        if dps:
            p.foe_land_t += dt
            while p.foe_land_t >= 1 / dps:
                p.foe_land_t -= 1 / dps
                if not p.shield_absorb(LAND_DAMAGE):
                    self.hurt_player(p, LAND_DAMAGE, hit=False, by=ENEMIES)
        else:
            p.foe_land_t = 0.0
        # у огненной стены соперника хозяина — FIRE_RING_DPS в секунду
        burners = [r.owner for r in self.rings if r.owner.team != p.team and r.near_wall(p)]   # свой не жжёт
        if burners:
            rate = max(scaling.of("FIRE_RING_DPS", o) for o in burners)
            p.ring_t += dt
            while p.ring_t >= 1 / rate:
                p.ring_t -= 1 / rate
                self.hurt_player(p, LAND_DAMAGE, hit=False, by=burners[0])
        else:
            p.ring_t = 0.0
        wall = self.thicket_of(p)             # вражеская «Стена деревьев» колет, пока маг в ней
        if wall is None:
            p.thorn_acc = 0.0
        else:
            p.thorn_acc = getattr(p, "thorn_acc", 0.0) + self.thorn_dps(p, wall) * dt
            n = int(p.thorn_acc)
            if n > 0:
                p.thorn_acc -= n
                self.hurt_player(p, n, hit=False, by=wall.owner)

    def thicket_of(self, p):
        """Вражеская «Стена деревьев», в которой стоит маг p (или None)."""
        for o in self.obstacles:
            if o.kind == "trees" and o.owner is not None and o.owner.team != p.team and o.overlaps(p.x, p.y, p.radius):
                return o
        return None

    def thorn_dps(self, p, wall):
        """Урон стены в секунду: проход насквозь (толщина + маг, на TREE_SLOW скорости) — TREE_CROSS жизней
        мага того уровня, что под ранг стены (TREE_RANK_LEVEL)."""
        from .heroes import stat_at
        rank = max(1, min(len(config.TREE_RANK_LEVEL), scaling.rank_of("trees", wall.owner)))
        hero, level = getattr(p, "hero", None), config.TREE_RANK_LEVEL[rank - 1]
        hp, speed = stat_at(hero, "hp", level), stat_at(hero, "speed", level)
        cross = (config.TREE_W + 2 * p.radius) / (speed * config.TREE_SLOW)
        return config.TREE_CROSS * hp / cross

    def fly(self, p, dt):
        """«Огненные крылья»: летит по прицелу каста — над камнями и сквозь врагов; край поля — стоп;
        за собой — горящий след."""
        step = FIREWINGS_SPEED * dt
        if "firewings" in p.effects:          # полёт — на FIREWINGS_DIST; дальше — только долететь с камня до земли
            step = min(step, getattr(p, "wings_left", FIREWINGS_DIST))
            p.wings_left = getattr(p, "wings_left", FIREWINGS_DIST) - step
            if p.wings_left <= 1e-6:
                p.effects.pop("firewings", None)
        nx, ny = p.x + math.cos(p.wings_dir) * step, p.y + math.sin(p.wings_dir) * step
        r = p.radius
        cx = max(F().left + r, min(F().right - r, nx))
        cy = max(TOP + r, min(F().bottom - r, ny))
        p.x, p.y = cx, cy
        if (cx, cy) != (nx, ny):              # край поля
            p.effects.pop("firewings", None)
            p.wings_dir = None
            return
        p.wings_run = getattr(p, "wings_run", 0.0) + step
        if p.wings_run >= FIRE_TRAIL_STEP:
            p.wings_run = 0.0
            self.fire_trail.append(FireTrail(p, p.x, p.y))

    def hurt_unit(self, u, n, by=ENEMIES):
        """Урон магу или двойнику (двойник теряет свои жизни); by — как у hurt_player."""
        if isinstance(u, Clone):
            taken = mult(u, "taken")
            u.hurt(n * taken if taken != 1.0 else n)
        else:
            self.hurt_player(u, n, by=by)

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
                rank = p.effect_ranks.get("judgement", 1)            # сила — по рангу наложившего
                moving = old is not None and math.hypot(p.x - old[0], p.y - old[1]) > 0.5
                if moving or (p.casting and scaling.scaled("JUDGEMENT_CAST", rank)):   # ранг V — и пока колдует
                    dps = scaling.scaled("JUDGEMENT_DPS", rank)
                    if not p.shield_absorb(dps * dt):
                        self.hurt_player(p, dps * dt, by=ENEMIES)
            p._judge_pos = (p.x, p.y)
            if "heal_mobs" in p.effects:
                for m in self.mobs:
                    if m.alive and m.target is self.other(p) and math.hypot(m.x - p.x, m.y - p.y) < 260:
                        m.hp = min(m.max_hp, m.hp + HEAL_MOBS_REGEN * dt)

