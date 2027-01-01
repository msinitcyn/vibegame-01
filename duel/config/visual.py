"""Вид и звук: цвета, палитры, спрайты, громкости, музыка и подписи справки."""
from .balance import HEROES

SHOP_SPRITE_SIZE = 40         # размер постройки на поле (ещё чуть меньше прежней)
SHOP_X = SHOP_SPRITE_SIZE // 2  # боковые магазины прижаты к краям
MONEY_COLOR = (255, 210, 80)
# справка: страницы артефактов героев (герои по порядку) и всего страниц
INTRO_MOVIE = "intro"            # ролик первого запуска (assets/movies/intro); пересмотреть — «Обучение» → «Об игре»
HELP_TABS = ("about", "mages", "artifacts", "rules")   # вкладки «Обучения»
HELP_BASICS = ("walk", "shoot", "melee", "foe_land")    # вкладка «Маги»: что умеет любой маг (сценки — assets/demos/)
HELP_PAGES = len(HELP_TABS)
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
HELP_LANDS = ("arena", "fire", "light", "wind", "frost", "dark", "earth")   # «Артефакты»: центральный магазин и 6 фракций
HERO_COLOR = {
    "fire": (255, 90, 80), "phoenix": (255, 145, 70), "bomber": (235, 100, 55), "sun": (255, 200, 70),
    "light": (255, 214, 80), "priest": (255, 245, 190), "warden": (220, 230, 160), "paladin": (255, 225, 120),
    "wind": (170, 230, 255), "storm": (150, 190, 255), "tornado": (200, 215, 235), "mist": (210, 230, 240),
    "frost": (215, 238, 255), "water": (80, 200, 235), "tide": (70, 160, 220), "abyss": (50, 90, 160),
    "dark": (185, 120, 245), "shadow": (110, 80, 150), "necro": (150, 90, 180), "witch": (205, 90, 200),
    "earth": (72, 168, 96), "nature": (110, 225, 100), "crystal": (130, 200, 220), "beastmaster": (160, 120, 70),
}
SPELL_TEXT = (255, 222, 140)     # названия заклинаний (выбор, магазин, подсказки, справка) — у всех один цвет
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
               "mobpeace": ("mob-truce.mp3", 0.6),     # мир с мобами
               "mirage": ("mirage.mp3", 0.6), "haze": ("tailwind.mp3", 0.6), "landswap": ("land-swap.mp3", 0.6),
               "bulletvortex": ("bullet-wind.mp3", 0.6), "holy_ground": ("holy-ground.mp3", 0.6),
               "hawk": ("eagle.mp3", 0.6), "foe_noitems": ("nullify.mp3", 0.6), "blackhole": ("black-hole.mp3", 0.6),
               "static": ("static.mp3", 0.6), "bone_cage": ("bone-hands.mp3", 0.6),
               "rocket": ("rocket-flight.mp3", 0.6),   # ракета: звук полёта; взрыв — ROCKET_BLAST_SOUND
               "wave": ("wave-start.mp3", 0.6)}        # «Волна»: каст — простилается река; волны — WAVE_SOUND
# звуки-циклы: играют, пока это происходит (шаги — маг идёт; чужая земля — горит; ледяная тропа — действует)
LOOP_SOUNDS = {"steps": ("steps.mp3", 0.32), "enemy-land": ("enemy-land.mp3", 0.35), "ice-road": ("ice-road.mp3", 0.5)}
LOOP_FADE_MS = 150
HIT_SOUND = ("hit-into-body.mp3", 0.6)   # пуля попала в мага
DEATH_SOUND = ("dying.mp3", 0.8)         # маг погиб (вылетает дух)
ROCKET_BLAST_SOUND = ("rocket-blast.mp3", 0.7)   # ракета упала и взорвалась (событие rocket_blast)
CHEST_SOUND = ("buy-a-cast.mp3", 0.7)         # сундук открыт (событие chest; заглушка)
CHEST_OPEN_TIME = 0.3                          # крышка сундука откидывается за столько секунд
CHEST_POPUP_TIME = 1.4                         # награда из сундука взлетает и тает за столько секунд
BOSS_DASH_SOUND = ("bear.mp3", 0.8)          # рывок Тарана (событие boss_dash; заглушка — рёв медведя)
MELEE_SOUND = ("slash.mp3", 1.5)               # удар посохом мага (событие melee; громкость × SFX_VOLUME, не больше 1); мобы — свой взмах
FIRE_FX_TIME = 0.8                             # сколько живёт метка срабатывания артефакта (анимация)
FEAR_SOUND = ("fear-scream.mp3", 0.6)          # «Страх» Тьмы: маг вскрикивает вместе с кадрами испуга (раз, при касте)
STYLE_SOUNDS = {                               # выстрел по стилю атаки (событие = стиль; shot — только пуля); заглушки
    "ray": ("sun-ray.mp3", 0.35),
    "spear": ("frost.mp3", 0.4),
    "bounce": ("shoot03.mp3", 0.4),
    "push": ("bullet-wind.mp3", 0.4),
    "toxin": ("cleanse.mp3", 0.35),
    "pellets": ("3shoot-effect.mp3", 0.4),
}
TRAP_SOUNDS = {                                # ловушки подземелья (события trap_warn / trap_hit; заглушки)
    "warn": ("static.mp3", 0.3),
    "spikes": ("slash.mp3", 0.6),
    "fire_strip": ("fire-ring.mp3", 0.5),
    "turret": ("shoot03.mp3", 0.5),
}
TRAP_SOUND_R = 420                             # ловушку слышно не дальше стольких пикс от своего мага
ADVENTURE_SHADOWS = True                       # полумрак и свет подземелья на клиенте (выкл. — всё видное светло)
LIGHT_FPS_LOSS = 5                             # свет на уровне отнимает не больше стольких кадров в секунду
ADVENTURE_AMBIENT = 0.82                            # подземелье: темнота непосвечённого на виду (доля чёрного)
DARK_LIT_MIN = 0.45                            # освещённое — не темнее этой доли света (у края радиуса света)
DARK_FLICKER = 0.08                            # мерцание факелов: яркость света гуляет на столько
FEAR_FPS = 6.0                                 # кадров испуга в секунду (dirN_fear1…K в mage3d.json; 8 кадров ≈ крик)
WAVE_SOUND = ("wave-splash.mp3", 0.6)           # «Волна»: всплеск на каждую волну (событие surge; первые 1.5 с — edits.json)
BUY_SOUND = ("buy-a-cast.mp3", 0.6)      # покупка в магазине (монетка); раньше играл звук самого артефакта
# правки звуков (обрезка, склейка шагов, усиление) — assets/sounds/edits.json; источники — assets/sounds/SOURCES.md
AMMO_COLOR = (190, 175, 255)      # заряды посоха — сиреневые, как кристалл на значке (деньги — золотые)
MOB_IDLE_COLOR = (200, 200, 210) # жизни моба, пока он ни на кого не злится
MOB_TIER_COLORS = {"weak": MOB_IDLE_COLOR, "medium": (255, 210, 80), "strong": (255, 120, 90)}
MOB_SHOT_COLOR = (190, 255, 90)  # ядовито-зелёный — не спутать с пулями магов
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
ICON_BG = (35, 38, 52)
# Контур спрайта (цвет) — тёмным героям, чтобы не терялись на тёмной земле
SPRITE_GLOW = {"mage_shadow": (150, 90, 220)}
# Мобы-варианты: одна модель — три уровня, другой оттенок (поворот, градусы) и размер (множитель к листу модели).
# Свой лист с тем же именем (assets/sprites/<имя>.json) главнее. Скелет-стрелок лежит в skeleton_ranged.* (не в игре).
MOB_VARIANTS = {
    "mob_medium_ranged": ("mob_weak_ranged", {"hue": 150, "scale": 1.25}),
}
BEAR_SHEET_SCALE = 0.55        # свой лист медведя героя (крупный холст): во столько раз меньше — чуть крупнее героя
# Герой растёт (свои кадры s2_/s3_ в листе): стадия = 1 + число действующих эффектов из списка
GROW_ON = {"fire": ("rapid", "firering")}

# Полоска «сколько ещё действует» под магом (эффект, а с ним и полное время — в снимке effects_full) и под
# призванными, двойниками, зомби, трентами: цвет — по виду; вид без цвета — TIMER_COLOR
TIMER_EFFECTS = ("bear", "freeze", "mirage")
TIMER_COLOR = (225, 225, 235)
TIMER_COLORS = {"bear": (210, 150, 80), "freeze": (150, 215, 255), "mirage": (220, 220, 240), "ash": (255, 140, 60),
                "avatar": (170, 225, 255), "sentries": (110, 200, 120), "hawk": (210, 180, 120),
                "clones": (200, 170, 255), "zombies": (150, 220, 120)}

ICON_ALIAS = {"splash": "watertrio", "bone_cage": "zombies", "zombies": "raise_mob", "vampirism": "damage_steal", "rewind": "dive", "manadrain": "ebb"}                      # вид -> чья картинка (своей пока нет)
__all__ = [n for n in list(globals()) if n.isupper()]
