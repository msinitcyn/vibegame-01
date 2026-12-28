"""Поле: арена жжёт (раз в секунду по LAND_DAMAGE жизней), выпадение по месту — арена: снаряжение, полоса: общие, земля: стихия героя."""
from duel.commands import Command
from duel.config import ARENA, BASE_SPEED, FIELD_LEFT, FIELD_RIGHT, HP_UNIT, MAX_HP, MONEY_DROP
from duel.match import Match


def test_arena_does_not_burn():
    """Территория мобов не жжёт (только замедляет)."""
    m = Match(seed=1)
    m.guardians, m.mobs, m.next_wave = [], [], 1e9     # без колонн и мобов
    b = m.blue
    b.x, b.y = ARENA
    for _ in range(int(2.05 * 60)):
        m.step(1 / 60)
    assert b.hp == MAX_HP
    assert m.danger(b) == (0, None)


def test_mob_kill_pays_killer_not_artifacts():
    """Добитый моб — деньги сразу добившему; никто не добил — ничьи (монет на земле нет)."""
    from duel.entities import Mob
    m = Match(seed=3, heroes={"blue": "fire", "red": "frost"})
    mob = Mob(600, 300, 12)
    before = m.blue.money
    m.drop_money(mob)                                # без добившего
    assert m.blue.money == before and m.red.money == before
    mob.last_attacker = m.blue
    m.drop_money(mob)
    assert not m.artifacts and m.blue.money == before + MONEY_DROP


def test_slower_mages():
    assert BASE_SPEED <= 220


def test_icewalk_is_frost_land():
    """С тропой хозяин не замедляется на чужой земле; соперник на тропе — замедляется и горит."""
    from duel.config import FOE_LAND_SLOW
    m = Match(seed=2, heroes={"blue": "frost", "red": "fire"})
    m.guardians, m.mobs, m.next_wave = [], [], 1e9
    b, r = m.blue, m.red
    b.x, b.y = 1000, 200                                     # синий на земле красного
    assert m.ground_slow(b) == FOE_LAND_SLOW
    m.apply_item(b, "icewalk")
    assert m.ground_slow(b) == 1.0 and not m.in_danger(b)   # с тропой — как дома
    for _ in range(30):                                      # оставляет след
        m.step(1 / 60, {"blue": Command(move=(0, 1))})
    t = m.ice[0]
    r.x, r.y = t.x, t.y                                      # красный встал на тропу — у себя дома
    assert m.ground_slow(r) == FOE_LAND_SLOW and m.danger(r) == (0, None)   # жжёт, только пока включено «Жжение»
    b.land_burn = 1.0
    assert m.danger(r)[1] == "frost" and m.danger(r)[0] > 0


def test_start_hp():
    assert MAX_HP == 30 * HP_UNIT and Match(seed=1).blue.hp == MAX_HP


def test_players_and_projectiles_stay_between_shop_strips():
    m = Match(seed=1)
    b = m.blue
    b.x = FIELD_LEFT - 100
    b.update(0, (0, 0))
    assert b.x >= FIELD_LEFT + b.radius
    b.x = FIELD_RIGHT + 100
    b.update(0, (0, 0))
    assert b.x <= FIELD_RIGHT - b.radius
