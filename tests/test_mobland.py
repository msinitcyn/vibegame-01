"""Земля мобов на карте из клеток (duel/rules/mobland.py): темп волн, выбор клеток, пятна."""
from duel.config import MOB_BLOB_R, MOB_CELL_WEIGHT, MOB_EVERY
from duel.rules.mobland import twin
from tests.conftest import DT


def test_wave_interval_follows_pace_table(match):
    """Интервал между волнами — из таблицы натиска MOB_PACE по времени партии (сначала редко, потом чаще)."""
    match.next_wave = 0
    times, wave = [], 0
    for _ in range(int(420 / DT)):
        match.blue.hp = match.red.hp = 10
        match.mobs = []                               # мобы не мешают считать время
        match.step(DT)
        if match.mob_wave != wave:
            wave = match.mob_wave
            times.append(match.match_time)
    gaps = [(a, round(b - a)) for a, b in zip(times, times[1:])]
    assert len(gaps) >= 12
    assert all(g == round(match.mob_pace(a)[0]) for a, g in gaps)
    assert gaps[0][1] == MOB_EVERY and gaps[-1][1] < MOB_EVERY      # к седьмой минуте — чаще


def test_cells_come_in_mirrored_pairs(match):
    """Клетки кемпов — из MOB_CELL_WEIGHT (клетки синего) и парами: у синего и зеркально у красного."""
    for _ in range(5):
        match.mob_next = []
        cells = match.pick_mob_cells()
        assert cells and all(c in MOB_CELL_WEIGHT or twin(c) in MOB_CELL_WEIGHT for c in cells)
        assert {twin(c) for c in cells} == set(cells)


def test_blob_grows_while_camp_lives_and_shrinks_after(match):
    """Пятно растёт, пока кемп жив; кемп перебит — пятно сходит и пропадает."""
    cell = next(iter(MOB_CELL_WEIGHT))
    match.grow_mob_blob(cell)
    match.spawn_cell_mobs(cell, "weak", {"hp": 9, "damage": 1, "money_mult": 0.5})
    x, y = match.field.cell_point(cell)
    assert match.on_mob_land(x, y)
    for _ in range(int(5 / DT)):
        match.update_mob_land(DT)
    blob = match.mob_blobs[cell]
    assert blob.r > MOB_BLOB_R
    match.mobs = []                                   # кемп перебит
    for _ in range(int(400 / DT)):
        match.update_mob_land(DT)
    assert cell not in match.mob_blobs and not match.on_mob_land(x, y)


def test_camps_skip_centre_and_stop_at_cap():
    """Средний ряд и клетки у центра — без кемпов (там дерутся); больше MOB_CAMPS_MAX кемпов разом не встаёт."""
    from duel.config import MOB_CAMPS_MAX
    from duel.match import Match
    m = Match(None, 7, None, "2v2")
    for _ in range(200):
        m.next_wave = 1000.0                          # самый густой натиск
        cells = m.pick_mob_cells()
        assert not set(cells) & {11, 12, 16, 17, 18, 19, 20, 24, 25}
        m.mob_next = [(c, m.next_wave) for c in cells]
        m.spawn_cell_wave()
    assert len(m.held_cells()) <= MOB_CAMPS_MAX + 1   # пара клеток может перешагнуть предел на одну


def test_blob_fades_in_fixed_time_whatever_size(match):
    """Земля сходит: пятна 100 и 200 пикс у перебитых кемпов пропадают за одно время MOB_BLOB_FADE_TIME."""
    from duel.config import MOB_BLOB_FADE_TIME
    cells = list(MOB_CELL_WEIGHT)[:2]
    for cell, r in zip(cells, (100.0, 200.0)):
        match.grow_mob_blob(cell)
        match.mob_blobs[cell].r = r
    match.mobs = []
    for _ in range(int((MOB_BLOB_FADE_TIME - 0.5) / DT)):
        match.update_mob_land(DT)
    assert all(c in match.mob_blobs for c in cells)              # ещё не сошли
    for _ in range(int(1.0 / DT)):
        match.update_mob_land(DT)
    assert not any(c in match.mob_blobs for c in cells)          # сошли оба — одновременно
