"""Четыре героя: выбор за одним компьютером, вид по герою, правила одинаковые."""
import pygame

from duel import i18n
from duel.config import HERO_COLOR, HEROES, MAX_HP, TEST_HP, WIDTH
from duel.match import Match
from duel.snapshot import snapshot
from tests.conftest import FakePad


def open_pick(game, hp=MAX_HP):
    game.heroes = None
    game.open_pick(hp)
    assert game.state == "pick"


def pick_lineup(game, pid, heroes, ready=True):
    """Тестовый помощник: взять стороне героя (первого из списка) и при необходимости нажать «Готов»."""
    if heroes:
        game.pick_set_hero(pid, heroes[0])
        game.pick[pid]["stage"] = 2
        game.pick_confirm(pid, True)
    if ready:
        game.pick_ready(pid)


def test_pick_with_gamepads(game):
    from tests.test_heroes import pick_lineup
    game.pads.pads = [(100, FakePad()), (101, FakePad())]
    open_pick(game, TEST_HP)
    pick_lineup(game, "blue", ["frost"])
    pick_lineup(game, "red", ["fire"])
    assert game.state == "play" and game.match.blue.hp == TEST_HP


def test_last_choice_remembered_and_restart_keeps_heroes(game):
    game.start(heroes={"blue": "dark", "red": "earth"})
    game.restart()
    assert game.match.blue.hero == "dark"
    game.open_pick(MAX_HP)
    assert game.pick["blue"]["hero"] == "dark" and game.pick["red"]["hero"] == "earth"


def test_hero_in_snapshot_and_colors(game):
    m = Match(seed=1, heroes={"blue": "nature", "red": "dark"})
    snap = snapshot(m)
    assert [p["hero"] for p in snap["players"]] == ["nature", "dark"]
    game.start(heroes={"blue": "nature", "red": "dark"})
    assert game.side_color("blue") == HERO_COLOR["nature"] and game.side_color("red") == HERO_COLOR["dark"]


def test_land_background_follows_heroes(game):
    """Земля — по фракции: у шести фракций шесть разных фонов."""
    from duel.heroes import HERO_FACTION
    seen = {}
    for left in HEROES:
        right = "fire" if left != "fire" else "frost"
        game.start(heroes={"blue": left, "red": right})
        bg = game.field_background()
        seen[HERO_FACTION[left]] = tuple(bg.get_at((150, 300)))[:3]
    assert len(set(seen.values())) == 6


def test_heroes_do_not_change_rules():
    """Одно зерно и одни команды — та же партия при любых героях."""
    from tools.fingerprint import digest
    a = Match(seed=5, heroes={"blue": "dark", "red": "nature"})
    b = Match(seed=5)
    for _ in range(600):
        a.step(1 / 60)
        b.step(1 / 60)
    assert digest(a) == digest(b)


def stick(game, iid, value):
    """Событие левого стика по горизонтали -> условная кнопка, как в цикле игры."""
    from types import SimpleNamespace
    e = SimpleNamespace(instance_id=iid, axis=pygame.CONTROLLER_AXIS_LEFTX, value=value)
    btn = game.pads.axis_event(e)
    if btn:
        game.on_pad(iid, btn)


def test_pick_with_left_stick(game):
    game.pads.pads = [(100, FakePad()), (101, FakePad())]
    open_pick(game)
    stick(game, 100, 32000)                     # левый: фракция Вода -> Тьма
    assert game.pick["blue"]["faction"] == "dark"
    stick(game, 100, 0)
    game.pick["blue"]["stage"] = 1
    stick(game, 100, 32000)                     # следующий герой ряда
    assert game.pick["blue"]["preview"] == "earth"
    game.draw_pick()


def test_one_pad_moves_right_row(game):
    game.pads.pads = [(100, FakePad())]
    open_pick(game)
    before = game.pick["red"]["preview"]
    stick(game, 100, 32000)
    assert game.pick["red"]["preview"] != before
    game.draw_pick()


def test_hud_name_in_hero_color_with_pads(game):
    """Подпись игрока — цветом героя, даже когда у него геймпад (цвет кнопки не перебивает)."""
    from duel.config import HERO_COLOR
    shown = []
    real = game.app.font.render

    class Spy:
        def render(self, text, aa, color):
            shown.append((text, tuple(color)))
            return real(text, aa, color)
    game.pads.pads = [(100, FakePad()), (101, FakePad())]
    game.start(heroes={"blue": "light", "red": "dark"})
    font, game.app.font = game.app.font, Spy()
    try:
        game.draw_hud()
    finally:
        game.app.font = font
    names = {t.split()[0]: c for t, c in shown if t.startswith((i18n.t("hero.light"), i18n.t("hero.dark")))}
    assert names[i18n.t("hero.light")] == HERO_COLOR["light"] and names[i18n.t("hero.dark")] == HERO_COLOR["dark"]


def test_pick_split_screen_spells_preview(game):
    """Вверх/вниз (свои клавиши игрока) листают заклинания героя — видна их сценка."""
    open_pick(game, MAX_HP)
    game.pick_set_hero("blue", "light")
    game.pick["blue"]["stage"] = 2
    game.pick_spell["blue"] = None
    game.on_key(pygame.KSCAN_S)                              # левый: вниз — первое заклинание Света
    assert game.pick_spell["blue"] == game.land_items("light")[0]
    game.pick_set_hero("red", "dark")
    game.pick["red"]["stage"] = 2
    game.on_key(pygame.KSCAN_DOWN)                           # правый: своё, левого не трогает
    assert game.pick_spell["red"] is not None


def test_pick_hover_spell_shows_demo(game, monkeypatch):
    open_pick(game, MAX_HP)
    game.pick_set_hero("blue", "fire")
    game.pick["blue"]["stage"] = 2
    shown = []
    monkeypatch.setattr(game, "draw_demo", lambda kind, box: shown.append(kind))
    monkeypatch.setattr(game.ui, "hovered", lambda r: r.collidepoint(game._probe))
    game._probe = (-1, -1)
    game.hits = []
    game.draw_pick()
    assert not shown                                         # без наведения — портрет мага
    spell_hits = [h for h in game.hits if h[0].w == 60 and h[0].h == 60 and h[0].x < WIDTH // 2]
    game._probe = spell_hits[1][0].center                    # навели на второе заклинание Огня
    game.hits = []
    game.draw_pick()
    assert shown == [game.land_items("fire")[1]]


def test_full_roster_24_factions_and_tables():
    from duel.config import (HERO_COLOR, HERO_EDGE, HERO_GROWTH, HERO_LAND, HERO_SPRITE, HERO_STATS)
    from duel.heroes import FACTIONS, HERO_FACTION
    assert len(HEROES) == 24 == len(set(HEROES))
    assert set(HERO_FACTION) == set(HEROES)
    for faction in FACTIONS:
        assert sum(1 for h in HEROES if HERO_FACTION[h] == faction) == 4
    for table in (HERO_COLOR, HERO_EDGE, HERO_LAND, HERO_SPRITE, HERO_STATS, HERO_GROWTH):
        assert set(table) == set(HEROES)
    assert HERO_STATS["phoenix"]["hp"] == 24 and HERO_STATS["tide"]["hp"] == 36
    assert HERO_GROWTH["phoenix"]["hp"] == 5


def test_new_hero_shop_uses_faction_founder_or_common():
    from duel.items import shop_items
    assert set(shop_items("phoenix")["land"]) == {"bloodrage", "ash", "firewings", "heat"}
    wind = shop_items("wind")["land"]
    assert len(wind) == 4 and set(wind) == {"teleport", "shopsteal", "overclock", "gust"}


def test_hero_timing_has_early_and_carry_in_every_faction():
    from duel.heroes import FACTIONS, HERO_FACTION, HERO_TIMING
    assert set(HERO_TIMING) == set(HERO_FACTION)
    for faction in FACTIONS:
        roles = {HERO_TIMING[h] for h in HERO_FACTION if HERO_FACTION[h] == faction}
        assert "early" in roles and "carry" in roles, faction


def test_dev_mode_opens_grid_with_all_heroes(game):
    from tests.test_heroes import open_pick
    open_pick(game)
    game.draw_pick()
    assert not [h for h in game.hits if h[0].w == 70 and h[0].h == 50]   # классический ряд
    game.settings["dev_mode"] = True
    game.open_pick(100)
    game.draw_pick()
    cells = [h for h in game.hits if h[0].w == 70 and h[0].h == 50 and h[0].x < 500]
    assert len(cells) == 24                                                   # все герои в сетке


def test_playable_roster_is_six_founders():
    from duel.heroes import FACTIONS, HERO_FACTION, PLAYABLE_HEROES
    assert len(PLAYABLE_HEROES) == 6
    assert {HERO_FACTION[h] for h in PLAYABLE_HEROES} == set(FACTIONS)


def test_dev_mode_roster_and_start(game):
    from duel.config import HEROES
    from tests.test_heroes import open_pick, pick_lineup
    game.settings["dev_mode"] = True
    open_pick(game)
    pick_lineup(game, "blue", ["abyss"], ready=False)
    pick_lineup(game, "red", ["fire"], ready=True)
    game.pick_ready("blue")
    assert game.state == "play"
    assert game.match.blue.hero == "abyss"
    assert set(game.match.hero_pool) == set(HEROES)
