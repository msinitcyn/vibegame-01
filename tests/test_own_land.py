"""Своя земля: приключение (клетки уровня — своя или нейтральная) и восстановление вне боя (арена тоже).
openspec: adventure-own-land."""
import pytest

from duel import config, field
from duel.adventure import center, make_level
from duel.config import CALM_DELAY, CALM_REGEN, OWN_LAND_CALM_MULT, OWN_LAND_SPEED
from duel.snapshot import snapshot
from tests.conftest import DT


@pytest.fixture(autouse=True)
def _level_field():
    """Правила уровня спрашивают геометрию поля (zone_at) — поле уровня, как в комнате приключения."""
    m = make_level(3, "fire")
    with field.use(m.field):
        yield


def _cells(m, own):
    lv = m.adventure
    return [(c, r) for r in range(lv.rows) for c in range(lv.cols)
            if ((c, r) in lv.own) == own and (c, r) != lv.finish]


def _quiet(m):
    """Без мобов и пятен — проверяем одну землю клеток."""
    m.mobs, m.mob_blobs = [], {}
    return m


def _gain(m, p, x, y, seconds=3.0):
    """Сколько жизней маг восстановил за seconds вне боя, стоя в (x, y)."""
    p.x, p.y = x, y
    p.hp = p.max_hp - 40
    p.hp_seen, p.calm_t = p.hp, CALM_DELAY
    before = p.hp
    for _ in range(int(seconds / DT)):
        m.hp_regen(DT)
    return p.hp - before


def test_level_own_land_same_seed_entrance_own_exit_neutral():
    """Вход — свой, выход — нейтральный, своих — доля ADVENTURE_OWN_LAND; то же зерно — та же земля."""
    m = make_level(7, "fire")
    lv = m.adventure
    total = lv.cols * lv.rows
    assert lv.start in lv.own and lv.finish not in lv.own
    assert len(lv.own) == 1 + round((total - 1) * config.ADVENTURE_OWN_LAND)
    assert make_level(7, "fire").adventure.own == lv.own
    assert make_level(8, "fire").adventure.own != lv.own


def test_own_cell_is_mage_land_mob_land_on_top():
    """Своя клетка — земля команды мага; где лежит земля мобов — действует она; пятно сошло — снова своя."""
    m = _quiet(make_level(3, "fire"))
    x, y = center(*_cells(m, True)[1])
    nx, ny = center(*_cells(m, False)[0])
    assert m.zone_of(x, y) == m.blue.team
    assert m.zone_of(nx, ny) not in (m.blue.team, "mobs")
    m.grow_mob_blob(999, at=(x, y))
    assert m.zone_of(x, y) == "mobs"                          # под землёй мобов
    for _ in range(int((config.MOB_BLOB_FADE_TIME + 1) / DT)):  # пачки нет — пятно сходит
        m.update_mob_land(DT)
    assert 999 not in m.mob_blobs and m.zone_of(x, y) == m.blue.team


def test_own_land_calm_regen_faster_adventure_and_arena(match):
    """Вне боя на своей земле восстановление быстрее в OWN_LAND_CALM_MULT раз — и в приключении, и в арене."""
    m = _quiet(make_level(3, "fire"))
    own = _gain(m, m.blue, *center(*_cells(m, True)[1]))
    plain = _gain(m, m.blue, *center(*_cells(m, False)[0]))
    assert abs(plain - CALM_REGEN * 3) <= 1 and abs(own - CALM_REGEN * OWN_LAND_CALM_MULT * 3) <= 1
    f = match.field
    with field.use(f):                                          # арена
        fx, fy = match.fountains()[match.blue.team]
        home = next(f.cell_point(n) for n in range(1, 36) if match.zone_of(*f.cell_point(n)) == match.blue.team
                    and abs(f.cell_point(n)[0] - fx) + abs(f.cell_point(n)[1] - fy) > 3 * config.FOUNTAIN_R)
        away = next(f.cell_point(n) for n in range(1, 36) if match.zone_of(*f.cell_point(n)) == "neutral")
        match.mobs, match.mob_blobs = [], {}
        assert abs(_gain(match, match.blue, *home) - CALM_REGEN * OWN_LAND_CALM_MULT * 3) <= 1
        assert abs(_gain(match, match.blue, *away) - CALM_REGEN * 3) <= 1
    assert match.blue.heal_fx <= 0                              # тихо, без вспышки


def test_own_land_no_regen_in_combat():
    """В бою (урон только что) своя земля не лечит: постоянного лечения нет."""
    m = _quiet(make_level(3, "fire"))
    p = m.blue
    p.x, p.y = center(*_cells(m, True)[1])                    # не вход: там фонтан
    p.hp = p.max_hp - 40
    p.hp_seen, p.calm_t = p.hp + 1, 0.0                        # только что ранен
    before = p.hp
    for _ in range(int((CALM_DELAY - 0.5) / DT)):
        m.hp_regen(DT)
    assert p.hp == before


def test_own_land_faster_run_and_mana():
    """На своей клетке маг бегает быстрее в OWN_LAND_SPEED раз и копит ману; на нейтральной — нет."""
    m = _quiet(make_level(3, "fire"))
    p = m.blue
    p.x, p.y = center(*_cells(m, True)[1])
    assert m.ground_slow(p) == OWN_LAND_SPEED
    p.mana = 0
    m.mana_regen(1.0)
    assert p.mana > 0
    p.x, p.y = center(*_cells(m, False)[0])
    assert m.ground_slow(p) == 1.0
    p.mana = 0
    m.mana_regen(1.0)
    assert p.mana == 0


def test_own_land_burn_hurts_mobs_not_mage():
    """Жжение своей земли: моб на ней теряет жизни, маг — нет."""
    m = make_level(3, "fire")
    p = m.blue
    mob = next(u for u in m.mobs)
    m.mobs = [mob]
    m.mob_blobs = {}
    x, y = center(*_cells(m, True)[1])
    p.x, p.y = x, y
    mob.x, mob.y = x + 30, y
    hp0, mob_hp = p.hp, mob.hp
    assert m.toggle_land_burn(p)
    for _ in range(int(1.0 / DT)):
        m.burn_mobs(DT)
    assert mob.hp < mob_hp
    assert m.danger(p)[0] == 0 and p.hp == hp0


def test_own_cell_seen_behind_walls_and_dark():
    """Моб на своей клетке мага есть в снимке игрока, даже когда маг далеко за стенами."""
    m = make_level(3, "fire")
    far = _cells(m, True)[-1]
    p = m.blue
    p.x, p.y = center(*_cells(m, False)[0])
    mob = m.mobs[0]
    mob.x, mob.y = center(*far)
    assert mob.id in {u["id"] for u in snapshot(m, p.team)["mobs"]}
    assert m.lit(mob.x, mob.y)                                  # в темноте своя земля освещена
