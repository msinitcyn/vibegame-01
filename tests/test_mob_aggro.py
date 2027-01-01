"""Агр мобов волны: своё место до смерти; обзор и радиус боя; терпение погони; урон издалека — агр дольше."""
import math

from duel.config import (BULLET_DAMAGE, MOB_AGGRO_R, MOB_AGGRO_R_RANGED, MOB_AGGRO_TIME, MOB_CHASE_SLACK,
                         MOB_HOME_REGEN, MOB_SPEED, WIDTH)
from duel.entities.mobs import mob_behavior, mob_fight_range
from duel.entities import Bullet
from tests.conftest import step
import pytest

pytestmark = pytest.mark.arena_map          # прежняя карта: арена мобов и кольца волн


def wave(match):
    """Одна волна прямо сейчас; следующие не придут, пока тест сам не вызовет."""
    match.next_wave = 1e9
    match.mob_plan = []                          # поток по дорожкам — не здесь (tests/test_mob_lanes.py)
    match.spawn_mob_wave()                       # волна сразу на места
    return match.mobs


def park(p, x, y):
    """Маг стоит в точке (x, y) и никуда не идёт."""
    p.x, p.y = x, y


def away(match):
    """Синего и красного — далеко от арены (на свои земли)."""
    park(match.blue, match.blue.land[0] + 40, 150)
    park(match.red, match.red.land[1] - 40, 150)


def beyond(m, d):
    """Точка на расстоянии d от места моба — в сторону дальнего края поля (чтобы не упереться в край)."""
    side = 1 if m.home[0] < WIDTH / 2 else -1
    return m.home[0] + side * d, m.home[1]


def calm(match, ranged=False):
    """Один спокойный моб волны; колонн нет — здесь агр, а не видимость (та — tests/test_obstacles.py)."""
    match.obstacles = []
    away(match)
    m = next(m for m in wave(match) if m.ranged == ranged)
    match.mobs = [m]
    return m


def hit(match, m, shooter):
    match.bullets.append(Bullet(m.x - 20, m.y, 600, 0, shooter))


def test_wave_mob_has_its_home():
    from tests.conftest import new_match
    match = new_match()
    for m in wave(match):
        assert m.home is not None and math.hypot(m.x - m.home[0], m.y - m.home[1]) < 1e-6


def test_calm_mob_ignores_far_mage_and_aggroes_on_sight(match):
    m = calm(match)
    step(match, 0.5)
    assert m.target is None and (m.x, m.y) == m.home              # никого рядом — стоит на месте
    park(match.blue, m.x - (MOB_AGGRO_R + match.blue.radius - 5), m.y)
    step(match)
    assert m.target is match.blue


def test_ranged_mob_sees_further(match):
    m = calm(match, ranged=True)
    d = (MOB_AGGRO_R + MOB_AGGRO_R_RANGED) / 2 + match.blue.radius
    park(match.blue, m.x - d, m.y)
    step(match)
    assert m.target is match.blue


def test_peace_and_hidden_mage_do_not_aggro(match):
    m = calm(match)
    park(match.blue, m.x - 40, m.y)
    match.blue.effects["mobpeace"] = 5.0
    step(match)
    assert m.target is None


def _short_lose(monkeypatch):
    """Короткая память (1 с): за настоящую моб успевает догнать и снова увидеть мага — поле маленькое."""
    import duel.rules.mobs as rules_mobs
    monkeypatch.setattr(rules_mobs, "MOB_LOSE_TIME", 1.0)
    return 1.0


def test_seen_then_gone_mob_calms_down_after_aggro_time(match, monkeypatch):
    MOB_LOSE_TIME = _short_lose(monkeypatch)
    """Цель пропала из виду и не выдаёт себя — моб ещё MOB_LOSE_TIME идёт следом, потом бросает и идёт домой."""
    m = calm(match)
    b = match.blue
    park(b, m.x - 60, m.y)
    step(match)
    assert m.target is b
    park(b, *beyond(m, 600))                                        # пропал из виду, урона нет
    step(match, MOB_LOSE_TIME - 0.3)
    assert m.target is b                                            # ещё помнит — идёт следом
    step(match, 0.6)
    assert m.target is None                                         # потерял — идёт домой


def chase_away(match, m, gap, seconds):
    """Маг всё время держится в gap пикселей от моба — в сторону дальнего края поля."""
    side = 1 if m.home[0] < WIDTH / 2 else -1
    for _ in range(int(seconds / 0.1)):
        park(match.blue, m.x + side * gap, m.y)
        step(match, 0.1)


def fight_r(m, p):
    return mob_fight_range(m.ranged, m.radius, p.radius, mob_behavior(m.behavior))


def test_mob_in_fight_range_never_gives_up(match):
    """Цель в радиусе боя (достаёт ударом) — моб не отстаёт, сколько бы это ни длилось."""
    m = calm(match)
    b = match.blue
    b.hp = b.max_hp = 9999
    park(b, m.x + 40, m.y)
    step(match)
    assert m.target is b
    chase_away(match, m, fight_r(m, b) - 15, MOB_AGGRO_TIME * 3)
    assert m.target is b


def test_mage_outside_fight_range_escapes_after_patience(match, monkeypatch):
    """Маг ушёл из радиуса боя (но моб его видит и бежит следом) — без урона моб остывает и идёт домой,
    а по дороге домой мага не замечает. Терпение — короткое: за настоящее маг упрётся в край поля."""
    import duel.entities.mobs as mobs_mod
    monkeypatch.setattr(mobs_mod, "MOB_AGGRO_TIME", 4.0)
    MOB_AGGRO_TIME = 4.0
    m = calm(match)
    b = match.blue
    b.hp = b.max_hp = 999
    park(b, m.x + 40, m.y)
    step(match)
    assert m.target is b
    chase_away(match, m, fight_r(m, b) + 10, MOB_AGGRO_TIME + 0.5)
    assert m.target is None and m.returning
    chase_away(match, m, 60, 0.2)
    assert m.target is None


def test_hit_from_afar_gives_longer_aggro(match, monkeypatch):
    """Урон издалека — агр не меньше времени бега до обидчика; вблизи — обычное терпение (короткое: дальше поля
    не отойти, а настоящее терпение дольше бега через всё поле)."""
    import duel.entities.mobs as mobs_mod
    monkeypatch.setattr(mobs_mod, "MOB_AGGRO_TIME", 4.0)
    MOB_AGGRO_TIME = 4.0
    m = calm(match)
    b = match.blue
    park(b, *beyond(m, 900))
    m.hurt(b, 1)
    assert m.aggro_t >= (900 + MOB_CHASE_SLACK) / MOB_SPEED > MOB_AGGRO_TIME
    m.aggro_t = 0.0
    park(b, m.x + 50, m.y)
    m.hurt(b, 1)
    assert m.aggro_t == MOB_AGGRO_TIME


def test_leash_behavior_keeps_mob_near_home(match, monkeypatch):
    """Поведение — строка в MOB_BEHAVIORS: с поводком моб не уходит от дома дальше него."""
    from duel.config import balance
    monkeypatch.setitem(balance.MOB_BEHAVIORS, "nest", {"leash": 80})
    m = calm(match)
    m.behavior = "nest"
    b = match.blue
    b.hp = b.max_hp = 9999
    park(b, m.x + 40, m.y)
    step(match)
    assert m.target is b
    far = 0.0
    side = 1 if m.home[0] < WIDTH / 2 else -1
    for _ in range(30):
        park(b, m.x + side * 40, m.y)
        step(match, 0.1)
        far = max(far, math.hypot(m.x - m.home[0], m.y - m.home[1]))
    assert far <= 80 + 10


def test_endless_patience_behavior(match, monkeypatch):
    """Терпение None — моб не остывает, даже если цель вне радиуса боя."""
    from duel.config import balance
    monkeypatch.setitem(balance.MOB_BEHAVIORS, "berserk", {"patience": None})
    m = calm(match)
    m.behavior = "berserk"
    b = match.blue
    b.hp = b.max_hp = 9999
    park(b, m.x + 40, m.y)
    step(match)
    chase_away(match, m, fight_r(m, b) + 10, MOB_AGGRO_TIME * 3)
    assert m.target is b


def test_damage_renews_aggro_from_afar(match):
    """Стреляют издалека, выдавая себя выстрелом (MOB_NOTICE): каждый урон продлевает агр — моб идёт на стрелка."""
    m = calm(match)
    b = match.blue
    park(b, *beyond(m, 400))
    b.hp = b.max_hp = 999                            # стоит на чужой земле — пусть не гибнет
    x0 = m.x
    for _ in range(3):
        b.expose(0)                                  # выстрел выдаёт мага мобам
        hit(match, m, b)
        for _ in range(int(MOB_AGGRO_TIME * 0.6 / 0.5)):
            step(match, 0.5)
            b.expose(0)                              # стреляет дальше
        assert m.target is b
    assert abs(m.x - x0) > 100                       # шёл на стрелка


def test_unseen_damage_does_not_pull_the_mob(match):
    """Урон от невидимого обидчика, который давно не выдавал себя (туча, птица издалека), — моб не уходит из лагеря."""
    m = calm(match)
    b = match.blue
    park(b, *beyond(m, 400))
    b.noticed = 0.0
    x0, y0 = m.x, m.y
    hit(match, m, b)
    step(match, 2.0)
    assert m.target is None and math.hypot(m.x - x0, m.y - y0) < 5


def test_hit_and_vanish_mob_returns(match, monkeypatch):
    MOB_LOSE_TIME = _short_lose(monkeypatch)
    """Ткнул и ушёл из виду: моб гонится, пока помнит (MOB_LOSE_TIME), потом возвращается."""
    m = calm(match)
    b = match.blue
    park(b, m.x - 60, m.y)
    b.expose(0)
    hit(match, m, b)
    step(match, 0.1)
    assert m.target is b
    park(b, *beyond(m, 600))
    step(match, MOB_LOSE_TIME + 0.5)
    assert m.target is None


def test_calm_mob_goes_home_and_heals_there(match):
    m = calm(match)
    b = match.blue
    hit(match, m, b)
    step(match, 0.1)
    park(b, *beyond(m, 600))
    b.hp = b.max_hp = 999
    m.hp = 2
    step(match, 2 * MOB_AGGRO_TIME + 4.0)            # гнался, пока злился, потом вернулся
    from duel.config import MOB_HOME_NEAR
    assert m.target is None and math.hypot(m.x - m.home[0], m.y - m.home[1]) <= MOB_HOME_NEAR   # дома (с допуском)
    m.hp, m.regen_t = 2, 0.0                         # отсчёт лечения — с этого мгновения
    hp = m.hp
    step(match, 2.0 / MOB_HOME_REGEN + 0.05)
    assert m.hp == min(m.max_hp, hp + 2)                            # дома — по жизни в 1/MOB_HOME_REGEN с


def test_mob_fights_near_its_home(match):
    m = calm(match)
    b = match.blue
    park(b, m.x - 50, m.y)
    for _ in range(-(-m.max_hp // BULLET_DAMAGE)):
        hit(match, m, b)
        step(match, 0.1)
    assert m not in match.mobs


def test_slot_stays_taken_while_mob_chases(match):
    away(match)
    mobs = wave(match)
    m = mobs[0]
    m.home = None                                    # гонится без возврата — далеко от слота
    m.x, m.y = 50, 50
    for _ in range(5):
        match.spawn_mob_wave()
    assert sum(1 for x in match.mobs if x.ring == m.ring and x.slot == m.slot) == 1


def test_darkness_redirect_ignores_aggro_time(match):
    m = calm(match)
    m.redirect(match.blue, match.red)                # Тьма синего: моб — на красного, тот далеко
    step(match, MOB_AGGRO_TIME + 1.0)
    assert m.target is match.red and m.unleashed


def test_ranged_mob_backs_off_toward_home_and_keeps_shooting(match):
    """Стрелок держит дистанцию: маг ближе MOB_KITE_R — отходит к своему месту, отстреливаясь; маг догоняет."""
    from duel.config import MOB_KITE_R
    m = calm(match, ranged=True)
    b = match.blue
    b.hp = b.max_hp = 999
    m.home = (m.x, m.y)
    m.x, m.y = m.home[0] + 60, m.home[1]                 # отошёл от места вправо
    park(b, m.x + MOB_KITE_R - 30, m.y)                  # маг справа, близко
    m.target = b
    d0 = math.hypot(m.x - m.home[0], m.y - m.home[1])
    step(match, 0.3)
    assert math.hypot(m.x - m.home[0], m.y - m.home[1]) < d0      # отходит к месту
    match.mob_shots = []
    m.shot_cd = 0
    step(match, 0.2)
    assert match.mob_shots or b.hp < b.max_hp                   # и стреляет


def test_ranged_mob_at_home_backs_straight_away(match):
    from duel.config import MOB_KITE_R
    m = calm(match, ranged=True)
    b = match.blue
    b.hp = b.max_hp = 999
    m.home = (m.x, m.y)
    park(b, m.x - MOB_KITE_R + 30, m.y)                  # маг слева, место — под мобом
    m.target = b
    x0 = m.x
    step(match, 0.3)
    assert m.x > x0                                       # прочь от мага


def test_ranged_mob_faces_its_target_even_backing_off(match):
    """Стрелок, видящий цель, смотрит на неё (в снимке aim — угол на цель), даже когда пятится от неё."""
    from duel.config import MOB_KITE_R
    from duel.render import mob_dir_frame
    from duel.snapshot import snapshot
    m = calm(match, ranged=True)
    b = match.blue
    b.hp = b.max_hp = 999
    m.home = (m.x, m.y)
    park(b, m.x - MOB_KITE_R + 30, m.y)                  # маг слева — моб пятится вправо
    m.target = b
    step(match, 0.3)
    s = next(x for x in snapshot(match)["mobs"] if x["id"] == m.id)
    assert s["aim"] is not None and math.cos(s["aim"]) < 0 and s["facing"] == -1
    assert mob_dir_frame(s, "mob_weak_ranged", time=10.0).startswith("dir2")      # лицом влево
