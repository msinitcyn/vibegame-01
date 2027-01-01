"""Земля мобов (примесь Match): вокруг каждого кемпа — пятно земли мобов; кемп перебит — пятно медленно сходит.

Пятно (MobBlob) — круг с неровным краем вокруг середины клетки, где встал кемп. Пока кемп жив, пятно растёт
(MOB_BLOB_GROW в секунду, до MOB_BLOB_MAX); перебили — сжимается за MOB_BLOB_FADE_TIME и пропадает. Соседние пятна
сливаются, как капли: земля мобов там, где сумма вкладов пятен не меньше порога (blob_value). Вклад пятна — только
вблизи него (до BLOB_REACH радиусов), поэтому далёкие пятна друг на друга не действуют.
Клиент рисует пятна по той же формуле (client/scripts/render/mob_land.gd) — менять обе вместе.

Места кемпов — клетки поля 7×5 (duel/field.py: cell_at, cell_point; номера 1..35 — слева направо, сверху вниз).
Поворот поля на 180° переводит клетку n в 36 − n, поэтому всё задано для синего, у красного — поворот.

Волна:
    1. за MOB_WARN секунд до неё на выбранных клетках мигает круг (mob_next: [(клетка, когда появятся)]);
    2. на клетке встаёт кемп (rules/mobs.py: spawn_cell_mobs), вокруг него — пятно (или оживает старое, ещё не сошедшее).

Куда — случайно, с весами MOB_CELL_WEIGHT: чаще с краёв, изредка в центре.
Клетки ходят парами — клетка и её близнец у соперника. На одной из пары кемп ещё жив — мобы приходят только на вторую:
кто не перебил свой кемп, у того передышка.
Чем дольше партия, тем чаще волны, больше кемпов за раз и тяжелее мобы (MOB_PACE): пятна появляются быстрее, чем сходят,
и под конец земля мобов затягивает всё поле.

Земля мобов жжёт любого мага долей от его запаса жизней: уровень, «Твёрдая почва», тропа и щит не спасают. Ману на ней
не копят. Фонтан лечит во всём своём круге, даже под ней (жечь она там всё равно жжёт). Мобов она не жжёт, и «Жжение» хозяина земли на ней не действует.
"""
import math

from ..config import (
    MOB_BLOB_GROW,
    MOB_BLOB_MAX,
    MOB_BLOB_R,
    MOB_BLOB_FADE_TIME,
    MOB_CAMPS_MAX,
    MOB_CELL_WEIGHT,
    MOB_PACE,
    MOB_PACE_GROW,
    MOB_WARN,
    MOBLAND_DPS,
    MOBLAND_GROW,
    MOBLAND_GROW_AT,
    MOBLAND_TICK,
)
from ..field import CELLS, F

BLOB_REACH = 1.6                       # вклад пятна кончается в стольких его радиусах
BLOB_EDGE = (1 - 1 / BLOB_REACH ** 2) ** 2    # порог: у одинокого пятна край — ровно на его радиусе
BLOB_WOBBLE = ((5, 0.09, 1.0), (3, 0.06, 2.3))     # неровный край: (волн по кругу, доля радиуса, сдвиг фазы)


def twin(cell):
    """Клетка-близнец: поворот поля на 180°."""
    return CELLS + 1 - cell


class MobBlob:
    """Пятно земли мобов вокруг кемпа на клетке cell."""
    def __init__(self, cell, x, y):
        self.cell, self.x, self.y = cell, x, y
        self.r = 0.0
        self.alive = True              # кемп ещё жив — пятно растёт; перебит — сходит
        self.grow = None               # своя скорость роста и предел (None — MOB_BLOB_GROW, MOB_BLOB_MAX)
        self.max = None
        self.fade_from = None          # радиус, с которого пятно начало сходить (кемп перебит)
        self.phase = cell * 1.7        # узор края — свой у каждой клетки

    def value(self, x, y):
        """Вклад пятна в точке (0 — далеко)."""
        dx, dy = x - self.x, y - self.y
        d2 = dx * dx + dy * dy
        if self.r <= 0 or d2 >= (self.r * 1.2 * BLOB_REACH) ** 2:
            return 0.0
        a = math.atan2(dy, dx)
        r = self.r * (1 + sum(k * math.sin(n * a + self.phase * f) for n, k, f in BLOB_WOBBLE))
        s = d2 / (r * BLOB_REACH) ** 2
        return (1 - s) ** 2 if s < 1 else 0.0


class MobLandRules:
    def reset_mob_land(self):
        self.mob_blobs = {}             # клетка -> пятно
        self.mob_next = []              # мигают: [(клетка, когда на ней появятся мобы — секунды партии)]

    # --- кто где ---

    def on_mob_land(self, x, y):
        """Точка на земле мобов."""
        if not self.mob_blobs:
            return False
        total = 0.0
        for b in self.mob_blobs.values():
            total += b.value(x, y)
            if total >= BLOB_EDGE:
                return True
        return False

    def mob_packs_at(self, x, y):
        """Чья земля мобов в точке: метки пятен-пачек. Пятна сливаются — на стыке несколько: каждое, в чьём
        одиночном крае точка, и самое сильное здесь. Не на земле мобов — пусто."""
        cache = self.__dict__.get("_packs_at")
        if cache is None or cache[0] != self.match_time:   # мобы спрашивают про тех же магов — раз за такт
            cache = self._packs_at = (self.match_time, {})
        out = cache[1].get((x, y))
        if out is None:
            if not self.on_mob_land(x, y):
                out = frozenset()
            else:
                vals = {n: b.value(x, y) for n, b in self.mob_blobs.items()}
                top = max(vals, key=vals.get)
                out = frozenset({n for n, v in vals.items() if v >= BLOB_EDGE} | {top})
            cache[1][(x, y)] = out
        return out

    def mob_land_everywhere(self):
        """Свободной земли не осталось (проверка по сетке точек)."""
        f = F()
        return all(self.on_mob_land(f.left + (f.right - f.left) * (i + 0.5) / 14, f.top + (f.bottom - f.top) * (j + 0.5) / 10)
                   for i in range(14) for j in range(10))

    def off_mob_land(self, x, y, margin=24.0):
        """Ближайшая к (x, y) точка не на земле мобов (и не ближе margin к ней); свободной нет — сама точка."""
        if not self.on_mob_land(x, y):
            return x, y
        f = F()
        best = None
        for i in range(int((f.right - f.left) // 32)):
            for j in range(int((f.bottom - f.top) // 32)):
                px, py = f.left + 16 + 32 * i, f.top + 16 + 32 * j
                d = math.hypot(px - x, py - y)
                if best is not None and d >= best[0]:
                    continue
                if not any(self.on_mob_land(px + ox, py + oy) for ox, oy in
                           ((0, 0), (margin, 0), (-margin, 0), (0, margin), (0, -margin))):
                    best = (d, px, py)
        return best[1:] if best else (x, y)

    def held_cells(self):
        """Клетки, на которых кемп ещё жив."""
        return {n for n, b in self.mob_blobs.items() if b.alive}

    # --- захват ---
    @staticmethod
    def mob_pace(t):
        """Натиск на секунде партии t: (интервал, клеток каждому, вид мобов, × жизней, × урона) — MOB_PACE."""
        start, every, cells, tier, hp, damage = next(row for row in reversed(MOB_PACE) if t >= row[0])
        if start == MOB_PACE[-1][0]:
            grow = 1 + MOB_PACE_GROW * (t - start) / 60.0
            hp, damage = hp * grow, damage * grow
        return every, cells, tier, hp, damage

    def pick_mob_cells(self):
        """Клетки следующей волны: каждому магу — сколько велит натиск (mob_pace)."""
        taken = self.held_cells()
        out = []
        for _ in range(self.mob_pace(self.next_wave)[1]):
            pairs = [n for n in MOB_CELL_WEIGHT if not {n, twin(n)} <= taken]      # свободна хоть одна из пары
            if not pairs or len(taken) >= MOB_CAMPS_MAX:
                break
            n = self.rng.choices(pairs, weights=[MOB_CELL_WEIGHT[n] for n in pairs])[0]
            new = sorted({n, twin(n)} - taken)        # занятую близнец не ждёт: мобы придут только к сопернику
            taken.update(new)
            out += new
        return out

    def warn_mob_cells(self):
        """За MOB_WARN до волны — выбрать клетки: на них замигает круг."""
        if not self.mob_next and self.match_time >= self.next_wave - MOB_WARN:
            self.mob_next = [(n, self.next_wave) for n in self.pick_mob_cells()]

    def update_mob_land(self, dt):
        """Пятна: у живого кемпа растёт, у перебитого сходит; сошло — убрать."""
        if not self.mob_blobs:
            return
        held = {m.slot[0] for m in self.mobs if m.alive and m.ring == "camp" and m.zombie_of is None}
        for n, b in list(self.mob_blobs.items()):
            b.alive = n in held
            if b.alive:
                b.r = min(b.max or MOB_BLOB_MAX, b.r + (b.grow or MOB_BLOB_GROW) * dt)
                b.fade_from = None
            else:
                if b.fade_from is None:
                    b.fade_from = b.r             # радиус в момент гибели кемпа: сходит за MOB_BLOB_FADE_TIME
                b.r -= b.fade_from / MOB_BLOB_FADE_TIME * dt
                if b.r <= 0:
                    del self.mob_blobs[n]

    def grow_mob_blob(self, cell, at=None):
        """Кемп встал на клетку: пятно вокруг него (старое, ещё не сошедшее, — оживает). at — своя точка пятна
        (кемп приключения: cell — его метка, а не клетка поля)."""
        b = self.mob_blobs.get(cell)
        if b is None:
            b = self.mob_blobs[cell] = MobBlob(cell, *(at or F().cell_point(cell)))
        b.alive = True
        b.r = max(b.r, MOB_BLOB_R)

    # --- жжёт ---

    def mob_land_rate(self):
        """Доля запаса жизней в секунду: MOBLAND_DPS, после MOBLAND_GROW_AT растёт на MOBLAND_GROW за минуту."""
        return MOBLAND_DPS + MOBLAND_GROW * max(0.0, self.match_time - MOBLAND_GROW_AT) / 60.0

    def burn_on_mob_land(self, p, dt):
        """Маг на земле мобов теряет жизни раз в MOBLAND_TICK с, целыми; остаток копится."""
        if not self.on_mob_land(p.x, p.y):
            p.mobland_t = p.mobland_acc = 0.0
            return
        p.mobland_t = getattr(p, "mobland_t", 0.0) + dt
        p.mobland_acc = getattr(p, "mobland_acc", 0.0) + self.mob_land_rate() * p.max_hp * dt
        if p.mobland_t >= MOBLAND_TICK and p.mobland_acc >= 1:
            n = int(p.mobland_acc)
            p.mobland_t = 0.0
            p.mobland_acc -= n
            self.hurt_player(p, n, hit=False, by=None)

    def mob_land_data(self):
        """Для снимка: пятна [x, y, радиус, клетка] и мигающие [клетка, когда появятся мобы]."""
        return {"blobs": [[round(b.x), round(b.y), round(b.r), n] for n, b in sorted(self.mob_blobs.items())],
                "next": [[n, round(t, 2)] for n, t in self.mob_next]}
