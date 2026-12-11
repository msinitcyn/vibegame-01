"""Эффекты артефактов героев, у которых своей анимации нет: значки-ауры на маге (пока действует эффект) и
вспышки срабатывания (по шагам артефакта: удар по площади, луч, волна, молния, притяжение, рывок, кража…).

Всё считается из снимка: эффект и сколько ему осталось, метка срабатывания (fire_fx) и время партии. Цвет —
стихия героя, но различаются эффекты прежде всего формой и движением (для дальтоников)."""
import math

import pygame

from . import INK, ease_out, halo, params, rgb

TAU = 2 * math.pi
WHITE = (250, 250, 240)
RELEASE_TIME = 0.8             # сколько живёт метка срабатывания (как FIRE_FX_TIME в правилах)


def _layer(r, pad=3.0):
    size = int(r * 2 * pad) + 40
    return pygame.Surface((size, size), pygame.SRCALPHA), size // 2


def _box_layer(points, pad):
    """Слой под набор точек (не во весь экран): (слой, сдвиг)."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, y0 = int(min(xs) - pad), int(min(ys) - pad)
    w, h = int(max(xs) + pad) - x0 + 1, int(max(ys) + pad) - y0 + 1
    return pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA), (x0, y0)


def _shift(points, off):
    return [(x - off[0], y - off[1]) for x, y in points]


def _blit(surf, layer, pos):
    surf.blit(layer, layer.get_rect(center=(int(pos[0]), int(pos[1]))))


def _above(pos, r, lift=0):
    """Высота значка над магом: выше полоски жизней (она над шляпой)."""
    from .mage import hp_bar_top
    return hp_bar_top(pos[1], r) - 10 - lift


def _appear(since, t=0.25):
    """0→1 за первые t секунд эффекта — значок вырастает, не возникает рывком."""
    return max(0.0, min(1.0, since / t)) if since is not None else 1.0


def _fade(left, t=0.4):
    return max(0.0, min(1.0, left / t))


def _col(name, key, default):
    return rgb(params(name).get(key), default)


# ---------------------------------------------------------------------- ауры на маге (эффекты)

def _orbit(surf, pos, r, n, rad, speed, time, draw_one, k):
    for i in range(n):
        a = time * speed + i * TAU / n
        draw_one(surf, pos[0] + math.cos(a) * rad, pos[1] + math.sin(a) * rad * 0.55, a, k)


def aura_evasion(surf, pos, r, since, left, time):
    """«Уклонение»: капли кружат вокруг, рядом — дрожащий двойник-контур (пули проходят мимо)."""
    k = _appear(since) * _fade(left)
    col = _col("evasion", "color", (120, 200, 255))
    layer, c = _layer(r)
    for i in (-1, 1):
        dx = int(i * (4 + 3 * math.sin(time * 9 + i)))
        pygame.draw.circle(layer, (*col, int(90 * k)), (c + dx, c), int(r * 0.95), 2)

    def drop(s, x, y, a, kk):
        x, y = x - pos[0] + c, y - pos[1] + c
        pygame.draw.polygon(s, (*col, int(230 * kk)), [(x, y - 6), (x - 4, y + 2), (x + 4, y + 2)])
        pygame.draw.circle(s, (*col, int(230 * kk)), (int(x), int(y + 2)), 4)
    _orbit(layer, pos, r, 3, r * 1.35, 2.6, time, drop, k)
    _blit(surf, layer, pos)


def aura_bloodrage(surf, pos, r, since, left, time):
    """«Кровавая ярость»: пульсирующее багровое кольцо, вверх — капли."""
    k = _appear(since) * _fade(left)
    col = _col("bloodrage", "color", (220, 40, 50))
    layer, c = _layer(r)
    beat = 0.5 + 0.5 * abs(math.sin(time * 6))
    pygame.draw.circle(layer, (*col, int(200 * k * beat)), (c, c), int(r * (1.05 + 0.12 * beat)), 3)
    for i in range(5):
        ph = (time * 0.9 + i / 5) % 1.0
        x = c + math.cos(i * 2.4) * r * 0.9
        y = c + r * 0.6 - ph * r * 2.0
        pygame.draw.circle(layer, (*col, int(220 * k * (1 - ph))), (int(x), int(y)), 3)
    _blit(surf, layer, pos)


def aura_firewings(surf, pos, r, since, left, time):
    """«Огненные крылья»: старая аура — не рисуется (полёт рисует duel/fx/wings.py по направлению)."""
    return
    k = _appear(since, 0.15) * _fade(left, 0.3)
    col = _col("firewings", "color", (255, 150, 40))
    tip = _col("firewings", "tip", (255, 230, 120))
    layer, c = _layer(r)
    flap = math.sin(time * 14) * 0.35
    for side in (-1, 1):
        base = (c + side * r * 0.5, c - r * 0.2)
        pts = [base]
        for j in range(4):
            a = -math.pi / 2 + side * (0.6 + j * 0.35 + flap)
            ln = r * (1.9 - j * 0.25)
            pts.append((base[0] + math.cos(a) * ln, base[1] + math.sin(a) * ln))
        pts.append((base[0] + side * r * 0.3, base[1] + r * 0.5))
        pygame.draw.polygon(layer, (*col, int(170 * k)), pts)
        pygame.draw.lines(layer, (*tip, int(230 * k)), False, pts[1:-1], 2)
    _blit(surf, layer, pos)


def aura_explosive(surf, pos, r, since, left, time):
    """«Взрывные пули»: над магом — бомбочка с искрящим фитилём."""
    k = _appear(since) * _fade(left)
    x, y = int(pos[0]), int(_above(pos, r))
    pygame.draw.circle(surf, INK, (x, y), 7)
    pygame.draw.circle(surf, (70, 70, 80), (x, y), 6)
    pygame.draw.circle(surf, (150, 150, 160), (x - 2, y - 2), 2)
    pygame.draw.line(surf, (200, 170, 110), (x + 4, y - 4), (x + 8, y - 9), 2)
    spark = (255, 230, 90) if int(time * 16) % 2 else (255, 140, 40)
    if k > 0.2:
        from . import star
        star(surf, (x + 9, y - 10), 6, 5 + 2 * math.sin(time * 20), 1, spark, time * 5, 1)


def aura_scorch(surf, pos, r, since, left, time):
    """«Опаление»: над головой — маленькое солнце с вращающимися лучами."""
    k = _appear(since) * _fade(left)
    col = _col("scorch", "color", (255, 210, 70))
    x, y = int(pos[0]), int(_above(pos, r))
    from . import star
    star(surf, (x, y), 8, 10 * k + 1, 5, col, time * 2, 2)
    pygame.draw.circle(surf, INK, (x, y), 6)
    pygame.draw.circle(surf, col, (x, y), 5)


def _plus(surf, x, y, s, col):
    pygame.draw.rect(surf, col, (x - s, y - s // 3, 2 * s, 2 * (s // 3) + 1))
    pygame.draw.rect(surf, col, (x - s // 3, y - s, 2 * (s // 3) + 1, 2 * s))


def aura_heal_mobs(surf, pos, r, since, left, time):
    """«Лечение мобов»: вокруг поднимаются крестики (мобы рядом не страшны — лечим их)."""
    k = _appear(since) * _fade(left)
    col = _col("heal_mobs", "color", (120, 230, 140))
    layer, c = _layer(r)
    for i in range(4):
        ph = (time * 0.7 + i / 4) % 1.0
        x = c + math.cos(i * 1.7 + 0.5) * r * 1.3
        y = c + r * 0.5 - ph * r * 1.8
        _plus(layer, int(x), int(y), 4, (*col, int(230 * k * (1 - ph))))
    _blit(surf, layer, pos)


def aura_redemption(surf, pos, r, since, left, time):
    """«Искупление»: золотой нимб над головой и мягкое сияние."""
    k = _appear(since) * _fade(left)
    col = _col("redemption", "color", (255, 220, 110))
    x, y = int(pos[0]), int(_above(pos, r, -2))
    halo(surf, pos, r * 0.7, col, 0.25 * k, 3)
    rect = pygame.Rect(0, 0, int(r * 1.3), int(r * 0.45))
    rect.center = (x, y + int(math.sin(time * 3) * 2))
    pygame.draw.ellipse(surf, INK, rect.inflate(4, 4), 2)
    pygame.draw.ellipse(surf, col, rect, 3)


def aura_oath(surf, pos, r, since, left, time):
    """«Клятва»: шестиугольник рун вокруг мага медленно вращается (пули отражаются)."""
    k = _appear(since) * _fade(left)
    col = _col("oath", "color", (240, 220, 150))
    layer, c = _layer(r)
    rad = r * (1.25 + 0.05 * math.sin(time * 4))
    pts = [(c + math.cos(time + i * TAU / 6) * rad, c + math.sin(time + i * TAU / 6) * rad) for i in range(6)]
    pygame.draw.polygon(layer, (*col, int(200 * k)), pts, 2)
    for x, y in pts:
        pygame.draw.circle(layer, (*col, int(240 * k)), (int(x), int(y)), 3)
    _blit(surf, layer, pos)


def aura_wrath(surf, pos, r, since, left, time):
    """«Гнев»: позади мага — зубцы пламени, как корона, вздрагивают."""
    k = _appear(since) * _fade(left)
    col = _col("wrath", "color", (255, 120, 40))
    tip = _col("wrath", "tip", (255, 220, 90))
    layer, c = _layer(r)
    pts = []
    for i in range(9):
        a = math.pi + i * math.pi / 8
        ln = r * (1.25 + (0.45 if i % 2 else 0.0) * (0.7 + 0.3 * math.sin(time * 11 + i)))
        pts.append((c + math.cos(a) * ln, c + math.sin(a) * ln))
    pygame.draw.lines(layer, (*col, int(220 * k)), False, pts, 3)
    pygame.draw.lines(layer, (*tip, int(160 * k)), False, pts, 1)
    _blit(surf, layer, pos)


def aura_blessed(surf, pos, r, since, left, time):
    """«Благословенный клинок»: вокруг кружат четырёхлучевые искры."""
    k = _appear(since) * _fade(left)
    col = _col("blessed", "color", (255, 245, 180))
    from . import star
    for i in range(3):
        a = time * 2.2 + i * TAU / 3
        x, y = pos[0] + math.cos(a) * r * 1.3, pos[1] + math.sin(a) * r * 0.8
        tw = 0.6 + 0.4 * math.sin(time * 9 + i * 2)
        star(surf, (int(x), int(y)), 4, 7 * k * tw + 1, 0, col, 0, 2)


def aura_guard(surf, pos, r, since, left, time):
    """«Аура стража»: под ногами — вращающийся квадрат-оберег (урон по магу меньше)."""
    k = _appear(since) * _fade(left)
    col = _col("guard", "color", (210, 200, 150))
    layer, c = _layer(r)
    for j, rad in enumerate((r * 1.2, r * 0.9)):
        t = time * (0.8 if j == 0 else -1.1)
        pts = [(c + math.cos(t + i * TAU / 4) * rad, c + 0.5 * r + math.sin(t + i * TAU / 4) * rad * 0.45)
               for i in range(4)]
        pygame.draw.polygon(layer, (*col, int((200 if j == 0 else 130) * k)), pts, 2)
    _blit(surf, layer, pos)


def aura_homing(surf, pos, r, since, left, time):
    """«Самонаведение»: вокруг мага кружит прицел."""
    k = _appear(since) * _fade(left)
    col = _col("homing", "color", (150, 230, 255))
    a = time * 2.5
    x, y = int(pos[0] + math.cos(a) * r * 1.4), int(pos[1] + math.sin(a) * r * 0.9)
    s = int(6 + 2 * k)
    pygame.draw.circle(surf, INK, (x, y), s + 1, 3)
    pygame.draw.circle(surf, col, (x, y), s, 1)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        pygame.draw.line(surf, col, (x + dx * (s - 3), y + dy * (s - 3)), (x + dx * (s + 4), y + dy * (s + 4)), 2)


def _zigzag(surf, a, b, col, seed, n=5, amp=6, width=2):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1
    nx, ny = -dy / d, dx / d
    pts = [a]
    for i in range(1, n):
        off = math.sin(seed * 12.9898 + i * 78.233) * amp
        pts.append((ax + dx * i / n + nx * off, ay + dy * i / n + ny * off))
    pts.append(b)
    pygame.draw.lines(surf, col, False, pts, width)


def aura_static(surf, pos, r, since, left, time):
    """«Статика»: по контуру мага проскакивают короткие молнии."""
    k = _appear(since) * _fade(left)
    col = _col("static", "color", (190, 220, 255))
    tick = int(time * 12)
    for i in range(3):
        a = (tick * 2.3 + i * 2.1) % TAU
        b = a + 0.9
        p1 = (pos[0] + math.cos(a) * r * 1.15, pos[1] + math.sin(a) * r * 1.15)
        p2 = (pos[0] + math.cos(b) * r * 1.15, pos[1] + math.sin(b) * r * 1.15)
        if k > 0.1:
            _zigzag(surf, p1, p2, col, tick + i, 4, 5, 2)


def aura_vortex(surf, pos, r, since, left, time):
    """«Вихрь пуль»: вокруг крутятся три спиральных рукава."""
    k = _appear(since) * _fade(left)
    col = _col("vortex", "color", (200, 235, 230))
    from ..config import VORTEX_R                 # рукава доходят до орбиты пуль
    layer, c = _layer(max(r, VORTEX_R / 3 + 4))
    for arm in range(3):
        pts = []
        for j in range(10):
            t = j / 9
            a = time * 4 + arm * TAU / 3 + t * 2.2
            rad = r * 0.9 + (VORTEX_R - r * 0.9) * t
            pts.append((c + math.cos(a) * rad, c + math.sin(a) * rad))
        pygame.draw.lines(layer, (*col, int(170 * k)), False, pts, 2)
    _blit(surf, layer, pos)


def aura_updraft(surf, pos, r, since, left, time):
    """«Восходящий поток»: вокруг мага вверх бегут штрихи ветра."""
    k = _appear(since) * _fade(left)
    col = _col("updraft", "color", (220, 240, 255))
    layer, c = _layer(r)
    for i in range(6):
        ph = (time * 1.6 + i / 6) % 1.0
        x = c + (i - 2.5) * r * 0.42
        y = c + r * 1.1 - ph * r * 2.4
        pygame.draw.line(layer, (*col, int(200 * k * math.sin(ph * math.pi))), (x, y), (x, y - 10), 2)
    _blit(surf, layer, pos)


def aura_fog(surf, pos, r, since, left, time):
    """«Туман»: вокруг мага клубы тумана."""
    k = _appear(since) * _fade(left)
    col = _col("fog", "color", (200, 205, 215))
    layer, c = _layer(r)
    for i in range(7):
        a = time * 0.6 + i * TAU / 7
        rad = r * (1.0 + 0.2 * math.sin(time * 1.3 + i))
        pygame.draw.circle(layer, (*col, int(70 * k)), (int(c + math.cos(a) * rad), int(c + math.sin(a) * rad * 0.7)),
                           int(r * 0.55))
    _blit(surf, layer, pos)


def aura_haze(surf, pos, r, since, left, time):
    """«Марево» на сопернике: волнистые линии над ним — плывёт картинка."""
    k = _appear(since) * _fade(left)
    col = _col("haze", "color", (210, 190, 230))
    layer, c = _layer(r)
    for j in range(3):
        y0 = c - r * 0.8 + j * r * 0.6
        pts = [(c - r * 1.2 + i * r * 0.2, y0 + math.sin(time * 5 + i * 0.9 + j) * 3) for i in range(13)]
        pygame.draw.lines(layer, (*col, int(150 * k)), False, pts, 2)
    _blit(surf, layer, pos)


def aura_backstab(surf, pos, r, since, left, time):
    """«Удар в спину»: за спиной поблёскивает кинжал, у ног — тень."""
    k = _appear(since) * _fade(left)
    col = _col("backstab", "color", (200, 190, 230))
    x, y = int(pos[0] + r * 0.9), int(pos[1] - r * 0.9 + math.sin(time * 3) * 2 - 4 * (1 - k))
    blade = [(x, y - 11), (x + 3, y + 1), (x - 3, y + 1)]
    pygame.draw.polygon(surf, INK, [(px, py) for px, py in blade], 0)
    pygame.draw.polygon(surf, col, blade, 1)
    pygame.draw.line(surf, (120, 90, 60), (x - 4, y + 2), (x + 4, y + 2), 2)
    pygame.draw.line(surf, (90, 60, 40), (x, y + 2), (x, y + 6), 2)
    if int(time * 3) % 3 == 0:
        pygame.draw.line(surf, WHITE, (x, y - 9), (x + 1, y - 3), 1)


def aura_damage_steal(surf, pos, r, since, left, time):
    """«Кража силы»: вокруг мага кружат души-огоньки с хвостами."""
    k = _appear(since) * _fade(left)
    col = _col("damage_steal", "color", (170, 120, 230))
    layer, c = _layer(r)
    for i in range(3):
        for j in range(5):
            a = time * 2 + i * TAU / 3 - j * 0.15
            x, y = c + math.cos(a) * r * 1.3, c + math.sin(a) * r * 0.9
            pygame.draw.circle(layer, (*col, int(220 * k * (1 - j / 5))), (int(x), int(y)), max(1, 4 - j // 2))
    _blit(surf, layer, pos)


def aura_harvest(surf, pos, r, since, left, time):
    """«Жатва»: коса описывает дугу вокруг мага."""
    k = _appear(since, 0.1) * _fade(left, 0.2)
    col = _col("harvest", "color", (190, 230, 200))
    layer, c = _layer(r)
    a0 = (since or 0) * 9
    rect = pygame.Rect(0, 0, int(r * 3), int(r * 3))
    rect.center = (c, c)
    pygame.draw.arc(layer, (*col, int(230 * k)), rect, -a0, -a0 + 2.2, 4)
    _blit(surf, layer, pos)


def aura_thorns(surf, pos, r, since, left, time):
    """«Шипы»: вокруг мага торчат кристаллические шипы."""
    k = _appear(since) * _fade(left)
    col = _col("thorns", "color", (170, 230, 220))
    for i in range(10):
        a = i * TAU / 10 + 0.1 * math.sin(time * 2)
        ln = r * (1.45 + 0.5 * k)
        base1 = (pos[0] + math.cos(a - 0.14) * r * 1.1, pos[1] + math.sin(a - 0.14) * r * 1.1)
        base2 = (pos[0] + math.cos(a + 0.14) * r * 1.1, pos[1] + math.sin(a + 0.14) * r * 1.1)
        tip = (pos[0] + math.cos(a) * ln, pos[1] + math.sin(a) * ln)
        pygame.draw.polygon(surf, col, [base1, tip, base2])
        pygame.draw.polygon(surf, INK, [base1, tip, base2], 1)


def aura_shards(surf, pos, r, since, left, time):
    """«Осколки»: вокруг кружат ромбы-кристаллы."""
    k = _appear(since) * _fade(left)
    col = _col("shards", "color", (160, 210, 255))
    for i in range(4):
        a = time * 1.8 + i * TAU / 4
        x, y = pos[0] + math.cos(a) * r * 1.45, pos[1] + math.sin(a) * r * 0.85
        s = 3 + 3 * k
        pts = [(x, y - s * 1.6), (x + s, y), (x, y + s * 1.6), (x - s, y)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, INK, pts, 1)


def aura_regen(surf, pos, r, since, left, time):
    """«Регенерация»: от ног поднимаются пузырьки."""
    k = _appear(since) * _fade(left)
    col = _col("regen", "color", (130, 220, 255))
    for i in range(5):
        ph = (time * 0.8 + i / 5) % 1.0
        x = pos[0] + math.sin(i * 2.1 + ph * 6) * r * 0.9
        y = pos[1] + r * 0.6 - ph * r * 2.0
        if k * (1 - ph) > 0.15:
            pygame.draw.circle(surf, col, (int(x), int(y)), 3, 1)


def aura_pelts(surf, pos, r, since, left, time):
    """«Шкуры»: на плечах — меховой воротник (пучки)."""
    k = _appear(since) * _fade(left)
    col = _col("pelts", "color", (170, 120, 70))
    for i in range(7):
        a = math.pi + 0.35 + i * (math.pi - 0.7) / 6
        x, y = pos[0] + math.cos(a) * r * 0.85, pos[1] + math.sin(a) * r * 0.35 - r * 0.1
        ln = 8 + 2 * math.sin(time * 4 + i)
        pygame.draw.line(surf, INK, (x, y), (x + math.cos(a) * ln * k, y + math.sin(a) * ln * k - 2), 6)
        pygame.draw.line(surf, col, (x, y), (x + math.cos(a) * ln * k, y + math.sin(a) * ln * k - 2), 4)


def aura_alpha(surf, pos, r, since, left, time):
    """«Вожак»: над головой — три когтистые полосы, от мага расходится рык-кольцо."""
    k = _appear(since) * _fade(left)
    col = _col("alpha", "color", (240, 200, 120))
    x, y = int(pos[0]), int(_above(pos, r))
    for i in (-1, 0, 1):
        pygame.draw.line(surf, INK, (x + i * 5 - 3, y - 6), (x + i * 5 + 3, y + 6), 4)
        pygame.draw.line(surf, col, (x + i * 5 - 3, y - 6), (x + i * 5 + 3, y + 6), 2)
    ph = (time * 0.8) % 1.0
    layer, c = _layer(r)
    pygame.draw.circle(layer, (*col, int(140 * k * (1 - ph))), (c, c), int(r * (1.0 + 1.2 * ph)), 2)
    _blit(surf, layer, pos)


def aura_dive(surf, pos, r, since, left, time):
    """«Погружение»: маг под водой — круги ряби и пузыри."""
    k = _appear(since, 0.15) * _fade(left, 0.3)
    col = _col("dive", "color", (90, 170, 230))
    layer, c = _layer(r)
    pygame.draw.ellipse(layer, (*col, int(120 * k)), pygame.Rect(c - r * 1.3, c + r * 0.2, r * 2.6, r * 0.9))
    for i in range(3):
        ph = (time * 1.2 + i / 3) % 1.0
        rad = r * (0.8 + 1.0 * ph)
        pygame.draw.ellipse(layer, (*WHITE, int(170 * k * (1 - ph))),
                            pygame.Rect(c - rad, c + r * 0.65 - rad * 0.35, rad * 2, rad * 0.7), 2)
    _blit(surf, layer, pos)


# --- на сопернике (дебаффы)

def aura_slow(surf, pos, r, since, left, time):
    """«Замедление»: под ногами лужа, с мага падают капли."""
    k = _appear(since) * _fade(left)
    col = _col("slow", "color", (80, 150, 230))
    layer, c = _layer(r)
    pygame.draw.ellipse(layer, (*col, int(110 * k)), pygame.Rect(c - r * 1.2, c + r * 0.5, r * 2.4, r * 0.8))
    for i in range(3):
        ph = (time * 1.4 + i / 3) % 1.0
        x = c + (i - 1) * r * 0.6
        y = c - r * 0.3 + ph * r * 1.1
        pygame.draw.circle(layer, (*col, int(230 * k)), (int(x), int(y)), 3)
    _blit(surf, layer, pos)


def aura_sealed(surf, pos, r, since, left, time):
    """«Печать на лавке»: над соперником — замок (магазин закрыт)."""
    k = _appear(since) * _fade(left)
    col = _col("sealed", "color", (230, 200, 120))
    x, y = int(pos[0]), int(_above(pos, r) + 3 * (1 - k))
    pygame.draw.rect(surf, INK, (x - 7, y - 3, 14, 11))
    pygame.draw.rect(surf, col, (x - 6, y - 2, 12, 9))
    pygame.draw.arc(surf, col, pygame.Rect(x - 5, y - 11, 10, 14), 0, math.pi, 2)
    pygame.draw.circle(surf, INK, (x, y + 2), 2)


def aura_judgement(surf, pos, r, since, left, time):
    """«Суд»: над соперником качаются весы."""
    k = _appear(since) * _fade(left)
    col = _col("judgement", "color", (240, 210, 100))
    x, y = int(pos[0]), int(_above(pos, r, 4))
    tilt = math.sin(time * 2.5) * 0.3 * k
    dx, dy = math.cos(tilt) * 10, math.sin(tilt) * 10
    pygame.draw.line(surf, col, (x, y), (x, y + 12), 2)
    pygame.draw.line(surf, col, (x - dx, y - dy), (x + dx, y + dy), 2)
    for sx, sy in ((x - dx, y - dy), (x + dx, y + dy)):
        pygame.draw.line(surf, col, (sx, sy), (sx, sy + 5), 1)
        pygame.draw.arc(surf, col, pygame.Rect(sx - 4, sy + 2, 8, 6), math.pi, TAU, 2)


def aura_airpit(surf, pos, r, since, left, time):
    """«Воздушная яма»: под ногами крутится воронка."""
    k = _appear(since, 0.1) * _fade(left, 0.25)
    col = _col("airpit", "color", (200, 225, 240))
    layer, c = _layer(r)
    for i in range(3):
        rad = r * (1.3 - i * 0.35)
        rect = pygame.Rect(0, 0, int(rad * 2), int(rad * 0.8))
        rect.center = (c, int(c + r * 0.7))
        a = time * (6 + i * 2)
        pygame.draw.arc(layer, (*col, int(220 * k)), rect, a, a + 3.6, 2)
    _blit(surf, layer, pos)


def aura_anchor(surf, pos, r, since, left, time):
    """«Якорь»: у ног — якорь, к магу тянется цепь."""
    k = _appear(since) * _fade(left)
    col = _col("anchor", "color", (170, 180, 195))
    x, y = int(pos[0] + r * 0.9), int(pos[1] + r * 0.9)
    pygame.draw.line(surf, col, (x, y - 8), (x, y + 6), 2)
    pygame.draw.line(surf, col, (x - 5, y - 4), (x + 5, y - 4), 2)
    pygame.draw.arc(surf, col, pygame.Rect(x - 7, y - 2, 14, 10), math.pi, TAU, 2)
    pygame.draw.circle(surf, col, (x, y - 10), 2, 1)
    for i in range(4):
        t = (i + 0.5) / 4
        cx, cy = x + (pos[0] - x) * t, (y - 10) + (pos[1] - (y - 10)) * t
        if k > 0.2:
            pygame.draw.ellipse(surf, col, pygame.Rect(cx - 3, cy - 2, 6, 4), 1)


def aura_bone_cage(surf, pos, r, since, left, time):
    """«Костяная клетка»: вокруг соперника вырастают кости-прутья."""
    k = _appear(since, 0.2) * _fade(left, 0.3)
    col = _col("bone_cage", "color", (235, 230, 210))
    top, bottom = pos[1] - r * 1.2, pos[1] + r * 0.9
    h = (bottom - top) * k
    for i in range(5):
        x = pos[0] + (i - 2) * r * 0.55
        pygame.draw.line(surf, INK, (x, bottom), (x, bottom - h), 5)
        pygame.draw.line(surf, col, (x, bottom), (x, bottom - h), 3)
        pygame.draw.circle(surf, col, (int(x), int(bottom - h)), 3)
    if k >= 1:
        pygame.draw.line(surf, col, (pos[0] - r * 1.2, top), (pos[0] + r * 1.2, top), 3)


def aura_hexed(surf, pos, r, since, left, time):
    """«Порча»: над соперником медленно вращается пятиконечная звезда-знак."""
    k = _appear(since) * _fade(left)
    col = _col("hexed", "color", (170, 230, 120))
    x, y = pos[0], _above(pos, r, 2)
    rad = 8 * k + 1
    pts = [(x + math.cos(time + i * 2 * TAU / 5 - math.pi / 2) * rad,
            y + math.sin(time + i * 2 * TAU / 5 - math.pi / 2) * rad) for i in range(5)]
    pygame.draw.polygon(surf, col, pts, 2)
    pygame.draw.circle(surf, col, (int(x), int(y)), int(rad) + 2, 1)


def aura_vampire(surf, pos, r, since, left, time):
    """«Вампиризм»: вокруг мага кружат алые капли."""
    k = _appear(since) * _fade(left)
    for i in range(4):
        a = time * 2.5 + i * TAU / 4
        x, y = pos[0] + math.cos(a) * (r + 8), pos[1] + math.sin(a) * (r + 8) * 0.6
        pygame.draw.circle(surf, INK, (int(x), int(y)), int(4 * k) + 1)
        pygame.draw.circle(surf, (190, 20, 40), (int(x), int(y)), int(3 * k) + 1)


def aura_drained(surf, pos, r, since, left, time):
    """«Высасывание маны»: над магом пустая синяя капля — мана не копится."""
    k = _appear(since) * _fade(left)
    x, y = int(pos[0]), int(_above(pos, r, 2))
    rad = int(5 * k) + 1
    pygame.draw.circle(surf, INK, (x, y), rad + 2)
    pygame.draw.circle(surf, (90, 150, 255), (x, y), rad + 1, 2)
    pygame.draw.line(surf, (90, 150, 255), (x, y - rad - 6), (x - rad, y - 1), 2)
    pygame.draw.line(surf, (90, 150, 255), (x, y - rad - 6), (x + rad, y - 1), 2)


def aura_mark(surf, pos, r, since, left, time):
    """«Метка»: на сопернике — прицельная метка, сжимается и разжимается."""
    k = _appear(since) * _fade(left)
    col = _col("mark", "color", (255, 90, 90))
    s = r * (1.1 + 0.15 * math.sin(time * 5)) * (2 - k)
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        cx, cy = pos[0] + sx * s, pos[1] + sy * s
        pygame.draw.line(surf, col, (cx, cy), (cx - sx * 7, cy), 2)
        pygame.draw.line(surf, col, (cx, cy), (cx, cy - sy * 7), 2)


def aura_pressure(surf, pos, r, since, left, time):
    """«Давление глубины»: со всех сторон к сопернику давят стрелки."""
    k = _appear(since) * _fade(left)
    col = _col("pressure", "color", (90, 160, 220))
    squeeze = 0.5 + 0.5 * math.sin(time * 4)
    for i in range(4):
        a = i * TAU / 4 + math.pi / 4
        d = r * (1.9 - 0.4 * squeeze)
        tx, ty = pos[0] + math.cos(a) * d, pos[1] + math.sin(a) * d
        hx, hy = pos[0] + math.cos(a) * (d - 9 * k), pos[1] + math.sin(a) * (d - 9 * k)
        nx, ny = -math.sin(a) * 5, math.cos(a) * 5
        pts = [(hx, hy), (tx + nx, ty + ny), (tx - nx, ty - ny)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, INK, pts, 1)


AURAS = {
    "evasion": aura_evasion, "bloodrage": aura_bloodrage, "firewings": aura_firewings, "explosive": aura_explosive,
    "scorch": aura_scorch, "heal_mobs": aura_heal_mobs, "redemption": aura_redemption, "oath": aura_oath,
    "wrath": aura_wrath, "blessed": aura_blessed, "guard": aura_guard, "homing": aura_homing, "static": aura_static,
    "vortex": aura_vortex, "updraft": aura_updraft, "fog": aura_fog, "haze": aura_haze, "backstab": aura_backstab,
    "damage_steal": aura_damage_steal, "harvest": aura_harvest, "thorns": aura_thorns, "shards": aura_shards,
    "regen": aura_regen, "pelts": aura_pelts, "alpha": aura_alpha, "dive": aura_dive, "slow": aura_slow,
    "sealed": aura_sealed, "judgement": aura_judgement, "airpit": aura_airpit, "anchor": aura_anchor,
    "bone_cage": aura_bone_cage, "hexed": aura_hexed, "mark": aura_mark,
    "pressure": aura_pressure,
}
from .light import aura_nullified  # noqa: E402  (Свет — отдельный модуль)
AURAS["nullified"] = aura_nullified
AURAS["vampire"] = aura_vampire
AURAS["drained"] = aura_drained


def draw_auras(surf, u, since_start, time):
    """Все ауры эффектов на маге u (из снимка). since_start(effect, left) — сколько эффект уже действует."""
    effects = u.get("effects") or {}
    pos = (u["x"], u["y"])
    r = u["r"]
    for name, left in effects.items():
        fn = AURAS.get(name)
        if fn is not None:
            fn(surf, pos, r, since_start(name, left), left, time)
    if u.get("evil_eye"):
        _eye(surf, (u["x"], _above(pos, r, 18 if any(e in AURAS for e in effects) else 0)), 1.0, time)
    if u.get("ash", 0) > 0:                       # «Из пепла»: ореол, пока окно открыто
        from .. import config
        from .ash import draw_ward
        draw_ward(surf, pos, r, u["ash"], config.ASH_TIME, time)
    if u.get("ash_rise") is not None:             # вышел из огня: вспышка поверх мага
        from .ash import draw_flash
        draw_flash(surf, pos, r, u["ash_rise"])


def _eye(surf, pos, k, time):
    """«Дурной глаз»: над магом — глаз; следующее заклинание обернётся против него."""
    x, y = int(pos[0]), int(pos[1])
    w, h = int(9 * k) + 1, int(5 * k) + 1
    pygame.draw.ellipse(surf, INK, pygame.Rect(x - w - 1, y - h - 1, 2 * w + 2, 2 * h + 2))
    pygame.draw.ellipse(surf, (240, 240, 220), pygame.Rect(x - w, y - h, 2 * w, 2 * h))
    look = math.sin(time * 1.7) * 3
    pygame.draw.circle(surf, (150, 40, 160), (int(x + look), y), max(1, h - 1))
    pygame.draw.circle(surf, INK, (int(x + look), y), max(1, h // 2))


def _embers(surf, pos, r, time, k):
    """«Пепел» Феникса: вокруг тлеют угольки — смерть обернётся возрождением."""
    for i in range(6):
        ph = (time * 0.6 + i / 6) % 1.0
        x = pos[0] + math.sin(i * 2.7 + ph * 4) * r * 1.1
        y = pos[1] + r * 0.8 - ph * r * 2.2
        col = (255, 170, 60) if (i + int(time * 6)) % 2 else (255, 230, 120)
        if (1 - ph) * k > 0.2:
            pygame.draw.circle(surf, col, (int(x), int(y)), 2)


# ---------------------------------------------------------------------- вспышки срабатывания (по шагам)

def _num(v):
    from .. import config
    return getattr(config, v) if isinstance(v, str) and hasattr(config, v) else v


def _ring(surf, center, radius, col, k, width=3):
    layer, c = _layer(radius, 1.1)
    pygame.draw.circle(layer, (*col, int(230 * (1 - k))), (c, c), max(2, int(radius * ease_out(k))), width)
    pygame.draw.circle(layer, (*col, int(60 * (1 - k))), (c, c), max(2, int(radius * ease_out(k))))
    _blit(surf, layer, center)


def release_damage_area(surf, step, k, me, foe, col, time):
    from .. import field
    where, radius = step[2], _num(step[3])
    center = field.F().arena if where == "arena" else (foe["x"], foe["y"]) if (where == "foe" and foe) else (
        me["x"], me["y"])
    _ring(surf, center, radius, col, k, 4)
    from . import star
    if k < 0.5:
        star(surf, (int(center[0]), int(center[1])), 10, radius * 0.6 * ease_out(k * 2), radius * 0.15,
             (*WHITE,), time, 2)


def release_damage_line(surf, step, k, me, foe, col, time, origin=None):
    length, width = _num(step[1]), _num(step[2])
    a = me.get("aim") or 0.0
    x0, y0 = origin or (me["x"], me["y"])
    x1, y1 = x0 + math.cos(a) * length, y0 + math.sin(a) * length
    w = max(2, int(width * 2 * (1 - k)))
    layer, off = _box_layer([(x0, y0), (x1, y1)], w + 2)
    a, b = _shift([(x0, y0), (x1, y1)], off)
    pygame.draw.line(layer, (*col, int(200 * (1 - k))), a, b, w)
    pygame.draw.line(layer, (*WHITE, int(240 * (1 - k))), a, b, max(1, w // 3))
    surf.blit(layer, off)


def release_wave(surf, step, k, me, foe, col, time, origin=None):
    """Волна: дуга воды катится по прицелу."""
    length, width = _num(step[1]), _num(step[2])
    a = me.get("aim") or 0.0
    x0, y0 = origin or (me["x"], me["y"])
    d = length * ease_out(k)
    cx, cy = x0 + math.cos(a) * d, y0 + math.sin(a) * d
    nx, ny = -math.sin(a), math.cos(a)
    pts = []
    for i in range(9):
        t = (i - 4) / 4
        back = (1 - t * t) * 10
        pts.append((cx + nx * t * width * 1.3 - math.cos(a) * (10 - back), cy + ny * t * width * 1.3 - math.sin(a) * (10 - back)))
    layer, off = _box_layer(pts, 6)
    pts = _shift(pts, off)
    pygame.draw.lines(layer, (*col, int(230 * (1 - k))), False, pts, 6)
    pygame.draw.lines(layer, (*WHITE, int(230 * (1 - k))), False, pts, 2)
    surf.blit(layer, off)


def release_chain(surf, step, k, me, foe, col, time):
    if not foe or k > 0.6:
        return
    seed = int(time * 20)
    _zigzag(surf, (me["x"], me["y"]), (foe["x"], foe["y"]), col, seed, 8, 10, 3)
    _zigzag(surf, (me["x"], me["y"]), (foe["x"], foe["y"]), WHITE, seed, 8, 10, 1)
    _ring(surf, (foe["x"], foe["y"]), _num(step[1]), col, k / 0.6, 2)


def release_pull(surf, step, k, origin, col, time, push=False):
    radius = _num(step[1])
    layer, c = _layer(radius, 1.1)
    for arm in range(4):
        pts = []
        for j in range(14):
            t = j / 13
            a = time * (-5 if push else 5) + arm * TAU / 4 + t * 3.0
            rad = radius * (t if not push else 1 - t) * (0.4 + 0.6 * (1 - k))
            pts.append((c + math.cos(a) * rad, c + math.sin(a) * rad))
        pygame.draw.lines(layer, (*col, int(220 * (1 - k))), False, pts, 3)
    _blit(surf, layer, origin)


def draw_zone(surf, z, col, time):
    """Область артефакта на земле: «Святая земля» (идёт за магом, лучи), «Котёл» (пузыри, вязко), огненная
    полоса (языки пламени). Край — пунктир, чтобы граница читалась без цвета."""
    r = z["r"]
    k = min(1.0, (z["total"] - z["left"]) / 0.3) * min(1.0, z["left"] / 0.4)
    kind = z["kind"]
    fill = {"holy": (255, 225, 130), "slow": (120, 200, 90), "burn": (255, 120, 40)}[kind]
    layer, c = _layer(r, 1.05)
    pygame.draw.circle(layer, (*fill, int(45 * k)), (c, c), int(r))
    n = max(12, int(r / 6))
    for i in range(n):                                  # пунктирный край, медленно вращается
        a = time * 0.4 + i * TAU / n
        pygame.draw.arc(layer, (*fill, int(200 * k)), pygame.Rect(c - r, c - r, 2 * r, 2 * r), a, a + TAU / n * 0.55, 2)
    if kind == "holy":
        from . import star
        star(layer, (c, c), 12, r * 0.85, r * 0.2, (*fill, int(110 * k)), time * 0.6, 2)
    elif kind == "slow":
        for i in range(9):
            ph = (time * 0.9 + i / 9) % 1.0
            a = i * 2.39
            d = r * (0.25 + 0.65 * ((i * 0.37) % 1.0))
            pygame.draw.circle(layer, (*fill, int(200 * k * (1 - ph))),
                               (int(c + math.cos(a) * d), int(c + math.sin(a) * d)), int(2 + 4 * ph), 1)
    else:
        for i in range(10):
            a = i * 2.39
            d = r * (0.2 + 0.7 * ((i * 0.61) % 1.0))
            x, y = c + math.cos(a) * d, c + math.sin(a) * d
            h = 6 + 4 * math.sin(time * 9 + i)
            pygame.draw.polygon(layer, (*fill, int(200 * k)), [(x - 4, y + 3), (x, y - h), (x + 4, y + 3)])
            pygame.draw.polygon(layer, (255, 230, 120, int(220 * k)), [(x - 2, y + 2), (x, y - h * 0.5), (x + 2, y + 2)])
    _blit(surf, layer, (z["x"], z["y"]))


def draw_pull(surf, z, col, time):
    """Воронка притяжения (или толчка): закрученные рукава, пока зона действует."""
    k = 1 - min(1.0, z["left"] / max(0.01, z["total"]))
    release_pull(surf, (None, z["r"]), k, (z["x"], z["y"]), col, time, push=z.get("push", False))


def _puff(surf, center, k, col):
    layer, c = _layer(24, 1.0)
    for i in range(6):
        a = i * TAU / 6
        d = 6 + 18 * ease_out(k)
        pygame.draw.circle(layer, (*col, int(170 * (1 - k))), (int(c + math.cos(a) * d), int(c + math.sin(a) * d)),
                           int(9 * (1 - k * 0.5)))
    _blit(surf, layer, center)


def release_move(surf, k, origin, me, col):
    """Рывок/перенос: дымок там, откуда ушёл, и там, где оказался; между — след."""
    _puff(surf, origin, k, (60, 50, 80) if col is None else col)
    _puff(surf, (me["x"], me["y"]), min(1.0, k * 1.4), (60, 50, 80) if col is None else col)
    if k < 0.5:
        layer, off = _box_layer([origin, (me["x"], me["y"])], 6)
        a, b = _shift([origin, (me["x"], me["y"])], off)
        pygame.draw.line(layer, (*(col or (150, 130, 190)), int(160 * (1 - 2 * k))), a, b, 5)
        surf.blit(layer, off)


def release_flash(surf, k, me, col):
    """Вспышка, гасящая пули: белое кольцо от мага."""
    halo(surf, (me["x"], me["y"]), 30 * (1 - k) + 5, WHITE, 0.6 * (1 - k), 3)
    _ring(surf, (me["x"], me["y"]), 220, col, k, 3)


def _stream(surf, a, b, k, col, n=6):
    """Капли/искры летят из a в b."""
    for i in range(n):
        t = min(1.0, max(0.0, k * 1.6 - i * 0.08))
        if 0 < t < 1:
            x = a[0] + (b[0] - a[0]) * t
            y = a[1] + (b[1] - a[1]) * t - math.sin(t * math.pi) * 30
            pygame.draw.circle(surf, INK, (int(x), int(y)), 5)
            pygame.draw.circle(surf, col, (int(x), int(y)), 4)


def release_hit(surf, k, foe, col):
    """Удар по сопернику: косой крест-разрез."""
    if not foe or k > 0.7:
        return
    x, y, s = foe["x"], foe["y"], foe["r"] * 1.2
    a = 1 - k / 0.7
    for sx in (-1, 1):
        pygame.draw.line(surf, INK, (x - s * sx, y - s), (x + s * sx, y + s), 6)
        pygame.draw.line(surf, col, (x - s * sx * a, y - s * a), (x + s * sx * a, y + s * a), 3)


HANDLED_ELSEWHERE = {"teleport", "gust", "shopsteal", "mobswap", "lasso", "beam", "firering", "trees", "watertrio",
                     "acidrain", "clones", "zombies", "wall", "bear", "immune", "sentries", "landswap", "speedsteal",
                     "clearfoe", "mobpeace", "invisible"}


def draw_release(surf, kind, age, total, origin, me, foe, col, time, draw_icon=None, item=None):
    """Вспышка срабатывания артефакта kind (age — с момента срабатывания, total — сколько живёт метка)."""
    from ..items import ARTIFACTS
    art = ARTIFACTS.get(kind)
    if art is None or kind in HANDLED_ELSEWHERE:
        return
    k = max(0.0, min(1.0, age / max(0.01, total)))
    for step in art.steps:
        s = step[0]
        if s == "damage_area":
            release_damage_area(surf, step, k, me, foe, col, time)
        elif s == "damage_line":
            release_damage_line(surf, step, k, me, foe, col, time, origin)
        elif s == "wave":
            release_wave(surf, step, k, me, foe, col, time, origin)
        elif s == "chain":
            release_chain(surf, step, k, me, foe, col, time)
        elif s in ("teleport", "dash"):
            release_move(surf, k, origin, me, col)
        elif s == "clear_bullets":
            release_flash(surf, k, me, col)
        elif s == "steal_ammo" and foe:
            _stream(surf, (foe["x"], foe["y"]), (me["x"], me["y"]), k, col)
        elif s == "steal" and foe:
            _stream(surf, (foe["x"], foe["y"]), (me["x"], me["y"]), k, col, 4)
        elif s == "damage" and step[1] == "foe":
            release_hit(surf, k, foe, col)
        elif s == "custom":
            name = step[1]
            if name == "spellsteal" and foe:
                if item and draw_icon and k < 0.9:
                    t = ease_out(k / 0.9)
                    x = foe["x"] + (me["x"] - foe["x"]) * t
                    y = foe["y"] + (me["y"] - foe["y"]) * t - math.sin(t * math.pi) * 40
                    draw_icon(surf, item, (int(x), int(y)), 12)
                else:
                    _stream(surf, (foe["x"], foe["y"]), (me["x"], me["y"]), k, col, 3)
            elif name == "manadrain" and foe:
                _stream(surf, (foe["x"], foe["y"]), (me["x"], me["y"]), k, (90, 150, 255), 10)
            elif name == "evil_eye" and foe:
                _stream(surf, (me["x"], me["y"]), (foe["x"], foe["y"]), k, (190, 90, 210), 3)
            elif name in ("redemption", "cleanse"):
                _ring(surf, (me["x"], me["y"]), 60, col, k, 3)
                halo(surf, (me["x"], me["y"]), 18, col, 0.5 * (1 - k), 3)
            elif name == "mirage":
                from .light import release_mirage
                release_mirage(surf, k, origin)
            elif name == "trial":
                from .light import release_trial
                release_trial(surf, k, origin, me)
        elif s == "give" and step[2] in AURAS:     # своя аура — и кольцо в момент срабатывания
            _ring(surf, (me["x"], me["y"]) if step[1] == "self" else ((foe["x"], foe["y"]) if foe else
                  (me["x"], me["y"])), 46, col, min(1.0, k * 2.2), 2)
