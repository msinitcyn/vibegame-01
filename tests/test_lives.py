"""1×1 на жизни: выбор нового героя после гибели, пауза и перенос выжившего."""
import pytest
from duel import config
from duel.commands import Command
from duel.match import Match
from duel.replay import Recorder
from tests.conftest import DT


def die(m, p):
    p.hp = 0
    m.step(DT)


def wait_winner(m):
    for _ in range(120):
        m.step(DT)
        if m.winner:
            return


def lives_match():
    return Match(seed=3, lives=3, heroes={"blue": "frost", "red": "fire"})


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_death_pauses_and_sells_but_keeps_money():
    m = lives_match(); r = m.red
    r.money, r.items[0], r.gear = 5, "triple", ["boots"]
    die(m, r)
    assert r.lives == 2 and r.picking and not m.winner
    gain = int(config.ITEM_PRICES["triple"] * config.SELL_SHARE) + int(config.ITEM_PRICES["boots"] * config.SELL_SHARE)
    assert r.money == 5 + gain + config.DEATH_BONUS and r.items == [None] * len(r.items) and r.gear == []
    t = m.match_time
    for _ in range(60):
        m.step(DT)
    assert m.match_time == t                         # пауза, пока выбирают


def test_survivor_moves_to_start_with_current_state():
    m = lives_match(); b, r = m.blue, m.red
    b.x, b.y = 500, 300
    r.hp, r.items[0], r.money = 11, "shield", 42
    die(m, b)
    assert (r.x, r.y) == (r.start_x, (r.start_y if r.start_y is not None else (config.TOP + config.BOTTOM) / 2))
    assert (r.hp, r.items[0], r.money) == (11, "shield", 42)


def test_pick_candidates_exclude_killed_and_opponent_faction():
    m = lives_match(); b = m.blue
    die(m, b)
    cands = m.pick_candidates(b)
    assert b.last_killed_hero not in cands
    assert all(__import__("duel.heroes", fromlist=["HERO_FACTION"]).HERO_FACTION[h] !=
               __import__("duel.heroes", fromlist=["HERO_FACTION"]).HERO_FACTION[m.red.hero] for h in cands)


def test_pick_after_death_uses_choice():
    m = lives_match(); b = m.blue
    die(m, b)
    hero = m.pick_candidates(b)[0]
    m.step(DT, {"blue": Command(pick=hero)})
    assert b.hero == hero and not b.picking and b.dead_at is None and b.hp == b.max_hp


def test_last_life_loses():
    m = lives_match(); b = m.blue
    for _ in range(3):
        die(m, b)
        if b.picking:
            m.step(DT, {"blue": Command(pick=m.pick_candidates(b)[0])})
    wait_winner(m)
    assert m.winner is m.red and b.lives == 0


def test_one_life_is_classic():
    m = Match(seed=3)
    die(m, m.blue)
    wait_winner(m)
    assert m.winner is m.red


def test_replay_keeps_lives_and_heroes():
    m = lives_match()
    head = Recorder(m, "local").head
    assert head["lives"] == 3 and head["heroes"]["blue"] == "frost"


def test_pick_screen_chooses_one_hero_each(game):
    from tests.test_heroes import open_pick, pick_lineup
    open_pick(game)
    pick_lineup(game, "blue", ["frost"], ready=False)
    pick_lineup(game, "red", ["fire"])
    pick_lineup(game, "blue", [], ready=True)
    assert game.state == "play"
    assert game.match.blue.hero == "frost" and game.match.red.hero == "fire"


def test_field_pick_input_and_mouse(game):
    game.start(heroes={"blue": "frost", "red": "fire"}, lives=3)
    m = game.match
    m.blue.hp = 0
    m.step(DT, {})
    game.refresh_snap()
    cands = game.pick_field_candidates("blue")
    assert cands
    c = game.controls["blue"]
    game.on_key(c.right[0])
    game.on_key(c.fire[0])
    game.update(DT)
    assert not m.blue.picking
    m.blue.hp = 0
    m.step(DT, {})
    game.refresh_snap(); game.draw()
    cards = game.pick_field_rects["blue"]
    game.on_mouse_button(1, cards[1][0].center)
    assert game.play_view.pending["blue"].pick == cards[1][1]


def test_snapshot_has_no_next_hero():
    m = lives_match(); b = m.blue
    die(m, b)
    from duel.snapshot import snapshot
    p = next(q for q in snapshot(m)["players"] if q["id"] == "blue")
    assert p["picking"] and p["pick_options"]
    assert "next_hero" not in p


def test_bot_pick_by_timing():
    from types import SimpleNamespace
    from duel.brain import pick_hero
    me = SimpleNamespace(level=1, lives=3, money=0)
    foe = SimpleNamespace(level=3, lives=3, money=10)
    cands = ["dark", "shadow", "necro", "witch"]
    assert pick_hero(me, foe, cands) == "shadow"
    me.level, me.lives, me.money = 4, 3, 20
    assert pick_hero(me, foe, cands) == "necro"


def test_bot_pick_on_server_and_lab_is_allowed():
    """Бот (сервер, лаборатория) после гибели берёт героя из pick_candidates — партия не встаёт навсегда."""
    from duel.brain import pick_hero
    m = lives_match()
    for _ in range(2):                     # две гибели подряд: на второй раньше падал IndexError
        die(m, m.red)
        assert m.red.picking
        hero = pick_hero(m.red, m.blue, m.pick_candidates(m.red))
        m.step(DT, {"red": Command(pick=hero)})
        assert not m.red.picking and m.red.hero == hero


def test_death_pick_only_playable_roster():
    from duel.heroes import PLAYABLE_HEROES
    m = lives_match(); b = m.blue
    die(m, b)
    assert set(m.pick_candidates(b)) <= set(PLAYABLE_HEROES)


def test_default_match_has_one_life():
    m = Match(seed=1)
    assert m.lives == 1 and m.blue.lives == 1 and m.red.lives == 1


def test_life_provider_injection_can_grant_extra_lives():
    from duel.heroes import PLAYABLE_HEROES
    from duel.lives import LifeProvider
    m = Match(seed=1, hero_pool=PLAYABLE_HEROES, life_provider=LifeProvider(PLAYABLE_HEROES, 4))
    assert m.lives == 4 and m.blue.lives == 4
    m.blue.hp = 0
    m.step(DT)
    assert m.blue.picking and m.blue.lives == 3
