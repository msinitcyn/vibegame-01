"""Маленький колобок бьёт прыжком: прыгает в мага с MOB_LEAP_RANGE и возвращается на место прыжка."""
from duel import config
from duel.entities import Mob
from tests.conftest import new_match, step


def test_small_ball_leaps_hits_and_comes_back():
    m = new_match()
    m.next_wave = 1e9
    b = m.blue
    b.hp = b.max_hp = 10000
    m.red.x, m.red.y = 1200, config.TOP + 60
    ball = Mob(b.x + 200, b.y, hp=500, tier="strong", damage=7)
    ball.roll, ball.radius = True, config.MOB_RADIUS * config.MOB_BALL_SIZE
    ball.target, ball.aggro_t = b, 1e9
    m.mobs = [ball]
    while ball.leap < 0:
        step(m, 1 / 60)
    start = ball.leap_from                                     # откуда прыгнул
    gap = abs(b.x - start[0]) - b.radius - ball.radius
    assert config.MOB_LEAP_RANGE - 10 < gap <= config.MOB_LEAP_RANGE + 1    # прыгает издалека, не вплотную
    closest = 1e9
    while ball.leap >= 0:
        step(m, 1 / 60)
        closest = min(closest, abs(b.x - ball.x))
    assert closest < b.radius + ball.radius                    # долетел до касания
    assert b.hp == 10000 - 7                                   # один удар
    assert abs(ball.x - start[0]) < 2 and abs(ball.y - start[1]) < 2   # вернулся на место прыжка


def test_red_ball_shakes_then_leaps_and_blows_up_on_landing():
    m = new_match()
    m.next_wave = 1e9
    b = m.blue
    b.hp = b.max_hp = 10000
    m.red.x, m.red.y = 1200, config.TOP + 60
    bomb = Mob(b.x + 220, b.y, hp=500, tier="strong", damage=9)
    bomb.roll = bomb.bomb = True
    bomb.radius = config.MOB_RADIUS * config.MOB_BOMB_SIZE
    bomb.target, bomb.aggro_t = b, 1e9
    m.mobs = [bomb]
    while bomb.fuse < 0:
        step(m, 1 / 60)
    lit = bomb.x
    assert abs(b.x - lit) - b.radius - bomb.radius > config.MOB_BOMB_TRIGGER - 10   # поджёг издалека
    while bomb.fuse < config.MOB_BOMB_FUSE - config.MOB_BOMB_LEAP - 0.02:
        step(m, 1 / 60)
    assert abs(bomb.x - lit) < 1 and b.hp == 10000                   # трясётся на месте
    landed = None
    for _ in range(120):
        landed = (bomb.x, bomb.leap)
        step(m, 1 / 60)
        if bomb not in m.mobs:
            break
    assert bomb not in m.mobs and b.hp < 10000                       # взорвался и задел мага
    assert landed[1] > 0.9 and abs(landed[0] - b.x) < b.radius + bomb.radius   # на приземлении, у мага
