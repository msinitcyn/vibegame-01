"""Тайлы земли и «реки из трещин» для полосы «Волны».

    .venv/bin/python tools/ground_tiles.py            # пишет в assets/sprites

Что делает:
  * tile_grass.png — земля Земли: мшистые плиты с мхом в щелях (вместо травы — как у остальных земель, плиты
    с трещинами); tile_cobble.png — брусчатка нейтральной полосы кривыми рядами. Обе — бесшовные, по зерну.
  * river_<земля>.png — лист ступеней раскола: LEVELS квадратов тайла сверху вниз. Ступень 0 — сам тайл,
    дальше трещины раздвигаются: плиты сжимаются к своему центру (форма та же), часть тонет, щели — заполнитель
    трещин, к глубине темнее или ярче (вода, лава, пропасть...). Клиент (field_bg.gd) в полосе «Волны» берёт
    ступень по расстоянию до середины полосы — посередине река, у краёв обычная земля.
Всё бесшовно: считаем на поле 3×3 тайла и вырезаем середину.
"""
import math
import random
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SPRITES = ROOT / "assets" / "sprites"
LEVELS = 8

# где у тайла трещина (заполнитель) — по цвету пикселя
CRACK = {
    "ice": lambda a: a.sum(2) < 230,                       # тёмная вода между светлыми пятнами
    "lava": lambda a: (a[..., 0] - a[..., 1]) > 28,         # рыжие трещины
    "ash": lambda a: a.sum(2) < 150,                       # чёрные трещины
    "air": lambda a: (a[..., 2] - a[..., 0]) > 18,          # голубые трещины
    "light": lambda a: a[..., 1] < 175,                     # оранжевые промежутки
    "grass": lambda a: ((a[..., 1] - a[..., 0]) > 25) & (a.sum(2) < 140),   # мох в щелях
    "cobble": lambda a: a.sum(2) < 80,                      # тёмные швы
    "arena": lambda a: (a[..., 2] - a[..., 1]) > 14,        # фиолетовые трещины (земля мобов)
}
# цвет глубины реки (середина): к нему щели темнеют/разгораются от цвета трещин
DEEP = {"ice": (14, 22, 42), "lava": (250, 150, 40), "ash": (6, 7, 10), "air": (86, 138, 190),
        "light": (255, 150, 20), "grass": (22, 52, 60), "cobble": (24, 40, 56),
        "arena": (130, 62, 205)}
SEP = {"ice": 3.0, "ash": 9.0, "lava": 8.0, "grass": 6.0, "cobble": 5.0}   # шаг деления больших плит


# --- новые тайлы -------------------------------------------------------------------------------------------

def _voronoi(size, pts, squash=1.0):
    yy, xx = np.mgrid[0:size, 0:size] + 0.5
    d1 = np.full((size, size), 1e9)
    d2 = d1.copy()
    lab = np.zeros((size, size), int)
    for k, (py, px) in enumerate(pts):
        for oy in (-size, 0, size):
            for ox in (-size, 0, size):
                d = np.hypot((yy - py - oy) * squash, xx - px - ox)
                closer = d < d1
                d2 = np.where(closer, d1, np.minimum(d2, d))
                lab = np.where(closer, k, lab)
                d1 = np.where(closer, d, d1)
    return lab, d2 - d1                    # d2-d1 — близость к шву (0 — на шве)


def _shade(lab, edge, rng, pal, gap, gapw, noise):
    """Плиты: pal от тёмного к светлому, блик сверху-слева, тень снизу; щели — gap."""
    size = lab.shape[0]
    out = np.zeros((size, size, 3))
    tone = {k: rng.randint(-1, 1) for k in np.unique(lab)}
    seam = edge < gapw
    for y in range(size):
        for x in range(size):
            if seam[y, x]:
                out[y, x] = gap
                continue
            i = 2 + tone[lab[y, x]]
            if seam[(y + 1) % size, x] or lab[(y + 1) % size, x] != lab[y, x]:
                i -= 2
            elif seam[(y - 1) % size, x] or seam[y, (x - 1) % size]:
                i += 1
            if noise and rng.random() < noise:
                i += rng.choice((-1, 1))
            out[y, x] = pal[max(0, min(len(pal) - 1, i))]
    return out


def earth_moss():
    rng = random.Random(5)
    pts = [(rng.random() * 32, rng.random() * 32) for _ in range(15)]     # плиты — мелкие, как у других земель
    lab, e = _voronoi(32, pts)
    pal = [(48, 58, 46), (64, 76, 58), (80, 94, 70), (98, 112, 82), (120, 132, 96)]
    im = _shade(lab, e, rng, pal, (34, 62, 30), 0.8, 0.12)
    for y in range(32):                    # пятна мха на плитах
        for x in range(32):
            if e[y, x] >= 0.8 and math.sin(x * 0.7 + lab[y, x]) + math.cos(y * 0.9 - lab[y, x]) > 1.3 \
                    and rng.random() < 0.6:
                im[y, x] = (60, 100, 44) if rng.random() < 0.7 else (84, 126, 56)
    return Image.fromarray(im.astype(np.uint8))


def cobble_rows():
    rng = random.Random(3)
    pts = []
    for row in range(8):                   # ряды по 8 пикс, швы гуляют, камни разной ширины
        y = row * 8 + 4 + rng.uniform(-1.2, 1.2)
        x = rng.uniform(0, 8)
        while x < 64:
            pts.append((y + rng.uniform(-0.8, 0.8), x))
            x += rng.uniform(7, 13)
    lab, e = _voronoi(64, pts, squash=1.35)
    pal = [(46, 43, 40), (60, 56, 52), (74, 70, 66), (88, 84, 80), (104, 100, 95)]
    return Image.fromarray(_shade(lab, e, rng, pal, (24, 22, 22), 1.5, 0.08).astype(np.uint8))


# --- река из трещин ----------------------------------------------------------------------------------------

def _chamfer(src):
    """Расстояние (шамфер 3-4, в пикселях) от каждого пикселя до ближайшего True."""
    h, w = src.shape
    inf = 10 ** 6
    d = [[0 if src[y, x] else inf for x in range(w)] for y in range(h)]
    for y in range(h):
        row, up = d[y], d[y - 1] if y else None
        for x in range(w):
            v = row[x]
            if x:
                v = min(v, row[x - 1] + 3)
            if up:
                v = min(v, up[x] + 3)
                if x:
                    v = min(v, up[x - 1] + 4)
                if x < w - 1:
                    v = min(v, up[x + 1] + 4)
            row[x] = v
    for y in range(h - 1, -1, -1):
        row, dn = d[y], d[y + 1] if y < h - 1 else None
        for x in range(w - 1, -1, -1):
            v = row[x]
            if x < w - 1:
                v = min(v, row[x + 1] + 3)
            if dn:
                v = min(v, dn[x] + 3)
                if x < w - 1:
                    v = min(v, dn[x + 1] + 4)
                if x:
                    v = min(v, dn[x - 1] + 4)
            row[x] = v
    return np.array(d) / 3.0


def _components(m):
    h, w = m.shape
    lab = np.zeros((h, w), int)
    n = 0
    for y in range(h):
        for x in range(w):
            if m[y, x] and not lab[y, x]:
                n += 1
                lab[y, x] = n
                st = [(y, x)]
                while st:
                    cy, cx = st.pop()
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= ny < h and 0 <= nx < w and m[ny, nx] and not lab[ny, nx]:
                            lab[ny, nx] = n
                            st.append((ny, nx))
    return lab


def _seeds(crack, sep):
    """Центры плит: самые далёкие от трещин точки (с заворотом), не ближе sep друг к другу."""
    t = crack.shape[0]
    d = _chamfer(np.tile(crack, (3, 3)))[t:2 * t, t:2 * t]
    cand = sorted(((d[y, x], y, x) for y in range(t) for x in range(t) if not crack[y, x] and d[y, x] >= 1),
                  reverse=True)
    out = []
    for v, y, x in cand:
        if all(min(abs(sy - y), t - abs(sy - y)) ** 2 + min(abs(sx - x), t - abs(sx - x)) ** 2
               >= (sep + v) ** 2 * 0.8 for _, sy, sx in out):
            out.append((v, y, x))
    return [(y, x) for _, y, x in out]


def _plates(crack, sep):
    """Плиты на поле 3×3: куски между трещинами, большие — поделены по ближайшему центру."""
    t = crack.shape[0]
    big = np.tile(crack, (3, 3))
    comp = _components(~big)
    pts = [(y + j * t, x + i * t) for j in range(-1, 4) for i in range(-1, 4) for y, x in _seeds(crack, sep)]
    yy, xx = np.mgrid[0:3 * t, 0:3 * t]
    near = np.zeros(big.shape, int)
    best = np.full(big.shape, 1e9)
    for k, (py, px) in enumerate(pts):
        dd = (yy - py) ** 2 + (xx - px) ** 2
        upd = dd < best
        best[upd] = dd[upd]
        near[upd] = k
    _, lab = np.unique(comp * 100000 + near, return_inverse=True)
    lab = lab.reshape(big.shape) + 1
    lab[big] = 0
    return lab


def river_sheet(tile, name):
    a = np.array(tile.convert("RGB")).astype(float)
    t = a.shape[0]
    crack = CRACK[name](a.astype(int))
    big = np.tile(a, (3, 3, 1))
    bigc = np.tile(crack, (3, 3))
    plates = _plates(crack, SEP.get(name, 7.0))
    base = a[crack].mean(0)
    deep = np.array(DEEP[name], float)
    info = []
    for p in range(1, plates.max() + 1):
        ys, xs = np.nonzero(plates == p)
        if len(ys) == 0:
            continue
        cy, cx = ys.mean(), xs.mean()
        rng = random.Random(zlib.crc32(f"{name}:{int(round(cy)) % t}:{int(round(cx)) % t}".encode()))
        info.append((ys, xs, cy, cx, 0.55 + rng.random() * 0.75, 0.5 + rng.random() * 0.12))
    sheet = Image.new("RGB", (t, t * LEVELS))
    for lv in range(LEVELS):
        k = lv / (LEVELS - 1)
        if lv == 0:
            sheet.paste(tile.convert("RGB"), (0, 0))
            continue
        out = np.full(big.shape, np.nan)
        keep = np.zeros(bigc.shape, bool)
        for ys, xs, cy, cx, sink, shrink in info:
            if k > sink:
                continue                                 # утонула
            sc = 1.0 - k * shrink
            own = set(zip(ys.tolist(), xs.tolist()))
            for oy in range(int(cy + (ys.min() - cy) * sc) - 1, int(cy + (ys.max() - cy) * sc) + 2):
                for ox in range(int(cx + (xs.min() - cx) * sc) - 1, int(cx + (xs.max() - cx) * sc) + 2):
                    sy = int(round(cy + (oy - cy) / sc))
                    sx = int(round(cx + (ox - cx) / sc))
                    if (sy, sx) in own and 0 <= oy < 3 * t and 0 <= ox < 3 * t:
                        out[oy, ox] = big[sy, sx]
                        keep[oy, ox] = True
        near = _chamfer(keep)
        for y in range(3 * t):
            for x in range(3 * t):
                if keep[y, x]:
                    continue
                if bigc[y, x] and near[y, x] <= 1 and k < 0.2:
                    out[y, x] = big[y, x]                # у самых краёв трещина ещё прежняя
                    continue
                q = round(min(1.0, max(0.0, (near[y, x] - 0.6) / 4.0)) * 3) / 3   # три ступени глубины
                out[y, x] = base * (1 - q) + deep * q
        for y in range(3 * t - 1):                       # плиты приподняты: тёмный нижний бок и тень под ним
            for x in range(3 * t):
                if keep[y, x] and not keep[y + 1, x]:
                    out[y, x] = out[y, x] * 0.55
                    if y + 2 < 3 * t and not keep[y + 2, x]:
                        out[y + 1, x] = out[y + 1, x] * 0.72
        crop = np.clip(out[t:2 * t, t:2 * t], 0, 255).astype(np.uint8)
        sheet.paste(Image.fromarray(crop), (0, lv * t))
    return sheet


def main():
    earth_moss().save(SPRITES / "tile_grass.png")
    cobble_rows().save(SPRITES / "tile_cobble.png")
    for name in CRACK:
        tile = Image.open(SPRITES / f"tile_{name}.png")
        river_sheet(tile, name).save(SPRITES / f"river_{name}.png")
        print(name)


if __name__ == "__main__":
    main()
