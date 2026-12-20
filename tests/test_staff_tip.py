"""Навершие посоха: у правого мага — зеркально левому, пули вылетают из нарисованного посоха."""
import math

import pytest

from duel.entities.projectiles import staff_tip


@pytest.mark.parametrize("angle", [0, math.pi / 2, math.pi, -math.pi / 2])
def test_red_tip_is_mirror_of_blue(angle):
    bx, by = staff_tip(0, 0, 10, angle)
    rx, ry = staff_tip(0, 0, 10, math.pi - angle, mirrored=True)
    assert (rx, ry) == pytest.approx((-bx, by))


def test_bullet_leaves_from_mage_middle_along_aim():
    """SHOT_FROM_STAFF выключен: пуля — с края мага по прицелу (линия выстрела идёт через середину мага)."""
    import math
    from duel.config import BULLET_R, SHOT_FROM_STAFF
    from duel.entities.projectiles import make_bullets
    from duel.match import Match
    assert not SHOT_FROM_STAFF
    m = Match(seed=1)
    p = m.blue
    for angle in (0.0, 1.0, math.pi, -2.0):
        b = make_bullets(p, p.x, p.y, angle, p.radius, (0.0,))[0]
        d = p.radius + BULLET_R
        assert (b.x, b.y) == pytest.approx((p.x + math.cos(angle) * d, p.y + math.sin(angle) * d))
