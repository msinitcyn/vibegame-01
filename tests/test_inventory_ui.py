"""Инвентарь в партии: перенос мышью, подсказки HUD, обмен через Command."""
from duel.commands import Command
from duel.match import Match
from tests.conftest import DT


def test_swap_command_swaps_items_and_charges():
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    p = m.blue
    p.items[0], p.items[1] = "triple", "shield"
    p.item_charges = {1: 2}
    m.step(DT, {"blue": Command(swap=(0, 1))})
    assert p.items[0] == "shield" and p.items[1] == "triple"
    assert p.item_charges == {0: 2}


def test_drag_and_drop_builds_swap_command(game):
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    m = game.match
    m.blue.items[0], m.blue.items[1] = "triple", "shield"
    game.refresh_snap()
    game.draw()
    a = next(h for h in game.item_hits if h["side"] == "blue" and h["slot"] == 0)
    b = next(h for h in game.item_hits if h["side"] == "blue" and h["slot"] == 1)
    game.on_mouse_button(1, a["rect"].center)
    assert game.drag_item["kind"] == "triple"
    game.ui_mouse = b["rect"].center
    game.on_mouse_up(1)
    assert game.pending["blue"].swap == (0, 1)
    assert game.drag_item is None


def test_hud_has_item_and_status_hits(game):
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    game.match.apply_item(game.match.blue, "shield")
    game.refresh_snap()
    game.draw()
    assert any(h["side"] == "blue" for h in game.item_hits)
    assert any(h["kind"] == "shield" for h in game.status_hits)


def test_hud_mouse_updates_while_cursor_captured(game):
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    game.match.apply_item(game.match.blue, "shield")
    game.refresh_snap()
    game.draw()
    game.mouse_captured = True
    pos = game.status_hits[0]["rect"].center
    game.on_mouse_move(pos)
    assert game.ui_mouse == pos
    game.draw_hud_tooltips()
