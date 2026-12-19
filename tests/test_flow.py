"""Жизненный цикл партии отдельно от симуляции: гибель, «Из пепла», выбор, новая жизнь, итог.

Тесты без pygame и без окна: только `Match`/`MatchFlow` и команда такта.
"""
from duel import config
from duel.commands import Command
from duel.heroes import PLAYABLE_HEROES
from duel.lives import LifeProvider
from duel.match import Match
from tests.conftest import DT, step


def die(m, p):
    p.hp = 0
    return m.step(DT)


def lives_match(lives=3):
    return Match(seed=3, lives=lives, heroes={"blue": "frost", "red": "fire"})


def events_of(events, kind):
    return [tuple(e[:2]) for e in events if e[0] == kind]


def test_flow_owns_match_and_life_provider():
    m = Match(seed=3)
    assert m.flow.match is m
    assert m.flow.life_provider is m.life_provider
    assert not m.flow.is_waiting() and m.flow.waiting_players() == []


def test_one_life_death_and_winner_after_animation():
    m = Match(seed=3)
    m.blue.hp = 0
    events = m.step(DT)
    assert ("dead", "blue") in events_of(events, "dead")
    assert m.blue.lives == 0 and m.blue.dead_at is not None
    assert not m.flow.is_picking(m.blue) and not m.flow.is_waiting()
    assert m.winner is None
    step(m, config.DEATH_TIME + 0.2)
    assert m.winner is m.red


def test_n_lives_pause_then_pick_starts_new_life():
    m = lives_match(3)
    b = m.blue
    die(m, b)
    assert b.lives == 2 and b.picking and b.next_hero is None
    assert m.flow.is_picking(b) and m.flow.is_waiting()
    assert m.flow.pick_candidates(b) == m.pick_candidates(b)
    t = m.match_time
    step(m, 1.0)
    assert m.match_time == t                       # пауза, пока выбирают
    hero = m.flow.pick_candidates(b)[0]
    m.step(DT, {"blue": Command(pick=hero)})
    assert b.hero == hero and not b.picking and b.dead_at is None
    assert b.hp == b.max_hp and not m.flow.is_waiting()


def test_flow_pick_accepts_only_allowed_hero():
    m = lives_match(3)
    b = m.blue
    die(m, b)
    assert b.hero not in m.flow.pick_candidates(b)       # только что погибший герой запрещён
    assert not m.flow.pick(b, b.hero)
    assert b.picking and b.next_hero is None
    hero = m.flow.pick_candidates(b)[0]
    assert m.flow.pick(b, hero)
    assert b.hero == hero and not b.picking


def test_invalid_pick_keeps_party_paused():
    m = lives_match(3)
    b = m.blue
    die(m, b)
    t = m.match_time
    m.step(DT, {"blue": Command(pick=b.hero)})
    assert b.picking and b.next_hero is None and m.flow.is_waiting()
    assert m.match_time == t


def test_ash_prevents_death_and_keeps_lives():
    m = Match(seed=3)
    b = m.blue
    b.ash_until = m.match_time + config.ASH_TIME
    b.hp = 0
    b.mana = 0
    events = m.step(DT)
    assert ("ash", "blue") in events_of(events, "ash")
    assert b.dead_at is None and b.lives == 1 and not b.picking
    assert b.ash_until == 0.0
    assert b.hp == max(1, int(b.max_hp * config.ASH_HP_SHARE))
    assert b.mana >= b.max_mana * config.ASH_MANA_SHARE - 1e-6     # встал с маной: есть чем отбиваться


def test_no_draw_when_both_die_last_lives():
    """Погибли оба в один такт — ничьих нет: побеждает тот, у кого больше опыта."""
    m = Match(seed=3)
    m.red.xp = 5
    m.blue.hp = m.red.hp = 0
    m.step(DT)
    assert m.blue.dead_at is not None and m.red.dead_at is not None
    step(m, config.DEATH_TIME + 0.2)
    assert m.winner is m.red


def test_2v2_uses_flow_respawns_and_team_winner():
    m = Match(seed=2, mode="2v2")
    assert not m.flow.is_waiting()                 # героя в 2×2 не выбирают
    r = m.player("red")
    r.hp = 0
    m.step(DT)
    assert r.dead_at is not None and r.lives == 1
    assert m.team_lives["red"] == config.TEAM_LIVES - 1
    for _ in range(int(config.RESPAWN_TIME / DT) + 2):
        m.step(DT)
    assert r.dead_at is None and r.hp == r.max_hp and r.x == r.start_x
    m.team_lives["red"] = 0
    for p in m.team("red"):
        p.hp = 0
    for _ in range(int((config.DEATH_TIME + 1) / DT)):
        m.step(DT)
        if m.winner:
            break
    assert m.winner == "blue"


def test_flow_uses_injected_life_provider():
    m = Match(seed=1, hero_pool=PLAYABLE_HEROES, life_provider=LifeProvider(PLAYABLE_HEROES, 4))
    assert m.flow.life_provider is m.life_provider
    m.blue.hp = 0
    m.step(DT)
    assert m.flow.is_waiting() and m.blue.lives == 3
