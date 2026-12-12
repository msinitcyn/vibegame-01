"""Фон поля для клиента на Godot: слои, отрисованные тем же кодом, что у pygame-клиента (duel/ui/play.py:
field_background_draw), — чтобы картинка совпадала до пикселя, а клиент не повторял рваные края, тайлы и куски земель.

    .venv/bin/python tools/field_images.py          # пересоздать assets/fields/ (после правок фона или карты)

Фон зависит от земли синих (герой слева) и земли красных. Пиксель зависит от одной из них, ни от одной или (смешанный круг в центре) от обеих
(проверяется: сборка из слоёв сравнивается с настоящей отрисовкой для всех пар земель). Для режима (1v1, 2v2):
    base.png              — то, что от героев не зависит (нейтральная полоса, края, дороги)
    blue_<земля>.png      — пиксели земли синих (прозрачно вне них), обрезано до рамки
    red_<земля>.png
    mix_<синие>_<красные>.png — смешанный круг в центре (зависит от обеих земель), на каждую пару
    fields.json           — {режим: {"size": [w, h], "layers": {"blue_lava": [x, y], ...}}} — где лежит слой
Клиент рисует base, поверх — слой земли синих, слой земли красных и смешанный круг пары (координаты — от верха поля, y = TOP).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np  # noqa: E402
import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

from duel import field  # noqa: E402
from duel.config import HERO_LAND  # noqa: E402
from duel.heroes import PLAYABLE_HEROES  # noqa: E402
from duel.ui.play import PlayUI  # noqa: E402

OUT = ROOT / "assets" / "fields"


class _View:
    """Сколько нужно от PlayUI для отрисовки фона: свой кэш и куски земель."""
    _field_bg = None
    draw_land_patches = PlayUI.draw_land_patches


def render(mode, heroes):
    with field.use(field.for_mode(mode)):
        surf = PlayUI.field_background_draw(_View(), tuple(heroes))
    return pygame.surfarray.array3d(surf).swapaxes(0, 1).astype(np.int16)    # (h, w, 3)


def ground_of(hero):
    return HERO_LAND[hero][0].removeprefix("bg_")


def build(mode):
    heroes = {ground_of(h): h for h in PLAYABLE_HEROES}       # земля -> какой-нибудь её герой
    grounds = sorted(heroes)
    ref = heroes[grounds[0]]
    full = {(a, b): render(mode, (heroes[a], heroes[b])) for a in grounds for b in grounds}
    h, w, _ = full[(grounds[0], grounds[0])].shape
    blue = np.zeros((h, w), bool)
    red = np.zeros((h, w), bool)
    for a in grounds:                      # по всем парам: пиксель может зависеть от земли лишь при иной соседней
        for b in grounds:
            blue |= (full[(a, b)] != full[(grounds[0], b)]).any(axis=2)
            red |= (full[(a, b)] != full[(a, grounds[0])]).any(axis=2)
    both = blue & red                     # смешанный круг в центре: зависит от обеих — картинка на каждую пару
    blue &= ~both
    red &= ~both
    base = full[(grounds[0], grounds[0])]
    out = OUT / mode
    out.mkdir(parents=True, exist_ok=True)
    save(base, np.ones((h, w), bool), out / "base.png")
    layers = {}
    for side, mask, pick in (("blue", blue, lambda g: full[(g, grounds[0])]),
                             ("red", red, lambda g: full[(grounds[0], g)])):
        ys, xs = np.nonzero(mask)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        for g in grounds:
            save(pick(g)[y0:y1, x0:x1], mask[y0:y1, x0:x1], out / f"{side}_{g}.png")
            layers[f"{side}_{g}"] = [int(x0), int(y0)]
    if both.any():
        ys, xs = np.nonzero(both)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        for (a, b), img in full.items():
            save(img[y0:y1, x0:x1], both[y0:y1, x0:x1], out / f"mix_{a}_{b}.png")
            layers[f"mix_{a}_{b}"] = [int(x0), int(y0)]
    # проверка: сборка из слоёв = настоящая отрисовка для всех пар земель
    for (a, b), img in full.items():
        got = base.copy()
        got[blue] = full[(a, grounds[0])][blue]
        got[red] = full[(grounds[0], b)][red]
        got[both] = img[both]
        if not (got == img).all():
            raise SystemExit(f"{mode} {a}/{b}: сборка из слоёв не совпала")
    del ref
    return {"size": [int(w), int(h)], "layers": layers}


def save(rgb, mask, path):
    h, w, _ = rgb.shape
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., :3] = rgb.astype(np.uint8)
    rgba[..., 3] = np.where(mask, 255, 0)
    surf = pygame.image.frombuffer(rgba.tobytes(), (w, h), "RGBA")
    pygame.image.save(surf, str(path))


def main():
    info = {mode: build(mode) for mode in ("1v1", "2v2")}
    (OUT / "fields.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    total = sum(p.stat().st_size for p in OUT.rglob("*.png"))
    print(f"{OUT.relative_to(ROOT)}: {len(list(OUT.rglob('*.png')))} картинок, {total // 1024} КБ")


if __name__ == "__main__":
    main()
