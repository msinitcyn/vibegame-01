"""Пересчитать STAFF_TIP (duel/config/balance.py): где навершие посоха в кадрах dir0…dir3 модели мага.
Навершие — пиксели цветов "staff_head" из assets/sprites/<модель>.json; смещение — в радиусах мага.
Запуск: .venv/bin/python tools/staff_tips.py — печатает строку для balance.py."""
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pygame  # noqa: E402

from duel.sprites import MAGE_MODEL, SPRITE_TO_HITBOX, SPRITES_DIR, sheet_scale  # noqa: E402


def main():
    meta = json.loads((SPRITES_DIR / f"{MAGE_MODEL}.json").read_text(encoding="utf-8"))
    img, n = pygame.image.load(SPRITES_DIR / f"{MAGE_MODEL}.png"), int(meta["size"])
    heads = {tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in meta["staff_head"]}
    per_r = 2 * SPRITE_TO_HITBOX * n / 32 * sheet_scale("mage_fire")    # ширина кадра в радиусах мага
    tips = []
    for k in range(4):
        c, r = meta["frames"][f"dir{k}"]
        pts = [(x, y) for y in range(n) for x in range(n)
               if img.get_at((c * n + x, r * n + y)).a and tuple(img.get_at((c * n + x, r * n + y)))[:3] in heads]
        cx, cy = sum(p[0] for p in pts) / len(pts) + 0.5, sum(p[1] for p in pts) / len(pts) + 0.5
        tips.append((round((cx - n / 2) / n * per_r, 2), round((cy - n / 2) / n * per_r, 2)))
    print("STAFF_TIP =", tuple(tips))


if __name__ == "__main__":
    main()
