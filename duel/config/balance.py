"""Баланс: бой, артефакты, мобы, магазин, инвентарь, эффекты, герои и каст.

Числа читаются в момент вызова (tuning.apply подменяет их во всех модулях duel.*).
"""
from .field import unit
# Деньги: моб оставляет эту сумму, её нужно подобрать касанием.
# ── Масштаб жизней и урона ────────────────────────────────────────────────────────────────────────────────
# Всё, что меряется в жизнях (запас жизней магов и мобов, урон заклинаний, ударов и мобов, жжение, лечение,
# щиты), записано как «исходное число × HP_UNIT». Поменять HP_UNIT — всё вырастет разом, соотношения те же.
# Пуля — отдельно: её урон и прирост ещё × BULLET_SHARE (5/6 — пуля на шестую часть слабее остального: заклинания
# весят в 1,2 раза больше). Обе ручки читаются при загрузке конфига: в лаборатории (tools/lab.py) их не
# подменить — там крутят сами константы.
HP_UNIT = 3
BULLET_SHARE = 5 / 6

MONEY_DROP = 15                  # деньги за добитого моба (× money_mult тира) — сразу добившему
SHOP_RADIUS = unit(18)        # радиус постройки
SHOP_REACH = 45               # магазин доступен, пока между краем мага и краем постройки не больше этого, пикс
# Экспериментальный баланс магазина: обычный предмет — после двух первых мобов.
ITEM_PRICES = { 'mana': 15,                 # банка маны (MANA_FLASK) — в нейтральных магазинах
 'heal_potion': 25,          # банка лечения (POTIONS) — в магазине базы, стопкой в ячейке
 'mana_potion': 20,          # банка маны (POTIONS) — там же
 'charges': 15,              # заряды посоха (AMMO_PACK) — в нейтральном магазине, после старта
 'triple': 20,
 'shrink': 20,
 'speed': 20,
 'wall': 20,
 'rapid': 20,
 'slowfoe': 20,
 'splash': 20,
 'vampirism': 35,
 'blackhole': 45,
 'poison_flask': 40,         # «Склянка с ядом» Тьмы
 'rewind': 40,
 'manadrain': 30,
 'fastshots': 20,
 'shield': 20,
 'heal': 20,
 'clones': 40,
 'wavy': 20,
 'clearfoe': 20,
 'cleanse': 20,
 'mobpeace': 20,
 'invisible': 30,
 'mobswap': 40,
 'beam': 20,
 'icewalk': 20,
 'trees': 25,
 'lasso': 45,
 'zombies': 30,
 'bear': 35,
 'immune': 20,
 'sentries': 35,
 'firering': 45,
 'landswap': 20,
 'firmground': 20,
 'speedsteal': 20,
 'quake': 20,
 'foe_grow': 20,
 'foe_freeze': 20,
 'foe_nofire': 20,
 'foe_invert': 20,
 'foe_noitems': 30,
 'watertrio': 30,
 'acidrain': 40,
 'avatar': 40,
 'evasion': 25,
 'foe_slow': 20,
 'hex': 30,
 'ratesteal': 35,
 'shadowstep': 35,
 'whirlpool': 40,
 'napalm': 35,
 'wolf': 40,
 'cloud': 40,
 'bloodrage': 40,
 'ash': 40,
 'firewings': 35,
 'heat': 35,
 'explosive': 30,
 'smoke': 30,
 'mine': 30,
 'rocket': 35,
 'burnstrip': 30,
 'lens': 35,
 'scorch': 30,
 'flash': 25,
 'heal_mobs': 30,
 'holy_ground': 35,
 'blessing': 30,
 'redemption': 40,
 'seal_shop': 30,
 'dome': 35,
 'guard_aura': 35,
 'oath': 30,
 'wrath': 35,
 'judgement': 30,
 'blessed_blade': 35,
 'trial': 40,
 'teleport': 30,
 'shopsteal': 35,
 'overclock': 30,
 'gust': 30,
 'homing': 35,
 'chain': 35,
 'static': 30,
 'tornado': 35,
 'airpit': 30,
 'bulletvortex': 35,
 'updraft': 30,
 'fog': 35,
 'haze': 30,
 'mirage': 35,
 'cloudwall': 35,
 'regen': 35,
 'wave': 35,
 'ebb': 30,
 'anchor': 35,
 'tentacle': 35,
 'pressure': 30,
 'dive': 40,
 'spellsteal': 40,
 'backstab': 35,
 'damage_steal': 35,
 'bone_cage': 30,
 'raise_mob': 35,
 'harvest': 40,
 'evil_eye': 35,
 'mark': 30,
 'cauldron': 30,
 'biome_wall': 35,
 'thorns': 30,
 'shards': 30,
 'druze': 40,
 'hawk': 35,
 'pelts': 30,
 'alpha': 40,
 'walls': 30,
 'boots': 20,
 'armor': 20,
 'gun': 20,
 'sword': 20}
FOE_LAND_DPS = 2                 # на чужой земле — столько ударов в секунду (по LAND_DAMAGE жизней)
LAND_DAMAGE = 2 * HP_UNIT        # жизней за удар чужой земли, арены и огненной стены
MOBLAND_DPS = 0.05               # земля мобов: доля запаса жизней мага в секунду (на любом уровне)
MOBLAND_GROW = 0.05              # …и на столько больше за каждую минуту
MOBLAND_GROW_AT = 900.0          # …начиная с этой секунды партии
MOBLAND_TICK = 0.5               # …отнимает раз в столько секунд
SHOP_POS = (22, 24)              # магазин синего: от левого верхнего угла поля — в самом углу, за фонтаном; красного — поворот
ARENA_DPS = 0                    # в арене мобов земля не жжёт (было 1)
LAND_BURN_TIME = 8.0             # «Жжение земли» (кнопка): столько секунд своя земля жжёт врагов и мобов
LAND_BURN_COOLDOWN = 30.0        # …потом перезарядка
LAND_BURN_REGEN = 0             # …а своих на ней лечит: жизней в секунду; None — столько же, сколько жжёт чужих (FOE_LAND_DPS × LAND_DAMAGE)
MOB_BURN_HIT_AGGRO = 3.0         # моб, горящий на чужой земле, уходит домой — если его не били так долго
FOE_LAND_SLOW = 0.6              # на чужой земле маг идёт медленнее (множитель скорости)
ARENA_SLOW = 0.6                 # в арене мобов — тоже
# «Луч света» — артефакт только героя Свет
BEAM_LENGTH = 260                # длина летящего луча, пикс
BEAM_WIDTH = 12                  # толщина (попадание — по ней)
BEAM_SPEED = 900                 # скорость полёта, пикс/сек (пуля — 520)
BEAM_DAMAGE = 8 * HP_UNIT        # урон луча: каждому, кого коснулся, — один раз за луч
HERO_FADE = 0.8                  # стена деревьев исчезает столько секунд — от мага к концу
# «Ледяная тропа» (Холод)
ICE_STEP = 14                    # кусок следа каждые столько пикселей пути
ICE_R = 22                       # радиус куска следа
ICE_LIFE = 6.0                   # кусок следа тает через столько секунд
# «Стена деревьев» (Природа)
TREE_LENGTH = 750                # длина стены, пикс
TREE_W = 26                      # толщина
TREE_SPEED = 2000                # как быстро вырастает, пикс/сек
TREE_TIME = 8.0                  # сколько стоит
# Сквозь стену можно пройти (пули она держит), но вражеский маг в ней еле ползёт и колется: проход насквозь стоит
# TREE_CROSS его максимальных жизней, если его уровень — TREE_RANK_LEVEL[ранг стены - 1] (стена I — маг 1-го,
# стена V — маг 25-го; маг слабее — больнее, сильнее — легче). Свои проходят свободно.
TREE_SLOW = 0.1                  # скорость в стене — такая доля обычной
TREE_CROSS = 0.8                 # доля жизней за проход насквозь (маг «своего» уровня, без ботинок)
TREE_RANK_LEVEL = (1, 7, 13, 19, 25)
# «Огненное лассо» (Огонь)
LASSO_SPEED = 450                # тянет к Огню быстрее, чем маг бегает (300): бег прочь только замедляет
# артефакт героя -> герой: выпадает только из мобов, добитых этим героем (подобрать может любой)
# «Восставшие мертвецы» (Тьма)
ZOMBIE_RADIUS = 140              # радиус оживления (ближний удар достаёт ~64)
ZOMBIE_MAX = 2                   # сколько мобов за раз становятся зомби
ZOMBIE_TIME = 40.0               # сколько живёт зомби
HIT_SHOW = 0.4                   # сколько секунд видна вспышка попадания пули (только картинка)
DEFLECT_FX = 0.9                 # «Дубовая кора»: столько летит и отскакивает заклинание соперника (только картинка)
PEACE_FX = 1.4                   # «Мир с мобами»: сколько над успокоенным мобом виден белый флажок
MOBSWAP_FX = 1.2                 # «Мобы на соперника»: сколько видна анимация на перенаправленном мобе
ZOMBIE_GUARD_R = 200            # зомби, посланный в пустое место, бросается на всех в этом радиусе от точки
ZOMBIE_RISE = 0.9                # сколько зомби встаёт (анимация превращения) — стоит и не бьёт
ZOMBIE_LEASH = 280               # радиус зомби вокруг хозяина: бьют злых на него мобов в нём и не уходят дальше;
                                 # не меньше дальности дальнобойного моба (MOB_RANGE) — стреляющих в хозяина достают
# «Медведь» (Природа)
BEAR_HP_SHARE = 1.3              # жизни медведя — столько максимальных жизней мага (после — прежние жизни мага)
BEAR_SIZE = 1.6                  # во сколько раз больше мага
BEAR_SPEED = 1.25                # во сколько раз быстрее мага
HEX_RANGE = 380                  # «Страх» (Тьма): цель — маг под курсором, не дальше этого, пикс (дальше — не колдуется)
JUDGEMENT_RANGE = 380            # «Суд» (Свет): то же
QUAKE_RANGE = 380                # «Толчки» (Земля): то же
SPEEDSTEAL_RANGE = 380           # «Кража скорости» (Земля): то же
FREEZE_RANGE = 380               # «Заморозка»: одна цель под курсором (маг, двойник или моб) — не дальше этого от мага, пикс
FREEZE_BREAK_DAMAGE = 8 * HP_UNIT # заморозка спадает, когда замороженный получил столько урона от попаданий
LIVES = 1                        # 1×1: жизней у игрока; после гибели — пауза и выбор нового героя (1 — до первой гибели)
SELL_SHARE = 0.6                 # гибель с запасом жизней: артефакты и снаряжение продаются за такую долю цены
DEATH_BONUS = 10                 # …и погибшему ещё столько денег
TEAM_LIVES = 5                   # 2×2: возрождений у команды
RESPAWN_TIME = 3.0               # 2×2: погибший появляется на своей земле через столько секунд
BULLET_WALL_BOUNCES = 2          # луч Света отскакивает от стенок поля не больше стольких раз
BULLET_RANGE = 450               # путь пули, пикс; зеркало начинает путь заново
BULLET_WALL_BOUNCE = True        # пуля отскакивает от стенок поля (False — гаснет о стенку)
BULLET_SPLASH = 0                # радиус сплеша пули, пикс (0 — без сплеша); у героя — HERO_STATS
# характеристики героев: герой -> {характеристика: число}; чего нет — общая константа (duel/heroes.py STATS)
# опыт и уровни: опыт — за убитых мобов (по тиру); уровень растит характеристики героя на прирост за уровень
XP_MOB = {"weak": 1, "medium": 2, "strong": 4}
# 25 уровней: активный фармер — ~10-й к 4-й минуте, 25-й — минут за 10 (только в очень долгих партиях).
# Разница в 10 уровней — решающий перевес (жизни ×1,5–2 и урон ×1,5–2 одновременно)
XP_LEVELS = (0, 9, 18, 29, 40, 52, 65, 79, 94, 110, 126, 144, 162, 181, 201, 222, 244, 267, 290, 315, 340, 366, 393, 421, 450)
GROWTH = {"hp": 5 * HP_UNIT, "speed": 1.5, "damage": 0.35 * HP_UNIT * BULLET_SHARE, "melee_damage": 0.5 * HP_UNIT, "mana": 10}   # прирост за уровень у всех героев
LAND_IMMUNE_LEVEL = 25           # жжение и замедление чужой земли слабеют с уровнем: на 1-м — полностью, на этом — нет
                                 # совсем (на 15-м — ~40 %: терпимо)
HERO_GROWTH = {h: {} for h in (
    "fire", "phoenix", "bomber", "sun", "light", "priest", "warden", "paladin",
    "wind", "storm", "tornado", "mist", "frost", "water", "tide", "abyss",
    "dark", "shadow", "necro", "witch", "earth", "nature", "crystal", "beastmaster",
)}
HERO_GROWTH["phoenix"] = {"hp": 5 * HP_UNIT, "damage": 0.4 * HP_UNIT * BULLET_SHARE}
# Стиль основной атаки (ЛКМ; openspec hero-attack-styles): "bullet" — одиночная пуля, "ray" — непрерывный луч,
# "shotgun" — картечь. Герою без своего "attack" в HERO_STATS — ATTACK_STYLE.
ATTACK_STYLE = "bullet"
RAY_RANGE = 270                  # луч Света: дальность, пикс (его "range")
RAY_DPS = 10.0                   # урон луча в секунду (при уроне героя BULLET_DAMAGE; растёт вместе с уроном)
RAY_AMMO_EVERY = 0.7             # патрон — за каждые столько секунд луча
SHOTGUN_PELLETS = 6              # картечь Воды: дробинок за выстрел (один патрон)
SHOTGUN_SPREAD = 0.52            # ширина веера, рад (~30°), дробинки — равномерно, без случайности
SHOTGUN_RANGE = 200              # путь дробинки, пикс (её "range")
SHOTGUN_DAMAGE = 2               # урон дробинки (её "damage")
SHOTGUN_SHOT_CD = 0.7            # пауза между выстрелами картечью, с (стиль без героя — ставят тесты)
BOUNCE_COUNT = 3                 # камень Земли: целей за выстрел (первая и прыжки)
BOUNCE_R = 220                   # прыжок — к ближайшему видимому врагу не дальше, пикс
BOUNCE_FALLOFF = 0.25            # урон каждого прыжка меньше прошлого на эту долю
OWN_LAND_CALM_MULT = 3.0         # восстановление вне боя на своей земле — во столько раз быстрее (арена и приключение)
OWN_LAND_SPEED = 1.15            # приключение: на своей земле маг бегает быстрее во столько раз
SCENE_RAY_HOLD = 0.4             # сцены и ролики: «fire» у луча Света — держать атаку столько секунд
PUSH_DIST = 70                   # серп Воздуха отбрасывает цель от мага на столько, пикс
HERO_STATS = {h: {} for h in HERO_GROWTH}
HERO_STATS.update({
    "light": {"attack": "ray", "range": RAY_RANGE},
    "frost": {"attack": "spear"},
    "earth": {"attack": "bounce"},
    "dark": {"attack": "toxin"},          # урон попадания — TOXIN_HIT (ниже, после BULLET_DAMAGE)
    "phoenix": {"hp": 24 * HP_UNIT},
    "bomber": {"splash": 40, "shot_cd": 0.45},
    "sun": {"range": 540},
    "tide": {"hp": 36 * HP_UNIT, "speed": 118},
    "abyss": {"melee_range": 30},
    "crystal": {"hp": 38 * HP_UNIT, "speed": 112},
    "beastmaster": {"ammo": 16},
    "priest": {"hp": 34 * HP_UNIT, "speed": 120},
    "warden": {"hp": 40 * HP_UNIT, "speed": 110, "range": 360},
    "paladin": {"hp": 40 * HP_UNIT, "melee_damage": 6 * HP_UNIT, "melee_range": 30, "range": 270},
    "shadow": {"hp": 24 * HP_UNIT, "speed": 145, "melee_damage": 6 * HP_UNIT},
    "necro": {"ammo": 24},
    "witch": {"range": 405},
    "wind": {"attack": "push", "speed": 150},
    "storm": {"range": 585, "shot_cd": 0.4},
    "tornado": {"hp": 32 * HP_UNIT},
    "mist": {"hp": 28 * HP_UNIT, "speed": 135},
})
BEAR_REACH = 45                  # на сколько дальше ближний удар, пикс
BEAR_MELEE_DAMAGE = 6 * HP_UNIT  # сила ближнего удара медведя
# «Огненный круг» (Огонь)
FIRE_RING_R = 140                # радиус кольца, пикс (с рангом — теснее, см. CAST_RANKS)
FIRE_RING_RANGE = 380            # кольцо ставится на ближайшего героя (соперник или его двойник) не дальше этого
LASSO_R = 60                     # радиус области, куда падает «Огненное лассо» (меньше кольца)
LASSO_RANGE = FIRE_RING_RANGE    # лассо бросается так же далеко, как ставится огненный круг

# «Вода» (водяной герой)
WATER_R = 55                     # радиус лужи после водяного выстрела
WATER_TIME = 8.0                 # сколько стоит лужа
WATER_DPS = 3                    # ударов в секунду врагу на луже (каждый — LAND_DAMAGE)
WATER_SHOTS = 3                  # сколько следующих выстрелов оставляют лужи
WATER_RANGE = 650                # дальность водяного выстрела (лужа не улетает за курсор)
WATER_CAST_CD = 0.22             # пауза между водяными выстрелами (не тратит патроны)
ACID_R = 90                      # радиус кислотного дождя
ACID_RANGE = FIRE_RING_RANGE     # дальность каста
ACID_DAMAGE = 2 * HP_UNIT        # урон за тик всем в области
ACID_TIME = 5.0                  # сколько стоит кислотное облако
ACID_TICK = 0.8                  # как часто капает кислота
HEX_TAKEN = 1.5                    # «Порча»: получаемый урон ×1.5
MISS_CHANCE = 0.5                # «Промахи»: шанс, что дальнее попадание не нанесёт урон
WATER_SLOW = 0.40                # «Замедление»: на сколько процентов медленнее (0.40 — на 40 %)
FIRE_RING_TIME = 6.0             # сколько горит
FIRE_RING_HEAT = 25              # ближе этого к стене — жжёт, пикс
FIRE_RING_DPS = 4                # ударов в секунду у стены (по LAND_DAMAGE жизней)
# «Лесные стражи» (Природа)
SENTRY_COUNT = 3                 # сколько деревьев-стрелков
SENTRY_TIME = 12.0               # сколько стоят
SENTRY_RANGE = 320               # стреляют, если соперник не дальше, пикс (семя летит на 20 дальше)
SENTRY_EVERY = 0.8               # пауза между выстрелами, сек
SENTRY_HP = 5                    # сколько попаданий держит трент: любое (пуля, удар) — минус одно, сила не важна
SENTRY_R = unit(20)              # размер дерева, пикс
SENTRY_PLACE_RANGE = 700         # докуда природный может поставить стража
CLOUD_RANGE = 450                # «Грозовая туча»: встаёт под курсор, не дальше (дальше — на границе к курсору)
# Призывы (общий набор поведений)
SUMMON_R = unit(16)
SUMMON_HP = 8 * HP_UNIT
SUMMON_TIME = 10.0
SUMMON_SPEED = 150
SUMMON_DAMAGE = 3 * HP_UNIT
SUMMON_RANGE = 300
SUMMON_EVERY = 1.2
WALL_PACK_COUNT = 4
WALL_PACK_HP = 24 * HP_UNIT
WALL_PACK_TIME = 60.0
SUMMONS = {
    "wolf": {"hp": 8, "time": 10.0, "speed": 160, "damage": 3, "range": 150, "every": 1.0, "behavior": "chase"},
    "cloud": {"hp": 6, "time": 8.0, "speed": 0, "damage": 2, "range": 300, "every": 1.2, "behavior": "turret"},
    "mine": {"hp": 1, "time": 25.0, "speed": 0, "damage": 8, "range": 45, "every": 1.0, "behavior": "mine"},
    "hawk": {"hp": 1, "time": 12.0, "speed": 0, "damage": 0, "range": 0, "every": 1.5, "behavior": "hawk",
             "flying": True},     # «Ястреб» Ветра: неуязвим, бьёт молнией (числа — HAWK_*)
    "tornado": {"hp": 10, "time": 8.0, "speed": 90, "damage": 2, "range": 40, "every": 1.0, "behavior": "chase"},
    "tentacle": {"hp": 8, "time": 6.0, "speed": 0, "damage": 2, "range": 50, "every": 1.0, "behavior": "block"},
    "druze": {"hp": 10, "time": 10.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    "zombie": {"hp": 5, "time": 8.0, "speed": 100, "damage": 2, "range": 40, "every": 1.0, "behavior": "chase"},
    "dome": {"hp": 20, "time": 8.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    "cloudwall": {"hp": 12, "time": 8.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    "biome": {"hp": 30, "time": 12.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    # «Ледяной аватар» Мороза: ледяная копия мага стреляет; hp — попаданий (любое — минус одно, как у трента)
    "avatar": {"hp": 4, "time": 7.0, "speed": 0, "damage": 2 * HP_UNIT, "range": 300, "every": 0.9,
               "behavior": "turret", "hits": True},
}
AVATAR_RANGE = 300               # «Ледяной аватар»: докуда ставится (короче телепорта); второй каст — прыжок в него
HERO_SHOP_SIZE = 4
PULL_RADIUS = 170               # «Водоворот»: воронка в точке у курсора — радиус, пикс
PULL_FORCE = 170                # …тянет всех (магов-врагов и мобов) к центру на столько пикс за PULL_TIME
WHIRL_RANGE = 450               # …дальность точки от мага
PULL_TIME = 0.8
NAPALM_RADIUS = 300
NAPALM_DAMAGE = 8 * HP_UNIT
DASH_DISTANCE = 180
TELEPORT_DIST = 360              # «Телепорт»: перенос по прицелу на столько, пикс

# Касты с зарядами: применяются подряд без пауз, пока есть заряды; каждый потраченный заряд возвращается
# сам через CHARGE_COOLDOWN секунд (у каждого — свой отсчёт). Зарядов нет — каст ждёт ближайший.
CHARGE_ITEMS = {"watertrio": WATER_SHOTS, "sentries": SENTRY_COUNT, "walls": WALL_PACK_COUNT,
                # касты, у которых ранг даёт заряды (CAST_RANKS "CHARGE_ITEMS.каст"); на ранге I — один заряд
                "teleport": 1, "rocket": 1, "trial": 1, "wall": 1, "rewind": 1, "firewings": 1, "poison_flask": 1}
CHARGE_COOLDOWN = {"watertrio": 6.0, "sentries": 15.0, "walls": 10.0,
                   # заряд копится столько, сколько у каста была перезарядка
                   "teleport": 5.0, "rocket": 4.0, "trial": 5.0, "wall": 4.0, "rewind": 18.0, "firewings": 4.8}
# Уровни артефактов 1..4: чем выше, тем реже и только из толстых мобов
ITEM_LEVEL = {
    "bear": 4, "firering": 4,
    "lasso": 4, "zombies": 3, "icewalk": 3, "sentries": 3, "trees": 3, "immune": 3, "clones": 3,
    "foe_freeze": 2, "shield": 2, "slowfoe": 2, "splash": 2,
    "rapid": 2, "mobswap": 2, "wall": 2, "beam": 2, "invisible": 2,
    "landswap": 4, "quake": 3, "speedsteal": 2, "firmground": 2,
    "watertrio": 3, "acidrain": 4, "avatar": 4, "evasion": 2, "foe_slow": 2,
    "hex": 2, "ratesteal": 3, "shadowstep": 4, "whirlpool": 3, "napalm": 3, "wolf": 3, "cloud": 4,
    "bloodrage": 4,
    "ash": 4,
    "firewings": 3,
    "heat": 3,
    "explosive": 2,
    "mine": 2,
    "rocket": 3,
    "burnstrip": 2,
    "lens": 3,
    "scorch": 2,
    "heal_mobs": 2,
    "holy_ground": 3,
    "blessing": 2,
    "redemption": 4,
    "seal_shop": 2,
    "dome": 3,
    "guard_aura": 3,
    "oath": 2,
    "wrath": 3,
    "judgement": 2,
    "blessed_blade": 3,
    "trial": 4,
    "teleport": 2,
    "shopsteal": 3,
    "overclock": 2,
    "gust": 2,
    "homing": 3,
    "chain": 3,
    "static": 2,
    "tornado": 3,
    "airpit": 2,
    "bulletvortex": 3,
    "updraft": 2,
    "fog": 3,
    "haze": 2,
    "mirage": 3,
    "cloudwall": 3,
    "regen": 3,
    "wave": 3,
    "ebb": 2,
    "anchor": 3,
    "tentacle": 3,
    "pressure": 2,
    "dive": 4,
    "spellsteal": 4,
    "backstab": 3,
    "damage_steal": 3,
    "bone_cage": 3,
    "vampirism": 2,
    "blackhole": 4,
    "poison_flask": 1,
    "rewind": 3,
    "manadrain": 2,
    "raise_mob": 3,
    "harvest": 4,
    "evil_eye": 3,
    "mark": 2,
    "cauldron": 2,
    "biome_wall": 3,
    "thorns": 2,
    "shards": 2,
    "druze": 4,
    "hawk": 3,
    "pelts": 2,
    "alpha": 4,
}                                # остальные — уровень 1
ITEM_HERO_LEVEL = {1: 1, 2: 3, 3: 5, 4: 7}           # купить артефакт уровня N может герой не ниже этого уровня
LEVEL_WEIGHT = {1: 1.0, 2: 0.7, 3: 0.4, 4: 0.2}      # относительная частота выпадения
LEVEL_MIN_MOB_HP = {1: 0, 2: 0, 3: 10 * HP_UNIT, 4: 12 * HP_UNIT}         # из моба с меньшим запасом жизней — не выпадает
# артефакт -> герой: выпадает только ему (подобрать может любой)
HERO_ONLY_ITEMS = {"smoke": "fire", "beam": "light", "clearfoe": "light", "mobpeace": "light", "invisible": "light",
                   "icewalk": "frost", "foe_freeze": "frost", "shield": "frost", "slowfoe": "frost", "splash": "frost",
                   "trees": "nature", "bear": "nature", "immune": "nature", "sentries": "nature",
                   "lasso": "fire", "firering": "fire", "triple": "fire", "rapid": "fire",
                   "zombies": "dark", "mobswap": "dark", "vampirism": "dark", "blackhole": "dark", "poison_flask": "dark", "rewind": "frost", "manadrain": "earth", "clones": "dark", "wall": "dark",
                   "landswap": "earth", "firmground": "earth", "speedsteal": "earth", "quake": "earth",
                   "watertrio": "water", "acidrain": "water", "avatar": "water", "evasion": "water", "foe_slow": "water",
                   "hex": "witch", "ratesteal": "shadow", "shadowstep": "shadow", "whirlpool": "tide",
                   "napalm": "bomber", "wolf": "beastmaster", "cloud": "storm",
                   "bloodrage": "phoenix", "ash": "phoenix", "firewings": "phoenix", "heat": "phoenix", "explosive": "bomber", "mine": "bomber", "rocket": "bomber", "burnstrip": "sun", "lens": "sun", "scorch": "sun", "flash": "sun", "heal_mobs": "priest", "holy_ground": "priest", "blessing": "priest", "redemption": "priest", "seal_shop": "warden", "dome": "warden", "guard_aura": "warden", "oath": "warden", "wrath": "paladin", "judgement": "paladin", "blessed_blade": "paladin", "trial": "paladin", "teleport": "wind", "shopsteal": "wind", "overclock": "wind", "gust": "wind", "homing": "storm", "chain": "storm", "static": "storm", "tornado": "tornado", "airpit": "tornado", "bulletvortex": "tornado", "updraft": "tornado", "fog": "mist", "haze": "mist", "mirage": "mist", "cloudwall": "mist", "regen": "tide", "wave": "tide", "ebb": "tide", "anchor": "abyss", "tentacle": "abyss", "pressure": "abyss", "dive": "abyss", "spellsteal": "shadow", "backstab": "shadow", "damage_steal": "necro", "bone_cage": "necro", "raise_mob": "necro", "harvest": "necro", "evil_eye": "witch", "mark": "witch", "cauldron": "witch", "biome_wall": "crystal", "thorns": "crystal", "shards": "crystal", "druze": "crystal", "hawk": "beastmaster", "pelts": "beastmaster", "alpha": "beastmaster"}



# Герои: только вид (правила у всех одинаковые). Сторона поля — blue (слева) / red (справа).
#   цвет интерфейса и пуль, спрайт мага, фон земли, у какой стороны картинки фона кромка к середине
HEROES = (
    # по фракциям по кругу: Огонь, Свет, Воздух, Вода, Тьма, Земля; основатель — первым
    "fire", "phoenix", "bomber", "sun",
    "light", "priest", "warden", "paladin",
    "wind", "storm", "tornado", "mist",
    "frost", "water", "tide", "abyss",
    "dark", "shadow", "necro", "witch",
    "earth", "nature", "crystal", "beastmaster",
)
DEFAULT_HERO = {"blue": "frost", "red": "fire"}      # с кого начинается выбор у каждой стороны
BASE_RADIUS = unit(18)
BASE_SPEED = 126                 # пикс/сек — медленнее мобов (MOB_SPEED); в ботинках — быстрее
BULLET_SPEED = 460
BULLET_R = unit(5)
SHOT_COOLDOWN = 0.35             # минимальная пауза между выстрелами; автомат — минус GEAR_FIRE за стак
MAX_HP = 30 * HP_UNIT            # жизней в начале партии
COUNTDOWN = 3.0                  # отсчёт 3 – 2 – 1 перед каждой партией, сек (0 — без отсчёта)
TEST_HP = 1000                   # жизни в тестовом режиме
HEAL_AMOUNT = 6 * HP_UNIT
# Улучшения оружия (веер, волна, скорострельность, сбивание) держатся WEAPON_TIME.
# Разных одновременно не больше WEAPON_MAX: новое вытесняет то, у которого меньше
# всего времени. Повтор того же — добавляет время, как у остальных эффектов.
WEAPON_TIME = 6.0                # сколько держится улучшение оружия, сек
WEAPON_MAX = 3

INVENTORY_SIZE = 4
TARGET_RADIUS = 70                # зона целевого артефакта: круг вокруг курсора (duel/items.py, ITEM_TARGETS)
CARRY_MAX = 4                    # артефактов при себе (ячейки + очередь) не больше — новый остаётся лежать (4 — без очереди)
QUEUE_SHOWN = 0                  # сколько следующих артефактов из очереди видно рядом с ячейками
ARTIFACT_R = unit(16)
ARTIFACT_LIFETIME = 20.0         # сколько лежит на земле, потом пропадает (рядом — таймер)
# Артефакты покупаются в боковом магазине; обычные артефакты на поле больше не выпадают.
# ARTIFACT_LIFETIME остаётся для артефактов, поставленных сценками и тестами.

START_AMMO = 40                  # зарядов посоха («патронов») у героя на старте партии, верхнего лимита нет
START_MONEY = 40                 # денег у мага в начале партии (до старта — купить и расставиться)
CHARGE_FX = 1.2                  # сколько светится посох, когда пришли заряды (только картинка)
AMMO_PACK = 20                   # патронов в пачке
AMMO_SPAWN = (6.0, 10.0)         # пачка раз в 6–10 с (в среднем 8 с ≈ 150 патронов в минуту)
AMMO_LIFETIME = 10.0             # сколько пачка лежит на поле
# Точки снабжения: на каждой нейтральной земле две отмеченные точки — патроны и мана. На верхней патроны ближе
# к синему, мана — к красному; на нижней наоборот (поворот на 180°). Взяли — через SUPPLY_EVERY с снова; за
# SUPPLY_WARN с до появления точка загорается (видно обоим). Дома — маленькая пачка у фонтана (только хозяину).
SUPPLY_AMMO = 40                 # патронов на нейтральной точке
SUPPLY_MANA_POTIONS = 1          # банок маны с нейтральной точки маны (в ячейку банок)
SUPPLY_EVERY = 15.0              # через сколько секунд после подбора точка снова даёт пачку
SUPPLY_FIRST = 8.0               # первая пачка — через столько секунд после старта
SUPPLY_WARN = 3.0                # за столько секунд до появления точка подсвечивается
SUPPLY_X = 165                   # точки: от середины поля на столько пикс влево и вправо (поле 1×1)
SUPPLY_Y = 0.5                   # и посередине между краем поля и арены (0 — у края, 1 — у арены)
FOUNTAIN_AMMO = 8                # маленькая пачка у своего фонтана
FOUNTAIN_AMMO_EVERY = 8.0        # раз в столько секунд после подбора
FOUNTAIN_MANA_REGEN = 6.0        # маны в секунду в своём фонтане

# Мобы приходят волнами в трёх виртуальных кольцах арены: внешнее — слабые, среднее —
# средние, внутреннее — сильные. У каждого кольца свои слоты спавна; пока моб стоит на слоте,
# слот занят, ушёл — место свободно. Интервал между волнами постоянный, после третьей минуты
# волна добавляет по одному мобу в каждое кольцо, пока кольца не заполнятся.
MOB_DELAY = 10.0                 # старт: первая волна через столько секунд; с ней маги получают заряды посоха,
                                 # до неё — ни зарядов, ни пачек, ни зарядов в магазине
MOB_EVERY = 25.0                 # интервал между волнами в начале партии
MOB_WARN = 5.0                   # за столько секунд до волны на её клетках мигает круг
# Натиск по времени партии: сначала редко, по одной клетке с лёгкими мобами; к концу — сразу несколько с тяжёлыми, и маги
# уже не успевают: победит тот, кто добьёт соперника раньше, чем мобы займут всё.
# (с какой секунды, интервал между волнами, клеток каждому магу, вид мобов, во сколько раз больше жизней, урона)
MOB_PACE = ((0.0, MOB_EVERY, 1, "weak", 1.0, 1.0),
            (180.0, 25.0, 1, "medium", 1.0, 1.0),
            (360.0, 20.0, 1, "strong", 1.0, 1.0),
            (540.0, 20.0, 2, "strong", 1.5, 1.3),
            (720.0, 15.0, 2, "strong", 2.5, 1.7),
            (900.0, 12.0, 2, "strong", 4.0, 2.3))
MOB_PACE_GROW = 0.5              # после последней строки мобы крепнут дальше: на такую долю за минуту
MOB_COUNT = 4                    # мобов в первой волне (все — слабые)
MOB_HP = 6 * HP_UNIT             # жизней у слабого моба (по умолчанию для Mob)
MOB_TIERS = {                    # жизни ×1,5 к прежним (6/12/18): моба с поводком можно кайтить
    "weak": {"hp": 9 * HP_UNIT, "damage": 1 * HP_UNIT, "money_mult": 0.5, "ring": "outer"},
    "medium": {"hp": 18 * HP_UNIT, "damage": 2 * HP_UNIT, "money_mult": 1.0, "ring": "outer"},
    "strong": {"hp": 27 * HP_UNIT, "damage": 3 * HP_UNIT, "money_mult": 2.0, "ring": "outer"},
}
# Лава и ловушки (openspec dungeon-look-and-hazards; duel/rules/hazards.py) — общие правила, пока только в приключении.
LAVA_DPS = 70                    # урон лавы в секунду (щит гасит); маг с полными жизнями не переживёт LAVA_KILL_TIME
LAVA_KILL_TIME = 2.0             # …столько секунд (проверка тестом: жизни любого героя / LAVA_DPS меньше)
LAVA_W = 56                      # ширина ручья лавы, пикс
TRAP_IDLE = 2.5                  # ловушка: покой, с
TRAP_WARN = 1.0                  # …предупреждение (видно и слышно), с
TRAP_HIT = 0.6                   # …удар (шипы торчат, полоса горит), с
SPIKES_R = 38                    # шипы: радиус
SPIKES_DAMAGE = 4 * HP_UNIT      # …урон стоящим на них в начале удара
FIRE_STRIP_W = 34                # огненная полоса: ширина
FIRE_STRIP_DPS = 24              # …урон в секунду, пока горит
TURRET_EVERY = 1.6               # турель на стене: выстрел раз в столько секунд (последние TRAP_WARN — предупреждение)
TURRET_HP = 15 * HP_UNIT         # …прочность (ломается пулями и ударами)
TURRET_R = 16                    # …радиус
TURRET_RANGE = 480               # …стреляет в видимого мага не дальше
TURRET_DAMAGE = 2 * HP_UNIT      # …урон снаряда
# Темнота (приключение): что видно игроку — только освещённое (duel/snapshot.py _sight).
SELF_LIGHT_R = 230               # свой свет мага
TORCH_LIGHT_R = 250              # факел
LAVA_LIGHT_R = 150               # лава (от любой точки ручья)
SHOT_LIGHT_R = 140               # вспышка выстрела (и мага, и моба, и турели)…
SHOT_LIGHT_TIME = 0.6            # …горит столько, с
LIGHT_GRID = 40                  # шаг сетки освещённости статичными светами, пикс (считается раз на уровень)

# Боссы (openspec adventure-big-level-boss): моб тира "boss" с полем boss = ключ таблицы. speed — множитель
# скорости моба, sprite — лист вида (заглушка), tint — тон, powers — суперсилы (duel/rules/bosses.py BOSS_POWERS).
BOSSES = {
    "charger": {"hp": 120 * HP_UNIT, "radius": 30, "speed": 0.9, "damage": 4 * HP_UNIT, "reward": 60, "xp": 12,
                "sprite": "mob_strong_melee", "tint": "#d27864", "powers": ("dash",)},
}
BOSS_RALLY_R = 420               # злой босс зовёт мобов без цели в таком радиусе (сквозь стены) на свою цель
CHARGER_DASH_R = 340             # Таран: начинает рывок, если цель ближе,
CHARGER_DASH_CD = 4.0            # …не чаще, с
CHARGER_DASH_WINDUP = 0.8        # замах: стоит столько, потом запоминает, где маг, и бежит туда
CHARGER_DASH_SPEED = 560         # скорость рывка, пикс/с
CHARGER_DASH_TIME = 0.75         # бежит не дольше, с (упёрся в препятствие — раньше)
CHARGER_DASH_DAMAGE = 7 * HP_UNIT   # урон касанием — раз за рывок (щит гасит)
CHARGER_KNOCK = 90               # отброс сбитого мага, пикс
MOB_RING_SLOTS = {"outer": 10, "middle": 0, "inner": 0}    # 1×1; в 2×2 умножается на 1.5
# Пока мобы — только на внешнем кольце (все тиры делят его 10 мест); среднее и внутреннее пустые.
MOB_TOTAL_SLOTS = sum(MOB_RING_SLOTS.values())
MOB_MAX = MOB_TOTAL_SLOTS         # больше мобов на поле не бывает
MOB_MAX_HP = 27 * HP_UNIT         # больше жизней у моба не бывает
MOB_RING_RADIUS = {"outer": 0.64, "middle": 0.50, "inner": 0.263}   # доля ARENA_R
# Состав волн: (слабые, средние, сильные). После последней волны +1 в каждое кольцо за волну.
MOB_WAVE_PLAN = (
    (4, 0, 0), (6, 0, 0), (4, 2, 0), (2, 4, 0), (1, 5, 0), (1, 4, 1),
    (1, 3, 2), (1, 3, 3), (1, 2, 4), (1, 4, 5), (2, 5, 6), (3, 7, 6), (3, 7, 6),
)
MOB_RADIUS = unit(16)
MOB_SLOT_CLEAR = MOB_RADIUS * 2 + 6   # ближе этого к слоту моб считается стоящим на нём
MOB_SPEED = 115                  # пикс/сек, когда идёт на обидчика (маг 120, в ботинках 140)
MOB_DAMAGE = 1 * HP_UNIT         # урон при касании и снарядом (крипы — урон не удвоен)
BULLET_DAMAGE = round(2 * HP_UNIT * BULLET_SHARE)   # урон пули мага (и двойника) — всем: магам, мобам, деревьям (колонны отражают пулю)
SENTRY_DAMAGE = round(2.5 * HP_UNIT)   # урон камня лесного стража (заклинание Природы, не крип)
MOB_HIT_COOLDOWN = 1.0           # пока касается — бьёт раз в столько секунд
MOB_WINDUP = 0.1                 # замах ближнего моба перед ударом, сек (отойти успевает только быстрый)
MOB_REACH_EXTRA = 26             # удар достаёт, если маг не дальше касания + столько пикселей (маг 22, с мечом 32)
MOB_SWING_TIME = 0.25            # сколько видна дуга удара
# Агр: у моба волны своё место (слот кольца) до самой смерти. Два радиуса: обзор (MOB_AGGRO_R, стрелок —
# MOB_AGGRO_R_RANGED) — увидел мага и злится; бой — цель, до которой моб достаёт (удар/выстрел + MOB_FIGHT_PAD / MOB_FIGHT_PAD_RANGED): пока
# она там, моб не отстаёт. Вышла — моб гонится, пока не надоест: MOB_AGGRO_TIME с без урона. Урон даёт агр не меньше
# терпения и не меньше времени бега до обидчика ((расстояние + MOB_CHASE_SLACK) / MOB_SPEED). Остыл — идёт домой
# (по дороге никого не замечает), стоя на месте восстанавливает MOB_HOME_REGEN жизней/с.
MOB_AGGRO_R = 60                 # лагерь злится, только когда зашёл на его землю
MOB_AGGRO_R_RANGED = 75
MOB_AGGRO_TIME = 12.0            # терпение погони, с
MOB_FIGHT_PAD = 8                # радиус боя мили — дальность удара + столько, пикс (маг быстрее моба на ~11 пикс/с)
MOB_FIGHT_PAD_RANGED = 0         # радиус боя стрелка — дальность выстрела + столько: дальше он не попадёт
MOB_CHASE_SLACK = 60             # агр от урона — время бега до обидчика + столько пикс
MOB_HOME_REGEN = 1.0 * HP_UNIT
# Поведения мобов (Mob.behavior): поправки к общим числам выше. Ключи: sight, sight_ranged — обзор; patience —
# терпение, с (None — бесконечное); fight_pad, fight_pad_ranged, chase_slack — как MOB_FIGHT_PAD, MOB_FIGHT_PAD_RANGED, MOB_CHASE_SLACK; leash — дальше этого
# от дома моб бросает цель (0 — без поводка). Новое поведение — новая строка.
MOB_BEHAVIORS = {
    "default": {},
}
# Дальнобойные мобы: каждый MOB_RANGED_EVERY-й моб волны. Злой дальнобойный подходит к цели
# на MOB_KEEP_DISTANCE от дальности и стреляет, когда цель не дальше MOB_RANGE.
MOB_RANGED_EVERY = 3
# Особенности мобов (вид моба — «тир_ближний|стрелок»; колобки и зомби — свои правила):
#   dash  — рывок к цели: раз в MOB_DASH_EVERY с, если цель в MOB_DASH_NEAR..MOB_DASH_FAR, MOB_DASH_TIME с бежит ×MOB_DASH_SPEED
#   burst — очередь: MOB_BURST снарядов подряд через MOB_BURST_GAP с
#   stun  — каждый MOB_STUN_EVERY-й попавший удар оглушает мага на MOB_STUN_TIME с; сам медленнее (×MOB_STRONG_SPEED)
#   slow  — снаряд замедляет мага: скорость −MOB_SLOW на MOB_SLOW_TIME с
MOB_TRAITS = {"medium_melee": "dash", "medium_ranged": "burst", "strong_melee": "stun", "strong_ranged": "slow"}
MOB_DASH_EVERY = 4.0
MOB_DASH_TIME = 0.35
MOB_DASH_SPEED = 3.0
MOB_DASH_NEAR = 70
MOB_DASH_FAR = 260
MOB_BURST = 2
MOB_BURST_GAP = 0.18
MOB_STUN_EVERY = 3
MOB_STUN_TIME = 0.5
MOB_STRONG_SPEED = 0.85
MOB_SLOW = 0.35
MOB_SLOW_TIME = 2.0
MOB_RANGED_HP = 0.6              # стрелок — хрупче ближнего того же тира (доля жизней)
# Лагерь колобков (катящиеся грязевые шары, лист mob_roll) — не с начала: с MOB_ROLL_FROM (третья ступень MOB_PACE,
# сильные мобы) каждой MOB_ROLL_EVERY-й волной вместо обычного:
# два маленьких (быстрые, бьют больно, но хрупкие) и красный — «крипер»:
# не бьёт, добегает до цели, раздувается и взрывается. Взрыв: урон магам рядом (не мобам) и капли яда в большом
# радиусе от имени того, кто его убил (или, если взорвался сам, — за кем гнался): мобы, на которых попал яд,
# злятся на этого мага сами (урон яда — от его имени); маги его соперника тоже травятся.
MOB_ROLL_FROM = 360.0            # колобки — с этой секунды партии (раньше — только обычные лагеря)
MOB_ROLL_EVERY = 2               # …и дальше каждая такая волна — лагеря колобков (0 — никогда)
MOB_BALL_HP = 0.6                # маленький колобок: жизней — доля от тира
MOB_BALL_DAMAGE = 1.5            # …урон — во столько раз больше
MOB_BALL_SPEED = 1.2             # …быстрее обычного моба во столько раз (маг 120, моб 115)
MOB_LEAP_RANGE = 80              # маленький колобок бьёт прыжком: прыгает, если до цели (край к краю) не дальше, пикс
MOB_LEAP_TIME = 0.45             # …прыжок туда и обратно, с (удар — на середине, в касании)
MOB_BALL_SIZE = 0.7              # …и меньше обычного моба во столько раз (радиус)
MOB_BOMB_HP = 1.5                # красный: жизней — во столько раз больше, чем у тира
MOB_BOMB_SIZE = 1.1              # …и во столько раз крупнее (радиус)
MOB_BOMB_TRIGGER = 80            # …до цели (край к краю) не дальше стольких пикс — поджигает фитиль
MOB_BOMB_FUSE = 0.9              # …фитиль: трясётся и раздувается, в конце прыгает в цель и взрывается при приземлении, с
MOB_BOMB_LEAP = 0.3              # …из них прыжок в цель, с (убили раньше — взрывается сразу)
MOB_BOMB_R = 90                  # взрыв: урон магам в этом радиусе, пикс
MOB_BOMB_DAMAGE = 3.0            # …урон — во столько раз больше урона тира
MOB_POISON_R = 260               # капли яда — в этом радиусе, пикс
MOB_POISON_TIME = 6.0            # …травят столько секунд
MOB_POISON_DPS = 0.3 * HP_UNIT   # …урон яда в секунду (очень слабый: важна злость, а не урон)
MOB_HOME_NEAR = 8                # моб «дома» (лечится), если от своего места не дальше, пикс
NAV_CELL = 12                    # клетка сетки обхода препятствий мобами, px
NAV_REPATH = 0.4                 # путь к сменившейся цели — пересчитывать не чаще, с
MOB_RANGE = 160                  # дальность выстрела и сколько пролетает снаряд, пикс
MOB_KITE_R = 110                 # стрелок держит дистанцию: маг ближе — отходит (к своему месту, а если оно в сторону
                                 # мага — прямо от мага), отстреливаясь
MOB_KITE_SPEED = 0.75            # …с такой долей своей скорости: маг (120) догоняет
# Колонны арены: четыре каменные колонны по диагоналям. Они не просыпаются и не нападают —
# остаются препятствиями, от которых отскакивают пули. (Имя GUARDIAN_* — историческое.)
GUARDIAN_RADIUS = unit(22)       # размер колонны (чуть больше моба)
GUARDIAN_POST = 0.6              # посты — на диагоналях арены, на такой доле радиуса от центра

# ------------------------------------------------------------------ препятствия (duel/rules/obstacles.py)
# Природа тел — битовая маска: препятствие держит природы из своего "blocks"; тело проходит сквозь
# препятствие, только если у него нет ни одной из них. Своих и чужих не различаем — одна физика для всех.
PHYSICAL = 1
ETHEREAL = 2
MISSILE = 4                      # пули и снаряды (ещё и PHYSICAL): «Стена деревьев» держит только их — тела проходят
BODY = 8                         # тела (маги, двойники, мобы, призывы; ещё и PHYSICAL): решётка держит только их
WALL_PACK_LEN = 56               # «Стенки»: длина стенки, пикс (встаёт поперёк прицела) — чуть шире мага
WALL_PACK_W = 18                 # …толщина
# Виды препятствий. shape: circle (r) / capsule (w — толщина, длина — у самого препятствия);
# blocks — какие природы держит; opaque — закрывает обзор (отдельно от blocks); hidden — не видно самого;
# bullet — что с пулей, если препятствие её держит: absorb (гаснет) / bounce (отскакивает);
# weaken — множитель урона пули, которую препятствие НЕ держит (кусты, туман), 1 — без ослабления;
# material — для MATERIAL_DAMAGE; hp — прочность (None — неразрушимое); time — сколько стоит (None — всегда);
# grow — как быстро вырастает в длину, пикс/с (None — сразу); fade — сколько секунд исчезает от начала к концу.
# Числа — именами констант (строками): лаборатория подменяет константы на лету, таблица их подхватит.
OBSTACLES = {
    "column": {"shape": "circle", "r": "GUARDIAN_RADIUS", "blocks": PHYSICAL, "opaque": True, "hidden": False,
               "bullet": "absorb", "weaken": 1.0, "material": "stone", "hp": None, "time": None,
               "grow": None, "fade": 0.0},
    "trees": {"shape": "capsule", "w": "TREE_W", "blocks": MISSILE, "opaque": True, "hidden": False,
              "bullet": "absorb", "weaken": 1.0, "material": "wood", "hp": None, "time": "TREE_TIME",
              "grow": "TREE_SPEED", "fade": "HERO_FADE"},
    "tree": {"shape": "circle", "r": "TREE_TRUNK_R", "blocks": PHYSICAL, "opaque": True, "hidden": False,
             "bullet": "absorb", "weaken": 1.0, "material": "wood", "hp": "TREE_HP", "time": None,
             "grow": None, "fade": 0.0},
    "rock": {"shape": "circle", "r": "ROCK_R", "blocks": PHYSICAL, "opaque": True, "hidden": False,
             "bullet": "bounce", "weaken": 1.0, "material": "stone", "hp": None, "time": None,
             "grow": None, "fade": 0.0},
    "maze_wall": {"shape": "capsule", "w": "ADVENTURE_WALL_W", "blocks": PHYSICAL, "opaque": True, "hidden": False,
                  "bullet": "absorb", "weaken": 1.0, "material": "stone", "hp": None, "time": None,
                  "grow": None, "fade": 0.0},
    "maze_brick": {"shape": "capsule", "w": "ADVENTURE_WALL_W", "blocks": PHYSICAL, "opaque": True, "hidden": False,
                   "bullet": "absorb", "weaken": 1.0, "material": "stone", "hp": None, "time": None,
                   "grow": None, "fade": 0.0},
    "maze_cracked": {"shape": "capsule", "w": "ADVENTURE_WALL_W", "blocks": PHYSICAL, "opaque": True, "hidden": False,
                     "bullet": "absorb", "weaken": 1.0, "material": "stone", "hp": "ADVENTURE_CRACKED_HP",
                     "time": None, "grow": None, "fade": 0.0},
    "maze_grate": {"shape": "capsule", "w": "ADVENTURE_GRATE_W", "blocks": BODY, "opaque": False, "hidden": False,
                   "bullet": "absorb", "weaken": 1.0, "material": "stone", "hp": None, "time": None,
                   "grow": None, "fade": 0.0},
    "turret": {"shape": "circle", "r": "TURRET_R", "blocks": PHYSICAL, "opaque": False, "hidden": False,
               "bullet": "absorb", "weaken": 1.0, "material": "stone", "hp": "TURRET_HP", "time": None,
               "grow": None, "fade": 0.0},
    "wall_block": {"shape": "capsule", "w": "WALL_PACK_W", "blocks": PHYSICAL, "opaque": True, "hidden": False,
                   "bullet": "absorb", "weaken": 1.0, "material": "stone", "hp": "WALL_PACK_HP",
                   "time": "WALL_PACK_TIME", "grow": None, "fade": 0.0},
}
# Лес: деревья и камни по фиксированному раскладу (duel/rules/forest.py, LAYOUT). Ствол — препятствие «tree»
# (держит всех и пули), рубится; срубленное отрастает из пня через TREE_REGROW. Камень — «rock», не рубится.
FOREST = True
TREE_TRUNK_R = unit(10)          # ствол
TREE_HP = 8 * HP_UNIT
TREE_REGROW = 20.0               # сек от пня до нового дерева
ROCK_R = 17                      # камень: не рубится, держит всех и пули
# Множитель урона по препятствию: (материал, вид урона) -> множитель; нет записи — 1.
# Виды урона: bullet — пули и снаряды, melee — ближний удар мага, mob — моб ломает препятствие.
MATERIAL_DAMAGE = {
    ("stone", "melee"): 0.25,    # ножом камень берётся плохо
}
MOB_POKE_RETREAT = 1.5           # стрелок после выстрела отходит до стольких дальностей, пока перезаряжается
MOB_KEEP_DISTANCE = 0.8          # где останавливается: доля дальности
MOB_SHOT_SPEED = 420             # скорость снаряда, пикс/сек (было 260: от него легко уходили)
MOB_SHOT_COOLDOWN = 2.0          # пауза между выстрелами, сек (маг — 0,35, стреляет чаще)
MOB_SHOT_R = unit(6)

# Ближний удар мага — только по мобам: всем, чей край не дальше MELEE_RANGE от края мага.
MELEE_DAMAGE = 4 * HP_UNIT
MELEE_RANGE = 22                 # пикс от края мага до края моба — меньше, чем у мобов; с мечом — больше
MELEE_COOLDOWN = 0.6             # сек между ударами
MELEE_FLASH = 0.25               # сколько виден взмах (анимация меча)
SHOT_FLASH = 0.1                 # сколько видны отдача и вспышка выстрела
WALK_FPS = 8                     # кадров шага в секунду

WALL_OFFSET = 110                # (прежнее) расстояние от игрока до стены
WALL_RANGE = 260                 # зеркало — заклинание на область: встаёт под курсором, не дальше этого от мага
WALL_MIN = 60                    # …и не ближе этого
WALL_H = 180                     # высота стены
WALL_W = 10                      # толщина стены
WALL_TIME = 8.0
POPUP_TIME = 1.5
COIN_POPUP_TIME = 0.9            # монета за добивание: взлетает с моба и тает

# Снаряжение — пассивные артефакты: своя ячейка у каждого, действует всю партию, повтор ничего не даёт.
# Выпадают только в арене мобов (и только они).
GEAR_ITEMS = ("boots", "armor", "gun", "sword")
# снаряжение складывается до GEAR_STACK раз; каждый стак прибавляет абсолютное значение
GEAR_STACK = 5
GEAR_SPEED = 11                  # ботинки: +11 пикс/с за стак (126 -> 137: уже быстрее мобов; 5 — 181)
GEAR_HP = 6 * HP_UNIT            # броня: +столько к запасу жизней за стак (и сразу столько же жизней)
GEAR_FIRE = 0.15                 # автомат: +15 % скорострельности за стак от исходной (5 стаков — +75 %)
GEAR_PRICES = (40, 60, 90, 130, 180)   # снаряжение: цена 1-го, 2-го … стака (каждый дороже); пусто — ITEM_PRICES
GEAR_LEVELS = (1, 5, 10, 15, 20)  # снаряжение (центральный магазин): с какого уровня героя продаётся 1-й, 2-й … стак
GEAR_SWORD_DAMAGE = 1 * HP_UNIT     # меч: +столько к урону удара за стак (начиная с GEAR_SWORD_FROM)
GEAR_SWORD_FROM = 1              # меч: начиная с этого стака каждый — ещё +GEAR_SWORD_DAMAGE к урону удара (1 — с первого)
GEAR_REACH = 8                   # меч: удар дальше на 8 px за стак (22 -> 30: уже дальше мобов; 5 — 62)
MIN_SHOT_COOLDOWN = 0.07         # быстрее этого не стреляет никто (автомат + скорострельность)
# эффекты на игроке: длительность
RAPID_FACTOR = 0.4               # пауза между выстрелами x0.4
SPEEDSTEAL = 0.15                # «Кража скорости»: соперник медленнее на 15 %, Земля быстрее на 15 %
QUAKE_PULSES = 3                 # «Толчки»: сколько раз соперник замирает
QUAKE_EVERY = 1.4                # через сколько секунд
QUAKE_STUN = 1.0                 # на сколько: ни ходить, ни стрелять, ни бить, ни применять артефакты
LANDSWAP_FADE = 0.6              # «Смена земель»: сколько секунд земли перетекают одна в другую (картинка)
SLOW_BULLET_FACTOR = 0.45        # «пули соперника замирают»: мобы, идущие на тебя, и их снаряды медленнее
STOP_BULLET_FACTOR = 0.0         # …а пули соперника стоят на месте
FAST_BULLET_FACTOR = 1.6         # «быстрые пули»: твои пули и мобы, идущие на соперника
SHIELD_GAP = 10                  # щит на столько пикселей шире шарика
EXPOSE_SHOT = 0.35               # невидимка выстрелил или ударил — столько секунд его видно (потом снова пропадает)
MOB_NOTICE = 1.0                # выстрел, удар, каст — мобы знают, где маг, столько секунд (где бы он ни был);
                                 # урон злит моба, только если обидчик виден или выдал себя не дольше этого назад,
                                 # и моб гонится, пока не потеряет его дольше этого (rules/mobs.py: mob_locates)
MOB_LOSE_TIME = 6.0              # цель не видна и не выдаёт себя столько секунд — моб её бросает (стоит на земле
                                 # его пачки — не бросает никогда: земля «чует»)
EXPOSE_CAST = 0.7                # невидимка применил артефакт — видно на время каста
REVEAL_TIME = 0.5                # сколько невидимка проявляется после конца невидимости (только картинка)
HEAL_FX = 1.2                    # сколько видна анимация лечения (только картинка)
DEATH_TIME = 0.5                 # погиб маг — через столько итог; погиб за это время и второй — ничья
SPIRIT_TIME = 1.6                # анимация гибели (дух улетает); надпись о победе — когда она кончилась
CLEANSE_FX = 1.0                 # сколько видна анимация очищения (только картинка)
CLEAR_FX = 0.45                  # «убрать пули соперника»: сколько видна волна (только картинка)
GEAR_FX = 0.5                    # снаряжение: вспышка при надевании (только картинка)
# большие заклинания трясут поле (как в ролике): артефакт -> (сила, пикселей; сколько секунд, затухает)
EPIC_SHAKE = {"firering": (7, 0.6), "bear": (6, 0.5), "zombies": (6, 0.6), "landswap": (8, 0.7),
              "trees": (5, 0.5), "quake": (6, 0.5), "sentries": (5, 0.4), "beam": (4, 0.35),
              "acidrain": (6, 0.5)}
SHIELD_FLASH = 0.25               # сколько видна рябь щита после погашенного удара (только картинка)
SHIELD_HP = 10 * HP_UNIT         # щит гасит столько урона (≈ 3 удара меча) или исчезает по времени
WAVE_AMP = (25, 55)              # размах волны пули, пикс (случайно для каждой пули)
WAVE_FREQ = (1.2, 2.4)           # частота волны, раз в секунду (случайно)

CLONE_COUNT = 2                  # сколько двойников даёт артефакт
MAX_CLONES = 4                   # максимум двойников у одного игрока
CLONE_SCATTER = 0.6               # двойники и маг стоят кучкой столько секунд, потом разбредаются
CLONE_TIME = 15.0                # двойник исчезает сам через это время
CLONE_RADIUS = BASE_RADIUS        # как у мага — не отличить
CLONE_SPEED = BASE_SPEED
CLONE_HP = round(4 * HP_UNIT * BULLET_SHARE)   # двойник держит одну пулю, гибнет от второй
CLONE_SHOT_EVERY = (0.6, 1.5)    # пауза между выстрелами двойника, сек
CLONE_TURN_EVERY = (0.4, 1.4)    # как часто двойник меняет направление
# эффекты хозяина, которые действуют и на его двойников
CLONE_EFFECTS = ("shield", "triple", "wavy", "rapid", "grow2", "shrink", "speed", "nofire", "invisible", "slow")

RATESTEAL_TIME = 6
# числа шагов артефактов фракций (steps хранят имена, а не значения)
HEAT_R = 180
HEAT_DAMAGE = 2 * HP_UNIT
# Навершие посоха мага (модель mage3d) по направлению кадра: вправо, вниз, влево, вверх — смещение от центра
# в радиусах мага (x, y; ось Y вниз), для левого мага; правый — зеркально. Пули вылетают отсюда. Пересчёт после смены спрайта: tools/staff_tips.py
STAFF_TIP = ((0.93, -0.71), (-1.23, -0.73), (-1.3, -0.95), (1.07, -0.7))
SHOT_FROM_STAFF = False          # пули — из навершия посоха (STAFF_TIP); False — из середины мага, с края по прицелу
FIREWINGS_DIST = 260             # «Огненные крылья»: полёт вперёд по прицелу, пикс (управление не слушается)
FIREWINGS_SPEED = 364            # скорость полёта, пикс/сек
FIREWINGS_TIME = FIREWINGS_DIST / FIREWINGS_SPEED + 0.05   # предел полёта, сек (выводится; кончается по дистанции)
FIRE_TRAIL_R = 20                # горящий след крыльев: радиус куска
FIRE_TRAIL_LIFE = 3.0            # сек горит (враг на нём горит, как на чужой горящей земле)
FIRE_TRAIL_STEP = 22             # кусок следа — через столько пикс полёта
ROCKET_R = 110                   # «Ракета»: радиус взрыва
ROCKET_DAMAGE = 8 * HP_UNIT      # урон всем врагам в круге: магам, двойникам, мобам (своим — нет)
ROCKET_RANGE = 520               # дальше прицела не летит
ROCKET_FLIGHT = 1.3              # сек полёта по дуге (метка падения видна всё это время — можно уйти)
ROCKET_ARC = 0.45                # высота дуги — доля пути
ROCKET_FIRE_TIME = 4.0           # после взрыва огонь горит столько секунд и жжёт врагов и мобов в круге
ROCKET_FIRE_DPS = 2.0 * HP_UNIT  # …столько жизней в секунду
ROCKET_BLAST = 0.9               # последние столько секунд огня — языки опадают
SMOKE_R = 120                    # «Дым»: облако пепла — радиус
SMOKE_TIME = 5.0                 # сколько держится
SMOKE_RANGE = 420                # дальше прицела не бросить
# Дым как кусты: кто в облаке, того не видно снаружи (сервер не шлёт); внутри одного облака видят друг друга.               # сек горит взрыв (анимация)
BURNSTRIP_R = 160
BURNSTRIP_DAMAGE = 3 * HP_UNIT
LENS_LENGTH = 900
LENS_WIDTH = 26
LENS_DAMAGE = 6 * HP_UNIT
HOLY_R = 180
HOLY_DAMAGE = 2 * HP_UNIT
TRIAL_DAMAGE = 6 * HP_UNIT
GUST_R = 180
GUST_FORCE = 100
GUST_DAMAGE = 3 * HP_UNIT        # «Порыв»: урон врагам (магам, двойникам, мобам) в радиусе GUST_R
CHAIN_R = 180
CHAIN_DAMAGE = 4 * HP_UNIT
CAULDRON_R = 150
CAULDRON_DAMAGE = 3 * HP_UNIT
SPLASH_DROPS = 8                # «Брызги»: удар, который попал, — столько капель веером по прицелу
SPLASH_SPREAD = 1.0             # …ширина веера, рад (~57°)
SPLASH_DAMAGE = 1 * HP_UNIT     # …урон капли (летит как пуля)
SPLASH_RANGE = 230              # …дальность капли, пикс
WAVE_LENGTH = 560               # «Волна»: сколько пролетает, пикс (сквозь стены и колонны)
WAVE_WIDTH = 200                # …ширина фронта
WAVE_DAMAGE = 4 * HP_UNIT       # …урон каждой волны (каждого задевает раз за волну)
WAVE_SPEED = 170                # …скорость, пикс/с
WAVE_COUNT = 3                  # …волн за каст: от точки каста по прицелу, одна за другой
WAVE_GAP = 1.1                  # …через столько секунд следующая
EBB_AMMO = 6
EXPLOSIVE_SPLASH = 40
JUDGEMENT_DPS = 3 * HP_UNIT
PRESSURE_HP = 6 * HP_UNIT
SEAL_TIME = 5
ASH_TIME = 4                     # «Из пепла»: окно после каста (над магом угли — соперник видит), сек
# Каст артефактов (по видам; нет в таблице — мгновенно, без кулдауна, как раньше). Значения крутит лаборатория.
# Лёгкие касты (усилить себя, уйти) — мгновенные, сбить нельзя: в таблице их нет. Тяжёлые (площадь, контроль,
# призыв, земля) — кастуются заметно, попадание сбивает (CAST_INTERRUPT_DEFAULT): соперник видит и может ответить.
CAST_TIME = {                    # вид -> время каста, с (маг всё это время ничего не делает)
    # огонь
    "firering": 1.0, "lasso": 0.8, "rocket": 0.7, "napalm": 0.8,
    # свет
    "dome": 0.7, "holy_ground": 0.8, "foe_noitems": 0.8, "judgement": 0.8,
    # ветер
    "chain": 0.6, "tornado": 0.8, "cloud": 0.8, "foe_nofire": 0.8, "hawk": 0.6, "anchor": 0.4,
    # мороз
    "foe_freeze": 0.25, "acidrain": 1.0, "whirlpool": 0.8, "wave": 0.6,
    # тьма
    "clones": 0.8, "zombies": 0.8, "hex": 0.6, "bone_cage": 0.6, "blackhole": 0.8, "vampirism": 0.3, "poison_flask": 0.4,
    # земля
    "landswap": 1.2, "quake": 0.8, "speedsteal": 0.6, "sentries": 0.6, "druze": 0.6, "manadrain": 0.5,
    # вне наборов (dev-герои)
    "foe_invert": 0.4, "foe_grow": 0.3, "shopsteal": 1.0,
}
CAST_RELEASE = {}                # вид -> момент срабатывания от начала каста, с (нет — в конце каста)
ITEM_COOLDOWN = {                # вид -> кулдаун у мага, с (с начала каста; и между зарядами пачки)
    "foe_freeze": 8, "lasso": 8, "quake": 8, "foe_nofire": 14, "foe_noitems": 8, "foe_invert": 8,
    "foe_grow": 6, "firering": 18, "beam": 8, "landswap": 15, "clones": 10, "zombies": 10,
    "heal": 3, "ash": 45, "teleport": 5, "avatar": 10, "gust": 4, "shopsteal": 10, "speedsteal": 8,
    "triple": 2, "shrink": 2, "speed": 2, "wall": 3, "rapid": 2, "slowfoe": 2, "splash": 10, "fastshots": 2, "shield": 3,
    "wavy": 2, "clearfoe": 3, "cleanse": 3, "mobpeace": 4, "invisible": 4, "mobswap": 4, "icewalk": 3,
    "firmground": 3, "overclock": 3, "walls": 0.5,
    "spellsteal": 6, "hawk": 20, "haze": 4, "anchor": 8,
    "bear": 30, "vampirism": 12, "blackhole": 16, "poison_flask": 7, "bone_cage": 12, "rewind": 18, "manadrain": 25,
    "heal_potion": 1.5, "mana_potion": 1.5,       # банки: короткая пауза между глотками
}
CAST_INTERRUPT = {}              # вид -> чем сбивается: набор из "damage" (попадания), "burn" (горение земли)
CAST_INTERRUPT_DEFAULT = ()          # пока касты не сбиваются ничем; вернуть — ("damage",)
CAST_BREAK_DAMAGE = 4 * HP_UNIT  # (если сбивание включено) каст сбивается, когда за время каста набралось столько урона (3 пули); 0 — с первого
CAST_BOUND = ()                  # виды, чьё действие обрывается вместе со сбитым кастом (поток, луч)
# Ветер
TAILWIND_LENGTH = 520            # «Попутный ветер»: поток от мага по прицелу — длина, пикс
TAILWIND_WIDTH = 100             # …ширина
TAILWIND_TIME = 6                # …сколько дует
TAILWIND_BOOST = 0.8             # чужие против ветра медленнее на эту долю (почти стоят); хозяин и его пули — без эффекта
TAILWIND_WITH = 0.3              # …по ветру чужие быстрее на эту долю
TAILWIND_BEND = 2600             # …чужие пули в потоке сносит по ветру (ускорение вбок, пикс/с²) — не попасть
TAILWIND_CARRY = 20              # …чужих магов и мобов сносит по ветру, пикс/с (растёт с рангом: на V — выталкивает)
HAWK_RANGE = 500                 # «Ястреб»: встаёт в точку курсора, не дальше этого
HAWK_TIME = 12                   # …сколько висит
HAWK_R = 140                     # …бьёт молнией врагов (магов, двойников, мобов) в этом радиусе под собой
HAWK_EVERY = 1.5                 # …раз в столько секунд
HAWK_DAMAGE = 4.5 * HP_UNIT      # …урон молнии (растёт с рангом — CAST_RANKS)
HAWK_SPEED = 160                 # …скорость перелёта в новую точку (щелчок по ястребу, потом — куда лететь); чуть быстрее мага — «на привязи»
VAMP_SHARE = 0.4                # «Вампиризм»: такая доля нанесённого урона (пули, удары, зомби) — жизнями себе
# «Склянка с ядом» Тьмы: летит навесом (над стенками и пулями) в точку у курсора, разбивается — мгновенное облако:
# врагам и мобам в радиусе удар и яд (тик раз в FLASK_EVERY, как попадание — сбивает банку и каст); мобы злятся
# на кастера. Повторное попадание обновляет время яда, урон не складывается. По рангу — в CAST_RANKS.
FLASK_RANGE = 300                # дальность, пикс (за ней — на границе, к курсору)
FLASK_R = 60                     # радиус облака, пикс
FLASK_FLY = 0.5                  # полёт склянки, с
FLASK_HIT = 3.0                  # урон удара облака (≈3 % жизней соперника того же уровня)
FLASK_TICK = 2.25                # урон тика яда (8 тиков ≈ 20 %)
FLASK_EVERY = 1.0                # тик яда раз в столько секунд
FLASK_TIME = 8.0                 # яд действует столько секунд
TOXIN_TIME = 3                  # сгусток Тьмы: яд столько секунд (тик — раз в FLASK_EVERY, как у «Склянки»)
TOXIN_HIT = round(0.5 * BULLET_DAMAGE)                          # урон попадания сгустка (меньше пули)
TOXIN_DPS = (1.6 * BULLET_DAMAGE - TOXIN_HIT) / TOXIN_TIME      # яд: вместе с попаданием ≈ 1.6 пули Огня
HERO_STATS["dark"]["damage"] = TOXIN_HIT
FLASK_FX = 0.6                   # вспышка пламени на тике, с (клиент)
HOLE_RANGE = 450                # «Чёрная дыра»: в точке у курсора не дальше этого
HOLE_R = 170                    # …радиус притяжения
HOLE_CORE = 40                  # …ядро: кто в нём — горит
HOLE_TIME = 4.0                 # …сколько лежит
HOLE_EDGE = 45                  # …тянет у края, пикс/с (меньше шага мага — можно выскочить)
HOLE_CENTER = 320               # …тянет у центра, пикс/с (больше шага — не уйти)
HOLE_DPS = 3 * HP_UNIT          # …урон в ядре, жизней в секунду
HOLE_BEND = 1500                # …чужие пули заворачивает к центру (пикс/с²); долетела до ядра — пропала
HANDS_RANGE = 450               # «Костяные руки»: поле рук в точке у курсора не дальше этого
HANDS_R = 110                   # …радиус поля
HANDS_DOWN = 20                 # …рука тянется к цели не ниже стольких градусов под горизонтом (вниз не заворачивается)
HANDS_GRID = (2.6, 0.64)        # …суставы — рядами: шаг в ряду и между рядами в долях (досягаемость короткой руки +
                                #    радиус мага), нечётные ряды сдвинуты на полшага. Подобрано так, чтобы срезанные
                                #    снизу круги хватания закрыли поле без проходов (tests/test_bone_hands.py)
HANDS_LONG = 0.7                # …доля длинных рук (гнутся в локте), остальные — короткие (в запястье)
HANDS_HIDDEN = True             # …руки в земле, вылезает та, что хватает (False — торчат все, всё время)
HANDS_SIZE = 44                 # …клетка спрайта руки (64 пикс листа) на поле, пикс. Круг хватания — от сустава
                                #    до кулака по листу (sprites/bone_hand<N>.json), в этом масштабе
HANDS_HOLD = 0.9                # …держит столько секунд, потом отпускает
HANDS_REGRAB = 2.0              # …ту же цель эта рука снова хватает не раньше, чем через столько секунд (не пермостан)
HANDS_TIME = 6.0                # …сколько торчат
REWIND_BACK = 2.5               # «Откат»: маг возвращается туда, где был столько секунд назад, с теми жизнями
DRAIN_MANA = 20                 # «Высасывание маны»: столько маны соперника — себе
DRAIN_RANGE = 350               # …цель — маг под курсором, не дальше этого от колдующего, пикс
STEAL_TIME = 20                 # «Воровство»: украденный каст держится столько секунд, потом пропадает
TETHER_RANGE = 350               # «Воздушная петля»: точка-якорь — у курсора, не дальше этого
TETHER_R = 220                   # …соперник в этом радиусе от точки — пойман; поводок не даёт уйти дальше
TETHER_MIN = 40                  # …радиус сжимается до этого
TETHER_TIME = 3                  # …за столько секунд (и столько держит)
MIRAGE_TIME = 8                  # «Мираж»: сколько длится; соперник видит копию, идущую зеркально (центр — точка каста)
MIRAGE_FADE = 0.8                # каст «Миража»: столько сопернику ещё виден тающий настоящий маг (копия уже есть)
MIRAGE_REVEAL = 0.3              # попали в настоящего мага — он на столько проявляется для соперника, сек
ASH_HP_SHARE = 0.3
ASH_MANA_SHARE = 1.0             # «Из пепла»: встал — с такой долей маны (защитный каст — чтобы было чем отбиваться)
REDEMPTION_TIME = 4
STATIC_SHARE = 0.3               # «Статика»: попали издалека (пуля мага, снаряд моба) — такая доля урона уходит молнией в стрелка, магу — остальное
STATIC_TIME = 4                  # сколько длится
STATIC_STUN = 0.12               # магу-стрелку — микростан (ни ходить, ни стрелять); мобу — только урон
STATIC_STUN_EVERY = 0.4          # не чаще раза в столько секунд — иначе быстрая стрельба = станлок
NULLIFY_TIME = 8                 # «Обнуление»: метка на сопернике; первый его каст за это время — впустую
TRIAL_RANGE = 300                # «Испытание»: цель под курсором (маг, двойник, моб) — не дальше этого от мага
UPDRAFT_TIME = 3
VORTEX_R = 60
VORTEX_SEEK_TURN = 7.0           # пули «Вихря» после него доворачивают на цель у курсора, рад/с
HOMING_TURN = 4.0
BLESSED_R = 100
REGEN_EFFECT = 6 * HP_UNIT        # эффект «regen»: жизней в секунду
HEAL_MOBS_REGEN = 5 * HP_UNIT     # «Лечение мобов»: жизней в секунду мобам, что гонятся за соперником
BLESSED_HEAL = 2 * HP_UNIT
THORNS_DAMAGE = 3 * HP_UNIT
BACKSTAB_FACTOR = 3
RATESTEAL_CD = 1.6
RATESTEAL_TIME = 6
HARVEST_R = 260
HARVEST_HEAL = 4 * HP_UNIT
SHARDS_COUNT = 3
HOLY_TIME = 5
HOLY_DPS = 2 * HP_UNIT
CAULDRON_TIME = 5
CAULDRON_DPS = 2 * HP_UNIT
CAULDRON_R = 150
BURNSTRIP_TIME = 5
WALL_HOLE_TIME = 4
BIOME_WALL_HP = 30 * HP_UNIT

# Касты навсегда (notes/casts.md). Купленный каст остаётся в ячейке до конца жизни героя и тратит ману;
# первый в наборе — родной: лежит в ячейке с начала, бесплатный, не продаётся. Касты продаёт только свой магазин.
CASTS_PERMANENT = True
NATIVE_CASTS = False             # True — первый каст набора родной (с начала в ячейке); False — все 8 продаются
# Характеристики кастов на экране выбора (и в справке): (вид, откуда) — откуда: имя константы баланса,
# "DURATION.эффект" (длительность эффекта) или "SUMMONS.призыв.поле". Цена, мана, кулдаун и время каста
# добавляются сами (duel/items.py, cast_stats). Виды: damage, dps, heal, range, radius, length, time, count, hp,
# absorb (щит гасит), stun (на толчок), miss (доля промахов), taken (множитель получаемого урона), slow (доля).
# Рост чисел кастов с рангом каста (duel/scaling.py): константа -> правило. add — линейно за ранг,
# pct — процент за уровень (экспонента), every — раз в столько уровней, max — потолок (плато). Нет — не растёт.
# Растёт только сила (урон, лечение, запас щита); дальность, радиус, длительность — нет.
# Уровни (ранги) артефактов: I … V. Повторная покупка каста в своём магазине поднимает его ранг; ранг N
# продаётся герою не ниже CAST_RANK_LEVELS[N-1] уровня и стоит цена каста × N. Ранг I любого каста — сразу.
# Что даёт ранг — у каждого каста своё (CAST_RANKS ниже): заряды, число целей, радиус, длительность, доля…
# Общих скидок за ранг нет (ручки оставлены — 0): мана и перезарядка — как у ранга I.
CAST_RANK_LEVELS = (1, 5, 10, 15, 20)
CAST_RANK_MAX = len(CAST_RANK_LEVELS)
CAST_RANK_MANA = 0.0             # каждый ранг после I — каст дешевле на столько базы (0 — не дешевле)
CAST_RANK_COOLDOWN = 0.0         # …и перезарядка короче на столько (0 — не короче; где нужно — в CAST_RANKS)
CAST_STATS = {
    # огонь
    "rapid": (("time", "DURATION.rapid"),),
    "firering": (("dps", "FIRE_RING_DPS"), ("radius", "FIRE_RING_R"), ("range", "FIRE_RING_RANGE"), ("time", "FIRE_RING_TIME")),
    "triple": (("time", "DURATION.triple"),),
    "lasso": (("range", "LASSO_RANGE"), ("radius", "LASSO_R"), ("time", "DURATION.lassoed")),
    "rocket": (("damage", "ROCKET_DAMAGE"), ("radius", "ROCKET_R"), ("range", "ROCKET_RANGE")),
    "ash": (("time", "ASH_TIME"),),
    "firewings": (("range", "FIREWINGS_DIST"),),
    "smoke": (("radius", "SMOKE_R"), ("range", "SMOKE_RANGE"), ("time", "SMOKE_TIME")),
    # свет
    "beam": (("damage", "BEAM_DAMAGE"), ("length", "BEAM_LENGTH")),
    "static": (("share", "STATIC_SHARE"), ("stun", "STATIC_STUN"), ("time", "DURATION.static")),
    "holy_ground": (("dps", "HOLY_DPS"), ("heal", "HOLY_DPS"), ("radius", "HOLY_R"), ("time", "HOLY_TIME")),
    "judgement": (("dps", "JUDGEMENT_DPS"), ("time", "DURATION.judgement")),
    "mobpeace": (("time", "DURATION.mobpeace"),),
    "trial": (("damage", "TRIAL_DAMAGE"), ("range", "TRIAL_RANGE")),
    "foe_noitems": (("time", "NULLIFY_TIME"),),
    "mirage": (("time", "MIRAGE_TIME"),),
    # ветер
    "gust": (("radius", "GUST_R"), ("damage", "GUST_DAMAGE")),
    "teleport": (("range", "TELEPORT_DIST"),),
    "overclock": (("time", "DURATION.overclock"),),
    "homing": (("time", "DURATION.homing"),),
    "chain": (("damage", "CHAIN_DAMAGE"), ("radius", "CHAIN_R")),
    "tornado": (("dps", "SUMMONS.tornado.damage"), ("time", "SUMMONS.tornado.time")),
    "cloud": (("damage", "SUMMONS.cloud.damage"), ("range", "SUMMONS.cloud.range"), ("time", "SUMMONS.cloud.time")),
    "foe_nofire": (("time", "DURATION.nofire"),),
    "bulletvortex": (("radius", "VORTEX_R"), ("time", "DURATION.vortex")),
    "haze": (("length", "TAILWIND_LENGTH"), ("boost", "TAILWIND_BOOST"), ("time", "TAILWIND_TIME")),
    "spellsteal": (("time", "STEAL_TIME"),),
    "hawk": (("damage", "HAWK_DAMAGE"), ("radius", "HAWK_R"), ("range", "HAWK_RANGE"), ("time", "HAWK_TIME")),
    "anchor": (("range", "TETHER_RANGE"), ("radius", "TETHER_R"), ("time", "TETHER_TIME")),
    # мороз
    "slowfoe": (("time", "DURATION.slowfoe"),),
    "splash": (("time", "DURATION.splash"), ("count", "SPLASH_DROPS"), ("damage", "SPLASH_DAMAGE"), ("range", "SPLASH_RANGE")),
    "shield": (("absorb", "SHIELD_HP"), ("time", "DURATION.shield")),
    "icewalk": (("time", "DURATION.icewalk"),),
    "foe_freeze": (("time", "DURATION.freeze"),),
    "acidrain": (("damage", "ACID_DAMAGE"), ("radius", "ACID_R"), ("range", "ACID_RANGE"), ("time", "ACID_TIME")),
    "avatar": (("range", "AVATAR_RANGE"), ("hp", "SUMMONS.avatar.hp"), ("damage", "SUMMONS.avatar.damage"),
               ("time", "SUMMONS.avatar.time")),
    "whirlpool": (("radius", "PULL_RADIUS"), ("range", "WHIRL_RANGE")),
    "wave": (("damage", "WAVE_DAMAGE"), ("count", "WAVE_COUNT"), ("length", "WAVE_LENGTH")),
    "evasion": (("miss", "MISS_CHANCE"), ("time", "DURATION.evasion")),
    # тьма
    "wall": (("range", "WALL_RANGE"), ("time", "WALL_TIME")),
    "clones": (("count", "CLONE_COUNT"), ("hp", "CLONE_HP"), ("time", "CLONE_TIME")),
    "mobswap": (),
    "zombies": (("count", "ZOMBIE_MAX"), ("radius", "ZOMBIE_RADIUS"), ("time", "ZOMBIE_TIME")),
    "shadowstep": (),
    "hex": (("taken", "HEX_TAKEN"), ("time", "DURATION.hexed")),
    "bone_cage": (("radius", "HANDS_R"), ("range", "HANDS_RANGE"), ("time", "HANDS_TIME")),
    "vampirism": (("vamp", "VAMP_SHARE"), ("time", "DURATION.vampire")),
    "blackhole": (("radius", "HOLE_R"), ("range", "HOLE_RANGE"), ("dps", "HOLE_DPS"), ("time", "HOLE_TIME")),
    "poison_flask": (("damage", "FLASK_HIT"), ("tick", "FLASK_TICK"), ("time", "FLASK_TIME"), ("radius", "FLASK_R"),
                     ("range", "FLASK_RANGE")),
    "rewind": (("time", "REWIND_BACK"),),
    "manadrain": (("drain", "DRAIN_MANA"), ("range", "DRAIN_RANGE")),
    "invisible": (("time", "DURATION.invisible"),),
    # земля
    "trees": (("length", "TREE_LENGTH"), ("time", "TREE_TIME")),
    "landswap": (("time", "DURATION.landswap"),),
    "quake": (("count", "QUAKE_PULSES"), ("stun", "QUAKE_STUN")),
    "speedsteal": (("slow", "SPEEDSTEAL"), ("time", "DURATION.sapped")),
    "sentries": (("count", "SENTRY_COUNT"), ("damage", "SENTRY_DAMAGE"), ("range", "SENTRY_RANGE"), ("time", "SENTRY_TIME")),
    "immune": (("time", "DURATION.immune"),),
    "bear": (("time", "DURATION.bear"), ("speed", "BEAR_SPEED")),
    "druze": (("hp", "SUMMONS.druze.hp"), ("time", "SUMMONS.druze.time")),
    "shards": (("count", "SHARDS_COUNT"), ("time", "DURATION.shards")),
}


def _lin(first, last, n=5):
    """Ровный рост от ранга I до ранга V (целые остаются целыми, если шаг целый)."""
    step = (last - first) / (n - 1)
    vals = [first + step * i for i in range(n)]
    return tuple(int(v) if float(v).is_integer() and isinstance(first, int) and isinstance(last, int) else round(v, 3)
                 for v in vals)


# Новые числа, которые двигает ранг (на ранге I — как раньше, «выключено»):
FAN_COUNT = 3                    # «Веер»: пуль в веере (на ±45°)
LASSO_STUN = 0.0                 # «Огненное лассо»: дотянуло — оглушение, сек (ранг V)
ASH_BLAST_DAMAGE = 0             # «Из пепла»: встал — взрыв вокруг, урон врагам (ранг V)
ASH_BLAST_R = 120                # …радиус взрыва
BEAM_BOUNCES = 2                 # «Луч света»: рикошетов от стенок поля
STATIC_STUN_GAP = 0.3            # «Статика»: между микростанами стрелку — не меньше столько свободы
JUDGEMENT_CAST = 0               # «Суд»: 1 — жжёт и пока колдует (ранг V)
MOBPEACE_TURN = 0                # «Мир с мобами»: 1 — успокоенные идут на соперника (ранг V)
NULLIFY_COUNT = 1                # «Обнуление»: сколько кастов подряд гасит
MIRAGE_KEEP = 0                  # «Мираж»: столько кастов его не снимают
MIRAGE_COPIES = 1                # «Мираж»: копий (2 — вторая отражает первую по горизонтали через мага)
HAWK_TARGETS = 1                 # «Ястреб»: целей у одной молнии
VORTEX_FEED = 1                  # «Вихрь пуль»: столько пуль на орбиту даёт каждая выпущенная
VORTEX_MAX = 10                  # …добавок не сверх стольких пуль мага в полёте
JAM_MELEE = 0                    # «Глушащий шквал»: 1 — глушит и меч (ранг V)
STEAL_RANK = 0                   # «Воровство»: 1 — краденый каст рангом соперника
STEAL_COUNT = 1                  # «Воровство»: 2 — и предпоследний каст (в свободную ячейку)
TETHER_SLOW = 0.0                # «Воздушная петля»: пойманный ещё и медленнее на эту долю
WAVE_LANE_SPEED = 1000           # «Волна»: полоса воды простилается с такой скоростью, пикс/с
WAVE_LANE_LEAD = 0.4             # …первая волна — через столько после каста (полоса уже впереди)
WAVE_SLOW = 0.4                  # …чужие в воде медленнее на эту долю
ICE_TRAIL_SLOW = 0.0             # «Ледяная тропа»: соперник на следе ещё и вязнет на эту долю
ACID_SLOW = WATER_SLOW           # «Ледяной дождь»: под тучей шаг медленнее на эту долю
SHIELD_FREEZE = 0.0              # «Щит»: лопнул от пули — стрелявший замерзает на столько, сек
REWIND_MANA = 0                  # «Откат»: 1 — возвращает и ману
MISS_REFLECT = 0                 # «Промахи»: 1 — промахнувшаяся пуля летит обратно, уже твоя
WALL_REFLECT = 1.0               # «Зеркальная стена»: отражённая пуля бьёт во столько раз сильнее
INVIS_AMBUSH = 1.0               # «Невидимость»: первый выстрел из неё — во столько раз сильнее
IMMUNE_RETURN = 0                # «Дубовая кора»: 1 — снятые проклятия уходят сопернику
IMMUNE_KEEP = ("lassoed", "tethered", "gripped", "soaked", "chilled")   # …эти не возвращаются (держатся за место)
LANDSWAP_CD_MINE = 2.0           # «Смена земель»: откат «Жжения» своей команды во столько раз быстрее
LANDSWAP_CD_FOE = 0.5            # …у соперников — во столько раз медленнее

_FW = lambda d: d / FIREWINGS_SPEED + 0.05      # полёт «Крыльев» кончается по дистанции

# Уровни (ранги) кастов: что растёт у каждого — {каст: {константа: (I, II, III, IV, V)}} (duel/scaling.py).
# Значение ранга I — то же, что сама константа. "DURATION.эффект" — длительность эффекта,
# "CHARGE_ITEMS.каст" — заряды, "CHARGE_COOLDOWN.каст" — сколько копится заряд. Чего нет — не растёт.
CAST_RANKS = {
    # огонь
    "rapid": {"DURATION.rapid": (6.0, 7.5, 9.0, 10.5, 12.0)},
    "firering": {"FIRE_RING_R": (140, 125, 110, 100, 90),              # чем меньше круг — тем хуже из него выйти
                 "FIRE_RING_TIME": _lin(6.0, 8.0), "FIRE_RING_DPS": _lin(4.0, 6.0)},
    "triple": {"FAN_COUNT": (3, 3, 4, 4, 5), "DURATION.triple": _lin(6.0, 8.0)},
    "lasso": {"LASSO_R": _lin(60, 100), "LASSO_RANGE": _lin(380, 460), "LASSO_STUN": (0.0, 0.0, 0.0, 0.0, 0.5)},
    "rocket": {"CHARGE_ITEMS.rocket": (1, 1, 2, 2, 3), "ROCKET_DAMAGE": _lin(ROCKET_DAMAGE, 12 * HP_UNIT),
               "ROCKET_R": _lin(110, 130)},
    "ash": {"ASH_TIME": _lin(4, 8), "ASH_HP_SHARE": _lin(0.3, 0.7), "ASH_BLAST_DAMAGE": (0, 0, 0, 0, 8 * HP_UNIT)},
    "firewings": {"FIREWINGS_DIST": _lin(260, 420), "DURATION.firewings": tuple(_FW(d) for d in _lin(260, 420)),
                  "FIRE_TRAIL_LIFE": _lin(3.0, 5.0), "CHARGE_ITEMS.firewings": (1, 1, 1, 1, 2)},
    "smoke": {"SMOKE_R": _lin(120, 200), "SMOKE_TIME": _lin(5.0, 8.0)},
    # свет
    "beam": {"BEAM_BOUNCES": (2, 3, 4, 5, 6), "BEAM_DAMAGE": _lin(BEAM_DAMAGE, 34)},
    "static": {"DURATION.static": _lin(4.0, 7.0), "STATIC_STUN": (0.12, 0.18, 0.25, 0.32, 0.4),
               "STATIC_SHARE": _lin(STATIC_SHARE, 0.5)},
    "holy_ground": {"HOLY_R": _lin(180, 240), "HOLY_TIME": _lin(5.0, 8.0), "HOLY_DPS": _lin(HOLY_DPS, HOLY_DPS * 1.8)},
    "judgement": {"DURATION.judgement": (4.0, 5.0, 5.5, 6.0, 7.0), "JUDGEMENT_DPS": _lin(JUDGEMENT_DPS, 17),
                  "JUDGEMENT_CAST": (0, 0, 0, 0, 1)},
    "mobpeace": {"DURATION.mobpeace": _lin(8.0, 16.0), "MOBPEACE_TURN": (0, 0, 0, 0, 1)},
    "trial": {"TRIAL_RANGE": (300, 340, 380, 420, 450), "TRIAL_DAMAGE": _lin(TRIAL_DAMAGE, 42),
              "CHARGE_ITEMS.trial": (1, 1, 1, 2, 2)},
    "foe_noitems": {"NULLIFY_COUNT": (1, 1, 2, 2, 3), "DURATION.nullified": _lin(8.0, 14.0)},
    "mirage": {"DURATION.mirage": (8.0, 10.0, 11.0, 12.0, 14.0), "MIRAGE_KEEP": (0, 0, 0, 1, 1),
               "MIRAGE_COPIES": (1, 1, 1, 1, 2)},
    # ветер
    "teleport": {"CHARGE_ITEMS.teleport": (1, 2, 2, 3, 3), "TELEPORT_DIST": _lin(360, 480)},
    "hawk": {"HAWK_TARGETS": (1, 1, 2, 2, 3), "HAWK_TIME": _lin(12.0, 14.0), "HAWK_DAMAGE": _lin(HAWK_DAMAGE, 6.5 * HP_UNIT)},
    "bulletvortex": {"VORTEX_FEED": (1, 1, 2, 2, 3), "VORTEX_MAX": _lin(10, 50), "VORTEX_R": _lin(60, 100)},
    "gust": {"GUST_R": _lin(180, 260), "GUST_FORCE": _lin(100, 160), "GUST_DAMAGE": _lin(GUST_DAMAGE, 7 * HP_UNIT)},
    "foe_nofire": {"DURATION.nofire": _lin(2.0, 4.0), "JAM_MELEE": (0, 0, 0, 0, 1)},
    "haze": {"TAILWIND_LENGTH": _lin(520, 800), "TAILWIND_TIME": _lin(6.0, 10.0), "TAILWIND_CARRY": (20, 35, 50, 70, 90)},
    "spellsteal": {"STEAL_TIME": _lin(20, 40), "STEAL_RANK": (0, 0, 1, 1, 1), "STEAL_COUNT": (1, 1, 1, 1, 2)},
    "anchor": {"TETHER_R": _lin(220, 300), "TETHER_TIME": _lin(3.0, 5.0), "DURATION.tethered": _lin(3.0, 5.0),
               "TETHER_SLOW": (0.0, 0.0, 0.0, 0.0, 0.3)},
    # мороз
    "wave": {"WAVE_COUNT": (3, 4, 5, 5, 6), "WAVE_GAP": (1.1, 1.0, 0.9, 0.8, 0.7), "WAVE_DAMAGE": _lin(WAVE_DAMAGE, 7 * HP_UNIT)},
    "icewalk": {"ICE_R": _lin(22.0, 44.0), "DURATION.icewalk": _lin(8.0, 14.0), "ICE_TRAIL_SLOW": (0.0, 0.0, 0.0, 0.0, 0.3)},
    "splash": {"SPLASH_DROPS": (8, 9, 10, 11, 12), "DURATION.splash": _lin(8.0, 12.0)},
    "shield": {"SHIELD_HP": _lin(SHIELD_HP, 30 * HP_UNIT), "DURATION.shield": _lin(7.0, 10.0),
               "SHIELD_FREEZE": (0.0, 0.0, 0.0, 0.0, 1.0)},
    "foe_freeze": {"DURATION.freeze": (3.0, 3.4, 3.8, 4.2, 4.5), "FREEZE_BREAK_DAMAGE": _lin(FREEZE_BREAK_DAMAGE, 12 * HP_UNIT)},
    "acidrain": {"ACID_R": _lin(90, 140), "ACID_TIME": _lin(5.0, 8.0), "ACID_SLOW": _lin(ACID_SLOW, ACID_SLOW + 0.15)},
    "rewind": {"REWIND_BACK": (2.5, 3.0, 3.5, 4.0, 5.0), "REWIND_MANA": (0, 0, 0, 1, 1), "CHARGE_ITEMS.rewind": (1, 1, 1, 1, 2)},
    "evasion": {"MISS_CHANCE": _lin(0.5, 0.7), "DURATION.evasion": _lin(6.0, 9.0), "MISS_REFLECT": (0, 0, 0, 0, 1)},
    # тьма
    "zombies": {"ZOMBIE_MAX": (2, 3, 3, 4, 5), "ZOMBIE_RADIUS": _lin(140, 220), "ZOMBIE_TIME": _lin(40.0, 60.0)},
    "clones": {"CLONE_COUNT": (2, 2, 3, 3, 4), "CLONE_HP": _lin(CLONE_HP, CLONE_HP * 3), "CLONE_TIME": _lin(15.0, 20.0)},
    "wall": {"WALL_H": _lin(180, 260), "WALL_TIME": _lin(8.0, 14.0), "CHARGE_ITEMS.wall": (1, 1, 2, 2, 2),
             "WALL_REFLECT": (1.0, 1.0, 1.0, 1.0, 1.5)},
    "vampirism": {"VAMP_SHARE": _lin(0.4, 0.7), "DURATION.vampire": _lin(8.0, 12.0)},
    "poison_flask": {"FLASK_RANGE": _lin(300, 420), "FLASK_R": _lin(60, 90), "FLASK_HIT": _lin(FLASK_HIT, 13.5),
                     "FLASK_TICK": _lin(FLASK_TICK, 11.25), "CHARGE_ITEMS.poison_flask": (1, 1, 2, 2, 3)},
    "blackhole": {"HOLE_R": _lin(170, 230), "HOLE_TIME": _lin(4.0, 6.0), "HOLE_DPS": _lin(HOLE_DPS, 17)},
    "hex": {"HEX_TAKEN": (1.5, 1.6, 1.7, 1.85, 2.0), "DURATION.hexed": _lin(5.0, 8.0)},
    "avatar": {"AVATAR_RANGE": _lin(300, 400)},
    "bone_cage": {"HANDS_R": (110, 130, 150, 166, 175), "HANDS_TIME": _lin(6.0, 9.0)},   # рук сеткой: 37, 53, 73, 83, 95
    "invisible": {"DURATION.invisible": _lin(6.0, 12.0), "INVIS_AMBUSH": (1.0, 1.0, 1.0, 1.0, 1.5)},
    # земля
    "sentries": {"CHARGE_ITEMS.sentries": (3, 3, 4, 4, 5), "CHARGE_COOLDOWN.sentries": (15.0, 13.0, 11.0, 9.0, 7.0),
                 "SENTRY_DAMAGE": _lin(SENTRY_DAMAGE, 4 * HP_UNIT), "SENTRY_RANGE": _lin(320, 400)},
    "speedsteal": {"SPEEDSTEAL": _lin(0.15, 0.35), "DURATION.sapped": _lin(6.0, 10.0), "DURATION.quickstep": _lin(6.0, 10.0)},
    "trees": {"TREE_LENGTH": _lin(750, 1100), "TREE_TIME": _lin(8.0, 14.0)},
    "landswap": {"DURATION.landswap": _lin(6.0, 12.0), "LANDSWAP_CD_MINE": _lin(2.0, 4.0),
                 "LANDSWAP_CD_FOE": (0.5, 0.4, 0.3, 0.2, 0.1)},
    "quake": {"QUAKE_PULSES": (3, 3, 4, 4, 5), "QUAKE_STUN": (1.0, 1.05, 1.1, 1.15, 1.2),
              "DURATION.quake": tuple(round((n - 1) * QUAKE_EVERY + st, 3) for n, st in
                                      zip((3, 3, 4, 4, 5), (1.0, 1.05, 1.1, 1.15, 1.2)))},
    "immune": {"DURATION.immune": _lin(6.0, 10.0), "IMMUNE_RETURN": (0, 0, 0, 0, 1)},
    "bear": {"DURATION.bear": _lin(10.0, 16.0), "BEAR_MELEE_DAMAGE": _lin(BEAR_MELEE_DAMAGE, 10 * HP_UNIT)},
    "manadrain": {"DRAIN_MANA": _lin(20, 60), "DRAIN_RANGE": _lin(350, 450)},
}
HERO_CASTS = {
    "fire": ("rapid", "firering", "triple", "lasso", "rocket", "ash", "firewings", "smoke"),
    "light": ("beam", "static", "holy_ground", "judgement", "mobpeace", "trial", "foe_noitems", "mirage"),
    "wind": ("gust", "teleport", "foe_nofire", "bulletvortex", "haze", "spellsteal", "hawk", "anchor"),
    "frost": ("splash", "shield", "icewalk", "foe_freeze", "avatar", "rewind", "wave", "evasion"),
    "dark": ("wall", "clones", "vampirism", "zombies", "poison_flask", "hex", "bone_cage", "invisible"),
    "earth": ("trees", "landswap", "quake", "speedsteal", "sentries", "immune", "bear", "manadrain"),
}
CAST_PRICE_MULT = 2              # каст навсегда стоит ITEM_PRICES × это
CAST_SELL_SHARE = 0.6            # продажа каста в своём магазине — за такую долю цены
CAST_BREAK_COOLDOWN = 2.0        # сбитый до срабатывания каст: мана потрачена, перезарядка — только эта, сек
CAST_COOLDOWN = 4.0              # перезарядка каста после применения, сек (плюс время действия эффекта)
CONSUMABLES = ()  # нейтральных магазинов нет — патроны и мана с точек снабжения; было ("charges", "mana")    # лечения в магазинах нет — фонтан и восстановление вне боя    # нейтральные магазины: срабатывают сразу при покупке
# Мана: тратят касты; копится на своей земле и в смешанном центре, на чужой и нейтральной — нет.
MANA_MAX = 130                   # запас маны на 1-м уровне (≈ три средних каста); растёт с уровнем — GROWTH["mana"]
MANA_START = None                # в начале партии; None — полный запас
MANA_REGEN = 2.0                 # маны в секунду на своей земле
MANA_FLASK = 50                  # банка маны
# Банки — расходники: покупаются в магазине базы, у каждого вида — своя ячейка рядом с четырьмя ячейками
# артефактов (до POTION_STACK штук; применение — ячейки 4 и 5, свои клавиши). Глоток — восстановление на время:
# POTION_HEAL жизней / POTION_MANA маны за POTION_TIME секунд поверх обычного; попадание (пуля, удар, снаряд)
# сбивает его. Пауза между глотками — ITEM_COOLDOWN.
POTIONS = ("heal_potion", "mana_potion")
POTION_STACK = 5                 # банок одного вида в ячейке не больше
POTION_HEAL = 6 * HP_UNIT        # банка лечения: жизней за всё время действия
POTION_MANA = 50                 # банка маны: маны за всё время действия
POTION_TIME = 6.0                # сколько секунд действует глоток
MANA_COST = {"manadrain": 0}    # каст -> маны; нет — цена (ITEM_PRICES) × MANA_COST_MULT
MANA_COST_MULT = 1.5             # 20–45 монет → 30–68 маны
FOUNTAIN_POS = (90, 80)          # фонтан синего: от левого верхнего угла поля, пикс; красного — поворот на 180°
FOUNTAIN_R = 72                  # радиус фонтана
FOUNTAIN_REGEN = 4.0 * HP_UNIT   # жизней в секунду в своём фонтане (лечение — только тут; банок нет)
CALM_DELAY = 5.0                 # сколько секунд без урона, чтобы пошло медленное восстановление
CALM_REGEN = 0.5 * HP_UNIT       # жизней в секунду вне боя (везде)
INCOME = 1.0                     # пассивный доход: монет в секунду каждому живому магу (после старта)

# Прицел кастов (клиент рисует, если включено «показывать дальность»): каст -> (дальность от мага, радиус
# области в точке падения или None). Дальность — пунктирный круг вокруг мага; пока каст взведён (быстрое
# применение выключено) — ещё и круг области там, куда он упадёт (у курсора, не дальше дальности).
CAST_AIM = {
    "firering": (FIRE_RING_RANGE, FIRE_RING_R), "lasso": (LASSO_RANGE, LASSO_R), "acidrain": (ACID_RANGE, ACID_R), "avatar": (AVATAR_RANGE, None),
    "smoke": (SMOKE_RANGE, SMOKE_R), "rocket": (ROCKET_RANGE, ROCKET_R), "sentries": (SENTRY_PLACE_RANGE, SENTRY_R),
    "wall": (WALL_RANGE, None), "watertrio": (WATER_RANGE, None), "firewings": (FIREWINGS_DIST, None),
    "teleport": (TELEPORT_DIST, None), "whirlpool": (WHIRL_RANGE, PULL_RADIUS), "trial": (TRIAL_RANGE, None),
    "anchor": (TETHER_RANGE, TETHER_R), "bone_cage": (HANDS_RANGE, HANDS_R), "blackhole": (HOLE_RANGE, HOLE_R), "poison_flask": (FLASK_RANGE, FLASK_R),
    "hawk": (HAWK_RANGE, HAWK_R), "cloud": (CLOUD_RANGE, None),
}


__all__ = [n for n in list(globals()) if n.isupper()]
