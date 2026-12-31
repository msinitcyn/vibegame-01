"""Кадры мага из анимации RD → в лист модели (assets/sprites/mage3d.png) и его описание (mage3d.json).

    .venv/bin/python tools/mage_frames.py fear assets/art_src/mage/fear03

В папке — четыре листа направлений: right-*.png (dir0), down-*.png (dir1), left-*.png (dir2), up-*.png (dir3).
Лист RD — сетка клеток CELL×CELL (кадр модели 64×64, увеличенный в SCALE раз), кадры по строкам слева направо.
Каждый кадр уменьшается до 64×64, цвета подгоняются к палитре модели (иначе перекраска под героя не найдёт
их: mage3d_palettes.json меняет точные цвета модели), прозрачность — да/нет. Кадры ложатся в конец листа как
dirN_<имя>1…K; уже были кадры с этим именем — заменяются на месте.
"""
import glob
import json
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, "assets", "sprites", "mage3d.png")
META = os.path.join(ROOT, "assets", "sprites", "mage3d.json")
DIRS = {"right": 0, "down": 1, "left": 2, "up": 3}
CELL = 256
SCALE = 4


def palette(sheet):
    """Цвета модели (непрозрачные пиксели листа)."""
    return sorted({(r, g, b) for r, g, b, a in sheet.get_flattened_data() if a})


def snap(rgb, pal, cache):
    if rgb not in cache:
        cache[rgb] = min(pal, key=lambda p: (p[0] - rgb[0]) ** 2 + (p[1] - rgb[1]) ** 2 + (p[2] - rgb[2]) ** 2)
    return cache[rgb]


def frames_of(path, size, pal):
    """Кадры листа RD: [Image size×size] по строкам; пустые клетки — пропускаются."""
    src = Image.open(path).convert("RGBA")
    out, cache = [], {}
    for y in range(0, src.height, CELL):
        for x in range(0, src.width, CELL):
            cell = src.crop((x, y, x + CELL, y + CELL))
            if cell.getbbox() is None:
                continue
            small = Image.new("RGBA", (size, size))
            sp, cp = small.load(), cell.load()
            off = (CELL - size * SCALE) // 2              # кадр модели — по центру клетки
            for j in range(size):
                for i in range(size):
                    r, g, b, a = cp[off + i * SCALE + SCALE // 2, off + j * SCALE + SCALE // 2]
                    if a >= 128:
                        sp[i, j] = snap((r, g, b), pal, cache) + (255,)
            out.append(small)
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__)
        return 2
    name, folder = argv
    meta = json.load(open(META))
    size = int(meta.get("size", 64))
    sheet = Image.open(SHEET).convert("RGBA")
    pal = palette(sheet)
    frames = meta["frames"]
    for prefix, d in DIRS.items():
        files = sorted(glob.glob(os.path.join(folder, prefix + "-*.png")))
        if not files:
            raise SystemExit(f"нет {prefix}-*.png в {folder}")
        for k, im in enumerate(frames_of(files[0], size, pal), 1):
            key = f"dir{d}_{name}{k}"
            if key in frames:
                col = frames[key][0]
            else:
                col = sheet.width // size
                grown = Image.new("RGBA", (sheet.width + size, sheet.height))
                grown.paste(sheet, (0, 0))
                sheet = grown
                frames[key] = [col, 0]
            sheet.paste(Image.new("RGBA", (size, size)), (col * size, 0))
            sheet.paste(im, (col * size, 0))
    sheet.save(SHEET)
    with open(META, "w") as f:
        json.dump(meta, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"{name}: кадров {sum(1 for k in frames if k.split('_', 1)[-1].rstrip('0123456789') == name)}, "
          f"лист {sheet.width}×{sheet.height}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
