"""Кодек команд: сеть и повтор кодируют одно и то же, старый формат повтора читается."""
from dataclasses import dataclass

import pytest

from duel import replay, wire
from duel.commands import REACH_FAR, Command
from duel.match import STEP, Match
from duel.snapshot import snapshot


FULL = Command(move=(-1, 1), fire=True, melee=True, use_slot=2, aim=1.234, reach=456.0,
               buy="shield", pick="fire", swap=(0, 3))


def test_roundtrip_all_fields():
    row = wire.encode_command(FULL)
    assert row["slot"] == 2 and "use_slot" not in row          # имя поля сети сохранено
    assert row["move"] == [-1, 1] and row["swap"] == [0, 3]
    assert wire.decode_command(row) == FULL


def test_missing_fields_are_defaults():
    assert wire.decode_command({"move": [1, 0]}) == Command(move=(1, 0))
    assert wire.decode_command({"move": [1, 0], "slot": 3}) == Command(move=(1, 0), use_slot=3)
    assert wire.decode_command({"move": [1, 0], "pick": "fire"}) == Command(move=(1, 0), pick="fire")


def test_unknown_field_is_ignored():
    assert wire.decode_command({"move": [0, 1], "nope": 1, "extra": {"a": 1}}) == Command(move=(0, 1))


@pytest.mark.parametrize("data, expected", [
    ({"move": "ab"}, Command()),
    ({"move": [1, 2, 3]}, Command()),
    ({"move": ["x", "y"]}, Command()),
    ({"move": [float("inf"), 0]}, Command()),
    ({"move": [10 ** 400, 0]}, Command()),                    # огромный int не должен ронять разбор
    ({"move": [5, -9]}, Command(move=(1, -1))),               # прежнее сведение к знаку
    ({"slot": True}, Command()),
    ({"slot": 7}, Command()),
    ({"aim": "x"}, Command()),
    ({"aim": True}, Command()),
    ({"aim": float("nan")}, Command()),
    ({"reach": True}, Command()),
    ({"reach": -5}, Command(reach=0.0)),
    ({"reach": 1e12}, Command(reach=REACH_FAR)),
    ({"pick": "nope"}, Command()),
    ({"pick": ["fire"]}, Command()),
    ({"swap": [1, 1]}, Command()),
    ({"swap": [0, 4]}, Command()),
    ({"swap": [0, True]}, Command()),
    ({"swap": [0, 3, 1]}, Command()),
    ({"buy": 42}, Command()),
])
def test_bad_values_are_dropped(data, expected):
    assert wire.decode_command(data) == expected


def test_fire_and_melee_keep_old_truthiness():
    # Прежний room.py делал bool(msg.get("fire")): кривое, но истинное значение стреляло.
    assert wire.decode_command({"fire": "x", "melee": 1}).fire is True
    assert wire.decode_command({"fire": "x", "melee": 1}).melee is True


def test_long_buy_is_truncated():
    assert wire.decode_command({"buy": "x" * 40}).buy == "x" * wire.BUY_MAX
    assert wire.decode_buy("y" * 40) == "y" * wire.BUY_MAX
    assert wire.decode_buy(5) is None and wire.decode_buy(None) is None


def test_base_merges_like_room_pending():
    base = Command(move=(1, 0), fire=True, melee=True, use_slot=1, aim=2.0, reach=10.0,
                   buy="shield", pick="fire", swap=(0, 1))
    c = wire.decode_command({"move": [0, -1], "aim": "x", "slot": True, "swap": [2, 2]}, base)
    assert c.move == (0, -1)                       # движение приходит каждым сообщением
    assert (c.fire, c.melee) == (True, True)       # нажатия накапливаются
    assert c.aim == 2.0 and c.use_slot == 1        # битые поля не затирают прежние
    assert c.swap == (0, 1) and c.buy == "shield" and c.pick == "fire"
    assert c.reach == 10.0


def test_base_move_resets_when_message_has_no_move():
    c = wire.decode_command({"fire": False}, base=Command(move=(1, 1), aim=3.0))
    assert c.move == (0, 0) and c.aim == 3.0


def test_network_fields_exclude_buy_but_keep_the_rest():
    row = wire.encode_command(FULL, wire.NETWORK_FIELDS)
    assert "buy" not in row and row["slot"] == 2
    assert wire.decode_command({"buy": "shield"}, only=wire.NETWORK_FIELDS).buy is None
    assert wire.encode_command(FULL, ("move", "fire")) == {"move": [-1, 1], "fire": True}


def test_only_keeps_base_fields_outside_the_channel():
    # Покупка пришла отдельным сообщением; следующий cmd не должен её стереть.
    base = Command(buy="shield", move=(1, 0))
    c = wire.decode_command({"move": [0, 1]}, base, only=wire.NETWORK_FIELDS)
    assert c.buy == "shield" and c.move == (0, 1)


def test_command_from_bot_args_uses_field_names():
    c = wire.command_from_args(((0, 1), True, False, 2, 1.5, 10.0, "shield"))
    assert c == Command(move=(0, 1), fire=True, melee=False, use_slot=2, aim=1.5,
                        reach=10.0, buy="shield")
    # Короткий кортеж обычного Bot (без reach/buy) — остальные поля по умолчанию.
    assert wire.command_from_args(((1, 0), False, False, None, 1.0)) == Command(move=(1, 0), aim=1.0)


def test_new_command_field_needs_no_consumer_edits(monkeypatch):
    @dataclass
    class ExtendedCommand(Command):
        extra: str = None

    monkeypatch.setattr(wire, "COMMAND_CLASS", ExtendedCommand)
    c = ExtendedCommand(move=(1, 0), extra="x")
    row = wire.encode_command(c)
    assert row["extra"] == "x"                     # encode видит поле через dataclass
    assert replay.pack(c)["extra"] == "x"          # реплей не правился
    back = replay.unpack(row)                      # decode и replay не правились
    assert isinstance(back, ExtendedCommand)
    assert back.extra == "x" and back.move == (1, 0)


def test_replay_format_two_and_legacy_rows():
    assert replay.FORMAT == 2
    assert isinstance(replay.pack(Command()), dict)
    assert replay.unpack(replay.pack(FULL)) == FULL

    base = {"move": [1, -1], "fire": False, "melee": False, "slot": None, "aim": None}
    expected = [
        (5, Command(move=(1, -1))),
        (6, Command(move=(1, -1), reach=100.0)),
        (7, Command(move=(1, -1), reach=100.0, buy="shield")),
        (8, Command(move=(1, -1), reach=100.0, buy="shield", pick="fire")),
        (9, Command(move=(1, -1), reach=100.0, buy="shield", pick="fire", swap=(0, 3))),
    ]
    for length, want in expected:
        row = [base["move"], base["fire"], base["melee"], base["slot"], base["aim"],
               100.0, "shield", "fire", [0, 3]][:length]
        assert replay.unpack(row) == want, length


def test_legacy_replay_plays_the_same_match():
    data = {"format": 1, "seed": 3, "hp": 10, "heroes": {"blue": "fire", "red": "frost"},
            "length": 2,
            "ticks": [[0, {"blue": [[1, 0], False, False, None, None],
                            "red": [[-1, 0], False, False, None, None]}]],
            "actions": []}
    player = replay.Player(data)
    expected = Match(10, 3, {"blue": "fire", "red": "frost"})
    for _ in range(2):
        expected.step(STEP, {"blue": Command(move=(1, 0)), "red": Command(move=(-1, 0))})
        player.step()
    assert snapshot(player.match)["players"] == snapshot(expected)["players"]


def test_press_survives_later_messages_until_tick():
    """Клиент шлёт команду каждый кадр: клик (fire true), потом кадры с false — до такта выстрел не теряется."""
    from duel.commands import Command
    from duel.wire import decode_command
    c = decode_command({"type": "cmd", "fire": True, "melee": False, "move": [1, 0]}, Command())
    for _ in range(3):
        c = decode_command({"type": "cmd", "fire": False, "melee": False, "move": [0, 1]}, c)
    assert c.fire is True and c.melee is False and c.move == (0, 1)


def test_summon_orders_one_or_several():
    """Приказ призванным — один ([x, y[, кому]]) или до трёх разом (выделение рамкой), по одному на группу."""
    dec = lambda v: wire.decode_command({"summon_to": v}).summon_to                     # noqa: E731
    assert dec([10, 20]) == (10.0, 20.0)
    assert dec([10, 20, 1]) == (10.0, 20.0, 1)
    assert dec([[10, 20], [10, 20, 1], [10, 20, 2]]) == ((10.0, 20.0), (10.0, 20.0, 1), (10.0, 20.0, 2))
    assert dec([[10, 20, 1], [5, 5, 1]]) is None                 # одной группе — два приказа: не принимаем
    assert dec([[10, 20], [1, 2], [3, 4], [5, 6]]) is None
    assert dec([[10, "x"]]) is None


def test_several_summon_orders_reach_hawk_and_zombies():
    m = Match(None, 7, {"blue": "wind", "red": "fire"})
    blue = m.player("blue")
    while not any(x.alive for x in m.mobs):          # дождаться первых мобов
        m.step(STEP, {})
    m.use_hawk(blue, m.player("red"))
    mob = next(x for x in m.mobs if x.alive)
    mob.zombie_of, mob.zombie_life, mob.order = blue, 30.0, None
    m.step(STEP, {"blue": Command(summon_to=((300.0, 300.0), (320.0, 310.0, 1)))})
    hawk = next(s for s in m.summons if s.kind == "hawk" and s.owner is blue)
    assert hawk.dest == (300.0, 300.0)
    assert mob.order is not None and mob.order[0] == "hold"

