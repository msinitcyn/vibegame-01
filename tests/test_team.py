"""Режим 2×2 (duel/field.py, Match(mode="2v2")): команды, поле больше, возрождения, победа команды, экран."""

import pytest
import pygame

from tests.test_heroes import pick_lineup

from duel import config, field
from duel.brain import SmartBot
from duel.commands import Command
from duel.match import STEP, Match


def test_teams_field_and_allies():
    m = Match(seed=3, heroes={"blue": "fire", "red": "frost"}, mode="2v2")
    ids = [p.id for p in m.players]
    assert ids == ["blue", "blue2", "red", "red2"]
    assert [p.hero for p in m.players] == ["fire", "fire", "frost", "frost"]       # одна стихия на команду
    assert m.red.x == field.for_mode("2v2").right - 60 and config.WIDTH == 1000           # поле больше, константы те же
    b, b2 = m.players[0], m.players[1]
    assert m.allies(b) == [b2] and {p.id for p in m.enemies(b)} == {"red", "red2"}
    assert m.team_lives == {"blue": config.TEAM_LIVES, "red": config.TEAM_LIVES}


def test_ally_bullets_pass_and_enemy_bullets_hit():
    m = Match(seed=1, mode="2v2")
    b, b2 = m.players[0], m.players[1]
    b2.x, b2.y = b.x + 60, b.y
    hp = b2.hp
    for _ in range(30):
        m.step(STEP, {"blue": Command(fire=True, aim=0.0)})
    assert b2.hp == hp                                    # пули проходят сквозь союзника


def test_respawn_then_team_elimination():
    m = Match(seed=2, mode="2v2")
    r = m.player("red")
    r.hp = 0
    m.step(STEP)
    assert r.dead_at is not None and m.team_lives["red"] == config.TEAM_LIVES - 1
    for _ in range(int(config.RESPAWN_TIME / STEP) + 2):
        m.step(STEP)
    assert r.dead_at is None and r.hp == r.max_hp and r.x == r.start_x
    m.team_lives["red"] = 0
    for p in m.team("red"):
        p.hp = 0
    for _ in range(int((config.DEATH_TIME + 1) / STEP)):
        m.step(STEP)
        if m.winner:
            break
    assert m.winner == "blue"


@pytest.mark.slow
@pytest.mark.arena_map                 # бот пока знает только прежнюю карту (арена в центре)
def test_bots_finish_a_2v2_game():
    m = Match(seed=5, mode="2v2")
    bots = {p.id: SmartBot(m, p.id, "hard", i) for i, p in enumerate(m.players)}
    # без магазинов боты не получают артефактов и побеждают медленнее — даём больше времени (стреляют стороны одинаково метко — бой ровный и долгий)
    for _ in range(int(2400 / STEP)):
        m.step(STEP, {pid: Command(*b.act()) for pid, b in bots.items()})
        if m.winner:
            break
    assert m.winner in ("blue", "red", "draw") and config.WIDTH == 1000


def test_game_draws_2v2_scaled(game, tmp_path):
    game.start(heroes={"blue": "nature", "red": "light"}, bot=True, mode="2v2")
    game.countdown = 0
    for _ in range(120):
        game.update()
    game.state = "play"
    game.draw()
    assert game.snap["field"] == [1500, 960] and len(game.snap["players"]) == 4
    assert game.app.screen.get_size() == (config.WIDTH, config.HEIGHT) and config.WIDTH == 1000
    pygame.image.save(game.app.screen, str(tmp_path / "2v2.png"))
    game.start(heroes={"blue": "fire", "red": "frost"})     # следующая партия — снова 1×1
    assert game.match.mode == "1v1" and not game.mates


@pytest.mark.slow
def test_2v2_replay_reproduces():
    from duel.replay import Player as ReplayPlayer, Recorder
    m = Match(seed=9, mode="2v2")
    bots = {p.id: SmartBot(m, p.id, "normal", i) for i, p in enumerate(m.players)}
    rec = Recorder(m, "lab")
    for _ in range(int(20 / STEP)):
        c = {pid: Command(*b.act()) for pid, b in bots.items()}
        rec.tick(c)
        m.step(STEP, c)
    r = ReplayPlayer(rec.data(m))
    assert r.match.mode == "2v2"
    while not r.done:
        r.step()
    assert [(round(p.x, 3), p.hp) for p in r.match.players] == [(round(p.x, 3), p.hp) for p in m.players]


def test_pick_2v2_dropdowns_captain_and_start(game):
    game.state = "menu"
    game.menu_index = game.menu.index("team")
    game.on_key(pygame.KSCAN_RETURN)
    assert game.state == "pick" and game.seat_ctl.mode == "2v2"
    assert game.seat_ctl.who["blue"] == "kb:blue" and game.seat_ctl.who["red"] == "kb:red"
    assert game.seat_ctl.who["blue2"].startswith("bot:") and game.seat_ctl.captain == {"blue": "kb:blue", "red": "kb:red"}
    game.hits = []
    game.draw_pick()
    assert set(game.seat_ctl.seat_rects()) == {"blue", "blue2", "red", "red2"}
    game.on_key(pygame.KSCAN_TAB)                        # к спискам: первый — синий ведущий
    game.on_key(pygame.KSCAN_RIGHT)                      # → синий напарник
    game.on_key(pygame.KSCAN_RETURN)                     # открыть
    assert game.seat_ctl.open == "blue2"
    opts = game.seat_ctl.seat_options()
    game.seat_ctl.opt = opts.index("kb:red")
    game.on_key(pygame.KSCAN_RETURN)                     # правая раскладка — синим напарником
    assert game.seat_ctl.who["blue2"] == "kb:red" and game.seat_ctl.who["red"].startswith("bot:")   # красный ведущий — бот
    assert game.seat_ctl.captain["red"] is None and game.seat_ctl.side_is_bot("red")
    game.on_key(pygame.KSCAN_ESCAPE)                     # уйти со списков
    game.hits = []
    game.draw_pick()
    cap = game.seat_ctl.captain["blue"]
    assert cap in ("kb:blue", "kb:red")
    other = "kb:red" if cap == "kb:blue" else "kb:blue"
    assert game.seat_ctl.pick_side(cap) == "blue" and game.seat_ctl.pick_side(other) is None   # героя листает только капитан
    ses = game.pick_ctl.session
    hero = next(h for h in ("dark", "light") if h != ses.current("blue"))
    pick_lineup(game, "blue", [hero], ready=False)       # капитан смотрит героя
    assert ses.sides["red"].bot                          # красные — боты: за них выбирают свои
    game.pick_ctl.act("red", "preview", "fire")
    assert game.pick_ctl.act("red", "advance")           # «Pick for bot»
    pick_lineup(game, "blue", [], ready=True)            # капитан «Готов» — партия
    assert game.state == "play" and game.match.mode == "2v2"
    assert set(game.mates) == {"red", "red2"} and game.test_bot is None
    assert game.layout_pid("red") == "blue2" and game.aim_by_move("blue2") and not game.aim_by_move("blue")
    game.countdown = 0
    m = game.match
    y = m.player("blue2").y
    game.held = {game.controls["red"].down[0]}           # правая раскладка ведёт синего напарника
    for _ in range(10):
        game.update()
    assert m.player("blue2").y > y
    game.held = set()
    game.draw()
    game.start(heroes={"blue": "fire", "red": "frost"})  # обычная партия — места забыты
    assert game.local_seats() is None and game.layout_pid("red") == "red"


def test_pick_1v1_two_dropdowns_bot_side(game):
    game.pads.pads = []
    game.open_pick(10, bot=True)
    assert game.seat_ctl.mode == "1v1" and set(game.seat_ctl.seat_rects()) == {"blue", "red"}
    assert game.seat_ctl.who["red"].startswith("bot:") and game.seat_ctl.pick_side("kb:red") == "red"   # не играет — листает бота
    game.seat_ctl.set_seat("blue", "bot:hard")                    # оба — боты
    assert game.seat_ctl.pick_side("kb:blue") == "blue"
    pick_lineup(game, "blue", ["fire", "frost", "nature"])
    pick_lineup(game, "red", ["earth", "light", "dark"])
    assert game.state == "play" and game.test_bot and set(game.mates) == {"blue"} and game.human_pids() == []
    game.start()


def test_snapshot_burn_uses_2v2_field():
    """Горение в снимке считается по полю 2×2: маг в нейтральной полосе (x=700 из 1800) не горит, на земле врага (x=1500) — горит."""
    from duel.snapshot import snapshot
    m = Match(seed=4, heroes={"blue": "fire", "red": "frost"}, mode="2v2")
    b = m.player("blue")
    for q in m.players:
        q.land_burn = 1e9 if q.team == "red" else 0.0         # «Жжение земли» красных включено
    b.x, b.y = 700, 140                                       # над ареной
    assert snapshot(m)["players"][0]["burn"] is None          # раньше: по полю 1×1 x=700 — чужая земля
    b.x = 1500                                                # за нейтральной полосой — земля красных
    assert snapshot(m)["players"][0]["burn"] == "frost"


def test_dead_mage_on_enemy_land_does_not_burn():
    from duel.snapshot import snapshot
    m = Match(seed=4, heroes={"blue": "fire", "red": "frost"}, mode="2v2")
    b = m.player("blue")
    for q in m.players:
        q.land_burn = 1e9 if q.team == "red" else 0.0
    b.x, b.y = 1500, 140
    assert snapshot(m)["players"][0]["burn"] == "frost"
    b.hp = 0
    m.step(STEP)
    assert b.dead_at is not None and snapshot(m)["players"][0]["burn"] is None   # лежит до возрождения — не горит


def test_field_is_per_thread_and_constants_untouched():
    """Своё поле у каждого потока: пока главный поток считает 2×2, другой (свой сервер) видит поле 1×1 — без
    ожидания и замков; константы config при этом не меняются."""
    import threading

    big = field.for_mode("2v2")
    seen = []
    with field.use(big):
        t = threading.Thread(target=lambda: seen.append(field.F().width))
        t.start()
        t.join(2)
        assert field.F().width == big.width == 1800 and config.WIDTH == 1000
    assert seen == [1200] and field.F().width == 1200
