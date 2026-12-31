"""«Костяные руки»: кладбище без проходов, рука не тянется вниз."""
import math
from types import SimpleNamespace

from duel.config import BASE_RADIUS, HANDS_DOWN
from duel.entities.zones import BoneHands, can_grab
from duel.match import Match


def _field():
    return BoneHands(Match(seed=3).blue, 500, 300)


def test_no_way_through():
    """Любая точка поля (кроме самого края) — в круге хватания хотя бы одной руки: маг не пройдёт насквозь."""
    f = _field()
    edge = max(h["reach"] for h in f.hands) + BASE_RADIUS
    holes = []
    step = 2
    for yy in range(-int(f.r), int(f.r) + 1, step):
        for xx in range(-int(f.r), int(f.r) + 1, step):
            if math.hypot(xx, yy) > f.r - edge:
                continue
            q = SimpleNamespace(x=f.x + xx, y=f.y + yy, radius=BASE_RADIUS)
            if not any(can_grab(h, q) for h in f.hands):
                holes.append((xx, yy))
    assert not holes, f"проходы: {holes[:5]}"


def test_hand_does_not_reach_down():
    """Под суставом (ниже HANDS_DOWN от горизонта) рука не хватает, даже вплотную."""
    f = _field()
    h = f.hands[0]
    jx, jy = h["joint"]
    rr = h["reach"] + BASE_RADIUS
    below = SimpleNamespace(x=jx, y=jy + rr * 0.9, radius=BASE_RADIUS)
    above = SimpleNamespace(x=jx, y=jy - rr * 0.9, radius=BASE_RADIUS)
    side = SimpleNamespace(x=jx + rr * 0.9, y=jy + rr * 0.9 * math.sin(math.radians(HANDS_DOWN)) * 0.5,
                           radius=BASE_RADIUS)
    assert not can_grab(h, below) and can_grab(h, above) and can_grab(h, side)
