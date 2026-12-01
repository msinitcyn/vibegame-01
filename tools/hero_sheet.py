"""Лист кадров героя из сгенерированных картинок: art/generated/<герой>/ → assets/sprites/mage_<герой>.png + .json.

    .venv/bin/python tools/hero_sheet.py storm
    .venv/bin/python tools/hero_sheet.py storm --melee 2,4     # кадры атаки (с 0) для замаха и удара
    .venv/bin/python tools/hero_sheet.py storm --idle tall1_64 --walk tall_walk0 --attack tall_attack0
    .venv/bin/python tools/hero_sheet.py paladin --idle idle80 --walk walk_clean --hit hit1_fit   # свой кадр удара

Берёт из art/generated/<герой>/: стойку (--idle, по умолчанию idle48), лист шагов (--walk, walk_clean),
лист атаки (--attack, attack0; необязательно). Размер кадра — по стойке (квадрат N×N).
Выстрел — стойка с отдачей на пиксель назад (вспышку рисует игра).
"""
import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
N = 48                                  # сторона кадра (берётся по стойке)


def cells(img):
    """Кадры листа слева направо, сверху вниз."""
    return [img.subsurface((x, y, N, N)).copy()
            for y in range(0, img.get_height(), N) for x in range(0, img.get_width(), N)]


def lean(img, dx):
    """Верх фигуры (выше середины) сдвинут на dx пикселей по горизонтали, ноги на месте."""
    out = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    cut = int(img.get_height() * 0.6)
    out.blit(img, (dx, 0), (0, 0, img.get_width(), cut))
    out.blit(img, (0, cut), (0, cut, img.get_width(), img.get_height() - cut))
    return out


def stage_frames(st, idle, walks, hit=None):
    """Кадры стадии роста st: s<st>_idle, _walkN, _shoot, _melee_wind, _melee_hit."""
    shoot = pygame.Surface((N, N), pygame.SRCALPHA)
    shoot.blit(idle, (-1, 0))
    out = {"idle": idle, "shoot": shoot, "melee_wind": lunge(idle, -2, -1), "melee_hit": hit or lunge(idle, 4, 3)}
    out.update({f"walk{i + 1}": f for i, f in enumerate(walks)})
    return {f"s{st}_{k}": v for k, v in out.items()}


def lunge(img, shift, tilt):
    """Рывок: вся фигура сдвинута на shift пикселей, верх — ещё на tilt (наклон)."""
    out = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    out.blit(lean(img, tilt), (shift, 0))
    return out


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("hero")
    a.add_argument("--melee", default=None, help="кадры атаки для замаха и удара, напр. 2,4")
    a.add_argument("--idle", default="idle48")
    a.add_argument("--walk", default="walk_clean")
    a.add_argument("--attack", default="attack0")
    a.add_argument("--scale", type=float, default=1.0, help="множитель размера героя в игре (масса фигуры)")
    a.add_argument("--hit", default=None, help="отдельный кадр удара (замах — наклон стойки назад)")
    for st in (2, 3):                       # стадии роста (config.GROW_ON): s2_…, s3_… кадры
        a.add_argument(f"--s{st}", default=None, help=f"стадия {st}: стойка,шаги[,удар] — имена файлов")
    o = a.parse_args(argv)
    pygame.init()
    global N
    src = ROOT / "art" / "generated" / o.hero
    idle = pygame.image.load(src / f"{o.idle}.png")
    N = idle.get_width()
    walk = src / f"{o.walk}.png"
    walks = cells(pygame.image.load(walk)) if walk.exists() else []      # ходьбы ещё нет — только стойка
    shoot = pygame.Surface((N, N), pygame.SRCALPHA)
    shoot.blit(idle, (-1, 0))                                # отдача: на пиксель назад
    frames = {"idle": idle, "shoot": shoot}
    frames.update({f"walk{i + 1}": f for i, f in enumerate(walks)})
    attack = src / f"{o.attack}.png"
    own = bool(o.hit) or bool(attack.exists() and o.melee)
    if o.hit:
        frames["melee_wind"], frames["melee_hit"] = lean(idle, -1), pygame.image.load(src / f"{o.hit}.png")
    elif attack.exists() and o.melee:
        hits = cells(pygame.image.load(attack))
        wind, hit = (int(v) for v in o.melee.split(","))
        frames["melee_wind"], frames["melee_hit"] = hits[wind], hits[hit]
    else:                                   # своего удара нет — наклон верха: замах назад, удар вперёд (меч рисует игра)
        frames["melee_wind"], frames["melee_hit"] = lunge(idle, -2, -1), lunge(idle, 4, 3)
    for st in (2, 3):
        spec = getattr(o, f"s{st}")
        if spec:
            parts = spec.split(",")
            sidle = pygame.image.load(src / f"{parts[0]}.png")
            frames.update(stage_frames(st, sidle, cells(pygame.image.load(src / f"{parts[1]}.png")),
                                       pygame.image.load(src / f"{parts[2]}.png") if len(parts) > 2 else None))
    names = list(frames)
    sheet = pygame.Surface((N * len(names), N), pygame.SRCALPHA)
    for i, name in enumerate(names):
        sheet.blit(frames[name], (i * N, 0))
    out = ROOT / "assets" / "sprites" / f"mage_{o.hero}"
    pygame.image.save(sheet, str(out.with_suffix(".png")))
    out.with_suffix(".json").write_text(json.dumps(
        {"size": N, "frames": {name: [i, 0] for i, name in enumerate(names)},
         "own_melee": own, "scale": o.scale}, indent=1) + "\n", encoding="utf-8")
    print(f"{out.with_suffix('.png')}: {len(names)} кадров")


if __name__ == "__main__":
    sys.exit(main())
