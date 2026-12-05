"""Модель выбора героев (duel/pick): этапы, снять выбор, исключение, бот, пул, сеть."""
from duel.config import HEROES
from duel.heroes import HERO_FACTION, PLAYABLE_HEROES
from duel.pick import ADVANCE, BACK, PREVIEW, PickSession, make_session


def local(**kw):
    s = make_session("local", **kw)
    s.set_roles({"blue": {"local"}, "red": {"local"}})
    return s


def net(bots=()):
    s = make_session("net")
    s.set_roles({"blue": {"blue"}, "red": {"red"}}, bots)
    return s


def test_local_one_button_ready_and_undo():
    s = local()
    s.act("local", "blue", PREVIEW, "frost")
    assert s.actions("local", "blue") == [(ADVANCE, "pick.do.ready")]
    assert s.act("local", "blue", ADVANCE)
    assert s.held("blue") == "frost" and not s.done()
    assert s.actions("local", "blue") == [(BACK, "pick.undo.ready")]
    assert s.act("local", "blue", BACK)                       # передумал
    assert s.held("blue") is None and s.sides["blue"].preview == "frost"
    s.act("local", "blue", PREVIEW, "dark")
    s.act("local", "blue", ADVANCE)
    s.act("local", "red", PREVIEW, "fire")
    s.act("local", "red", ADVANCE)
    assert s.done() and s.finish() == {"blue": "dark", "red": "fire"}


def test_net_lock_then_ready():
    s = net()
    s.act("blue", "blue", PREVIEW, "wind")
    assert [a for a, _ in s.actions("blue", "blue")] == [ADVANCE]
    s.act("blue", "blue", ADVANCE)                            # забил
    assert s.actions("blue", "blue") == [(ADVANCE, "pick.do.ready"), (BACK, "pick.undo.lock")]
    assert "wind" in s.blocked("red")
    s.act("blue", "blue", ADVANCE)                            # готов
    assert s.actions("blue", "blue") == [(BACK, "pick.undo.ready")]
    s.act("blue", "blue", BACK)
    s.act("blue", "blue", BACK)                               # снял «Забил» — герой снова свободен
    assert "wind" not in s.blocked("red")


def test_cannot_take_blocked_or_act_for_others():
    s = net()
    s.act("blue", "blue", PREVIEW, "fire")
    s.act("blue", "blue", ADVANCE)
    s.act("red", "red", PREVIEW, "fire")
    assert s.actions("red", "red") == [] and not s.act("red", "red", ADVANCE)
    assert not s.act("red", "blue", BACK)                     # чужая сторона
    assert not s.act("blue", "blue", PREVIEW, "dark")         # забил — не листает


def test_faction_exclusion_in_full_pool():
    s = local(pool="all")
    fire = [h for h in HEROES if HERO_FACTION[h] == "fire"]
    s.act("local", "blue", PREVIEW, fire[0])
    s.act("local", "blue", ADVANCE)
    assert set(fire) <= s.blocked("red")
    assert len(s.pool) == len(HEROES)


def test_bot_side_ready_and_free_unless_chosen():
    s = net(bots=("red",))
    s.set_roles({"blue": {"blue"}, "red": {"blue"}}, ("red",))   # 1×1: за бота выбирает соперник
    assert s.blocked("blue") == set()                         # бот ничего не держит
    s.act("blue", "red", PREVIEW, "wind")
    assert s.actions("blue", "red") == [(ADVANCE, "pick.do.bot")]
    s.act("blue", "red", ADVANCE)
    assert "wind" in s.blocked("blue")
    s.act("blue", "red", BACK)
    assert "wind" not in s.blocked("blue")
    s.act("blue", "blue", PREVIEW, "wind")
    s.act("blue", "blue", ADVANCE)
    s.act("blue", "blue", ADVANCE)
    assert s.done()
    heroes = s.finish()
    assert heroes["blue"] == "wind" and HERO_FACTION[heroes["red"]] != "air"


def test_roles_change_resets_side():
    s = local()
    s.act("local", "red", ADVANCE)
    s.set_roles({"blue": {"local"}, "red": {"local"}}, ("red",))
    assert s.sides["red"].bot and s.held("red") is None


def test_dict_roundtrip():
    s = net(bots=("red",))
    s.act("blue", "blue", PREVIEW, "earth")
    s.act("blue", "blue", ADVANCE)
    t = PickSession.from_dict(s.to_dict())
    assert t.to_dict() == s.to_dict() and t.held("blue") == "earth" and t.pool == PLAYABLE_HEROES
