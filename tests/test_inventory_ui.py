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
    game.on_mouse_button(3, a["rect"].center)          # тянут правой кнопкой
    assert game.drag_item["kind"] == "triple"
    game.ui_mouse = b["rect"].center
    game.on_mouse_up(3)
    assert game.play_view.pending["blue"].swap == (0, 1)
    assert game.drag_item is None


def test_left_click_on_slot_presses_it(game):
    """ЛКМ по ячейке — как её клавиша: выбрать (второй щелчок — применить), без выстрела и переноса."""
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    game.match.blue.items[0] = "triple"
    game.refresh_snap()
    game.draw()
    a = next(h for h in game.item_hits if h["side"] == "blue" and h["slot"] == 0)
    game.on_mouse_button(1, a["rect"].center)
    pending = game.play_view.pending.get("blue")
    assert game.drag_item is None
    assert not (pending and pending.fire)
    assert game.armed_slot("blue") == 0 or (pending and pending.use_slot == 0)


def test_left_click_on_burn_button(game):
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    game.refresh_snap()
    game.draw()
    game.on_mouse_button(1, game.ensure_layout().burn["blue"].center)
    assert game.play_view.pending["blue"].burn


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


def test_same_artifacts_stack_in_one_slot():
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    p = m.blue
    p.add_item("triple")
    p.add_item("triple")
    p.add_item("shield")
    assert p.items[:2] == ["triple", "shield"]
    assert p.item_counts[0] == 2
    p.take_item(0)
    assert p.items[0] == "triple" and p.item_counts[0] == 1
    p.take_item(0)
    assert p.items[0] is None and 0 not in p.item_counts


def test_stack_count_reaches_snapshot():
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    m.blue.add_item("triple")
    m.blue.add_item("triple")
    from duel.snapshot import snapshot
    row = next(p for p in snapshot(m)["players"] if p["id"] == "blue")
    assert row["counts"][0] == 2


def test_static_gear_has_status_hit(game):
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    game.match.blue.gear = ["boots"]
    game.refresh_snap()
    game.draw()
    assert any(h["kind"] == "boots" for h in game.status_hits)
