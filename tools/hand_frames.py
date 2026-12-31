"""Костяные руки из анимаций RD → assets/sprites/bone_hand<N>.png и .json.

    .venv/bin/python tools/hand_frames.py

Исходники — assets/art_src/bone_hands/hand-0N.png: лист 1024×512, 8 клеток 256×256 (пиксель — 4×4), по строкам:
rise1…4 (вылезает), open1…2 (растопырена), fist1…2 (сжимается). Кадр уменьшается до 64×64 без потерь.
В открытых кадрах и кулаке убираются отлетевшие комья (мелкие отдельные пятна): эти кадры клиент гнёт —
верх руки поворачивается вокруг сгиба (pivot) к схваченному, комья вращались бы вместе с ним.
pivot — точка сгиба в клетке (у длинной руки — локоть, у короткой — запястье), base — где рука выходит из земли,
fist — середина кулака (кадр fist2, светлые пиксели выше сгиба). Круг хватания руки — с центром в сгибе и радиусом
до кулака: сервер берёт его отсюда (duel/entities/zones.py, hand_kinds), клиент поворачивает верх так, чтобы кулак
лёг на схваченного.
"""
import json
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "art_src", "bone_hands")
OUT = os.path.join(ROOT, "assets", "sprites")
CELL, SCALE, SIZE = 256, 4, 64
NAMES = ["rise1", "rise2", "rise3", "rise4", "open1", "open2", "fist1", "fist2"]
HANDS = {                           # номер: (файл, сгиб, выход из земли, своя кучка земли под рукой, поднять руку на) —
    1: ("hand-01.png", (35, 41), (34, 51), None, 0),          # сгиб и выход — по кадру open1 исходника
    2: ("hand-02.png", (42, 46), (31, 57), "mound_64.png", 4),  # RD нарисовал без кучки — подкладываем; рука выше —
}                                                             # вылезает из середины кучки, не из-под неё
CRUMB = 40                          # пятно меньше стольких пикселей — отлетевший ком


def frame(src, k):
    x, y = (k % 4) * CELL, (k // 4) * CELL
    out = Image.new("RGBA", (SIZE, SIZE))
    sp, op = src.load(), out.load()
    for j in range(SIZE):
        for i in range(SIZE):
            c = sp[x + i * SCALE, y + j * SCALE]
            if c[3] >= 128:
                op[i, j] = c[:3] + (255,)
    return out


def drop_crumbs(im):
    p = im.load()
    seen = set()
    for y in range(SIZE):
        for x in range(SIZE):
            if p[x, y][3] == 0 or (x, y) in seen:
                continue
            blob, stack = [], [(x, y)]
            seen.add((x, y))
            while stack:
                cx, cy = stack.pop()
                blob.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < SIZE and 0 <= ny < SIZE and (nx, ny) not in seen and p[nx, ny][3]:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if len(blob) < CRUMB:
                for bx, by in blob:
                    p[bx, by] = (0, 0, 0, 0)
    return im


def fist_point(im, pivot):
    """Середина кулака: светлые (кость) пиксели кадра выше сгиба."""
    p = im.load()
    pts = [(x, y) for y in range(pivot[1]) for x in range(SIZE) if p[x, y][3] and sum(p[x, y][:3]) > 450]
    return [round(sum(x for x, _ in pts) / len(pts) + 0.5, 1), round(sum(y for _, y in pts) / len(pts) + 0.5, 1)]


def main():
    for n, (file, pivot, base, mound, lift) in HANDS.items():
        pivot, base = (pivot[0], pivot[1] - lift), (base[0], base[1] - lift)
        src = Image.open(os.path.join(SRC, file)).convert("RGBA")
        under = Image.open(os.path.join(SRC, mound)).convert("RGBA") if mound else None
        sheet = Image.new("RGBA", (SIZE * len(NAMES), SIZE))
        fist = None
        for k, name in enumerate(NAMES):
            im = frame(src, k)
            if lift:
                im = im.transform(im.size, Image.AFFINE, (1, 0, 0, 0, 1, lift))
            if name == "fist2":
                fist = fist_point(im, pivot)
            if not name.startswith("rise"):
                im = drop_crumbs(im)
            if under is not None:
                im = Image.alpha_composite(under, im)
            sheet.paste(im, (k * SIZE, 0))
        sheet.save(os.path.join(OUT, f"bone_hand{n}.png"))
        meta = {"size": SIZE, "frames": {name: [k, 0] for k, name in enumerate(NAMES)},
                "pivot": list(pivot), "base": list(base), "fist": fist}
        with open(os.path.join(OUT, f"bone_hand{n}.json"), "w") as f:
            json.dump(meta, f, indent=1)
            f.write("\n")
        print(f"bone_hand{n}: {len(NAMES)} кадров")



if __name__ == "__main__":
    main()
