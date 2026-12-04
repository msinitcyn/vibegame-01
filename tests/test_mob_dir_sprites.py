"""Мобы с листами по направлениям: кадр — по тому, куда моб сдвинулся, шаг — пока идёт, стоит — dirK."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from duel import render  # noqa: E402
from duel.sprites import dir_count, walk_frames  # noqa: E402

pygame.init()

NEW = ("mob_weak_melee", "mob_medium_melee", "mob_strong_melee", "mob_weak_ranged", "mob_strong_ranged")


def mob(x, y, mid=900, **kw):
    m = {"id": mid, "x": x, "y": y, "r": 16, "windup": 0, "swing": 0, "swing_dir": 0}
    m.update(kw)
    return m


def test_new_mob_sheets_have_four_directions_and_steps():
    for name in NEW:
        assert dir_count(name) == 4, name
        for d in range(4):
            assert walk_frames(name, f"dir{d}_walk") == 8, (name, d)


def test_direction_follows_movement_and_stands_still():
    name, f = "mob_weak_melee", render.mob_dir_frame
    render._MOB_DIR.clear()
    f(mob(100, 100), name, 0.0)
    assert f(mob(103, 100), name, 0.05).startswith("dir0_walk")      # вправо
    assert f(mob(103, 104), name, 0.10).startswith("dir1_walk")      # вниз
    assert f(mob(99, 104), name, 0.15).startswith("dir2_walk")       # влево
    assert f(mob(99, 100), name, 0.20).startswith("dir3_walk")       # вверх
    assert f(mob(99, 100), name, 1.0) == "dir3"                      # стоит — последнее направление


def test_swing_turns_to_target():
    name = "mob_strong_melee"
    render._MOB_DIR.clear()
    assert render.mob_dir_frame(mob(0, 0, swing=0.2, swing_dir=3.14159), name, 5.0) == "dir2"


def test_draw_mob_with_direction_sheet():
    surf = pygame.Surface((200, 200))
    for i, (tier, ranged) in enumerate((("weak", False), ("medium", False), ("strong", False),
                                        ("weak", True), ("strong", True))):
        m = mob(100, 100, mid=950 + i, hp=5, max_hp=6, ranged=ranged, tier=tier, facing=1, flash=0, swing_hit=False,
                zombie=None, zombie_life=0, heal_fx=0, swap=0, swap_by=None, peace=0, swap_dir=None, target=None)
        assert render.mob_sprite(m) == f"mob_{tier}_{'ranged' if ranged else 'melee'}"
        render.draw_mob(surf, m)
