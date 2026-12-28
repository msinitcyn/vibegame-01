"""Тестовые команды игры с ботом: /give, /bot — в тестовом режиме, разминке и по сети против бота."""
import pytest
import math

import pygame

from duel import config, i18n, testcmd
from duel.bot import Bot
from duel.i18n import set_lang
from duel.match import Match
from tests.test_network import Client, make_server, playing, wait


def test_find_item_by_code_and_name():
    set_lang("en")
    assert testcmd.find_item("lasso") == "lasso"
    assert testcmd.find_item("LASSO") == "lasso"           # часть названия, без учёта регистра
    assert testcmd.find_item("bone_hands") == testcmd.find_item("Bone Hands") == "bone_cage"   # код из /items
    assert testcmd.find_item("storm_eagle") == "hawk"
    assert testcmd.find_item("абракадабра") is None
    assert testcmd.find_item("") is None


def test_bot_modes_and_use():
    bot = Bot(1, forward=math.pi)
    bot.mode = "stop"
    assert bot.act() == ((0, 0), False, False, None, math.pi)
    bot.mode = "fire"
    move, fire, melee, slot, aim = bot.act()
    assert move == (0, 0) and fire and not melee and aim == math.pi
    bot.use_next = 2
    assert bot.act()[3] == 2 and bot.act()[3] is None         # ячейка — один раз
    bot.mode = "play"
    assert len(bot.act()) == 5


def test_run_gives_and_checks():
    m = Match(seed=1)
    bot = Bot(1)
    assert testcmd.run(m, bot, "blue", {"do": "give", "kind": "lasso"})
    assert "lasso" in m.blue.items
    assert testcmd.run(m, bot, "blue", {"do": "give", "kind": "beam", "to": "foe"})
    assert "beam" in m.red.items
    assert not testcmd.run(m, bot, "blue", {"do": "give", "kind": "nuke"})
    assert not testcmd.run(m, bot, "blue", {"do": "bot", "mode": "dance"})
    assert not testcmd.run(m, bot, "blue", {"do": "bot", "use": 7})
    assert testcmd.run(m, bot, "blue", {"do": "bot", "mode": "stop"}) and bot.mode == "stop"


def test_server_accepts_only_against_bot(monkeypatch):
    monkeypatch.setattr(config, "COUNTDOWN", 0.0)
    srv = make_server(bot=True)
    try:
        a = Client(srv)
        playing(srv, a)
        room = srv.room
        a.conn.send({"type": "test", "do": "give", "kind": "lasso", "to": "foe"})
        a.conn.send({"type": "test", "do": "bot", "mode": "stop"})
        wait(srv, lambda: room.bots["red"].mode == "stop", clients=(a,))
        assert "lasso" in room.match.red.items
        x, y = room.match.red.x, room.match.red.y
        for _ in range(30):
            a.cmd()
            srv.step()
        assert (room.match.red.x, room.match.red.y) == (x, y)       # бот стоит
    finally:
        srv.close()
    srv = make_server()
    try:
        a, b = Client(srv), Client(srv)
        playing(srv, a, b)
        a.conn.send({"type": "test", "do": "give", "kind": "lasso"})
        for _ in range(20):
            a.cmd()
            b.cmd()
            srv.step()
        assert "lasso" not in srv.room.match.player(a.you).items     # против человека — нет
    finally:
        srv.close()


def command(game, text):
    game.on_key(pygame.KSCAN_T)
    game.on_text("t" + text)
    game.on_key(pygame.KSCAN_RETURN)


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_local_test_mode_bot_and_commands(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=True)
    game.countdown = 0
    try:
        assert game.test_bot and game.player_label("red") == "Bot"
        command(game, "/give lasso")
        assert "lasso" in game.match.blue.items
        command(game, "/give beam bot")
        assert "beam" in game.match.red.items
        command(game, "/bot stop")
        assert game.test_bot.mode == "stop"
        red = game.match.red
        x, y = red.x, red.y
        game.held = {game.controls["red"].up}                         # клавиши красного не двигают бота
        for _ in range(30):
            game.update()
        assert (red.x, red.y) == (x, y)
        command(game, "/bot use 1")
        game.update()
        assert game.match.red.items[0] != "beam"                     # бот применил ячейку
        game.on_key(pygame.KSCAN_T)
        game.on_text("tпривет")
        game.on_key(pygame.KSCAN_RETURN)                             # обычный текст — только себе
        assert game.chat.lines[-1][:3] == ("blue", game.player_label("blue"), "привет")
        game.draw()
    finally:
        game.held = set()
        game.start()


def test_local_test_commands_always_on(game):
    """За одним компьютером тестовые команды работают всегда (чекбокса больше нет); чат по T — нет."""
    set_lang("en")
    game.chat.reset()
    game.on_key(pygame.KSCAN_T)                                      # два человека за одним компьютером: чата нет
    assert not game.chat.typing
    game.chat.command("give lasso")
    assert "lasso" in game.match.blue.items


def test_pick_in_test_mode_bot_row_by_click_and_keys(game):
    from tests.test_heroes import pick_lineup
    game.pads.pads = []
    game.open_pick(config.TEST_HP, bot=True)
    pick_lineup(game, "blue", ["frost", "water", "earth"], ready=False)
    assert game.state == "pick" and game.pick_ctl.session.sides["red"].bot
    pick_lineup(game, "red", ["fire"])                                # за бота — Огонь
    pick_lineup(game, "blue", [], ready=True)
    assert game.state == "play" and game.test_bot and game.match.red.hero == "fire"
    game.start()


def test_bot_stand_and_noshoot_flags():
    bot = Bot(3)
    testcmd.set_bot_mode(bot, "stand")
    testcmd.set_bot_mode(bot, "noshoot")
    acts = [bot.act() for _ in range(300)]
    assert all(a[0] == (0, 0) and not a[1] for a in acts)
    testcmd.set_bot_mode(bot, "walk")
    assert any(bot.act()[0] != (0, 0) for _ in range(300))
    assert not bot.shoot                                     # «не стреляет» осталось
    testcmd.set_bot_mode(bot, "play")
    assert bot.walk and bot.shoot


def test_drops_off():
    from duel.entities import Mob
    m = Match(seed=1)

    def kill():
        mob = Mob(500, 300, 3)
        mob.last_attacker = m.blue
        before = m.blue.money
        m.drop_money(mob)
        return m.blue.money - before
    assert testcmd.run(m, None, "blue", {"do": "drops", "on": False})
    assert kill() == 0                                       # мобы денег не дают
    testcmd.run(m, None, "blue", {"do": "drops", "on": True})
    assert kill() > 0 and not m.artifacts


def test_console_stays_open(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=True)
    game.countdown = 0
    try:
        game.on_key(pygame.KSCAN_GRAVE)
        game.on_text("ё")                                    # знак самой клавиши — не печатается
        assert game.chat.typing and game.chat.console and game.chat.text == ""
        game.on_text("/drops off")
        game.on_key(pygame.KSCAN_RETURN)
        assert game.chat.typing and not game.match.drops     # выполнено, консоль открыта
        game.on_text("/bot noshoot")
        game.on_key(pygame.KSCAN_RETURN)
        assert not game.test_bot.shoot
        assert [x[0] for x in game.chat.lines[-4:]] == ["cmd", "sys", "cmd", "sys"]
        game.on_key(pygame.KSCAN_PAGEUP)
        game.draw()
        game.on_key(pygame.KSCAN_GRAVE)
        assert not game.chat.typing and not game.chat.console
        game.on_key(pygame.KSCAN_T)                         # T — одна строка: после Enter закрыта
        game.on_text("t/bot shoot")
        game.on_key(pygame.KSCAN_RETURN)
        assert not game.chat.typing and game.test_bot.shoot
    finally:
        game.start()


def test_ammo_to_me_and_bot():
    m = Match(seed=1)
    a, b = m.blue.ammo, m.red.ammo
    assert testcmd.run(m, None, "blue", {"do": "ammo", "n": 50})
    assert testcmd.run(m, None, "blue", {"do": "ammo", "n": 7, "to": "foe"})
    assert (m.blue.ammo, m.red.ammo) == (a + 50, b + 7)
    assert not testcmd.run(m, None, "blue", {"do": "ammo", "n": 0})
    assert not testcmd.run(m, None, "blue", {"do": "ammo", "n": True})


def test_ammo_command(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=True)
    try:
        a, b = game.match.blue.ammo, game.match.red.ammo
        game.chat.command("ammo")
        game.chat.command("ammo 5 bot")
        game.chat.command("ammo много")
        assert game.match.blue.ammo == a + config.AMMO_PACK and game.match.red.ammo == b + 5
        assert "/ammo" in game.chat.lines[-1][2]
    finally:
        game.start()


def test_commands_work_while_paused(game):
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=True)
    game.countdown = 0
    try:
        game.on_key(pygame.KSCAN_ESCAPE)
        assert game.paused
        game.on_key(pygame.KSCAN_GRAVE)
        game.on_text("`/bot stop")
        game.on_key(pygame.KSCAN_RETURN)
        assert game.test_bot.mode == "stop" and game.paused          # выполнено, пауза стоит
        game.on_key(pygame.KSCAN_ESCAPE)                              # Esc закрывает консоль, не паузу
        assert not game.chat.typing and game.paused
    finally:
        game.paused = False
        game.start()


def test_pause_and_chat_keys_are_reassignable(game):
    from duel import keys
    custom = keys.assign({}, "blue", "item1", 0, pygame.KSCAN_T)    # T — под ячейку: чат получает «1»
    cur = keys.current(custom)
    assert cur["blue"]["item1"][0] == pygame.KSCAN_T and cur["common"]["chat"][0] == pygame.KSCAN_1
    custom = keys.assign(custom, "common", "pause", 0, pygame.KSCAN_O)
    game.settings["keys"] = custom
    game.apply_keys()
    try:
        game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=True)
        game.countdown = 0
        game.on_key(pygame.KSCAN_O)
        assert game.paused
        game.on_key(pygame.KSCAN_O)
        game.on_key(pygame.KSCAN_1)                                   # чат теперь на «1»
        assert game.chat.typing and not game.chat.console
        game.on_key(pygame.KSCAN_ESCAPE)
        game.on_key(pygame.KSCAN_P)                                   # P больше не пауза
        assert not game.paused
    finally:
        game.settings["keys"] = {}
        game.apply_keys()
        game.start()


def test_hp_command_sets_lives_for_me_or_bot():
    from duel import testcmd
    from duel.match import Match
    m = Match(seed=1)
    assert testcmd.run(m, None, "blue", {"do": "hp", "n": 1000, "to": "me"})
    assert m.blue.hp == m.blue.max_hp == 1000
    assert testcmd.run(m, None, "blue", {"do": "hp", "n": 50, "to": "foe"})
    assert m.red.hp == m.red.max_hp == 50
    assert not testcmd.run(m, None, "blue", {"do": "hp", "n": 0})
    assert not testcmd.run(m, None, "blue", {"do": "hp", "n": testcmd.HP_MAX_GIVE + 1})


def test_hp_chat_command_in_test_game(game):
    game.start(15, {"blue": "fire", "red": "frost"}, bot=True)
    game.restart()
    game.state = "play"
    game.chat.command("hp 1000")
    game.chat.command("hp 300 bot")
    assert game.match.blue.hp == 1000 and game.match.red.hp == 300


def test_local_bot_test_is_not_in_menu_but_pick_still_works(game):
    from duel.config import MAX_HP
    game.state = "menu"
    assert "test" not in game.menu
    game.open_pick(MAX_HP, bot=True)
    assert game.state == "pick" and game.pick_hp == MAX_HP


def test_console_opens_without_bots_and_test_commands_work(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=False)
    game.countdown = 0
    try:
        game.on_key(pygame.KSCAN_GRAVE)
        assert game.chat.typing and game.chat.console
        game.chat.command("give lasso")
        assert "lasso" in game.match.blue.items
        game.on_key(pygame.KSCAN_GRAVE)
        assert not game.chat.typing and not game.chat.console
    finally:
        game.start()


def test_console_test_commands_work_when_local_2v2_has_bots(game):
    set_lang("en")
    game.start(config.TEST_HP, mode="2v2")
    game.countdown = 0
    try:
        assert game.chat.has_bots()
        game.on_key(pygame.KSCAN_GRAVE)
        game.chat.command("give lasso")
        assert "lasso" in game.match.blue.items
    finally:
        game.on_key(pygame.KSCAN_ESCAPE)
        game.start()


def test_parse_targets_side_and_seat():
    pids = ["blue", "red", "blue2", "red2"]
    bots = {"blue2", "red2"}
    assert testcmd.parse_targets(["right", "first", "lasso"], pids, bots, "blue") == (["red"], ["lasso"])
    assert testcmd.parse_targets(["left", "second", "lasso"], pids, bots, "blue") == (["blue2"], ["lasso"])
    assert testcmd.parse_targets(["red2", "lasso"], pids, bots, "blue") == (["red2"], ["lasso"])
    assert testcmd.parse_targets(["all", "lasso"], pids, bots, "blue") == (pids, ["lasso"])
    assert testcmd.parse_targets(["bots", "lasso"], pids, bots, "blue") == (["blue2", "red2"], ["lasso"])
    assert testcmd.parse_targets(["lasso"], pids, bots, "blue") == (["blue"], ["lasso"])


def test_give_and_hp_to_any_human_in_2v2():
    m = Match(mode="2v2")
    assert testcmd.run(m, {}, "blue", {"do": "give", "kind": "lasso", "targets": ["red2"]})
    assert "lasso" in m.player("red2").items
    assert testcmd.run(m, {}, "blue", {"do": "hp", "n": 77, "targets": ["blue2", "red2"]})
    assert m.player("blue2").hp == m.player("red2").hp == 77


def test_test_mode_allows_commands_without_bots(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=False)
    game.countdown = 0
    try:
        game.chat.command("give right lasso")
        assert "lasso" in game.match.red.items
        game.chat.command("hp left 55")
        assert game.match.blue.hp == 55
        game.chat.command("ammo right 33")
        assert game.match.red.ammo >= 33
        game.chat.command("bot stop")                        # ботов нет
        assert game.chat.lines[-1][2] == i18n.t("cmd.bot_none")
    finally:
        game.start()


def test_test_mode_only_on_bots_for_bot_commands(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=True)
    game.countdown = 0
    try:
        game.test_mode = True
        game.chat.command("bot right stop")                  # right здесь человек? нет — красный бот
        assert game.test_bot.mode == "stop"
        game.chat.command("bot left stop")                   # человек
        assert game.chat.lines[-1][2] == i18n.t("cmd.bot_only")
    finally:
        game.start()


def test_console_history_up_and_down(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=False)
    game.countdown = 0
    try:
        game.test_mode = True
        game.chat.send("/give blue lasso")
        game.on_key(pygame.KSCAN_GRAVE)                      # открыть консоль
        assert game.chat.console
        game.on_key(pygame.KSCAN_UP)
        assert game.chat.text == "/give blue lasso"
        game.on_key(pygame.KSCAN_DOWN)
        assert game.chat.text == ""
        game.on_key(pygame.KSCAN_ESCAPE)
    finally:
        game.start()


def test_server_test_mode_allows_human_targets(monkeypatch):
    monkeypatch.setattr(config, "COUNTDOWN", 0.0)
    srv = make_server()
    try:
        a, b = Client(srv), Client(srv)
        playing(srv, a, b)
        a.conn.send({"type": "test", "do": "give", "kind": "lasso", "targets": [b.you]})
        for _ in range(20):
            a.cmd()
            b.cmd()
            srv.step()
        assert "lasso" not in srv.room.match.player(b.you).items
        a.conn.send({"type": "test_mode", "on": True})
        wait(srv, lambda: srv.room.test_mode, clients=(a, b))
        a.conn.send({"type": "test", "do": "give", "kind": "lasso", "targets": [b.you]})
        wait(srv, lambda: "lasso" in srv.room.match.player(b.you).items, clients=(a, b))
    finally:
        srv.close()


def test_local_pick_has_no_test_mode_checkbox(game):
    game.open_pick(config.TEST_HP)
    game.hits = []
    game.draw_pick()
    assert not [h for h in game.hits if h[0].h == 14 and h[0].w >= 130]
    assert game.chat.test_mode_on()


def test_console_gives_new_water_items_and_money(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "water", "red": "fire"}, bot=False)
    game.countdown = 0
    try:
        game.test_mode = True
        for kind in ("watertrio", "avatar", "evasion", "foe_slow"):
            game.chat.command(f"give {kind}")
            assert kind in game.match.blue.items or kind in game.match.blue.queue
        blue, red = game.match.blue.money, game.match.red.money       # стартовые деньги
        game.chat.command("money 250")
        assert game.match.blue.money == blue + 250
        game.chat.command("money right first 100")
        assert game.match.red.money == red + 100
    finally:
        game.start()


def test_console_scrolls_by_wheel_and_home_end(game):
    set_lang("en")
    game.start(config.TEST_HP, {"blue": "fire", "red": "frost"}, bot=True)
    game.countdown = 0
    try:
        for i in range(30):
            game.chat.system(f"line {i}")
        assert not game.chat.wheel(1)                      # консоль закрыта — колесо не её
        game.on_key(pygame.KSCAN_GRAVE)
        game.on_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1))
        assert game.chat.console_scroll == 3
        game.chat.wheel(-1)
        assert game.chat.console_scroll == 0
        game.chat.wheel(-5)
        assert game.chat.console_scroll == 0                        # дальше последней строки — некуда
        game.on_key(pygame.KSCAN_HOME)
        assert game.chat.console_scroll == len(game.chat.lines) - 1
        game.draw()
        game.on_key(pygame.KSCAN_END)
        assert game.chat.console_scroll == 0
        game.on_key(pygame.KSCAN_ESCAPE)
    finally:
        game.start()


def test_console_wraps_long_lines():
    from duel.client_chat import wrap_text
    pygame.font.init()
    font = pygame.font.Font(None, 20)
    text = "word " * 60 + "x" * 300
    rows = wrap_text(font, text.strip(), 200)
    assert len(rows) > 3 and all(font.size(r)[0] <= 200 for r in rows)
    assert "".join(rows).replace(" ", "") == text.replace(" ", "")
    assert wrap_text(font, "", 200) == [""]
