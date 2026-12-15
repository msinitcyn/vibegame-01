"""Навершие посоха: у правого мага — зеркально левому, пули вылетают из нарисованного посоха."""
import math

import pytest

from duel.entities.projectiles import staff_tip


@pytest.mark.parametrize("angle", [0, math.pi / 2, math.pi, -math.pi / 2])
def test_red_tip_is_mirror_of_blue(angle):
    bx, by = staff_tip(0, 0, 10, angle)
    rx, ry = staff_tip(0, 0, 10, math.pi - angle, mirrored=True)
    assert (rx, ry) == pytest.approx((-bx, by))
