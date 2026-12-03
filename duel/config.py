"""Все настройки игры: размеры, скорости, длительности, патроны, цвета, звук."""

import sys
from pathlib import Path


WIDTH, HEIGHT = 1000, 724
HUD_H = 84                       # верхняя полоса с информацией (статус)
HUD_CENTER = 62                  # полуширина центра статуса — там таймер волн
TOP, BOTTOM = HUD_H, HEIGHT      # границы игрового поля
FPS = 60

# Магазин — постройка на поле: к ней подходят, чтобы открыть панель покупок.
SHOP_WIDTH = 96               # ширина панели покупок: крупный значок и цена
SHOP_ROW_H = 52               # высота одной строки товара
SHOP_PAD = 8                  # поля панели сверху и снизу
FIELD_LEFT, FIELD_RIGHT = 0, WIDTH
FIELD_WIDTH = WIDTH

# Поле: левая и правая половины — земли игроков, в центре — круглая арена мобов.
# Маги ходят в любом направлении по своей половине, в арену не заходят; сверху и снизу
# от арены они сходятся у центральной линии. Мобы появляются в арене.
BLUE_LAND = (0, WIDTH / 2)
RED_LAND = (WIDTH / 2, WIDTH)
ARENA = (WIDTH / 2, (TOP + BOTTOM) / 2)      # центр арены мобов
# все фигуры (маги, мобы, колонны, пули, артефакты, деревья) — в таком масштабе: меньше — поле просторнее
UNIT_SCALE = 0.75


def unit(size):
    """Размер фигуры с учётом UNIT_SCALE (целые пиксели)."""
    return max(2, round(size * UNIT_SCALE))


# Деньги: моб оставляет эту сумму, её нужно подобрать касанием.
MONEY_DROP = 15                  # немного больше: на чужой земле мобы денег не роняют
MONEY_RADIUS = unit(12)
MONEY_LIFETIME = 20.0
MONEY_COLOR = (255, 210, 80)
SHOP_SPRITE_SIZE = 40         # размер постройки на поле (ещё чуть меньше прежней)
SHOP_RADIUS = unit(18)        # радиус постройки: герой «встал на магазин», когда коснулся её
SHOP_X = SHOP_SPRITE_SIZE // 2  # боковые магазины прижаты к краям

# Экспериментальный баланс магазина: обычный предмет — после двух первых мобов.
ITEM_PRICES = {'triple': 20,
 'shrink': 20,
 'speed': 20,
 'wall': 20,
 'rapid': 20,
 'slowfoe': 20,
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
 'firering': 30,
 'landswap': 20,
 'firmground': 20,
 'speedsteal': 20,
 'quake': 20,
 'foe_grow': 20,
 'foe_freeze': 20,
 'foe_nofire': 20,
 'foe_invert': 20,
 'foe_noitems': 20,
 'watertrio': 30,
 'acidrain': 40,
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


ARENA_R = 190                    # радиус арены, пикс
FOE_LAND_DPS = 2                 # на чужой земле — столько ударов в секунду (по LAND_DAMAGE жизней)
LAND_DAMAGE = 2                  # жизней за удар чужой земли, арены и огненной стены
ARENA_DPS = 1                    # в арене мобов — столько (тоже «чужая земля»: щит гасит, ледяная тропа спасает)
NEUTRAL_HALF = ARENA_R           # нейтральная полоса над и под ареной: от центра на столько влево и вправо
FOE_LAND_SLOW = 0.6              # на чужой земле маг идёт медленнее (множитель скорости)
ARENA_SLOW = 0.6                 # в арене мобов — тоже
# «Луч света» — артефакт только героя Свет
BEAM_LENGTH = 260                # длина летящего луча, пикс
BEAM_WIDTH = 12                  # толщина (попадание — по ней)
BEAM_SPEED = 900                 # скорость полёта, пикс/сек (пуля — 520)
BEAM_DAMAGE = 8                  # урон луча: каждому, кого коснулся, — один раз за луч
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
# «Огненное лассо» (Огонь)
LASSO_SPEED = 450                # тянет к Огню быстрее, чем маг бегает (300): бег прочь только замедляет
# артефакт героя -> герой: выпадает только из мобов, добитых этим героем (подобрать может любой)
# «Восставшие мертвецы» (Тьма)
ZOMBIE_RADIUS = 140              # радиус оживления (ближний удар достаёт ~64)
ZOMBIE_MAX = 2                   # сколько мобов за раз становятся зомби
ZOMBIE_TIME = 20.0               # сколько живёт зомби
HIT_SHOW = 0.4                   # сколько секунд видна вспышка попадания пули (только картинка)
DEFLECT_FX = 0.9                 # «Дубовая кора»: столько летит и отскакивает заклинание соперника (только картинка)
PEACE_FX = 1.4                   # «Мир с мобами»: сколько над успокоенным мобом виден белый флажок
MOBSWAP_FX = 1.2                 # «Мобы на соперника»: сколько видна анимация на перенаправленном мобе
ZOMBIE_RISE = 0.9                # сколько зомби встаёт (анимация превращения) — стоит и не бьёт
ZOMBIE_LEASH = 280               # радиус зомби вокруг хозяина: бьют злых на него мобов в нём и не уходят дальше;
                                 # не меньше дальности дальнобойного моба (MOB_RANGE) — стреляющих в хозяина достают
# «Медведь» (Природа)
BEAR_HP = 30                     # жизни медведя (после — прежние жизни мага)
BEAR_SIZE = 1.6                  # во сколько раз больше мага
BEAR_SPEED = 1.3                 # во сколько раз быстрее мага
FREEZE_BREAK_DAMAGE = 8          # заморозка спадает, когда замороженный получил столько урона от попаданий
LIVES = 1                        # 1×1: жизней у игрока; после гибели — пауза и выбор нового героя (1 — до первой гибели)
SELL_SHARE = 0.6                 # гибель с запасом жизней: артефакты и снаряжение продаются за такую долю цены
DEATH_BONUS = 10                 # …и погибшему ещё столько денег
TEAM_LIVES = 5                   # 2×2: возрождений у команды
RESPAWN_TIME = 3.0               # 2×2: погибший появляется на своей земле через столько секунд
BULLET_WALL_BOUNCES = 2          # луч Света отскакивает от стенок поля не больше стольких раз
BULLET_RANGE = 2000              # путь пули, пикс: отскоки от стенок тратят его; зеркало начинает путь заново
BULLET_SPLASH = 0                # радиус сплеша пули, пикс (0 — без сплеша); у героя — HERO_STATS
# характеристики героев: герой -> {характеристика: число}; чего нет — общая константа (duel/heroes.py STATS)
# опыт и уровни: опыт — за убитых мобов (по тиру); уровень растит характеристики героя на прирост за уровень
XP_MOB = {"weak": 1, "medium": 2, "strong": 4}
XP_LEVELS = (0, 3, 7, 12, 18, 25, 33, 42, 52, 63)    # опыт, с которого начинается уровень 1, 2, 3…
GROWTH = {"hp": 3, "speed": 2, "damage": 0.25, "melee_damage": 0.5}     # прирост за уровень у всех героев
HERO_GROWTH = {h: {} for h in (
    "fire", "phoenix", "bomber", "sun", "light", "priest", "warden", "paladin",
    "wind", "storm", "tornado", "mist", "frost", "water", "tide", "abyss",
    "dark", "shadow", "necro", "witch", "earth", "nature", "crystal", "beastmaster",
)}
HERO_GROWTH["phoenix"] = {"hp": 5, "damage": 0.4}
HERO_STATS = {h: {} for h in HERO_GROWTH}
HERO_STATS.update({
    "phoenix": {"hp": 24},
    "bomber": {"splash": 40, "shot_cd": 0.45},
    "sun": {"range": 2400},
    "tide": {"hp": 36, "speed": 118},
    "abyss": {"melee_range": 30},
    "crystal": {"hp": 38, "speed": 112},
    "beastmaster": {"ammo": 16},
    "priest": {"hp": 34, "speed": 120},
    "warden": {"hp": 40, "speed": 110, "range": 1600},
    "paladin": {"hp": 40, "melee_damage": 6, "melee_range": 30, "range": 1200},
    "shadow": {"hp": 24, "speed": 145, "melee_damage": 6},
    "necro": {"ammo": 24},
    "witch": {"range": 1800},
    "wind": {"speed": 150, "hp": 26},
    "storm": {"range": 2600, "shot_cd": 0.4},
    "tornado": {"hp": 32},
    "mist": {"hp": 28, "speed": 135},
})
BEAR_REACH = 45                  # на сколько дальше ближний удар, пикс
BEAR_MELEE_DAMAGE = 6            # сила ближнего удара медведя
# «Огненный круг» (Огонь)
FIRE_RING_R = 95                 # радиус кольца вокруг соперника, пикс
FIRE_RING_RANGE = 380            # кольцо ставится на ближайшего героя (соперник или его двойник) не дальше этого
LASSO_R = 60                     # радиус области, куда падает «Огненное лассо» (меньше кольца)
LASSO_RANGE = FIRE_RING_RANGE    # лассо бросается так же далеко, как ставится огненный круг

# «Вода» (водяной герой)
WATER_R = 55                     # радиус лужи после водяного выстрела
WATER_TIME = 8.0                 # сколько стоит лужа
WATER_DPS = 3                    # урон в секунду врагу на луже (по LAND_DAMAGE)
WATER_SHOTS = 3                  # сколько следующих выстрелов оставляют лужи
WATER_RANGE = 650                # дальность водяного выстрела (лужа не улетает за курсор)
WATER_CAST_CD = 0.22             # пауза между водяными выстрелами (не тратит патроны)
ACID_R = 90                      # радиус кислотного дождя
ACID_RANGE = FIRE_RING_RANGE     # дальность каста
ACID_DAMAGE = 2                  # урон за тик всем в области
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
SENTRY_TIME = 10.0               # сколько стоят
SENTRY_RANGE = 260               # стреляют, если соперник не дальше, пикс (семя летит 280)
SENTRY_EVERY = 1.2               # пауза между выстрелами, сек
SENTRY_HP = 6                    # жизней у дерева
SENTRY_R = unit(20)              # размер дерева, пикс
SENTRY_PLACE_RANGE = 700         # докуда природный может поставить стража
# Призывы (общий набор поведений)
SUMMON_R = unit(16)
SUMMON_HP = 8
SUMMON_TIME = 10.0
SUMMON_SPEED = 150
SUMMON_DAMAGE = 3
SUMMON_RANGE = 300
SUMMON_EVERY = 1.2
WALL_PACK_COUNT = 4
WALL_PACK_HP = 24
WALL_PACK_TIME = 60.0
SUMMONS = {
    "wolf": {"hp": 8, "time": 10.0, "speed": 160, "damage": 3, "range": 150, "every": 1.0, "behavior": "chase"},
    "cloud": {"hp": 6, "time": 8.0, "speed": 0, "damage": 2, "range": 300, "every": 1.2, "behavior": "turret"},
    "mine": {"hp": 1, "time": 25.0, "speed": 0, "damage": 8, "range": 45, "every": 1.0, "behavior": "mine"},
    "wall_block": {"hp": WALL_PACK_HP, "time": WALL_PACK_TIME, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    "hawk": {"hp": 5, "time": 9.0, "speed": 0, "damage": 2, "range": 360, "every": 1.0, "behavior": "turret"},
    "tornado": {"hp": 10, "time": 8.0, "speed": 90, "damage": 2, "range": 40, "every": 1.0, "behavior": "chase"},
    "tentacle": {"hp": 8, "time": 6.0, "speed": 0, "damage": 2, "range": 50, "every": 1.0, "behavior": "block"},
    "druze": {"hp": 10, "time": 10.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    "zombie": {"hp": 5, "time": 8.0, "speed": 100, "damage": 2, "range": 40, "every": 1.0, "behavior": "chase"},
    "dome": {"hp": 20, "time": 8.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    "cloudwall": {"hp": 12, "time": 8.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
    "biome": {"hp": 30, "time": 12.0, "speed": 0, "damage": 0, "range": 0, "every": 1.0, "behavior": "block"},
}
HERO_SHOP_SIZE = 4
PULL_RADIUS = 260
PULL_FORCE = 180
PULL_TIME = 0.8
NAPALM_RADIUS = 300
NAPALM_DAMAGE = 8
DASH_DISTANCE = 180

# Артефакты с зарядами: один предмет — несколько применений, как у водяного залпа.
CHARGE_ITEMS = {"watertrio": WATER_SHOTS, "sentries": SENTRY_COUNT, "walls": WALL_PACK_COUNT}
# Уровни артефактов 1..4: чем выше, тем реже и только из толстых мобов
ITEM_LEVEL = {
    "bear": 4, "firering": 4,
    "lasso": 4, "zombies": 3, "icewalk": 3, "sentries": 3, "trees": 3, "immune": 3, "clones": 3,
    "cleanse": 2, "foe_nofire": 2, "foe_noitems": 2, "foe_freeze": 2, "shield": 2, "slowfoe": 2,
    "rapid": 2, "mobswap": 2, "wall": 2, "beam": 2, "invisible": 2,
    "landswap": 4, "quake": 3, "speedsteal": 2, "firmground": 2,
    "watertrio": 3, "acidrain": 4, "evasion": 2, "foe_slow": 2,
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
    "bone_cage": 2,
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
    "walls": 2,
}                                # остальные — уровень 1
ITEM_HERO_LEVEL = {1: 1, 2: 3, 3: 5, 4: 7}           # купить артефакт уровня N может герой не ниже этого уровня
LEVEL_WEIGHT = {1: 1.0, 2: 0.7, 3: 0.4, 4: 0.2}      # относительная частота выпадения
LEVEL_MIN_MOB_HP = {1: 0, 2: 0, 3: 10, 4: 12}         # из моба с меньшим запасом жизней — не выпадает
# справка: страницы артефактов героев (герои по порядку) и всего страниц
INTRO_MOVIE = "intro"            # ролик первого запуска (assets/movies/intro); пересмотреть — «Обучение» → «Об игре»
HELP_TABS = ("about", "mages", "artifacts", "rules")   # вкладки «Обучения»
HELP_BASICS = ("walk", "shoot", "melee", "foe_land")    # вкладка «Маги»: что умеет любой маг (сценки — assets/demos/)
HELP_PAGES = len(HELP_TABS)
# артефакт -> герой: выпадает только ему (подобрать может любой)
HERO_ONLY_ITEMS = {"beam": "light", "clearfoe": "light", "mobpeace": "light", "invisible": "light",
                   "icewalk": "frost", "foe_freeze": "frost", "shield": "frost", "slowfoe": "frost",
                   "trees": "nature", "bear": "nature", "immune": "nature", "sentries": "nature",
                   "lasso": "fire", "firering": "fire", "triple": "fire", "rapid": "fire",
                   "zombies": "dark", "mobswap": "dark", "clones": "dark", "wall": "dark",
                   "landswap": "earth", "firmground": "earth", "speedsteal": "earth", "quake": "earth",
                   "watertrio": "water", "acidrain": "water", "evasion": "water", "foe_slow": "water",
                   "hex": "witch", "ratesteal": "shadow", "shadowstep": "shadow", "whirlpool": "tide",
                   "napalm": "bomber", "wolf": "beastmaster", "cloud": "storm",
                   "bloodrage": "phoenix", "ash": "phoenix", "firewings": "phoenix", "heat": "phoenix", "explosive": "bomber", "mine": "bomber", "rocket": "bomber", "burnstrip": "sun", "lens": "sun", "scorch": "sun", "flash": "sun", "heal_mobs": "priest", "holy_ground": "priest", "blessing": "priest", "redemption": "priest", "seal_shop": "warden", "dome": "warden", "guard_aura": "warden", "oath": "warden", "wrath": "paladin", "judgement": "paladin", "blessed_blade": "paladin", "trial": "paladin", "teleport": "wind", "shopsteal": "wind", "overclock": "wind", "gust": "wind", "homing": "storm", "chain": "storm", "static": "storm", "tornado": "tornado", "airpit": "tornado", "bulletvortex": "tornado", "updraft": "tornado", "fog": "mist", "haze": "mist", "mirage": "mist", "cloudwall": "mist", "regen": "tide", "wave": "tide", "ebb": "tide", "anchor": "abyss", "tentacle": "abyss", "pressure": "abyss", "dive": "abyss", "spellsteal": "shadow", "backstab": "shadow", "damage_steal": "necro", "bone_cage": "necro", "raise_mob": "necro", "harvest": "necro", "evil_eye": "witch", "mark": "witch", "cauldron": "witch", "biome_wall": "crystal", "thorns": "crystal", "shards": "crystal", "druze": "crystal", "hawk": "beastmaster", "pelts": "beastmaster", "alpha": "beastmaster"}



def resource_root():
    """Где лежат файлы игры: папка проекта или, внутри готовой сборки, папка распаковки."""
    unpacked = getattr(sys, "_MEIPASS", None)
    return Path(unpacked) if unpacked else Path(__file__).resolve().parent.parent


ASSETS = resource_root() / "assets"
FONTS_DIR = ASSETS / "fonts"          # шрифт внутри игры: одинаковые буквы и значки на Linux и Windows
FONT_FILES = {False: "DejaVuSansCondensed.ttf", True: "DejaVuSansCondensed-Bold.ttf"}
ICON_FILE = ASSETS / "icon.png"
ICON_ART_DIR = ASSETS / "icons"      # редактируемые PNG-иконки 32×32
MUSIC_DIR = ASSETS / "music"
SOUNDS_DIR = ASSETS / "sounds"
UPDATE_REPO = "msinitcyn/vibegame-01"     # откуда брать новые версии (GitHub Releases)
SPRITES_DIR = ASSETS / "sprites"
# Маг нарисован один раз — assets/sprites/mage.sprite (текст: палитра и кадры) в ледяных (синих) цветах.
# Красный получается заменой цветов команды: «цвет на рисунке» -> «цвет у красного».
# Остальные цвета (лицо, борода, автомат, сапоги) у обоих одинаковые.
# зомби Тьмы — спрайты мобов в трупных цветах ({"#было": "#стало"})
MOB_ZOMBIE_PALETTE = {"#4a4060": "#687a5c", "#2e2840": "#42503a", "#706488": "#96a880",
                      "#c878ff": "#c8ff78"}
MOB_RANGED_ZOMBIE_PALETTE = {"#38462c": "#787c6c", "#222c1c": "#4e5046", "#586c42": "#a0a492",
                             "#beff5a": "#78ffc8", "#ebffaa": "#c8fff0"}
MAGE_RED_PALETTE = {
    "#b9d4f0": "#dc3c32",        # мантия и шляпа
    "#6e96cd": "#8c1e23",        # тень
    "#f0f8ff": "#ff8c64",        # блик
    "#78e1ff": "#ffd646",        # ледяной кристалл -> золотая звезда
}
MAGE_GREEN_PALETTE = {
    "#b9d4f0": "#58b84a",        # мантия и шляпа
    "#6e96cd": "#2d6e2e",        # тень
    "#f0f8ff": "#b6f0a0",        # блик
    "#78e1ff": "#ffe14a",        # кристалл -> жёлтый цветок
}
MAGE_YELLOW_PALETTE = {
    "#b9d4f0": "#e8c440",        # мантия и шляпа — золотые
    "#6e96cd": "#a07c1c",        # тень
    "#f0f8ff": "#fff4b0",        # блик
    "#78e1ff": "#ffffff",        # кристалл -> белая звезда
}
MAGE_EARTH_PALETTE = {
    "#b9d4f0": "#2f6e3c",        # мантия и шляпа — тёмно-зелёные
    "#6e96cd": "#173f22",        # тень
    "#f0f8ff": "#6fae6a",        # блик
    "#78e1ff": "#d89a3c",        # кристалл -> янтарный камень
}
MAGE_BLACK_PALETTE = {
    "#b9d4f0": "#3a3046",        # мантия и шляпа — почти чёрные
    "#6e96cd": "#1e1726",        # тень
    "#f0f8ff": "#76619a",        # блик
    "#78e1ff": "#c04dff",        # кристалл -> фиолетовый огонёк
}
MAGE_WATER_PALETTE = {
    "#b9d4f0": "#3aa8c8",        # мантия и шляпа — морская волна
    "#6e96cd": "#1c6288",        # тень
    "#f0f8ff": "#b8f4ff",        # блик
    "#78e1ff": "#c8ffb0",        # кристалл -> капля/пузырь
}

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
HELP_LANDS = ("neutral", "arena", "fire", "frost", "nature", "dark", "light", "earth", "water")  # пока старые 7: справка 24 — отдельным изменением
HERO_COLOR = {
    "fire": (255, 90, 80), "phoenix": (255, 145, 70), "bomber": (235, 100, 55), "sun": (255, 200, 70),
    "light": (255, 214, 80), "priest": (255, 245, 190), "warden": (220, 230, 160), "paladin": (255, 225, 120),
    "wind": (170, 230, 255), "storm": (150, 190, 255), "tornado": (200, 215, 235), "mist": (210, 230, 240),
    "frost": (215, 238, 255), "water": (80, 200, 235), "tide": (70, 160, 220), "abyss": (50, 90, 160),
    "dark": (185, 120, 245), "shadow": (110, 80, 150), "necro": (150, 90, 180), "witch": (205, 90, 200),
    "earth": (72, 168, 96), "nature": (110, 225, 100), "crystal": (130, 200, 220), "beastmaster": (160, 120, 70),
}
HERO_SPRITE = {h: f"mage_{h}" for h in HEROES}
HERO_LAND = {
    "fire": ("bg_lava", "right"), "phoenix": ("bg_lava", "right"), "bomber": ("bg_lava", "right"),
    "sun": ("bg_lava", "right"),
    "light": ("bg_light", "left"), "priest": ("bg_light", "left"), "warden": ("bg_light", "left"),
    "paladin": ("bg_light", "left"),
    "wind": ("bg_air", "left"), "storm": ("bg_air", "left"), "tornado": ("bg_air", "left"),
    "mist": ("bg_air", "left"),
    "frost": ("bg_ice", "left"), "water": ("bg_ice", "left"), "tide": ("bg_ice", "left"),
    "abyss": ("bg_ice", "left"),
    "dark": ("bg_ash", "left"), "shadow": ("bg_ash", "left"), "necro": ("bg_ash", "left"),
    "witch": ("bg_ash", "left"),
    "earth": ("bg_grass", "left"), "nature": ("bg_grass", "left"), "crystal": ("bg_grass", "left"),
    "beastmaster": ("bg_grass", "left"),
}
DEFAULT_HERO = {"blue": "frost", "red": "fire"}      # с кого начинается выбор у каждой стороны
# кромка земли героя (светлая линия, тёмная полоса) — ею же красятся края полосы мобов
HERO_EDGE = {
    "fire": ("#96320f", "#78280e"), "phoenix": ("#96320f", "#78280e"), "bomber": ("#96320f", "#78280e"),
    "sun": ("#96320f", "#78280e"),
    "light": ("#d2a02a", "#7a5a14"), "priest": ("#d2a02a", "#7a5a14"), "warden": ("#d2a02a", "#7a5a14"),
    "paladin": ("#d2a02a", "#7a5a14"),
    "wind": ("#7ab8d8", "#356078"), "storm": ("#7ab8d8", "#356078"), "tornado": ("#7ab8d8", "#356078"),
    "mist": ("#7ab8d8", "#356078"),
    "frost": ("#6ea0d7", "#34547c"), "water": ("#6ea0d7", "#34547c"), "tide": ("#6ea0d7", "#34547c"),
    "abyss": ("#6ea0d7", "#34547c"),
    "dark": ("#783ca0", "#4e2268"), "shadow": ("#783ca0", "#4e2268"), "necro": ("#783ca0", "#4e2268"),
    "witch": ("#783ca0", "#4e2268"),
    "earth": ("#5aa046", "#284a22"), "nature": ("#5aa046", "#284a22"), "crystal": ("#5aa046", "#284a22"),
    "beastmaster": ("#5aa046", "#284a22"),
}

MUSIC_VOLUME = 0.2                # громкость музыки при уровне 5 (было 0,4 — жаловались, что громко)
MUSIC_GAIN = {"menu-01": 0.5}     # громкость отдельных треков (имя файла без .mp3): трек меню громкий сам по себе
SFX_VOLUME = 0.35                # все звуки (выстрелы, удары, артефакты, шаги) при уровне 5 — во столько раз от своих громкостей
# музыка подбирается по маске имени файла — новые треки подхватываются сами
MUSIC = {
    "menu": "menu-*.mp3",          # меню и справка, по кругу
    "game": "background-*.mp3",    # игра: все треки по очереди, вперемешку
}
MUSIC_FADE_MS = 800
SHOOT_VOLUME = 0.6
# звуки артефактов героев: артефакт -> (файл в assets/sounds, громкость; файлы разной громкости)
ITEM_SOUNDS = {"beam": ("sun-ray.mp3", 0.9), "firering": ("fire-ring.mp3", 0.45), "bear": ("bear.mp3", 0.75),
               "zombies": ("zombie.mp3", 0.55), "clones": ("clone.mp3", 0.6), "lasso": ("lasso.mp3", 0.6),
               "foe_freeze": ("frost.mp3", 0.6), "shield": ("ice-shield.mp3", 0.6), "wall": ("mirror.mp3", 0.6),
               "trees": ("tree-wall.mp3", 0.6),
               "triple": ("3shoot-effect.mp3", 0.6),    # тройной выстрел: выезжают ещё два ствола
               "heal": ("healing.mp3", 0.6),            # лечение: при подборе
               "cleanse": ("cleanse.mp3", 0.6),
               "immune": ("oak-bark.mp3", 0.6),        # дубовая кора: скрип дерева
               "mobpeace": ("mob-truce.mp3", 0.6)}     # мир с мобами
# звуки-циклы: играют, пока это происходит (шаги — маг идёт; чужая земля — горит; ледяная тропа — действует)
LOOP_SOUNDS = {"steps": ("steps.mp3", 0.32), "enemy-land": ("enemy-land.mp3", 0.35), "ice-road": ("ice-road.mp3", 0.5)}
LOOP_FADE_MS = 150
HIT_SOUND = ("hit-into-body.mp3", 0.6)   # пуля попала в мага
DEATH_SOUND = ("dying.mp3", 0.8)         # маг погиб (вылетает дух)
# правки звуков (обрезка, склейка шагов, усиление) — assets/sounds/edits.json; источники — assets/sounds/SOURCES.md

BASE_RADIUS = unit(18)
BASE_SPEED = 126                 # пикс/сек — медленнее мобов (MOB_SPEED); в ботинках — быстрее
BULLET_SPEED = 495
BULLET_R = unit(5)
SHOT_COOLDOWN = 0.35             # минимальная пауза между выстрелами; автомат — минус GEAR_FIRE за стак
MAX_HP = 30                      # жизней в начале партии
PING_EVERY = 1.0                 # по сети: раз в столько секунд мерим пинг и шлём серверу свою статистику связи
CHAT_MAX = 80                    # чат по сети: длина сообщения
CHAT_GAP = 0.4                   # не чаще одного сообщения за столько секунд (сервер)
CHAT_KEEP = 10.0                 # строка чата видна столько секунд
CHAT_BUBBLE = 4.0                # пузырь над магом — столько секунд
LOBBY_CHAT_KEEP = 20             # чат лобби: столько последних сообщений сервер помнит и показывает входящему
PAUSE_LIMIT = 3                  # сетевая игра: сколько раз за партию игрок может поставить общую паузу
PAUSE_RESUME = 3.0               # после снятия паузы — отсчёт 3-2-1, потом игра
PAUSE_COOLDOWN = 5.0             # после отсчёта столько секунд новую паузу ставить нельзя
COUNTDOWN = 3.0                  # отсчёт 3 – 2 – 1 перед каждой партией, сек (0 — без отсчёта)
TEST_HP = 1000                   # жизни в тестовом режиме
HEAL_AMOUNT = 6
# Улучшения оружия (веер, волна, скорострельность, сбивание) держатся WEAPON_TIME.
# Разных одновременно не больше WEAPON_MAX: новое вытесняет то, у которого меньше
# всего времени. Повтор того же — добавляет время, как у остальных эффектов.
WEAPON_TIME = 6.0                # сколько держится улучшение оружия, сек
WEAPON_MAX = 3

INVENTORY_SIZE = 4
TARGET_RADIUS = 70                # зона целевого артефакта: круг вокруг курсора (duel/items.py, ITEM_TARGETS)
CARRY_MAX = 6                    # артефактов при себе (ячейки + очередь) не больше — новый остаётся лежать
QUEUE_SHOWN = 3                  # сколько следующих артефактов из очереди видно рядом с ячейками
ARTIFACT_R = unit(16)
ARTIFACT_LIFETIME = 20.0         # сколько лежит на земле, потом пропадает (рядом — таймер)
# Артефакты покупаются в боковом магазине; обычные артефакты на поле больше не выпадают.
# ARTIFACT_LIFETIME остаётся для артефактов, поставленных сценками и тестами.

START_AMMO = 20                  # патронов в начале партии, верхнего лимита нет
AMMO_PACK = 20                   # патронов в пачке
AMMO_SPAWN = (10.0, 16.7)        # пачка раз в 10–16,7 с (в среднем 13,3 с ≈ 90 патронов в минуту)
AMMO_LIFETIME = 10.0             # сколько пачка лежит на поле
AMMO_COLOR = (230, 200, 90)

# Мобы приходят волнами в трёх виртуальных кольцах арены: внешнее — слабые, среднее —
# средние, внутреннее — сильные. У каждого кольца свои слоты спавна; пока моб стоит на слоте,
# слот занят, ушёл — место свободно. Интервал между волнами постоянный, после третьей минуты
# волна добавляет по одному мобу в каждое кольцо, пока кольца не заполнятся.
MOB_DELAY = 0.0                  # первая волна — сразу
MOB_EVERY = 15.0                 # интервал между волнами — всегда такой
MOB_COUNT = 4                    # мобов в первой волне (все — слабые)
MOB_HP = 6                       # жизней у слабого моба (по умолчанию для Mob)
MOB_TIERS = {
    "weak": {"hp": 6, "damage": 1, "money_mult": 0.5, "ring": "outer"},
    "medium": {"hp": 12, "damage": 2, "money_mult": 1.0, "ring": "middle"},
    "strong": {"hp": 18, "damage": 3, "money_mult": 2.0, "ring": "inner"},
}
MOB_RING_SLOTS = {"outer": 10, "middle": 6, "inner": 6}    # 1×1; в 2×2 умножается на 1.5
MOB_TOTAL_SLOTS = sum(MOB_RING_SLOTS.values())
MOB_MAX = MOB_TOTAL_SLOTS         # больше мобов на поле не бывает
MOB_MAX_HP = 18                   # больше жизней у моба не бывает
MOB_RING_RADIUS = {"outer": 0.76, "middle": 0.50, "inner": 0.263}   # доля ARENA_R
# Состав волн: (слабые, средние, сильные). После последней волны +1 в каждое кольцо за волну.
MOB_WAVE_PLAN = (
    (4, 0, 0), (6, 0, 0), (4, 2, 0), (2, 4, 0), (1, 5, 0), (1, 4, 1),
    (1, 3, 2), (1, 3, 3), (1, 2, 4), (1, 4, 5), (2, 5, 6), (3, 7, 6), (3, 7, 6),
)
MOB_RADIUS = unit(16)
MOB_SLOT_CLEAR = MOB_RADIUS * 2 + 6   # ближе этого к слоту моб считается стоящим на нём
MOB_SPEED = 115                  # пикс/сек, когда идёт на обидчика (маг 120, в ботинках 140)
MOB_DAMAGE = 1                   # урон при касании и снарядом (крипы — урон не удвоен)
BULLET_DAMAGE = 2                # урон пули мага (и двойника) — всем: магам, мобам, деревьям (колонны отражают пулю)
SENTRY_DAMAGE = 2                # урон семени лесного стража (заклинание Природы, не крип)
MOB_HIT_COOLDOWN = 1.0           # пока касается — бьёт раз в столько секунд
MOB_WINDUP = 0.1                 # замах ближнего моба перед ударом, сек (отойти успевает только быстрый)
MOB_REACH_EXTRA = 26             # удар достаёт, если маг не дальше касания + столько пикселей (маг 22, с мечом 32)
MOB_SWING_TIME = 0.25            # сколько видна дуга удара
MOB_IDLE_COLOR = (200, 200, 210) # жизни моба, пока он ни на кого не злится
MOB_TIER_COLORS = {"weak": MOB_IDLE_COLOR, "medium": (255, 210, 80), "strong": (255, 120, 90)}
# Дальнобойные мобы: каждый MOB_RANGED_EVERY-й моб волны. Злой дальнобойный подходит к цели
# на MOB_KEEP_DISTANCE от дальности и стреляет, когда цель не дальше MOB_RANGE.
MOB_RANGED_EVERY = 3
MOB_RANGE = 280                  # дальность выстрела и сколько пролетает снаряд, пикс
# Колонны арены: четыре каменные колонны по диагоналям. Они не просыпаются и не нападают —
# остаются препятствиями, от которых отскакивают пули. (Имя GUARDIAN_* — историческое.)
GUARDIAN_RADIUS = unit(22)       # размер колонны (чуть больше моба)
GUARDIAN_POST = 0.6              # посты — на диагоналях арены, на такой доле радиуса от центра
MOB_KEEP_DISTANCE = 0.8          # где останавливается: доля дальности
MOB_SHOT_SPEED = 260             # скорость снаряда, пикс/сек
MOB_SHOT_COOLDOWN = 1.2          # пауза между выстрелами, сек (маг — 0,35, стреляет чаще)
MOB_SHOT_R = unit(6)
MOB_SHOT_COLOR = (190, 255, 90)  # ядовито-зелёный — не спутать с пулями магов

# Ближний удар мага — только по мобам: всем, чей край не дальше MELEE_RANGE от края мага.
MELEE_DAMAGE = 4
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

BG = (18, 20, 28)
BLUE = (130, 200, 255)          # ледяной
RED = (255, 80, 80)
WHITE = (235, 235, 235)
GREY = (120, 120, 130)
SELF_RING = (80, 220, 120)       # зелёная рамка — артефакт усиливает тебя
BAD_TEXT = (255, 110, 90)
FOE_RING = (255, 150, 40)        # оранжевая рамка — артефакт бьёт по сопернику
ATTACK_RING = (80, 170, 255)     # синяя рамка — артефакт усиливает атаку
GEAR_RING = (225, 190, 110)      # золотая рамка — снаряжение (пассивный артефакт)

# Снаряжение — пассивные артефакты: своя ячейка у каждого, действует всю партию, повтор ничего не даёт.
# Выпадают только в арене мобов (и только они).
GEAR_ITEMS = ("boots", "armor", "gun", "sword")
RETIRED_ITEMS = ("speed", "fastshots", "wavy")   # убраны из игры: не выпадают и не в справке (эффект и /give остались)
# снаряжение складывается до GEAR_STACK раз; каждый стак прибавляет абсолютное значение
GEAR_STACK = 5
GEAR_SPEED = 11                  # ботинки: +11 пикс/с за стак (126 -> 137: уже быстрее мобов; 5 — 181)
GEAR_HP = 6                      # броня: +6 к запасу жизней за стак (и сразу +6 жизней)
GEAR_FIRE = 0.05                 # автомат: пауза между выстрелами −0,05 с за стак (0,35 -> 0,30 … 0,10)
GEAR_SWORD_FROM = 1              # меч: начиная с этого стака каждый — ещё +1 к урону удара (1 — с первого)
GEAR_REACH = 8                   # меч: удар дальше на 8 px за стак (22 -> 30: уже дальше мобов; 5 — 62)
MIN_SHOT_COOLDOWN = 0.07         # быстрее этого не стреляет никто (автомат + скорострельность)
ICON_BG = (35, 38, 52)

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
SHIELD_HP = 10                   # щит гасит столько урона (пуля — 2, меч — 4, луч — 8…) или исчезает по времени
WAVE_AMP = (25, 55)              # размах волны пули, пикс (случайно для каждой пули)
WAVE_FREQ = (1.2, 2.4)           # частота волны, раз в секунду (случайно)

CLONE_COUNT = 2                  # сколько двойников даёт артефакт
MAX_CLONES = 4                   # максимум двойников у одного игрока
CLONE_SCATTER = 0.6               # двойники и маг стоят кучкой столько секунд, потом разбредаются
CLONE_TIME = 15.0                # двойник исчезает сам через это время
CLONE_RADIUS = BASE_RADIUS        # как у мага — не отличить
CLONE_SPEED = BASE_SPEED
CLONE_HP = 4                     # жизней у двойника
CLONE_SHOT_EVERY = (0.6, 1.5)    # пауза между выстрелами двойника, сек
CLONE_TURN_EVERY = (0.4, 1.4)    # как часто двойник меняет направление
# эффекты хозяина, которые действуют и на его двойников
CLONE_EFFECTS = ("shield", "triple", "wavy", "rapid", "grow2", "shrink", "speed", "nofire", "invisible", "slow")

# Браузерная версия: к какому серверу подключаться по умолчанию (WebSocket). Для своего сервера в интернете —
# wss://имя.домен/ (Caddy или Cloudflare Tunnel дают TLS); для пробы на своём компьютере — ws://localhost:5560/.
# Сервер в интернете — первой строкой «Играть по сети» и у компьютерной игры, и в браузере.
PUBLIC_SERVER = ("Spellgunners", "wss://spellgunners.duckdns.org/")    # сервер в интернете (docs/deploy-aws.md)
WEB_SERVER = PUBLIC_SERVER[1]

RATESTEAL_TIME = 6
# производные таблицы эффектов (duel/effects.py) — старые имена оставлены для потребителей
from .effects import bad_effects as _bad_effects, durations as _durations, weapon_effects as _weapon_effects  # noqa: E402
DURATION = _durations()
BAD_EFFECTS = _bad_effects()
WEAPON_ITEMS = _weapon_effects()

# числа шагов артефактов фракций (steps хранят имена, а не значения)
HEAT_R = 180
HEAT_DAMAGE = 2
FIREWINGS_DIST = 180
ROCKET_R = 150
ROCKET_DAMAGE = 8
BURNSTRIP_R = 160
BURNSTRIP_DAMAGE = 3
LENS_LENGTH = 900
LENS_WIDTH = 26
LENS_DAMAGE = 6
HOLY_R = 180
HOLY_DAMAGE = 2
TRIAL_DIST = 140
TRIAL_DAMAGE = 6
GUST_R = 180
GUST_FORCE = 60
CHAIN_R = 180
CHAIN_DAMAGE = 4
CAULDRON_R = 150
CAULDRON_DAMAGE = 3
WAVE_LENGTH = 800
WAVE_WIDTH = 40
WAVE_DAMAGE = 4
EBB_AMMO = 6
EXPLOSIVE_SPLASH = 40
JUDGEMENT_DPS = 3
PRESSURE_HP = 6
SEAL_TIME = 5
ASH_TIME = 10
# Контур спрайта (цвет) — тёмным героям, чтобы не терялись на тёмной земле
SPRITE_GLOW = {"mage_shadow": (150, 90, 220), "mob_medium_ranged": (170, 110, 240)}
BEAR_SHEET_SCALE = 0.55        # свой лист медведя героя (крупный холст): во столько раз меньше — чуть крупнее героя
# Герой растёт (свои кадры s2_/s3_ в листе): стадия = 1 + число действующих эффектов из списка
GROW_ON = {"fire": ("rapid", "firering")}
# Каст артефактов (по видам; нет в таблице — мгновенно, без кулдауна, как раньше). Значения крутит лаборатория.
CAST_TIME = {                    # вид -> время каста, с (маг всё это время ничего не делает)
    "foe_freeze": 0.5, "lasso": 0.4, "quake": 0.6, "foe_nofire": 0.4, "foe_noitems": 0.4, "foe_invert": 0.4,
    "foe_grow": 0.3, "firering": 0.6, "beam": 0.5, "landswap": 1.0, "clones": 0.5, "zombies": 0.6,
    "heal": 0.8, "teleport": 0.3, "gust": 0.2, "shopsteal": 1.0, "speedsteal": 0.4,
}
CAST_RELEASE = {}                # вид -> момент срабатывания от начала каста, с (нет — в конце каста)
ITEM_COOLDOWN = {                # вид -> кулдаун у мага, с (с начала каста; и между зарядами пачки)
    "foe_freeze": 8, "lasso": 8, "quake": 8, "foe_nofire": 8, "foe_noitems": 8, "foe_invert": 8,
    "foe_grow": 6, "firering": 8, "beam": 8, "landswap": 15, "clones": 10, "zombies": 10,
    "heal": 6, "teleport": 5, "gust": 4, "shopsteal": 10, "speedsteal": 8,
    "triple": 2, "shrink": 2, "speed": 2, "wall": 3, "rapid": 2, "slowfoe": 2, "fastshots": 2, "shield": 3,
    "wavy": 2, "clearfoe": 3, "cleanse": 3, "mobpeace": 4, "invisible": 4, "mobswap": 4, "icewalk": 3,
    "firmground": 3, "overclock": 3, "walls": 0.5,
}
CAST_INTERRUPT = {}              # вид -> чем сбивается: набор из "damage" (попадания), "burn" (горение земли)
CAST_INTERRUPT_DEFAULT = ("damage",)
CAST_BOUND = ()                  # виды, чьё действие обрывается вместе со сбитым кастом (поток, луч)
MIRAGE_DX = 120                  # «Морок»: ложная позиция мага — смещение, пикс
MIRAGE_DY = -40
ASH_HP_SHARE = 0.3
REDEMPTION_TIME = 4
STATIC_DAMAGE = 3
UPDRAFT_TIME = 3
VORTEX_R = 90
HOMING_TURN = 4.0
BLESSED_R = 100
BLESSED_HEAL = 2
THORNS_DAMAGE = 3
BACKSTAB_FACTOR = 3
RATESTEAL_CD = 1.6
RATESTEAL_TIME = 6
HARVEST_R = 260
HARVEST_HEAL = 4
SHARDS_COUNT = 3
HOLY_TIME = 5
HOLY_DPS = 2
CAULDRON_TIME = 5
CAULDRON_DPS = 2
CAULDRON_R = 150
BURNSTRIP_TIME = 5
WALL_HOLE_TIME = 4
BIOME_WALL_HP = 30
