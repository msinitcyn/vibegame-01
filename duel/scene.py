"""Сцена: маленькая настоящая партия по сценарию — общий движок для сценок «Обучения» (duel/demos.py)
и роликов (duel/movie.py). Плюс общие сервисы: участок поля без искажений (fit_view) и тряска (Shake) —
ими пользуется и сама игра.

Сценарий сцены (JSON или словарь из Python):

    {
      "length": 4.0,                            // сколько секунд идёт сцена
      "speed": 0.7,                             // скорость (0,5 — вдвое медленнее)
      "heroes": {"blue": "fire", "red": "frost"},
      "lands": ["fire", "frost"],               // фон земель (необязательно; иначе — по героям)
      "camera": [x, y, w, h],                   // участок поля (расширяется до пропорций кадра, без искажений)
      "setup": {
        "blue": {"x": 400, "y": 150, "hp": 15, "hp_lost": 6, "hidden": true},   // всё, кроме x, y, — по желанию
        // "offstage": true — маг «за кадром»: не виден, пули, снаряды и лучи его не задевают
        "red": {...},
        "mobs": [{"x": 500, "y": 150, "hp": 3, "ranged": false, "angry": false, "target": "blue"}],
        "artifacts": [{"kind": "heal", "x": 470, "y": 150}],
        "guardians": ["blue"]                   // колонны арены этих сторон остаются
      },
      "mortal_mobs": true,                      // мобы гибнут (и роняют артефакты); иначе — бессмертны
      "mortal_players": true,                   // маг может погибнуть (дух вылетает); иначе — жизни восстанавливаются
      "script": [                               // вызовы API сцены (методы Scene из API) по времени
        {"t": 0.5, "do": "cast", "who": "blue", "item": "lasso"},
        {"t": [1, 3], "every": 0.35, "do": "fire", "who": "red", "at": "blue"},
        {"t": [0.5, 2], "do": "move", "who": "red", "dir": [0, 1]}     // [от, до] — это t и time
      ]
    }

Маги в сцене не погибают (жизни кончились — снова полные); мобы — только при "mortal_mobs".
Мобов-волн, пачек патронов и колонн арены нет — только то, что в сценарии.
"""
import math
import time
from .heroes import stat_of
from .rules.hazards import Lava, Trap
from collections import Counter

from . import field
from .commands import Command
from .config import (COIN_POPUP_TIME, HP_UNIT, ITEM_PRICES, MOB_TIERS, MONEY_COLOR, REVEAL_TIME, SCENE_RAY_HOLD, SHOP_PAD,
                     SHOP_ROW_H, SHOP_WIDTH, TOP)
from .entities import Artifact, Mob
from .match import STEP, Match
from .snapshot import snapshot

FIELD = (0, TOP, field.default().width, field.default().bottom - TOP)   # поле карты без верхней панели
DIRS8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

# методы Scene, которые может вызывать сценарий
API = ("view", "move", "walk_to", "aim", "fire", "melee", "burn", "cast", "use", "teleport", "appear", "vanish", "hero", "mob", "camp",
       "drop", "send", "gear", "buy", "camera", "follow", "shake", "speed")


def ease(k):
    """Плавно 0..1 (медленно в начале и в конце)."""
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


def fit_view(view, aspect, bounds=FIELD):
    """Участок поля (x, y, w, h) в пропорциях aspect (ширина / высота): расширяется вокруг того же центра;
    больше поля — уменьшается целиком (пропорции важнее: круги остаются кругами); за край поля не выходит."""
    x, y, w, h = (float(v) for v in view)
    bx, by, bw, bh = bounds
    cx, cy = x + w / 2, y + h / 2
    if w / h > aspect:
        h = w / aspect
    else:
        w = h * aspect
    k = min(1.0, bw / w, bh / h)
    w, h = w * k, h * k
    x = max(bx, min(cx - w / 2, bx + bw - w))
    y = max(by, min(cy - h / 2, by + bh - h))
    return (x, y, w, h)


class Shake:
    """Тряска (кадра ролика или поля в игре): сила в пикселях, затухает за seconds. Часы — свои
    (время сцены) или time.monotonic (игра)."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.power0, self.since, self.seconds = 0.0, 0.0, 0.0

    def start(self, power, seconds):
        """Сильнее текущей — заменяет её; слабее — не мешает."""
        if self.power() < power:
            self.power0, self.since, self.seconds = float(power), self.clock(), float(seconds)

    def power(self):
        left = self.seconds - (self.clock() - self.since)
        return self.power0 * min(1.0, left / self.seconds) if left > 0 and self.seconds else 0.0

    def offset(self):
        k = self.power()
        if k <= 0:
            return 0, 0
        t = self.clock()
        return int(math.sin(t * 53) * k), int(math.cos(t * 41) * k)


def _span(t):
    return (float(t[0]), float(t[1])) if isinstance(t, (list, tuple)) else (float(t), None)


class Scene:
    """Сцена: своя партия, свои часы и API, которым её программируют (сценарий зовёт те же методы).
    who — "blue" / "red"; точки — координаты поля. aspect — пропорции кадра (камера без искажений)."""

    def __init__(self, data, aspect=16 / 9):
        self.data = data
        self.aspect = aspect
        self.length = float(data.get("length", 4.0))
        self.reset()

    def reset(self):
        d = self.data
        self.rate = max(0.05, float(d.get("speed", 1.0) or 1.0))
        # сценки и ролики — на карте партии (поле 1×1): расставлены по ней
        m = Match(seed=int(d.get("seed", 1)), heroes=d.get("heroes") or {})
        m.level_gate = False                  # сценки и ролики покупают что угодно
        m.ammo_timer = {p: 1e9 for p in m.players}
        m.supply = []                                 # сценке точки снабжения не нужны
        m.next_wave = 1e9
        setup = d.get("setup") or {}
        keep = setup.get("guardians") or []
        m.obstacles = [o for o in m.obstacles if (o.kind != "column" or o.side in keep)
                       and (o.kind != "tree" or setup.get("forest"))]     # ролики — без леса, если не просили
        m.mobs, m.artifacts, m.ammo_packs = [], [], []
        self.match = m
        self.mortal = bool(d.get("mortal_mobs"))
        self.mortal_players = bool(d.get("mortal_players"))   # маг может погибнуть (сцена «Побеждай»)
        self.shop = d.get("shop")                  # сцена магазина: панель и покупки
        self.bought = Counter()
        self.dead_at = None                   # когда партия сцены встала (итог)
        self.death_seen = {}                  # погибший маг -> время сцены, когда погиб (для анимации духа)
        self.lands = tuple(d["lands"]) if d.get("lands") else None
        self.hidden = set()
        self.vanishing = {}                   # кто исчезает: с какого времени
        for p in m.players:
            spot = setup.get(p.id) or {}
            p.x, p.y = float(spot.get("x", p.x)), float(spot.get("y", p.y))
            # жизни в сценах записаны в прежних единицах (HP_UNIT = 1): умножаем — сцены не переписывать
            p.hp = p.max_hp = round(spot["hp"] * HP_UNIT) if "hp" in spot else p.max_hp
            p.hp -= round(spot.get("hp_lost", 0) * HP_UNIT)            # ранен с начала (сценка лечения)
            p.ammo = int(spot.get("ammo", 999))
            p.money = int(spot.get("money", p.money))
            if "mana" in spot:
                p.mana = float(spot["mana"])
            for kind in spot.get("items") or []:        # артефакты в сумке с начала (кражу видно)
                p.inventory.add(kind)
            if spot.get("hidden"):
                self.hidden.add(p.id)
            if spot.get("offstage"):          # соперник «где-то далеко»: не виден, пули сквозь него
                p.offstage = True
                self.hidden.add(p.id)
        for a in setup.get("artifacts") or []:
            self.drop(a["kind"], a["x"], a["y"])
        self.calm = []
        for mob in setup.get("mobs") or []:
            self.mob(**mob)
        for camp in setup.get("camps") or []:
            self.camp(**camp)
        for w in setup.get("walls") or []:            # стены подземелья: {kind, x, y, angle, len}
            m.add_obstacle(w.get("kind", "maze_wall"), float(w["x"]), float(w["y"]), float(w.get("angle", 0.0)),
                           float(w["len"]))
        for lv in setup.get("lava") or []:            # ручьи лавы: {x0, y0, x1, y1}
            m.lava.append(Lava(float(lv["x0"]), float(lv["y0"]), float(lv["x1"]), float(lv["y1"])))
        for tr in setup.get("traps") or []:           # ловушки: {kind, x, y, [x1, y1], [shift]}
            x, y = float(tr["x"]), float(tr["y"])
            ob = m.add_obstacle("turret", x, y) if tr["kind"] == "turret" else None
            m.traps.append(Trap(tr["kind"], x, y, float(tr.get("shift", 0.0)), tr.get("x1"), tr.get("y1"), obstacle=ob))
        m.number_new()
        self.t = 0.0
        self.acc = 0.0
        self.events = []
        self.moves = {}                       # кто идёт: (dx, dy, до какого времени)
        self.walks = {}                       # кто идёт к точке: (x, y, до какого времени)
        self.holds = {}                       # кто держит атаку (луч): до какого времени
        self.pending = {p.id: Command() for p in m.players}
        self.cam = fit_view(d.get("camera") or d.get("view") or FIELD, self.aspect)
        self.cam_move = None                  # переезд камеры: (откуда, куда, начало, длина)
        self.following = None                 # (кто, ширина участка)
        self.shaker = Shake(clock=lambda: self.t)
        self.script = list(d.get("script") or [])
        self.view_team = d.get("view_team")    # чьими глазами (сценарий меняет: "do": "view")
        self.done = set()
        self.control = {}                     # кем управляет игрок: who -> Command (комната-сценарий)

    # ------------------------------------------------------------------ API сцены

    def player(self, who):
        return self.match.player(who)

    def _point(self, at):
        if isinstance(at, str):
            p = self.player(at)
            return p.x, p.y
        return float(at[0]), float(at[1])

    def move(self, who, dir, time=0.5):
        """Идти в направлении dir ([dx, dy], каждое -1/0/1) time секунд."""
        self.walks.pop(who, None)
        self.moves[who] = (int(dir[0]), int(dir[1]), self.t + time)

    def view(self, team=None, time=None):
        """Смотреть глазами команды team (дым прячет от неё врагов); None — общий взгляд."""
        self.view_team = team

    def walk_to(self, who, x, y, time=10.0):
        """Идти к точке (по 8 направлениям, как игрок), пока не дойдёт (или time секунд)."""
        self.moves.pop(who, None)
        self.walks[who] = (float(x), float(y), self.t + time)

    def aim(self, who, at, time=None):
        """Прицел на мага ("red"), ближайшего моба ("mob") или точку [x, y] — как курсор: и направление, и расстояние (огненный круг — туда)."""
        p = self.player(who)
        if at == "mob":                       # ближайший живой моб (нет — прицел не меняется)
            alive = [u for u in self.match.mobs if u.alive]
            if not alive:
                return
            u = min(alive, key=lambda u: math.hypot(u.x - p.x, u.y - p.y))
            at = [u.x, u.y]
        x, y = self._point(at)
        ox, oy = (p.mirage_x, p.mirage_y) if "mirage" in p.effects else (p.x, p.y)   # «Мираж»: целится копия
        p.aim = math.atan2(y - oy, x - ox)
        p.reach = math.hypot(x - ox, y - oy)

    def fire(self, who, at=None, time=None):
        if at is not None:
            self.aim(who, at)
        p = self.player(who)
        p.ammo = max(p.ammo, 99)
        self.pending[who].fire = True
        if stat_of(p, "attack") == "ray":         # луч — пока зажата атака: держим time (или SCENE_RAY_HOLD) секунд
            self.holds[who] = self.t + (float(time) if time else SCENE_RAY_HOLD)

    def melee(self, who, time=None):
        self.pending[who].melee = True

    def burn(self, who, time=None):
        """«Жжение земли» мага who."""
        self.pending[who].burn = True

    def cast(self, who, item, at=None, time=None):
        """Применить артефакт (at — сначала прицелиться)."""
        if at is not None:
            self.aim(who, at)
        self.match.apply_marked(self.player(who), item)      # с меткой срабатывания — видна вспышка артефакта

    def use(self, who, item=None, slot=None, time=None):
        """Применить артефакт из инвентаря, как игрок (ячейка slot или та, где лежит item)."""
        p = self.player(who)
        if slot is None and item in p.inventory.kinds():
            slot = p.inventory.kinds().index(item)
        if slot is not None:
            self.pending[who].use_slot = int(slot)

    def send(self, who, at, zombies=False, time=None):
        """Послать своего орла (ястреба) — или зомби (zombies) — в точку [x, y] или к магу: как щелчок по нему и по полю."""
        self.pending[who].summon_to = tuple(self._point(at)) + ((1,) if zombies else ())

    def teleport(self, who, x, y, time=None):
        p = self.player(who)
        p.x, p.y = float(x), float(y)

    def appear(self, who, x=None, y=None, hero=None, time=None):
        """Проявиться (из марева и искр), можно — в другом месте и другим героем."""
        p = self.player(who)
        if x is not None:
            p.x, p.y = float(x), float(y)
        if hero:
            p.hero = hero
        self.hidden.discard(who)
        self.vanishing.pop(who, None)
        p.reveal = REVEAL_TIME

    def vanish(self, who, time=None):
        """Раствориться (за REVEAL_TIME), потом мага не видно."""
        self.vanishing[who] = self.t

    def hero(self, who, hero, time=None):
        """Сменить героя: маг проявляется заново уже другим."""
        self.appear(who, hero=hero)

    def mob(self, x, y, hp=3, ranged=False, angry=False, target=None, time=None, kind=None):
        """Поставить моба: спокойный (не нападает) или злой (target — на кого идёт). Без "mortal_mobs" — бессмертный.
        kind — вид моба как в партии ("weak_melee", "medium_ranged", …, "roll", "bomb"): жизни, урон, особенность
        и картинка — его (hp тогда не нужен); без kind — прежний моб с hp в прежних единицах."""
        if kind is not None:
            unit = self.kind_mob(float(x), float(y), kind)
        else:
            unit = Mob(float(x), float(y), round(hp * HP_UNIT), ranged=bool(ranged))   # hp — в прежних единицах
        unit.immortal = not self.mortal
        self.match.mobs.append(unit)
        if not angry:
            self.calm.append(unit)
        elif target:
            unit.target = self.player(target)
        return unit

    def kind_mob(self, x, y, kind):
        """Моб вида kind — с жизнями, уроном и особенностями, как в лагерях партии (rules/mobs.py: spawn_cell_mobs)."""
        from .config import MOB_BALL_DAMAGE, MOB_BALL_HP, MOB_BALL_SIZE, MOB_BALL_SPEED, MOB_BOMB_HP, MOB_BOMB_SIZE, \
            MOB_RADIUS, MOB_RANGED_HP
        if kind.startswith("boss_"):           # босс: "boss_charger" — ключ BOSSES после boss_
            from .rules.bosses import make_boss
            unit = make_boss(Mob, kind[5:], x, y)
            unit.home = None                  # в сцене без поводка
            return unit
        if kind in ("roll", "bomb"):
            data = MOB_TIERS["strong"]
            bomb = kind == "bomb"
            unit = Mob(x, y, hp=max(1, round(data["hp"] * (MOB_BOMB_HP if bomb else MOB_BALL_HP))), tier="strong",
                       damage=data["damage"] if bomb else max(1, round(data["damage"] * MOB_BALL_DAMAGE)))
            unit.roll, unit.bomb = True, bomb
            unit.radius = MOB_RADIUS * (MOB_BOMB_SIZE if bomb else MOB_BALL_SIZE)
            unit.speed_k = 1.0 if bomb else MOB_BALL_SPEED
            return unit
        tier, how = kind.split("_")
        data = MOB_TIERS[tier]
        ranged = how == "ranged"
        return Mob(x, y, hp=max(1, round(data["hp"] * (MOB_RANGED_HP if ranged else 1.0))), ranged=ranged, tier=tier,
                   damage=data["damage"])

    def camp(self, cell, tier="weak", hp_left=None, land=100, angry=False, time=None):
        """Лагерь мобов на клетке поля — как волна в партии: пятно земли мобов и пачка на местах CAMP_SLOTS
        (жизни тира; hp_left — сколько осталось, «бой уже идёт»). Лагерь перебит — земля сходит сама."""
        m = self.match
        data = dict(MOB_TIERS[tier])
        before = len(m.mobs)
        m.grow_mob_blob(cell)
        m.mob_blobs[cell].r = max(m.mob_blobs[cell].r, float(land))     # пятно сразу заметное
        m.spawn_cell_mobs(cell, tier, data)
        for unit in m.mobs[before:]:
            unit.immortal = not self.mortal
            if not angry:
                unit.home = None              # спокойные — стоят; злые — как в партии: агрятся на выстрел, поводок
            if hp_left is not None:
                unit.hp = min(unit.hp, int(hp_left))
            if not angry:
                self.calm.append(unit)

    def drop(self, kind, x, y, time=None):
        """Бросить артефакт на поле."""
        self.match.artifacts.append(Artifact(float(x), kind, float(y)))

    def gear(self, who, kind, time=None):
        self.match.take_gear(self.player(who), kind)

    def buy(self, who, kind, time=None):
        """Купить артефакт в магазине, на котором стоит маг (для сцены ролика)."""
        if self.match.buy(self.player(who), kind):
            self.bought[kind] += 1

    def overlay(self, img, game):
        """Поверх кадра сцены: панель магазина (товары, наведение с подсказкой, покупки) и «нажатие» кнопки."""
        import pygame                                 # рисование — только у клиента; сервер ставит сцену без pygame
        self.draw_press(img)
        cfg = self.shop
        if not cfg:
            return
        if isinstance(cfg, str):
            cfg = {"kind": cfg}
        if self.t < float(cfg.get("show_at", 0)):
            return
        shop = next((x for x in self.match.shops if x.kind == cfg.get("kind")), None)
        if shop is None:
            return
        stock = self.match.shop_stock(shop)
        if not stock:
            return
        hover = None
        if cfg.get("hover") and self.t >= float(cfg["hover"][0]):
            hover = cfg["hover"][1]
        side = cfg.get("side", "blue")
        x0 = 4 if side == "blue" else img.get_width() - SHOP_WIDTH - 4
        y0 = 4
        h = 2 * SHOP_PAD + SHOP_ROW_H * len(stock)
        panel = pygame.Surface((SHOP_WIDTH, h), pygame.SRCALPHA)
        panel.fill((8, 9, 15, 245))
        pygame.draw.rect(panel, (245, 210, 120), panel.get_rect(), 2)
        for i in range(1, len(stock)):
            y = SHOP_PAD + i * SHOP_ROW_H - 1
            pygame.draw.line(panel, (34, 32, 44), (3, y), (SHOP_WIDTH - 4, y), 1)
        img.blit(panel, (x0, y0))
        from .icons import draw_icon
        for i, kind in enumerate(stock):
            cy = y0 + SHOP_PAD + i * SHOP_ROW_H + SHOP_ROW_H // 2
            row = pygame.Rect(x0 + 1, y0 + SHOP_PAD + i * SHOP_ROW_H, SHOP_WIDTH - 2, SHOP_ROW_H)
            if self.bought.get(kind):
                pygame.draw.rect(img, (44, 64, 48), row)
                pygame.draw.rect(img, (245, 210, 120), row, 1)
            elif hover == kind:
                pygame.draw.rect(img, (42, 48, 68), row, border_radius=3)
                pygame.draw.rect(img, (245, 210, 120), row, 1, border_radius=3)
            draw_icon(img, kind, (x0 + 18, cy), 13, level=False)
            price = ITEM_PRICES.get(kind, 0)
            txt = game.app.small.render(str(price), True, MONEY_COLOR)
            img.blit(txt, txt.get_rect(midleft=(x0 + 36, cy)))
        if hover in stock:                        # подсказка к товару под курсором — как в партии
            i = stock.index(hover)
            cy = y0 + SHOP_PAD + i * SHOP_ROW_H + SHOP_ROW_H // 2
            self.draw_tooltip(img, game, hover, (x0 + SHOP_WIDTH - 10, cy), left_of=x0 if side != "blue" else None)

    def draw_tooltip(self, img, game, kind, at, left_of=None):
        """Подсказка товара: имя, описание, цена; стрелка курсора на строке."""
        import pygame                                 # рисование — только у клиента; сервер ставит сцену без pygame
        from .items import ITEMS, item_help, item_name
        title = game.app.small.render(item_name(kind), True, (255, 230, 140))
        lines = game.ui.wrap(item_help(kind), 260, game.app.tiny_text)[:5]
        body = [game.app.tiny_text.render(line, True, (235, 235, 240)) for line in lines]
        price = game.app.tiny_text.render(str(ITEM_PRICES.get(kind, 0)), True, MONEY_COLOR)
        w = 280
        h = 12 + title.get_height() + 6 + len(body) * 15 + 8 + price.get_height() + 10
        box = pygame.Rect(at[0] + 14, at[1] + 10, w, h)
        if left_of is not None:                     # панель справа — подсказка слева от неё
            box.right = left_of - 6
        box.clamp_ip(img.get_rect())
        back = pygame.Surface(box.size, pygame.SRCALPHA)
        back.fill((8, 10, 17, 245))
        img.blit(back, box)
        pygame.draw.rect(img, ITEMS[kind][1], box, 2, border_radius=6)
        img.blit(title, (box.x + 10, box.y + 8))
        yy = box.y + 10 + title.get_height() + 4
        for line in body:
            img.blit(line, (box.x + 10, yy))
            yy += 15
        img.blit(price, (box.x + 10, yy + 6))
        x, y = at                                   # курсор-стрелка
        arrow = [(x, y), (x, y + 16), (x + 4, y + 12), (x + 8, y + 19), (x + 11, y + 17), (x + 7, y + 11), (x + 12, y + 11)]
        pygame.draw.polygon(img, (255, 255, 255), arrow)
        pygame.draw.polygon(img, (0, 0, 0), arrow, 1)

    def draw_press(self, img):
        """«Нажатие» кнопки жжения земли: крупный полупрозрачный значок посреди кадра — вдавливается и тает."""
        import pygame                                 # рисование — только у клиента; сервер ставит сцену без pygame
        press = self.data.get("press")
        if not isinstance(press, dict) or "key" in press:      # клавиши-колпачки рисует только новый клиент
            return
        t = self.t - float(press.get("at", 0))
        life = float(press.get("time", 1.0))
        if not 0 <= t < life:
            return
        k = t / life
        size = round(img.get_height() * float(press.get("size", 0.28)) * (1 - 0.18 * math.sin(min(1.0, k * 3) * math.pi)))
        icon = pygame.Surface((size, size), pygame.SRCALPHA)
        rect = icon.get_rect()
        hot = k > 0.25
        pygame.draw.rect(icon, (150, 50, 12) if hot else (22, 24, 34), rect, border_radius=size // 8)
        pygame.draw.rect(icon, (255, 220, 120) if hot else (90, 140, 255), rect, max(2, size // 22), border_radius=size // 8)
        cx, cy, r = size / 2, size / 2 + size * 0.03, size * 0.36
        flame = [(cx, cy - r - size * 0.06), (cx + r * 0.75, cy), (cx + r * 0.45, cy + r * 0.7), (cx, cy + r * 0.85),
                 (cx - r * 0.45, cy + r * 0.7), (cx - r * 0.75, cy)]
        inner = [(x * 0.55 + cx * 0.45, y * 0.55 + (cy + r * 0.4) * 0.45) for x, y in flame]
        pygame.draw.polygon(icon, (255, 120, 30), [(round(x), round(y)) for x, y in flame])
        pygame.draw.polygon(icon, (255, 220, 90), [(round(x), round(y)) for x, y in inner])
        icon.set_alpha(int(170 * (1 - max(0.0, k - 0.5) / 0.5)))
        img.blit(icon, icon.get_rect(center=(round(img.get_width() * float(press.get("x", 0.5))),
                                             round(img.get_height() * float(press.get("y", 0.5))))))

    def camera(self, view, time=0.0):
        """Камера на участок view ([x, y, w, h]) — сразу или плавно за time секунд."""
        self.following = None
        target = fit_view(view, self.aspect)
        if time and time > 0:
            self.cam_move = (self.cam, target, self.t, float(time))
        else:
            self.cam, self.cam_move = target, None

    def follow(self, who, w=420, time=None):
        """Камера следит за магом (участок шириной w); who=None — перестать."""
        self.cam_move = None
        self.following = (who, float(w)) if who else None

    def shake(self, power=6, time=0.4):
        """Тряска кадра: сила (пиксели), сколько секунд (затухает)."""
        self.shaker.start(power, time)

    def speed(self, k, time=None):
        """Скорость сцены: 0.5 — замедление вдвое, 1 — обычная."""
        self.rate = max(0.05, float(k))

    # ------------------------------------------------------------------ ход сцены

    def run_script(self):
        for i, a in enumerate(self.script):
            name = a.get("do")
            if name not in API:
                continue
            start, end = _span(a.get("t", 0))
            every = float(a.get("every", 0) or 0)
            n = int((self.t - start) / every + 1e-9) if every and self.t >= start else 0
            if self.t < start or (every and end is not None and self.t > end) or (i, n) in self.done:
                continue
            self.done.add((i, n))
            kwargs = {k: v for k, v in a.items() if k not in ("t", "do", "every")}
            if end is not None and not every:
                kwargs.setdefault("time", end - start)      # «t»: [от, до] — это t и time
            getattr(self, name)(**kwargs)

    def commands(self):
        out = self.pending
        self.pending = {p.id: Command() for p in self.match.players}
        for who, (dx, dy, until) in list(self.moves.items()):
            if self.t > until:
                del self.moves[who]
            else:
                out[who].move = (dx, dy)
        for who, (x, y, until) in list(self.walks.items()):
            p = self.player(who)
            dx, dy = x - p.x, y - p.y
            if self.t > until or math.hypot(dx, dy) <= 6:
                del self.walks[who]
                continue
            out[who].move = DIRS8[round(math.atan2(dy, dx) / (math.pi / 4)) % 8]
        for who, until in list(self.holds.items()):
            if self.t > until:
                del self.holds[who]
            else:
                out[who].hold = True
        out.update(self.control)
        return out

    def step(self):
        """Один такт сцены: сценарий, партия, никто из магов не гибнет."""
        self.t += STEP
        self.run_script()
        m = self.match
        calm_at = [(u, u.x, u.y) for u in self.calm]  # спокойные стоят: урон (горение) не сдвигает их ни на шаг
        pushed = bool(m.pull_zones)                   # «Порыв», «Водоворот»: толкают и спокойных — там и стоят
        events = m.step(STEP, self.commands())
        pushed = pushed or bool(m.pull_zones)
        if not self.mortal_players:                   # бессмертные маги не «погибают» — и звука гибели нет
            events = [e for e in events if e[0] != "dead"]
        self.events += events
        self.coins = [[x, y, n, left - STEP] for x, y, n, left in getattr(self, "coins", []) if left > STEP]
        for ev in events:                             # добил моба — монета взлетает с него (как в партии)
            if ev[0] == "bounty":
                self.coins.append([ev[1], ev[2], ev[3], COIN_POPUP_TIME])
        for unit, x, y in calm_at:                    # спокойные мобы не идут и не бьют
            unit.target = None
            if not pushed:
                unit.x, unit.y = x, y
        if self.mortal_players:                       # маг может погибнуть: партия кончилась — запомнить когда
            if m.winner and self.dead_at is None:
                self.dead_at = self.t
                m.bullets, m.mob_shots, m.hits = [], [], []   # партия встала — пули и вспышки не висят
        else:
            for p in m.players:                       # маг не гибнет: кончились жизни — снова полные
                if p.hp <= 0 or p.dead_at is not None:
                    p.hp, p.dead_at = p.max_hp, None
            m.winner, m.end_at = None, None
        for who, since in list(self.vanishing.items()):
            if self.t - since >= REVEAL_TIME:
                del self.vanishing[who]
                self.hidden.add(who)

    def update(self, dt):
        """Сцена идёт dt секунд (на своей скорости). Часы сцены идут вместе с её тактами: на медленном
        компьютере или в браузере (редкие кадры) сцена идёт медленнее, но сценарий и партия не расходятся."""
        self.acc += min(dt * self.rate, 0.1)          # за кадр — не больше 0,1 с партии
        while self.acc >= STEP:
            self.acc -= STEP
            self.step()
        self.update_camera(dt)

    def update_camera(self, dt):
        if self.cam_move:
            a, b, t0, length = self.cam_move
            k = ease((self.t - t0) / length)
            self.cam = tuple(x + (y - x) * k for x, y in zip(a, b))
            if k >= 1:
                self.cam_move = None
        elif self.following:
            who, w = self.following
            p = self.player(who)
            h = w / self.aspect
            want = fit_view((p.x - w / 2, p.y - h / 2, w, h), self.aspect)
            k = 1 - math.exp(-dt * 5)                       # мягко догоняет мага
            self.cam = tuple(x + (y - x) * k for x, y in zip(self.cam, want))

    def take_events(self):
        """События с прошлого раза (выстрелы, удары, артефакты) — чтобы сцена звучала."""
        out, self.events = self.events, []
        return out

    def shake_offset(self):
        return self.shaker.offset()

    def snapshot(self):
        """Снимок для рисования: спрятанных магов нет, исчезающие тают; герои сторон — отдельно (для цветов)."""
        snap = snapshot(self.match, getattr(self, "view_team", self.data.get("view_team")))   # глазами команды
        snap["heroes"] = {p.id: p.hero for p in self.match.players}
        players = []
        for p in snap["players"]:
            if p["id"] in self.hidden:
                continue
            since = self.vanishing.get(p["id"])
            if since is not None:
                p["reveal"] = REVEAL_TIME * min(1.0, (self.t - since) / REVEAL_TIME)
            players.append(p)
        for p in players:                             # погибший: сколько летит дух — по часам сцены (партия встаёт)
            if p.get("dead") is None:
                self.death_seen.pop(p["id"], None)
            else:
                p["dead"] = self.t - self.death_seen.setdefault(p["id"], self.t - p["dead"])
        snap["players"] = players
        snap["coins"] = [list(c) for c in getattr(self, "coins", [])]
        return snap

    def lands_pair(self):
        return self.lands or (self.match.blue.hero, self.match.red.hero)
