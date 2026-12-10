"""Геометрия интерфейса: Pointer и FrameLayout без окна и без отрисовки."""
import copy

import pygame

from duel.config import HEIGHT, HUD_H, TOP, WIDTH
from duel.match import Match
from duel.snapshot import snapshot
from duel.ui.layout import LayoutMetrics, build_layout
from duel.ui.pointer import Pointer


def measure(text):
    """Простое измерение для тестов: ширина зависит только от текста."""
    return (len(text) * 7, 15)


METRICS = LayoutMetrics(small=measure, font=measure)


def rects(layout):
    return [tuple(h["rect"]) for h in layout.items]


def test_pointer_round_trip_1v1():
    p = Pointer((WIDTH, HEIGHT), (WIDTH, HEIGHT - TOP))
    assert p.scale == 1.0
    for point in ((0, 0), (12, 90), (999, 723)):
        assert p.screen_to_field(point) == point
        assert p.field_to_screen(point) == point


def test_pointer_round_trip_2v2():
    p = Pointer((WIDTH, HEIGHT), (1500, 960))
    assert p.scale == 1.5
    for point in ((0, TOP), (100, 300), (999, 723)):
        back = p.field_to_screen(p.screen_to_field(point))
        assert back is not None
        assert abs(back[0] - point[0]) < 1e-6 and abs(back[1] - point[1]) < 1e-6
    assert p.screen_to_field((0, TOP)) == (0, TOP)
    assert p.screen_to_field((WIDTH, HEIGHT))[1] == TOP + (HEIGHT - TOP) * 1.5


def test_build_layout_is_pure_and_repeatable():
    m = Match(seed=3, heroes={"blue": "fire", "red": "frost"})
    snap = snapshot(m)
    before = copy.deepcopy(snap)
    one = build_layout(snap, {}, (WIDTH, HEIGHT), metrics=METRICS,
                       labels={"blue": "Blue", "red": "Red"})
    two = build_layout(snap, {}, (WIDTH, HEIGHT), metrics=METRICS,
                       labels={"blue": "Blue", "red": "Red"})
    assert snap == before                       # снимок не изменился
    assert rects(one) == rects(two) and one.status == two.status
    assert len(one.items) == 8                  # по четыре ячейки у каждого мага


def test_inventory_zones_stay_on_screen_and_do_not_overlap():
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    snap = snapshot(m)
    for pad_pids in ((), ("blue",), ("blue", "red")):
        layout = build_layout(snap, {}, (WIDTH, HEIGHT), metrics=METRICS, pad_pids=pad_pids)
        screen = pygame.Rect(0, 0, WIDTH, HEIGHT)
        assert all(screen.contains(h["rect"]) for h in layout.items)
        blues = [h["rect"] for h in layout.items if h["side"] == "blue"]
        reds = [h["rect"] for h in layout.items if h["side"] == "red"]
        assert not any(a.colliderect(b) for a in blues for b in reds)
        assert len({tuple(r) for r in blues + reds}) == 8


def test_team_inventory_zones_stay_on_screen_and_do_not_overlap():
    m = Match(seed=2, mode="2v2")
    snap = snapshot(m)
    layout = build_layout(snap, {}, (WIDTH, HEIGHT), metrics=METRICS)
    screen = pygame.Rect(0, 0, WIDTH, HEIGHT)
    assert len(layout.items) == 16
    assert all(screen.contains(h["rect"]) for h in layout.items)
    for side in ("blue", "red"):
        cells = [h["rect"] for h in layout.items if h["side"].startswith(side)]
        assert len(cells) == 8
        assert not any(a.colliderect(b) for i, a in enumerate(cells) for b in cells[i + 1:])


def test_hud_and_field_rects():
    m = Match(seed=1)
    layout = build_layout(snapshot(m), {}, (WIDTH, HEIGHT), metrics=METRICS)
    assert tuple(layout.hud) == (0, 0, WIDTH, HUD_H)
    assert tuple(layout.field) == (0, TOP, WIDTH, HEIGHT - TOP)


def test_draw_uses_one_layout_for_hits(game):
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    game.match.blue.add_item("triple")
    game.match.apply_item(game.match.blue, "shield")
    game.refresh_snap()
    game.draw()
    assert game.item_hits is game.layout.items
    assert game.status_hits is game.layout.status
    blue = next(p for p in game.snap["players"] if p["id"] == "blue")
    block = game.layout.status_blocks["blue"]
    assert block["name"]["rect"].w == game.name_line(blue, game.side_color("blue")).get_width()
    chips_w = game.status_chips(blue, game.snap).get_width()
    if block["chips"]["scaled"]:                      # не влезла — сжата в своё место
        assert block["chips"]["rect"].w < chips_w
    else:
        assert block["chips"]["rect"].w == chips_w
    for hit in game.status_hits:
        assert game.status_at(hit["rect"].center) is not None
    for hit in game.item_hits:
        assert game.item_at(hit["rect"].center) is not None


def test_2v2_cells_come_from_layout(game):
    game.start(heroes={"blue": "nature", "red": "light"}, bot=True, mode="2v2")
    game.countdown = 0
    game.refresh_snap()
    game.draw()
    assert len(game.item_hits) == 16
    assert {(h["side"], h["slot"]) for h in game.item_hits} == {
        (pid, i) for pid in ("blue", "blue2", "red", "red2") for i in range(4)
    }
    assert all(pygame.Rect(0, 0, WIDTH, HEIGHT).contains(h["rect"]) for h in game.item_hits)


def test_shop_rows_and_panels_come_from_layout(game):
    from tests.test_shops import stand

    game.start()
    game.countdown = 0
    stand(game.match, game.match.blue)
    game.refresh_snap()
    game.draw()
    assert game.shop_hits is game.layout.shops
    assert game.layout.panels
    panel = next(p for p in game.layout.panels if p["side"] == "blue")
    rows = [h for h in game.shop_hits if h["side"] == "blue"]
    assert rows and all(panel["rect"].contains(h["rect"]) for h in rows)
    assert game.shop_at(rows[0]["rect"].center) is rows[0]


def test_pick_cards_come_from_layout(game):
    game.start(heroes={"blue": "fire", "red": "frost"})
    game.countdown = 0
    game.match.blue.picking = True
    game.refresh_snap()
    game.draw()
    cards = game.pick_field_rects.get("blue")
    assert cards and len(cards) == len(game.match.pick_candidates(game.match.blue))
    assert game.layout.picks["blue"] == cards
    assert all(pygame.Rect(0, 0, WIDTH, HEIGHT).contains(r) for r, _hero in cards)


def test_frame_builds_layout_before_events(game, monkeypatch):
    """Ввод кадра видит уже собранную геометрию — и она от текущего снимка, а не прошлого кадра."""
    game.start()
    game.countdown = 0
    game.layout = None
    seen = []

    def event(e):
        seen.append((game.layout is not None, game.layout.snap_id == id(game.snap)))

    monkeypatch.setattr(game, "on_event", event)
    key = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, scancode=pygame.KSCAN_A, mod=0, unicode="a")
    monkeypatch.setattr(pygame.event, "get", lambda: [key])
    assert game.frame() is True
    assert seen == [(True, True)]


def test_hit_testing_after_step_uses_fresh_layout(game):
    game.start()
    game.countdown = 0
    game.draw()
    old = game.layout
    game.update(1 / 60)
    game.item_at((0, 0))                          # ввод после такта — геометрия нового снимка
    assert game.layout is not old
    assert game.layout.snap_id == id(game.snap)


def test_pick_field_click_without_draw_builds_layout(game):
    game.start()
    game.countdown = 0
    game.layout = None
    assert game.pick_field_click((0, 0)) is False
    assert game.layout is not None and game.layout.snap_id == id(game.snap)
