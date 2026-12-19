"""Схема карты по клеткам — картинка для правки и обсуждения: docs/map/cells.svg и docs/map/cells.png.

    .venv/bin/python tools/map_picture.py
    .venv/bin/python tools/map_picture.py --routes 08-5 28-5      # плюс маршруты синего мага между тайлами

Что на схеме (всё берётся из текущего конфига и настоящей партии, после правки карты — перезапустить):
  * 7×5 клеток (CELL_COLS, CELL_ROWS) — толстые линии и большой номер 01..35;
  * в каждой — 3×3 подклетки (тонкие линии, маленький номер 1..9): место пишется «клетка-подклетка», 18-5 — центр;
  * чья клетка (LAND_MAP): B — синих, R — красных, «.» — нейтральная, X — общая; цвет и буква (буква — для
    дальтоников: цвет не обязателен);
  * препятствия, магазины (S), фонтаны (F), веса мест кемпов (MOB_CELL_WEIGHT: «w6»; у красных — поворот).
SVG открывается в браузере и правится в Inkscape; PNG — для быстрого просмотра.
"""
import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from duel import config  # noqa: E402
from duel.field import F  # noqa: E402
from duel.match import Match  # noqa: E402

OUT = ROOT / "docs" / "map"
# цвета земель: синий и оранжевый различимы и при дальтонизме; буква в клетке дублирует цвет
LAND_FILL = {"B": "#3d6fb6", "R": "#c9782e", ".": "#7a7a7a", "X": "#8a5fb0"}
LAND_NAME = {"B": "B", "R": "R", ".": "·", "X": "X"}


def svg(route_ends=None):
    m = Match()
    f = F()
    x0, y0, w, h = f.left, f.top, f.right - f.left, f.bottom - f.top
    cols, rows = config.CELL_COLS, config.CELL_ROWS
    cw, ch = w / cols, h / rows
    pad = 30
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w + 2 * pad:.0f}" height="{h + 2 * pad + 40:.0f}" '
           f'viewBox="{x0 - pad} {y0 - pad} {w + 2 * pad} {h + 2 * pad + 40}" font-family="DejaVu Sans, sans-serif">',
           f'<rect x="{x0 - pad}" y="{y0 - pad}" width="{w + 2 * pad}" height="{h + 2 * pad + 40}" fill="#1b1d24"/>']
    # земли
    out.append('<g id="lands" opacity="0.55">')
    for r in range(rows):
        for c in range(cols):
            land = config.LAND_MAP[r][c]
            out.append(f'<rect x="{x0 + c * cw:.1f}" y="{y0 + r * ch:.1f}" width="{cw:.1f}" height="{ch:.1f}" '
                       f'fill="{LAND_FILL.get(land, "#555")}"/>')
    out.append('</g>')
    # подклетки 3×3
    out.append('<g id="subcells" stroke="#ffffff" stroke-opacity="0.25" stroke-width="1">')
    for i in range(cols * 3 + 1):
        x = x0 + i * cw / 3
        out.append(f'<line x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y0 + h}"/>')
    for j in range(rows * 3 + 1):
        y = y0 + j * ch / 3
        out.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0 + w}" y2="{y:.1f}"/>')
    out.append('</g>')
    out.append('<g id="subcell-numbers" fill="#ffffff" fill-opacity="0.45" font-size="9">')
    for n in range(1, cols * rows + 1):
        for k in range(1, 10):
            px, py = f.cell_point(n, k)
            out.append(f'<text x="{px - cw / 6 + 3:.1f}" y="{py - ch / 6 + 10:.1f}">{k}</text>')
    out.append('</g>')
    # клетки
    out.append('<g id="cells" stroke="#ffffff" stroke-width="2.5" fill="none">')
    for c in range(cols + 1):
        out.append(f'<line x1="{x0 + c * cw:.1f}" y1="{y0}" x2="{x0 + c * cw:.1f}" y2="{y0 + h}"/>')
    for r in range(rows + 1):
        out.append(f'<line x1="{x0}" y1="{y0 + r * ch:.1f}" x2="{x0 + w}" y2="{y0 + r * ch:.1f}"/>')
    out.append('</g>')
    # препятствия
    out.append('<g id="obstacles" fill="#2a2a2a" stroke="#d8d8d8" stroke-width="1.5">')
    for o in m.obstacles:
        if o.shape == "circle":
            out.append(f'<circle cx="{o.x:.1f}" cy="{o.y:.1f}" r="{o.thick:.1f}"/>')
        else:
            ex, ey = o.x + math.cos(o.angle) * o.length, o.y + math.sin(o.angle) * o.length
            out.append(f'<line x1="{o.x:.1f}" y1="{o.y:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#d8d8d8" '
                       f'stroke-width="{2 * o.thick:.1f}" stroke-linecap="round"/>')
    out.append('</g>')
    # фонтаны и магазины
    out.append('<g id="fountains">')
    for team, (x, y) in m.fountains().items():
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{config.FOUNTAIN_R}" fill="none" stroke="#7fd0ff" '
                   f'stroke-width="2" stroke-dasharray="6 4"/>')
        out.append(f'<text x="{x:.1f}" y="{y + 5:.1f}" fill="#7fd0ff" font-size="14" text-anchor="middle">F</text>')
    out.append('</g><g id="shops">')
    for s in m.shops:
        reach = s.radius + config.SHOP_REACH
        out.append(f'<circle cx="{s.x:.1f}" cy="{s.y:.1f}" r="{reach:.1f}" fill="none" stroke="#ffd45a" '
                   f'stroke-dasharray="3 3"/>')
        out.append(f'<circle cx="{s.x:.1f}" cy="{s.y:.1f}" r="{s.radius:.1f}" fill="#ffd45a"/>')
        out.append(f'<text x="{s.x:.1f}" y="{s.y + 5:.1f}" fill="#1b1d24" font-size="13" font-weight="bold" '
                   f'text-anchor="middle">S</text>')
    out.append('</g>')
    # номера клеток, буква земли, вес кемпа
    out.append('<g id="cell-labels" font-weight="bold">')
    total = cols * rows + 1
    for n in range(1, cols * rows + 1):
        bx0, by0, bx1, by1 = f.cell_box(n)
        r, c = divmod(n - 1, cols)
        land = config.LAND_MAP[r][c]
        cx = (bx0 + bx1) / 2
        out.append(f'<text x="{cx:.1f}" y="{by0 + 32:.1f}" font-size="22" fill="#ffffff" '
                   f'fill-opacity="0.9" text-anchor="middle">{n:02d}</text>')
        out.append(f'<text x="{bx1 - 6:.1f}" y="{by0 + 18:.1f}" font-size="16" fill="#ffffff" '
                   f'text-anchor="end">{LAND_NAME.get(land, land)}</text>')
        weight = config.MOB_CELL_WEIGHT.get(n) or config.MOB_CELL_WEIGHT.get(total - n)
        if weight:
            out.append(f'<text x="{cx:.1f}" y="{by1 - 8:.1f}" font-size="13" fill="#9cff8a" '
                       f'text-anchor="middle">w{weight}</text>')
    out.append('</g>')
    if route_ends:                              # маршруты (duel/routes.py): синий маг, «Жжение» соперника готово
        import time
        from duel import routes
        (a, b) = [f.cell_point(int(t.split("-")[0]), int(t.split("-")[1])) for t in route_ends]
        w = routes.Walker.of_player(m, m.blue)
        found = routes.find(m, w, a, b, deadline=time.perf_counter() + 2)
        palette = ("#ffffff", "#ffd45a", "#9cff8a", "#ff8ad8", "#7fd0ff", "#ffa060", "#c0a0ff", "#a0ffe0",
                   "#ff6060", "#d0d060")
        out.append('<g id="routes" fill="none" stroke-width="3" stroke-opacity="0.85">')
        for k, r in enumerate(found):
            pts = " ".join(f"{x:.0f},{y:.0f}" for x, y in [a] + list(r.points))
            out.append(f'<polyline points="{pts}" stroke="{palette[k % len(palette)]}"/>')
            out.append(f'<text x="{r.points[len(r.points) // 2][0]:.0f}" y="{r.points[len(r.points) // 2][1] - 6:.0f}" '
                       f'fill="{palette[k % len(palette)]}" font-size="11">{k + 1}: {r.time:.1f}s '
                       f'{r.dmg_now:.0f}..{r.dmg_worst:.0f}hp</text>')
        out.append('</g>')
    legend = ("B — земля синих, R — красных, · — нейтральная, X — общая.  Клетка 01..35, подклетка 1..9 "
              "(«18-5» — центр).  S — магазин (пунктир — где доступен), F — фонтан, w — вес места кемпа.")
    out.append(f'<text x="{x0}" y="{y0 + h + 28}" font-size="12" fill="#dddddd">{legend}</text>')
    out.append('</svg>')
    return "\n".join(out)


def main(argv):
    OUT.mkdir(parents=True, exist_ok=True)
    ends = argv[argv.index("--routes") + 1:argv.index("--routes") + 3] if "--routes" in argv else None
    path = OUT / ("routes.svg" if ends else "cells.svg")
    path.write_text(svg(ends), encoding="utf-8")
    print(path)
    try:
        png = path.with_suffix(".png")
        subprocess.run(["convert", "-density", "96", str(path), str(png)], check=True)
        print(png)
    except (OSError, subprocess.CalledProcessError) as e:
        print("PNG не собран (нужен ImageMagick convert):", e)


if __name__ == "__main__":
    main(sys.argv[1:])
