"""Консоль Godot-клиента (~): строку разбирает сервер (duel/server/console.py), действия — duel/testcmd.py."""
from duel.server import console
from duel.server.room import Room


def playing_room(bot=True):
    """Комната 1×1 в партии: человек на синем, на красном бот (или никого)."""
    room = Room(1, clock=lambda: 0.0, log=lambda t: None)
    room.seats["blue"].conn = object()
    if bot:
        room.set_seat_bot("red", True)
    room.phase = "play"
    return room


def test_give_money_mana_level_ammo():
    room = playing_room()
    blue, red = room.match.player("blue"), room.match.player("red")
    out = console.run(room, "blue", "/give lasso")
    assert "lasso" in str(out).lower() or "lasso" in out[0], out
    assert "lasso" in str(blue.inventory.__dict__)
    money = blue.money
    console.run(room, "blue", "/money 500")
    assert blue.money == money + 500
    console.run(room, "blue", "/mana bot 777")
    assert red.mana == 777 and red.max_mana >= 777
    console.run(room, "blue", "/level 5")
    assert blue.level == 5
    ammo = blue.ammo
    console.run(room, "blue", "/ammo")
    assert blue.ammo > ammo


def test_bot_mode_and_errors():
    room = playing_room()
    out = console.run(room, "blue", "/bot stop")
    assert room.bots["red"].mode == "stop", out
    assert "/nope" in console.run(room, "blue", "/nope")[0]
    assert console.run(room, "blue", "/money")[0].startswith("/money")      # без числа — подсказка
    assert len(console.run(room, "blue", "/help")) >= 2
    lines = console.run(room, "blue", "/items")
    text = " ".join(lines)
    assert "fire_lasso" in text and "bone_hands" in text and "storm_eagle" in text   # коды — из названий в игре
    assert "bone_cage" not in text and "napalm" not in text                         # ни внутренних, ни несуществующих


def test_without_bot_needs_own_room_or_test_mode():
    room = playing_room(bot=False)
    room.seats["red"].conn = object()                # второй человек — другое соединение, комната открыта
    room.open = True
    blue = room.match.player("blue")
    money = blue.money
    console.run(room, "blue", "/money 100")
    assert blue.money == money                       # тестовый режим выключен — не выполнилось
    console.run(room, "blue", "/test on")
    console.run(room, "blue", "/money 100")
    assert blue.money == money + 100
