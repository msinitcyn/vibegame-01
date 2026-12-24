"""«Склянка с ядом» Тьмы: летит навесом, облако — удар и яд врагам и мобам, тики сбивают банку, мобы злятся."""
import math

from duel import config
from duel.entities import Mob
from duel.items import SHELVED_ITEMS, hero_casts
from tests.conftest import new_match, step


def setup():
    m = new_match()
    m.next_wave = 1e9
    b, r = m.blue, m.red
    b.x, b.y = 300, config.TOP + 200
    r.x, r.y = 500, config.TOP + 200
    b.aim, b.reach = 0.0, 200
    r.hp = r.max_hp = 1000
    return m, b, r


def test_flask_flies_then_hits_and_poisons():
    m, b, r = setup()
    m.use_poison_flask(b, r)
    assert m.flasks and r.hp == 1000
    step(m, config.FLASK_FLY - 0.1)
    assert r.hp == 1000                                   # ещё летит
    step(m, 0.2)
    assert not m.flasks and r.hp == 1000 - config.FLASK_HIT and r.venom > 0
    hp = r.hp
    step(m, config.FLASK_TIME + 1)
    ticks = round(config.FLASK_TIME / config.FLASK_EVERY)
    assert math.isclose(hp - r.hp, ticks * config.FLASK_TICK)   # все тики, потом яд кончился
    assert r.venom == 0


def test_cast_beyond_range_lands_on_border():
    m, b, r = setup()
    b.reach = None
    m.use_poison_flask(b, r)
    f = m.flasks[0]
    assert math.isclose(math.hypot(f.x - b.x, f.y - b.y), config.FLASK_RANGE, abs_tol=1)


def test_poison_tick_breaks_potion():
    m, b, r = setup()
    m.use_poison_flask(b, r)
    step(m, config.FLASK_FLY + 0.05)
    r.effects["heal_potion"] = config.POTION_TIME
    step(m, config.FLASK_EVERY + 0.05)
    assert "heal_potion" not in r.effects


def test_repeat_refreshes_not_stacks():
    m, b, r = setup()
    m.use_poison_flask(b, r)
    step(m, config.FLASK_FLY + 0.05)
    step(m, 3.0)
    m.use_poison_flask(b, r)
    step(m, config.FLASK_FLY + 0.05)
    assert math.isclose(r.venom, config.FLASK_TIME, abs_tol=0.1) and r.venom_tick == config.FLASK_TICK


def test_mobs_hit_poisoned_and_angry():
    m, b, r = setup()
    r.x = 1200
    mob = Mob(500, config.TOP + 200, hp=100)
    m.mobs = [mob]
    m.use_poison_flask(b, r)
    step(m, config.FLASK_FLY + 0.05)
    assert mob.target is b and mob.venom > 0 and mob.hp < 100


def test_blackhole_on_shelf_and_flask_in_dark_kit():
    assert "blackhole" in SHELVED_ITEMS
    assert "poison_flask" in hero_casts("dark") and "blackhole" not in hero_casts("dark")


def test_homing_bullet_ignores_invisible():
    from duel.entities import Bullet
    m, b, r = setup()
    r.y = b.y + 120                                       # цель сбоку от линии полёта
    b.effects["homing"] = 10.0
    r.effects["invisible"] = 10.0
    bl = Bullet(b.x, b.y, 1.0, 0.0, b)
    m.bullets = [bl]
    step(m, 0.3)
    assert abs(bl.vy) < 1e-6                              # не доворачивает на невидимку
