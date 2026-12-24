"""Доп. кадры к листу моба из анимации Retro Diffusion → новый ряд в assets/sprites/<имя>.png + .json.

    python3 tools/mob_extra_frames.py mob_medium_melee raw/mobs/dire-wolf-attack-01.png atk --grid 2x2 \
        --order 2,0,1,3

Вход — лист RD (cols×rows клеток, пиксель RD — целое число пикселей листа). Кадры уменьшаются до клетки листа
моба (без сглаживания) и ставятся так, чтобы первый кадр стоял ногами и серединой там же, где «dir0» (смотрит
вправо). В .json — кадры <prefix>1…N; уже бывшие кадры с этим префиксом заменяются (ряд — тот же).
--order — какие клетки RD (по порядку чтения) и в какой последовательности брать.
"""
import argparse
import json
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("name")
    a.add_argument("source")
    a.add_argument("prefix")
    a.add_argument("--grid", default="2x2")
    a.add_argument("--order", default="")
    a.add_argument("--fps", type=float, default=0.0, help="скорость (в .json как <prefix>_fps), 0 — не писать")
    o = a.parse_args(argv)
    png = os.path.join(ROOT, "assets", "sprites", o.name + ".png")
    meta_path = os.path.join(ROOT, "assets", "sprites", o.name + ".json")
    meta = json.load(open(meta_path))
    cell = int(meta["size"])
    sheet = Image.open(png).convert("RGBA")
    src = Image.open(o.source).convert("RGBA")
    cols, rows = (int(v) for v in o.grid.split("x"))
    cw, ch = src.width // cols, src.height // rows
    cells = [src.crop((c * cw, r * ch, c * cw + cw, r * ch + ch)) for r in range(rows) for c in range(cols)]
    order = [int(v) for v in o.order.split(",")] if o.order else list(range(len(cells)))
    frames = [cells[i].resize((cell, cell), Image.NEAREST) for i in order]
    # выравнивание по первому кадру: низ и середина силуэта — как у dir0
    dx, dy = meta["frames"]["dir0"][:2]
    ref = sheet.crop((dx * cell, dy * cell, dx * cell + cell, dy * cell + cell)).getbbox()
    box = frames[0].getbbox()
    sx = round((ref[0] + ref[2]) / 2 - (box[0] + box[2]) / 2)
    sy = ref[3] - box[3]
    old = [k for k in meta["frames"] if k.startswith(o.prefix) and k[len(o.prefix):].isdigit()]
    row = meta["frames"][old[0]][1] if old else sheet.height // cell
    for k in old:
        del meta["frames"][k]
    width = max(sheet.width, len(frames) * cell)
    out = Image.new("RGBA", (width, max(sheet.height, (row + 1) * cell)))
    out.paste(sheet, (0, 0))
    out.paste(Image.new("RGBA", (width, cell)), (0, row * cell))
    for i, f in enumerate(frames):
        out.alpha_composite(f, (i * cell + sx, row * cell + sy)) if 0 <= sx and 0 <= sy else \
            out.paste(f.crop((max(0, -sx), max(0, -sy), cell, cell)), (i * cell + max(0, sx), row * cell + max(0, sy)))
        meta["frames"][f"{o.prefix}{i + 1}"] = [i, row]
    if o.fps:
        meta[o.prefix + "_fps"] = o.fps
    out.save(png)
    json.dump(meta, open(meta_path, "w"), indent=1)
    print(o.name, f"{o.prefix}1…{len(frames)}", "ряд", row, "сдвиг", (sx, sy))


if __name__ == "__main__":
    main()
