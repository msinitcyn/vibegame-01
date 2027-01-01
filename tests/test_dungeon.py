"""Подземелье приключения (openspec dungeon-look-and-hazards): залы, виды стен, лава, ловушки, факелы, темнота."""
import math

from duel import config
from duel.adventure import make_level, path
from duel.commands import Command
from duel.entities import Bullet, Mob
from duel.match import STEP, Match
from duel.rules.hazards import Lava, Trap
from duel.snapshot import snapshot


def door(e, cell=config.ADVENTURE_CELL):
    (c, r), (c2, r2) = e
    return (c + c2 + 1) / 2 * cell, config.TOP + (r + r2 + 1) / 2 * cell


def test_halls_and_slanted_walls():
    """Не квадратно: залы есть, и есть стены не под прямым углом."""
    for seed in range(6):
        m = make_level(seed, "fire")
        assert len(m.adventure.halls) >= config.ADVENTURE_HALLS - 1
        slanted = [o for o in m.obstacles if o.shape == "capsule"
                   and min(abs(math.sin(o.angle)), abs(math.cos(o.angle))) > 0.02]
        assert slanted


def test_every_passage_fits_biggest_mob():
    """Проходимо: в каждом проходе (середина общей стороны) помещается крупнейший моб (и маг)."""
    big = max([config.MOB_RADIUS] + [b["radius"] for b in config.BOSSES.values()])
    for seed in range(6):
        m = make_level(seed, "fire")
        with __import__("duel.field", fromlist=["use"]).use(m.field):
            for e in m.adventure.passages:
                x, y = door(e)
                assert m.blocked_at(x, y, big, Mob.nature) is None, (seed, e)
        assert config.ADVENTURE_MIN_GAP >= 2 * big


def test_same_seed_same_dungeon():
    a, b = make_level(4, "fire"), make_level(4, "fire")
    assert a.adventure.torches == b.adventure.torches and a.adventure.halls == b.adventure.halls
    assert [(o.kind, round(o.x), round(o.y)) for o in a.obstacles] == [(o.kind, round(o.x), round(o.y)) for o in b.obstacles]
    assert a.adventure.lava_edges == b.adventure.lava_edges


def test_torches_in_halls():
    m = make_level(2, "fire")
    lv = m.adventure
    cell = config.ADVENTURE_CELL
    for c, r in lv.halls:
        x0, y0 = c * cell, config.TOP + r * cell
        inside = [t for t in lv.torches if x0 - 30 <= t[0] <= x0 + 2 * cell + 30 and y0 - 30 <= t[1] <= y0 + 2 * cell + 30]
        assert inside, (c, r)


def test_cracked_wall_opens_shortcut():
    """Срезал: треснувшую стену сломали — она пропала, в графе новый проход (и мобам)."""
    for seed in range(10):
        m = make_level(seed, "fire")
        if m.adventure.cracked:
            break
    lv = m.adventure
    wall, e = next(iter(lv.cracked.items()))
    assert e not in lv.passages
    m.hurt_obstacle(wall, 1000, "bullet")
    m.step(STEP, {"blue": Command()})
    assert wall not in m.obstacles and e in lv.passages
    assert lv.hops.get((e[0], e[1])) == e[1]


def open_match():
    m = Match(seed=1, heroes={"blue": "fire", "red": "fire"})
    m.started = True
    m.mobs, m.obstacles, m.next_wave = [], [], math.inf
    return m


def test_grate_passes_bullets_not_bodies():
    """Сквозь решётку: пуля проходит и попадает, моб пройти не может."""
    m = open_match()
    me = m.blue
    grate = m.add_obstacle("maze_grate", me.x + 100, me.y - 100, math.pi / 2, 200)
    mob = Mob(me.x + 200, me.y, 300)
    mob.speed_k = 0.0
    m.mobs.append(mob)
    me.aim, me.ammo = 0.0, 10
    m.step(STEP, {"blue": Command(fire=True), "red": Command()})
    for _ in range(60):
        m.step(STEP, {"blue": Command(), "red": Command()})
    assert mob.hp < mob.max_hp
    assert m.blocked_at(grate.x, me.y, 10, Mob.nature) is grate
    assert m.blocked_at(grate.x, me.y, 4, Bullet.nature) is None


def test_lava_run_across_and_kill_time():
    m = open_match()
    me = m.blue
    m.lava.append(Lava(me.x + 40, me.y - 200, me.x + 40, me.y + 200))
    m.number_new()
    hp = me.hp
    me.x += 40
    for _ in range(round(0.3 / STEP)):
        m.step(STEP, {"blue": Command(), "red": Command()})
    assert abs((hp - me.hp) - 0.3 * config.LAVA_DPS) <= 2
    tops = [config.HERO_STATS.get(h, {}).get("hp", config.MAX_HP) for h in config.HEROES]
    assert max(tops) / config.LAVA_DPS < config.LAVA_KILL_TIME


def test_mobs_go_around_lava():
    """Мобы обходят: моб гонится за магом за лавой — на лаву сам не заходит."""
    m = open_match()
    me = m.blue
    m.lava.append(Lava(me.x + 100, me.y - 60, me.x + 100, me.y + 60))
    mob = Mob(me.x + 200, me.y, 300)
    mob.target, mob.aggro_t = me, 100.0
    m.mobs.append(mob)
    m.number_new()
    for _ in range(round(3 / STEP)):
        m.step(STEP, {"blue": Command(), "red": Command()})
        assert not m.on_lava(mob.x, mob.y)


def test_way_around_lava_on_level():
    """Обход лавы: к выходу есть путь без проходов с лавой; мобы в таблице путей лаву не берут."""
    for seed in range(8):
        lv = make_level(seed, "fire").adventure
        assert lv.lava_edges
        assert path(lv.passages - set(lv.lava_edges), lv.start, lv.finish)
        for a, b in lv.lava_edges:
            assert lv.hops.get((a, b)) != b


def spikes_match():
    m = open_match()
    tr = Trap("spikes", m.blue.x + 150, m.blue.y, 0.0)
    m.traps.append(tr)
    m.number_new()
    return m, tr


def run_until(m, tr, phase):
    for _ in range(round(10 / STEP)):
        if tr.phase(m.match_time)[0] == phase:
            return
        m.step(STEP, {"blue": Command(), "red": Command()})


def test_spikes_dodged_during_warning():
    """Успел: сошёл с шипов во время предупреждения — урона нет."""
    m, tr = spikes_match()
    me = m.blue
    run_until(m, tr, "idle")
    run_until(m, tr, "warn")
    me.x, me.y = tr.x, tr.y
    hp = me.hp
    m.step(STEP, {"blue": Command(), "red": Command()})
    me.x -= 150                               # ушёл
    run_until(m, tr, "hit")
    m.step(STEP, {"blue": Command(), "red": Command()})
    assert me.hp == hp


def test_spikes_hit_mob():
    """Заманил: моб на шипах в момент удара теряет SPIKES_DAMAGE."""
    m, tr = spikes_match()
    mob = Mob(tr.x, tr.y, 300)
    mob.speed_k = 0.0
    m.mobs.append(mob)
    m.number_new()
    run_until(m, tr, "idle")
    run_until(m, tr, "hit")
    m.step(STEP, {"blue": Command(), "red": Command()})
    assert mob.max_hp - mob.hp == config.SPIKES_DAMAGE


def test_turret_shoots_only_visible_mage():
    m = open_match()
    me = m.blue
    o = m.add_obstacle("turret", me.x + 300, me.y)
    m.traps.append(Trap("turret", o.x, o.y, 0.0, obstacle=o))
    m.number_new()
    for _ in range(round(2 * config.TURRET_EVERY / STEP)):
        m.step(STEP, {"blue": Command(), "red": Command()})
    assert any(getattr(s, "turret", False) for s in m.mob_shots) or me.hp < me.max_hp
    m2 = open_match()
    me2 = m2.blue
    o2 = m2.add_obstacle("turret", me2.x + 300, me2.y)
    m2.add_obstacle("maze_wall", me2.x + 150, me2.y - 100, math.pi / 2, 200)   # маг за стеной
    m2.traps.append(Trap("turret", o2.x, o2.y, 0.0, obstacle=o2))
    m2.number_new()
    for _ in range(round(2 * config.TURRET_EVERY / STEP)):
        m2.step(STEP, {"blue": Command(), "red": Command()})
    assert not any(getattr(s, "turret", False) for s in m2.mob_shots)


def dark_match():
    m = open_match()
    m.sight_walls = m.sight_dark = True
    m.lights = []
    m.build_light_grid()
    return m


def test_mob_in_dark_not_in_snapshot():
    """Моб в темноте: на линии взгляда, но дальше SELF_LIGHT_R и без факелов — его нет в снимке."""
    m = dark_match()
    me = m.blue
    far = Mob(me.x + config.SELF_LIGHT_R + 80, me.y, 30)
    near = Mob(me.x + config.SELF_LIGHT_R - 40, me.y, 30)
    m.mobs += [far, near]
    m.number_new()
    ids = {x["id"] for x in snapshot(m, "blue")["mobs"]}
    assert near.id in ids and far.id not in ids
    m.lights = [(far.x, far.y + 40, config.TORCH_LIGHT_R)]       # факел рядом — виден
    m.build_light_grid()
    assert far.id in {x["id"] for x in snapshot(m, "blue")["mobs"]}


def test_shot_lights_the_shooter():
    """Выстрел освещает: выстрел моба даёт вспышку; моб в темноте во вспышке виден SHOT_LIGHT_TIME, потом — нет."""
    m = dark_match()
    me = m.blue
    shooter = Mob(me.x + config.MOB_RANGE - 20, me.y, 300, ranged=True)
    shooter.target, shooter.aggro_t, shooter.speed_k = me, 100.0, 0.0
    far = Mob(me.x + config.SELF_LIGHT_R + 120, me.y + 60, 300)
    far.speed_k = 0.0
    m.mobs += [shooter, far]
    m.number_new()
    for _ in range(round(2 / STEP)):
        m.step(STEP, {"blue": Command(), "red": Command()})
        if m.flashes:
            break
    assert m.flashes                                          # выстрел моба — вспышка
    assert far.id not in {x["id"] for x in snapshot(m, "blue")["mobs"]}
    m.add_flash(far.x, far.y)                                 # дальний выстрелил бы — его видно
    assert far.id in {x["id"] for x in snapshot(m, "blue")["mobs"]}
    m.mobs.remove(shooter)
    for _ in range(round((config.SHOT_LIGHT_TIME + 0.1) / STEP)):
        m.step(STEP, {"blue": Command(), "red": Command()})
    assert far.id not in {x["id"] for x in snapshot(m, "blue")["mobs"]}


def test_arena_has_no_hazards():
    m = Match(seed=3)
    assert not m.lava and not m.traps and not m.sight_dark
    assert "lava" not in snapshot(m) and "traps" not in snapshot(m)
