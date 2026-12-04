"""Агр и поводок мобов волны: своё место до смерти, злится на подошедшего, далеко не уходит, домой — неуязвим."""
import math

from duel.config import BULLET_DAMAGE, MOB_AGGRO_R, MOB_AGGRO_R_RANGED, MOB_LEASH_R, MOB_TIERS
from duel.entities import Bullet
from tests.conftest import step


def wave(match):
    """Одна волна прямо сейчас; следующие не придут, пока тест сам не вызовет."""
    match.next_wave = match.match_time
    step(match)
    match.next_wave = 1e9
    return match.mobs


def park(p, x, y):
    """Маг стоит в точке (x, y) и никуда не идёт."""
    p.x, p.y = x, y


def away(match):
    """Синего и красного — далеко от арены (на свои земли)."""
    park(match.blue, match.blue.land[0] + 40, 150)
    park(match.red, match.red.land[1] - 40, 150)


def calm_melee(match):
    away(match)
    m = next(m for m in wave(match) if not m.ranged)
    match.mobs = [m]
    return m


def test_wave_mob_has_its_home():
    from tests.conftest import new_match
    match = new_match()
    for m in wave(match):
        assert m.home is not None and math.hypot(m.x - m.home[0], m.y - m.home[1]) < 1e-6


def test_calm_mob_ignores_far_mage_and_aggroes_on_near(match):
    m = calm_melee(match)
    step(match, 0.5)
    assert m.target is None and (m.x, m.y) == m.home              # никого рядом — стоит на месте
    park(match.blue, m.x - (MOB_AGGRO_R + match.blue.radius - 5), m.y)
    step(match)
    assert m.target is match.blue


def test_ranged_mob_aggroes_from_further(match):
    away(match)
    m = next(m for m in wave(match) if m.ranged)
    match.mobs = [m]
    d = (MOB_AGGRO_R + MOB_AGGRO_R_RANGED) / 2 + match.blue.radius
    park(match.blue, m.x - d, m.y)
    step(match)
    assert m.target is match.blue


def test_peace_and_hidden_mage_do_not_aggro(match):
    m = calm_melee(match)
    park(match.blue, m.x - 40, m.y)
    match.blue.effects["mobpeace"] = 5.0
    step(match)
    assert m.target is None


def test_leash_breaks_mob_goes_home_immune_and_heals(match):
    m = calm_melee(match)
    b = match.blue
    park(b, m.x - 60, m.y)
    step(match)
    assert m.target is b
    m.hp -= 3
    park(b, m.home[0] - MOB_LEASH_R - 50, m.home[1])                # убежал дальше поводка
    step(match)
    assert m.target is None and m.returning
    m.x -= 80                                                       # моб успел отойти от дома
    hp = m.hp
    match.bullets.append(Bullet(m.x - 20, m.y, 600, 0, b))
    step(match, 0.1)
    assert m.hp == hp                                               # домой — неуязвим
    step(match, 2.0)
    assert (m.x, m.y) == m.home and not m.returning and m.hp == m.max_hp


def test_far_shooter_cannot_chip_mob(match):
    """Пуля через всё поле: моб злится, но цель за поводком — он сразу «сбрасывается» и не теряет жизней."""
    m = calm_melee(match)
    for _ in range(3):
        match.bullets.append(Bullet(m.x - 20, m.y, 600, 0, match.blue))
        step(match, 0.3)
    step(match, 1.0)
    assert m.hp == MOB_TIERS[m.tier]["hp"] and m.target is None


def test_mob_fights_near_its_home(match):
    m = calm_melee(match)
    b = match.blue
    park(b, m.x - 50, m.y)
    for _ in range(-(-m.max_hp // BULLET_DAMAGE)):
        match.bullets.append(Bullet(m.x - 20, m.y, 600, 0, b))
        step(match, 0.1)
    assert m not in match.mobs


def test_slot_stays_taken_while_mob_chases(match):
    away(match)
    mobs = wave(match)
    m = mobs[0]
    m.home = None                                    # гонится без поводка — далеко от слота
    m.x, m.y = 50, 50
    taken = sum(1 for x in match.mobs if x.ring == m.ring and x.slot == m.slot)
    for _ in range(5):
        match.spawn_mob_wave()
    assert sum(1 for x in match.mobs if x.ring == m.ring and x.slot == m.slot) == taken == 1


def test_darkness_redirect_ignores_leash(match):
    m = calm_melee(match)
    m.redirect(match.blue, match.red)                # Тьма синего: моб — на красного
    step(match, 1.0)
    assert m.target is match.red and m.unleashed
