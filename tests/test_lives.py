"""Партия 1×1 на фракции: выбор героя следующей фракции после гибели, распродажа, повтор."""
from duel import config
from duel.commands import Command
from duel.match import Match
from duel.replay import Recorder
from tests.conftest import DT


def die(m, p):
    p.hp = 0
    m.step(DT)


def run(m, seconds, commands=None):
    for _ in range(round(seconds / DT)):
        m.step(DT, commands or {})


def lives_match():
    return Match(seed=3, lives=3, heroes={"blue": "frost", "red": "fire"},
                 factions={"blue": ("frost", "dark", "light"), "red": ("fire", "water", "earth")})


def test_death_with_lives_opens_pick_and_sells():
    m = lives_match(); r = m.red
    r.money, r.items[0], r.gear = 5, "triple", ["boots"]
    die(m, r)
    assert r.lives == 2 and r.picking and not m.winner
    gain = int(config.ITEM_PRICES["triple"] * config.SELL_SHARE) + int(config.ITEM_PRICES["boots"] * config.SELL_SHARE)
    assert r.money == 5 + gain + config.DEATH_BONUS and r.items == [None] * len(r.items) and r.gear == []
    run(m, config.DEATH_TIME + config.RESPAWN_PICK_TIME + 0.1)
    assert r.dead_at is None and r.hero == "frost" and r.hp == r.max_hp


def test_pick_after_death_and_wrong_faction():
    m = lives_match(); r = m.red
    die(m, r)
    m.step(config.DEATH_TIME + 0.1, {"red": Command(pick="fire")})   # не из Воды
    assert r.hero == "fire" and r.picking
    m.step(DT, {"red": Command(pick="tide")})
    m.step(DT)
    assert r.hero == "tide" and not r.picking


def test_default_after_timeout():
    m = lives_match(); r = m.red
    die(m, r)
    run(m, config.DEATH_TIME + config.RESPAWN_PICK_TIME + 0.1)
    assert r.hero == "frost" and not r.picking


def test_level_stays_and_last_life_loses():
    m = lives_match(); b = m.blue
    m.gain_xp(b, config.XP_LEVELS[2])
    die(m, b)
    run(m, config.DEATH_TIME + config.RESPAWN_PICK_TIME + 0.1)
    assert b.hero == "dark" and b.level == 3
    for _ in range(2):
        die(m, b)
        run(m, config.DEATH_TIME + config.RESPAWN_PICK_TIME + 0.1)
    assert m.winner is m.red and b.lives == 0


def test_one_life_is_classic():
    m = Match(seed=3)
    die(m, m.blue)
    run(m, config.DEATH_TIME + config.RESPAWN_PICK_TIME + 0.1)
    assert m.winner is m.red


def test_replay_keeps_factions_and_lives():
    m = lives_match()
    head = Recorder(m, "local").head
    assert head["lives"] == 3 and head["heroes"]["blue"] == "frost"
    assert head["factions"]["blue"] == ["frost", "dark", "light"]


def test_pick_screen_draft_and_first_hero(game):
    from tests.test_heroes import open_pick, pick_lineup
    open_pick(game)
    pick_lineup(game, "blue", ["frost", "water", "earth"], ready=False)
    pick_lineup(game, "red", ["fire", "dark", "light"])
    game.pick_ready("blue")
    assert game.state == "play"
    assert game.match.blue.factions[0] == "water"
    assert game.match.blue.hero == "frost"
    game.draw()


def test_field_pick_input_and_timer(game):
    game.start(heroes={"blue": "frost", "red": "fire"}, lives=3,
               factions={"blue": ("frost", "dark", "light"), "red": ("fire", "water", "earth")})
    m = game.match
    m.blue.hp = 0
    m.step(DT, {})
    game.refresh_snap()
    assert game.pick_field_candidates("blue")
    c = game.controls["blue"]
    game.on_key(c.right[0])
    game.on_key(c.fire[0])
    game.update(DT)
    assert m.blue.picking
    m.blue.pick_until = m.match_time - 1
    m.blue.respawn_at = m.match_time - 1
    game.update(DT)
    assert m.blue.hero == "shadow"


def test_snapshot_has_factions_but_not_next_hero():
    m = lives_match(); r = m.red
    die(m, r)
    r.next_hero = "tide"
    from duel.snapshot import snapshot
    p = next(q for q in snapshot(m)["players"] if q["id"] == "red")
    assert p["picking"] and p["factions"] == ["fire", "water", "earth"]
    assert "next_hero" not in p and "lineup" not in p


def test_draft_order_and_back(game):
    from tests.test_heroes import open_pick
    open_pick(game)
    order = game.draft_order
    assert order == "ABBAAB"
    sides = []
    for _ in range(2):
        side = game.draft_side()
        sides.append(side)
        game.pick_set_faction(side, next(f for f in __import__("duel.heroes", fromlist=["FACTIONS"]).FACTIONS
                                        if f not in game.draft_taken))
        game.pick_enter(side)
    assert sides[0] == game.draft_first and sides[1] != sides[0]
    assert game.pick_back(sides[1]) is None


def test_bot_pick_by_timing():
    from types import SimpleNamespace
    from duel.brain import pick_hero
    me = SimpleNamespace(level=1, lives=3, money=0)
    foe = SimpleNamespace(level=3, lives=3, money=10)
    cands = ["dark", "shadow", "necro", "witch"]
    assert pick_hero(me, foe, cands) == "shadow"       # shadow — early
    me.level, me.lives, me.money = 4, 3, 20
    assert pick_hero(me, foe, cands) == "necro"        # necro — carry


def test_field_pick_mouse_card(game):
    game.start(heroes={"blue": "frost", "red": "fire"}, lives=3,
               factions={"blue": ("frost", "dark", "light"), "red": ("fire", "water", "earth")})
    m = game.match
    m.blue.hp = 0
    m.step(DT, {})
    game.refresh_snap()
    game.draw()
    cards = game.pick_field_rects["blue"]
    game.on_mouse_button(1, cards[1][0].center)
    assert game.pending["blue"].pick == cards[1][1]
