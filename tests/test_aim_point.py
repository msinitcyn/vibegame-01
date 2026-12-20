"""Курсор-прицел: команда несёт точку прицела (aim_at), сервер целится в неё от настоящего места мага."""
import math

import pytest

from duel.commands import Command
from tests.conftest import DT


def test_aim_point_from_real_position(match):
    """Курсор-прицел: команда несёт точку; сервер целится в неё от настоящего места мага — пуля идёт через точку,
    даже если клиент прислал устаревший угол (маг на экране отстаёт)."""
    p = match.blue
    target = (p.x + 200.0, p.y - 120.0)
    match.step(DT, {"blue": Command(aim=1.0, reach=50.0, aim_at=target, fire=True)})
    b = match.bullets[0]
    # прямая пули проходит через точку прицела
    cross = (target[0] - b.x) * b.vy - (target[1] - b.y) * b.vx
    assert abs(cross) / math.hypot(b.vx, b.vy) < 0.5
    assert p.reach == pytest.approx(math.hypot(target[0] - p.x, target[1] - p.y), abs=1.0)


def test_aim_point_on_wire():
    from duel.wire import decode_command, encode_command
    c = decode_command({"aim_at": [10, 20.5]})
    assert c.aim_at == (10.0, 20.5)
    assert decode_command({"aim_at": "x"}).aim_at is None
    assert encode_command(Command(aim_at=(1.0, 2.0)))["aim_at"] in ([1.0, 2.0], (1.0, 2.0))


def test_triple_side_bullets_arc_to_aim_point():
    """Веер: боковые пули летят по дуге и сходятся в точке прицела."""
    import math
    from duel.match import Match, STEP
    m = Match(seed=1)
    p = m.players[0]
    p.effects["triple"] = 5.0
    p.ammo, p.cooldown = 10, 0
    tx, ty = p.x + 300, p.y + 60
    m.aim_to(p, (tx, ty))
    bullets = p.shoot()
    assert len(bullets) == 3
    for b in bullets:
        best = 1e9
        for _ in range(200):
            b.update(STEP)
            best = min(best, math.hypot(b.x - tx, b.y - ty))
        assert best < 6
