"""Партия 1×1 на жизни: тройка героев по порядку, распродажа при гибели, итог — без жизней."""
from duel import config
from duel.match import Match
from duel.replay import Recorder
from tests.conftest import DT


def die(m, p):
    p.hp = 0
    m.step(DT)


def run(m, seconds):
    for _ in range(round(seconds / DT)):
        m.step(DT)


def lives_match():
    return Match(seed=3, heroes={"blue": ["frost", "water", "earth"], "red": ["fire", "dark", "light"]}, lives=3)


def test_death_with_lives_brings_next_hero():
    m = lives_match()
    r = m.red
    r.money, r.items[0], r.gear = 5, "triple", ["boots"]
    die(m, r)
    assert r.lives == 2 and not m.winner
    gain = int(config.ITEM_PRICES["triple"] * config.SELL_SHARE) + int(config.ITEM_PRICES["boots"] * config.SELL_SHARE)
    assert r.money == 5 + gain + config.DEATH_BONUS and r.items == [None] * len(r.items) and r.gear == []
    run(m, config.DEATH_TIME + 0.1)
    assert r.dead_at is None and r.hero == "dark" and r.hp == r.max_hp == config.MAX_HP


def test_level_stays_with_player():
    m = lives_match()
    b = m.blue
    m.gain_xp(b, config.XP_LEVELS[2])
    die(m, b)
    run(m, config.DEATH_TIME + 0.1)
    assert b.hero == "water" and b.level == 3 and b.max_hp == config.MAX_HP + 2 * config.GROWTH["hp"]


def test_last_life_loses():
    m = lives_match()
    for _ in range(3):
        die(m, m.blue)
        run(m, config.DEATH_TIME + 0.1)
    assert m.winner is m.red and m.blue.lives == 0


def test_one_life_is_classic():
    m = Match(seed=3)
    die(m, m.blue)
    run(m, config.DEATH_TIME + 0.1)
    assert m.winner is m.red


def test_replay_keeps_lineups_and_lives():
    m = lives_match()
    head = Recorder(m, "local").head
    assert head["lives"] == 3 and head["heroes"]["blue"] == ["frost", "water", "earth"] and head["hp"] is None


def test_pick_screen_takes_three_in_order(game):
    from tests.test_heroes import open_pick, pick_lineup
    open_pick(game)
    pick_lineup(game, "blue", ["frost", "water", "earth"], ready=False)
    assert game.pick["blue"]["ok"] and len(game.pick["blue"]["lineup"]) == 3
    game.pick_confirm("blue", False)
    assert not game.pick["blue"]["ok"] and len(game.pick["blue"]["lineup"]) == 2
    game.pick_set_hero("blue", "earth")
    game.pick["blue"]["stage"] = 2
    game.pick_confirm("blue", True)
    blue = list(game.pick["blue"]["lineup"])
    pick_lineup(game, "red", ["fire", "dark", "light"], ready=False)
    red = game.pick["red"]["lineup"]
    assert not set(blue) & set(red)
    game.pick_ready("blue")
    game.pick_ready("red")
    assert game.state == "play" and game.match.blue.lineup == blue and game.match.red.lineup == red
    assert game.match.lives == 3
    game.draw()
