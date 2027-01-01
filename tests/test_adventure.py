"""Приключение: уровень-лабиринт (duel/adventure.py) и его комната на сервере."""
import json
import math
import random
import socket

from duel import config
from duel.adventure import CAMP_KEY, center, level_result, make_level, maze, path, several_paths
from duel.commands import Command
from duel.match import STEP
from duel.net import Conn
from duel.protocol2 import schema
from duel.snapshot import snapshot
from tests.test_network import make_server, wait
from tools.proto2_client import Proto2Client, hello_msg


def test_maze_has_several_paths_and_reaches_every_cell():
    for seed in range(20):
        cols, rows = config.ADVENTURE_CELLS
        p = maze(random.Random(seed), cols, rows, config.ADVENTURE_LOOPS)
        assert several_paths(p, (0, 0), (cols - 1, rows - 1))
        assert all(path(p, (0, 0), (c, r)) or (c, r) == (0, 0) for c in range(cols) for r in range(rows))


def test_same_seed_same_level():
    a, b = make_level(5, "fire"), make_level(5, "fire")
    assert a.adventure.passages == b.adventure.passages
    assert [(m.x, m.y) for m in a.mobs] == [(m.x, m.y) for m in b.mobs]
    assert [(p.x, p.y) for p in a.ammo_packs] == [(p.x, p.y) for p in b.ammo_packs]
    assert make_level(6, "fire").adventure.passages != a.adventure.passages


def test_level_setup():
    m = make_level(3, "frost")
    assert m.blue.hero == "frost" and m.blue.ammo == config.ADVENTURE_AMMO
    assert not m.supply and all(o.kind in ("maze_wall", "maze_brick", "maze_cracked", "maze_grate", "turret")
                                for o in m.obstacles)
    assert sorted(s.kind for s in m.shops) == ["arena", "blue"]             # свой и нейтральный, в тупиках
    for c, r in m.adventure.shops:
        assert sum(1 for e in m.adventure.passages if (c, r) in e) == 1
    assert len(m.chests) == config.ADVENTURE_CHESTS and not m.ammo_packs
    assert len({mob.slot[0] for mob in m.mobs if mob.slot}) == config.ADVENTURE_DIFFICULTIES[config.ADVENTURE_DIFFICULTY]["camps"]
    assert all(key >= CAMP_KEY for key in m.mob_blobs)
    w, h = m.field.size()
    assert (w, h) == tuple(n * config.ADVENTURE_CELL for n in config.ADVENTURE_CELLS)
    json.dumps(snapshot(m), allow_nan=False)            # клиент (Godot) не разбирает Infinity/NaN


def test_no_waves_and_ammo_only_from_chests(monkeypatch):
    m = make_level(4, "fire")
    for _ in range(int(60 / STEP)):                     # минута: волн нет, патронов не прибавилось
        m.step(STEP, {"blue": Command()})
    assert m.mob_wave == 0 and m.blue.ammo == config.ADVENTURE_AMMO
    m.blue.ammo = 0
    shots = len(m.bullets)
    m.step(STEP, {"blue": Command(fire=True)})
    assert len(m.bullets) == shots                      # патронов нет — выстрела нет
    monkeypatch.setattr(config, "CHEST_WEIGHTS", {"ammo": 1})
    chest = m.chests[0]
    m.blue.x, m.blue.y = chest.x, chest.y
    m.step(STEP, {"blue": Command()})
    assert m.blue.ammo == config.CHEST_AMMO


def test_walls_hold_the_mage():
    m = make_level(2, "fire")
    wall = m.obstacles[0]
    x = wall.x + math.cos(wall.angle) * wall.length / 2
    y = wall.y + math.sin(wall.angle) * wall.length / 2
    nx, ny = -math.sin(wall.angle), math.cos(wall.angle)            # поперёк стены
    m.blue.x, m.blue.y = x - nx * 40, y - ny * 40
    move = (round(nx), round(ny))
    for _ in range(int(2 / STEP)):
        m.step(STEP, {"blue": Command(move=move)})
    side = (m.blue.x - x) * nx + (m.blue.y - y) * ny
    assert side < 0                                     # так и остался по свою сторону


def test_exit_wins_and_death_loses():
    m = make_level(1, "fire")
    assert level_result(m) is None
    m.blue.x, m.blue.y = m.adventure.exit
    assert level_result(m) == "won"
    m = make_level(1, "fire")
    m.blue.x, m.blue.y = center(0, 0)
    m.blue.hp = 0
    for _ in range(int(10 / STEP)):
        m.step(STEP, {"blue": Command()})
        if level_result(m):
            break
    assert level_result(m) == "lost"


def test_adventure_room_on_server():
    srv = make_server()
    try:
        conn = Conn(socket.create_connection(("127.0.0.1", srv.port)))
        client = Proto2Client()
        got = []

        def pump():
            for msg in conn.recv():
                got.append(msg)
                client.handle(msg)
                assert schema.validate(msg, schema.S2C) == [], msg
            return True

        conn.send(hello_msg())
        conn.send({"type": "adventure_open", "hero": "fire", "seed": 9})
        wait(srv, lambda: pump() and client.state, timeout=10)
        assert client.room["adventure"]["seed"] == 9 and client.room["scenario"]["you"] == "blue"
        assert [p["id"] for p in client.state["players"]] == ["blue"]
        x0 = next(p for p in client.state["players"] if p["id"] == "blue")["x"]
        room = next(iter(srv.solo_rooms.values()))

        def walk():
            conn.send({"type": "cmd", "move": [1, 0]})
            pump()
            return room.match.blue.x > x0 + 20
        wait(srv, walk, timeout=10)
        room.match.blue.x, room.match.blue.y = room.match.adventure.exit
        wait(srv, lambda: pump() and any(m["type"] == "level_over" for m in got), timeout=10)
        assert next(m for m in got if m["type"] == "level_over")["won"] is True
        conn.send({"type": "adventure_again"})
        wait(srv, lambda: pump() and room.result is None and room.match.match_time < 1)
        conn.send({"type": "pause", "pause": True})                  # Esc: уровень стоит
        wait(srv, lambda: pump() and room.paused)
        t = room.match.match_time
        for _ in range(20):
            srv.tick() if hasattr(srv, "tick") else None
        assert room.match.match_time == t
        conn.send({"type": "pause", "pause": False})
        wait(srv, lambda: pump() and room.match.match_time > t)
        conn.send({"type": "leave"})
        wait(srv, lambda: pump() and not srv.solo_rooms)
        conn.send({"type": "adventure_open", "hero": "light", "seed": 4})   # снова зайти — новый уровень
        wait(srv, lambda: pump() and srv.solo_rooms and client.room.get("adventure", {}).get("seed") == 4,
             timeout=10)
    finally:
        srv.close()


def test_walls_block_sight_in_snapshot():
    """За стеной моба нет в снимке игрока (сервер его не шлёт); на виду — есть; повтору (без команды) — всё."""
    m = make_level(2, "fire")
    wall = m.obstacles[0]
    x = wall.x + math.cos(wall.angle) * wall.length / 2
    y = wall.y + math.sin(wall.angle) * wall.length / 2
    nx, ny = -math.sin(wall.angle), math.cos(wall.angle)
    m.blue.x, m.blue.y = x - nx * 60, y - ny * 60
    mob = m.mobs[0]
    mob.x, mob.y = x + nx * 60, y + ny * 60                      # за стеной, напротив
    ids = lambda s: {u["id"] for u in s["mobs"]}
    assert mob.id not in ids(snapshot(m, m.blue.team))
    assert mob.id in ids(snapshot(m))
    mob.x, mob.y = m.blue.x - nx * 40, m.blue.y - ny * 40        # по эту сторону
    assert mob.id in ids(snapshot(m, m.blue.team))


def _bare_level():
    """Уровень без кемпов: кемпы в тесте ставим сами."""
    m = make_level(7, "fire")
    m.mobs, m.mob_blobs = [], {}
    return m


def test_pack_aggro_by_stepping_on_its_land():
    """Пачка злится, только когда маг ступил на её землю, — видеть его мало; на стыке двух пачек злятся обе."""
    from duel.adventure import _camp
    m = _bare_level()
    _camp(m, CAMP_KEY, 3, 2, "weak")
    _camp(m, CAMP_KEY + 1, 4, 2, "weak")
    for b in m.mob_blobs.values():
        b.r = 110                                           # две соседние пачки — земли сливаются
    a = [u for u in m.mobs if u.slot and u.slot[0] == CAMP_KEY]
    b = [u for u in m.mobs if u.slot and u.slot[0] == CAMP_KEY + 1]
    ax, ay = center(3, 2)
    m.obstacles = []                                        # стены не мешают видеть
    m.blue.x, m.blue.y = ax - 200, ay                       # рядом, на виду, но не на земле
    assert not m.on_mob_land(m.blue.x, m.blue.y)
    m.step(STEP, {"blue": Command()})
    assert all(u.target is None for u in a + b)
    m.blue.x, m.blue.y = ax - 60, ay                        # на земле первой пачки
    m.step(STEP, {"blue": Command()})
    assert all(u.target is m.blue for u in a) and all(u.target is None for u in b)
    m2 = _bare_level()
    _camp(m2, CAMP_KEY, 3, 2, "weak")
    _camp(m2, CAMP_KEY + 1, 4, 2, "weak")
    for blob in m2.mob_blobs.values():
        blob.r = 110
    m2.obstacles = []
    m2.blue.x, m2.blue.y = ax + 100, ay                     # на стыке
    assert m2.mob_packs_at(m2.blue.x, m2.blue.y) == {CAMP_KEY, CAMP_KEY + 1}
    m2.step(STEP, {"blue": Command()})
    assert all(u.target is m2.blue for u in m2.mobs)


def test_chase_camps_move_forward():
    from duel.adventure import CHASE_KEY, adventure_tick
    m = make_level(3, "fire")
    lv = m.adventure
    steps = []
    for k in range(1, 4):
        m.match_time = lv.chase_at
        adventure_tick(m)
        assert lv.chase_step == k
        blob = m.mob_blobs.get(CHASE_KEY + k)
        if blob is not None:
            cell = (int(blob.x // config.ADVENTURE_CELL), int((blob.y - config.TOP) // config.ADVENTURE_CELL))
            steps.append(lv.dist[cell])
    assert steps == sorted(steps) and steps and all(d >= 1 for d in steps)


def test_land_is_remembered_as_last_seen():
    """Землю мобов игрок получает, только если видел её, и такой, какой видел: за стеной она растёт без него."""
    m = make_level(2, "fire")
    team = m.blue.team
    blobs = lambda: {b[3]: b for b in snapshot(m, team)["mobland"]["blobs"]}
    first = blobs()
    hidden = [k for k in m.mob_blobs if k not in first]
    assert hidden                                           # с начала видно не всё
    key = hidden[0]
    bx, by = m.mob_blobs[key].x, m.mob_blobs[key].y
    m.blue.x, m.blue.y = bx, by                             # пришёл к пачке — увидел
    r_seen = blobs()[key][2]
    m.blue.x, m.blue.y = center(0, 0)                       # ушёл туда, откуда её не видно
    m.mob_blobs[key].r += 50                                # выросла без него
    assert blobs()[key][2] == r_seen                        # помнит прежнюю
    m.blue.x, m.blue.y = bx, by
    assert blobs()[key][2] == r_seen + 50                   # вернулся — видит, как разрослась


def test_mage_fits_through_narrow_passage():
    m = make_level(4, "fire")
    (c, r), (c2, r2) = m.adventure.narrow[0]
    m.mobs, m.mob_blobs = [], {}
    m.blue.x, m.blue.y = center(c, r)
    tx, ty = center(c2, r2)
    move = (c2 - c, r2 - r)
    best = math.inf
    for _ in range(int(3 / STEP)):
        m.step(STEP, {"blue": Command(move=move)})
        best = min(best, math.hypot(m.blue.x - tx, m.blue.y - ty))
    assert best < 10                                        # дошёл до середины соседней клетки сквозь щель


def test_can_buy_in_level_shop():
    from duel.items import item_price
    m = make_level(5, "fire")
    shop = next(s for s in m.shops if s.kind == "blue")
    m.blue.x, m.blue.y = shop.x, shop.y
    m.blue.money = 10_000
    kind = next(iter(m.shop_stock(shop)))
    m.step(STEP, {"blue": Command(buy=kind)})
    assert m.blue.money == 10_000 - item_price(kind)


def test_chase_land_is_big_and_grows():
    from duel.adventure import CHASE_KEY, adventure_tick
    m = make_level(3, "fire")
    lv = m.adventure
    m.match_time = lv.chase_at
    adventure_tick(m)
    blob = m.mob_blobs[CHASE_KEY + 1]
    assert blob.r == config.ADVENTURE_CHASE_LAND
    r0 = blob.r
    for _ in range(int(5 / STEP)):
        m.step(STEP, {"blue": Command()})
    assert blob.r > r0 + 5 * config.MOB_BLOB_GROW


def test_pack_hunts_mage_on_its_land_behind_wall():
    """Земля пачки просочилась за стену, маг стоит на ней: мобы злятся и идут к нему в обход стены."""
    m = make_level(11, "fire")
    spot = None
    for key, b in sorted(m.mob_blobs.items()):
        b.r = b.max = 200                     # земля пачки — за стену (и не сжимается до своего потолка)
        for a in range(0, 360, 10):
            for d in range(60, 170, 10):       # не у края: земля — метабол, край мягкий
                x, y = b.x + d * math.cos(math.radians(a)), b.y + d * math.sin(math.radians(a))
                p = type("P", (), {"x": x, "y": y})()
                if key in m.mob_packs_at(x, y) and not m.sees(type("C", (), {"x": b.x, "y": b.y})(), p) \
                        and m.free_spot(x, y, 16):
                    spot = (key, x, y)
                    break
            if spot:
                break
        if spot:
            break
    key, x, y = spot
    pack = [u for u in m.mobs if u.slot and u.slot[0] == key]
    start = min(math.hypot(u.x - x, u.y - y) for u in pack)
    for _ in range(int(4 / STEP)):
        m.blue.x, m.blue.y, m.blue.hp = x, y, m.blue.max_hp
        m.step(STEP, {"blue": Command()})
    assert all(u.target is m.blue for u in pack)
    assert min(math.hypot(u.x - x, u.y - y) for u in pack) < start - 40     # пришли


def test_always_two_shops():
    """Магазинов всегда ADVENTURE_SHOPS — и когда тупиков меньше (openspec adventure)."""
    from duel.config import ADVENTURE_SHOPS
    for seed in range(40):
        m = make_level(seed, "fire")
        assert len(m.shops) == ADVENTURE_SHOPS, seed
        assert len({(s.x, s.y) for s in m.shops}) == ADVENTURE_SHOPS
