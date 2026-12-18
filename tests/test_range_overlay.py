"""Радиусы на поле (настройки show_*_range) и настройки из консоли (/set, /get)."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402
import pytest  # noqa: E402

from duel import range_overlay, settings as cfg  # noqa: E402
from duel.config import FIRE_RING_RANGE, LASSO_RANGE, MOB_AGGRO_TIME  # noqa: E402
from duel.i18n import set_lang  # noqa: E402
from duel.snapshot import snapshot as build_snap  # noqa: E402
from tests.conftest import step  # noqa: E402
from tests.test_mob_aggro import calm, park  # noqa: E402

pytestmark = pytest.mark.arena_map          # мобы волны в арене — как в tests/test_mob_aggro.py

pygame.init()


def test_cast_ranges_group_equal_distances():
    p = {"hero": "fire", "items": ["lasso", "heal", "watertrio"]}
    rs = dict(range_overlay.cast_ranges(p))
    assert FIRE_RING_RANGE == LASSO_RANGE and set(rs[FIRE_RING_RANGE]) == {"lasso", "firering"}
    assert all(isinstance(r, (int, float)) for r in rs)
    assert range_overlay.cast_ranges({"hero": "frost", "items": ["heal"]}) == []


def test_snapshot_tells_how_long_mob_stays_angry(match):
    m = calm(match)
    assert build_snap(match)["mobs"][0]["aggro"] is None                # спокоен
    park(match.blue, m.x - 60, m.y)
    step(match, 1.0)
    a = build_snap(match)["mobs"][0]["aggro"]
    assert a == MOB_AGGRO_TIME                                          # маг в радиусе боя — терпение не тратится


def test_overlay_draws_every_layer(match):
    m = calm(match, ranged=True)
    park(match.blue, m.x - 60, m.y)
    match.blue.items = ["lasso", None, None, None]
    step(match, 0.5)
    snap = build_snap(match)
    surf = pygame.Surface((1600, 1000), pygame.SRCALPHA)
    font = pygame.font.Font(None, 14)
    range_overlay.draw(surf, snap, {}, font)                            # всё выключено — ничего
    assert surf.get_bounding_rect().width == 0
    range_overlay.draw(surf, snap, {k: True for k in range_overlay.SETTINGS}, font, viewer="blue")
    assert surf.get_bounding_rect().width > 0


@pytest.fixture
def con(game):
    set_lang("en")
    game.chat.reset()
    yield game
    for k in range_overlay.SETTINGS:
        game.settings[k] = False


def test_set_and_get_settings_from_console(con):
    con.chat.command("set show_aggro_range on")
    assert con.settings["show_aggro_range"] is True and cfg.load()["show_aggro_range"] is True   # и сохранено
    con.chat.command("set aim_mouse 7")
    assert con.settings["aim_mouse"] == 7
    con.chat.command("get show_")
    shown = [line[2] for line in con.chat.lines[-3:]]
    assert "show_aggro_range = true" in shown and "show_cast_range = false" in shown
    con.chat.command("set Name Bob Smith")                              # строка — как набрана, с пробелами
    assert con.settings["name"] == "Bob Smith"


def test_set_rejects_unknown_key_and_bad_value(con):
    con.chat.command("set no_such_thing 1")
    assert "No such setting" in con.chat.lines[-1][2]
    con.chat.command("set aim_mouse many")
    assert con.settings.get("aim_mouse") != "many" and "Bad value" in con.chat.lines[-1][2]


def test_parse_value_types():
    assert cfg.parse_value("save_replays", "yes") is True and cfg.parse_value("save_replays", "0") is False
    assert cfg.parse_value("keys", '{"blue": {}}') == {"blue": {}}
    with pytest.raises(ValueError):
        cfg.parse_value("save_replays", "maybe")


def test_console_opens_in_menu_and_sets_settings(con):
    import pygame as pg
    from duel.client_chat import CONSOLE_KEY
    con.state = "menu"
    con.on_key(CONSOLE_KEY)
    assert con.chat.typing and con.chat.console
    con.on_text("~")                                          # сама ~ — в ввод не попадает
    con.on_text("/set show_cast_range on")
    con.on_key(pg.KSCAN_RETURN)
    assert con.settings["show_cast_range"] is True
    assert con.state == "menu" and con.chat.console                # консоль открыта, меню на месте
    con.on_key(pg.KSCAN_ESCAPE)
    assert not con.chat.typing and con.state == "menu"        # Esc закрыл консоль, а не меню


def test_help_in_local_game_lists_settings_commands(con):
    con.chat.command("help")
    lines = " ".join(line[2] for line in con.chat.lines[-3:])
    assert "/set" in lines and "/get" in lines


@pytest.mark.parametrize("line", ["set show_cast_range = true", "set show_cast_range=true", "set show_cast_range =1"])
def test_set_accepts_equals_sign(con, line):
    con.chat.command(line)
    assert con.settings["show_cast_range"] is True
