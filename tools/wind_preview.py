"""Превью анимаций Ветра: кадры кастов и срабатываний → art/generated/fx/wind_preview.png."""
import os, sys
os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, "/home/msin/projects/fast-game")
import pygame
pygame.init(); pygame.display.set_mode((1, 1))
from duel.match import Match
from duel.commands import Command
from duel.snapshot import snapshot
from duel import render
from duel.field import F
DT = 1 / 60
font = pygame.font.Font(None, 16)
W, H = F().width, F().bottom + 20
rows = []
plan = {"teleport": [0.1, 0.25, 0.32, 0.45, 0.6], "gust": [0.08, 0.18, 0.25, 0.4, 0.55],
        "shopsteal": [0.2, 0.5, 0.9, 1.15, 1.5], "overclock": [0.2, 0.5, 0.8, 1.1, 1.4]}
for kind, times in plan.items():
    m = Match(seed=1)
    m.set_heroes({"blue": "wind", "red": "fire"})
    b = m.blue
    b.x, b.y = 500, 420
    m.red.x, m.red.y = 1100, 420
    b.aim = -0.3
    b.items[0] = kind
    t, shots, cmd = 0.0, [], Command(use_slot=0)
    move = (1, 0) if kind == "overclock" else (0, 0)
    for target in times:
        while t < target:
            m.step(DT, {b.id: Command(use_slot=0, move=move) if cmd else Command(move=move), m.red.id: Command()})
            cmd = None; t += DT
        snap = snapshot(m)
        if kind != "teleport":
            pass
        surf = pygame.Surface((W, H)); surf.fill((30, 30, 40))
        render.draw_field(surf, snap, font)
        cx = int(b.x) if kind != "shopsteal" else 640
        x0 = max(0, min(W - 520, cx - 200))
        crop = surf.subsurface((x0, int(b.y) - 160, 520, 300)).copy()
        crop.blit(font.render(f"{kind} t={target:.2f}", True, (255, 255, 255)), (6, 6))
        shots.append(crop)
    rows.append(shots)
out = pygame.Surface((5 * 520, len(rows) * 300))
for r, shots in enumerate(rows):
    for c, s in enumerate(shots):
        out.blit(s, (c * 520, r * 300))
pygame.image.save(out, "/home/msin/projects/fast-game/art/generated/fx/wind_preview.png")
print("ok")
