"""Каст артефактов: время каста, момент срабатывания, кулдаун, сбивание (openspec cast-time)."""
import pytest

from duel import config
from duel.commands import Command
from tests.conftest import DT, new_match

pytestmark = pytest.mark.consumables      # время каста и сбивание — на механике расходников


@pytest.fixture(autouse=True)
def break_at_first_hit(monkeypatch):
    """Здесь каст сбивается с первого попадания (порог CAST_BREAK_DAMAGE — в test_cast_breaks_after_enough_damage)."""
    import duel.rules.items as rules_items
    monkeypatch.setattr(rules_items, "CAST_BREAK_DAMAGE", 0)


@pytest.fixture
def cast(monkeypatch):
    """Задать каст вида: cast(kind, time, release=None, cd=0, interrupt=("damage",), bound=False)."""
    def set_(kind, time, release=None, cd=0.0, interrupt=("damage",), bound=False):
        monkeypatch.setitem(config.CAST_TIME, kind, time)
        if release is not None:
            monkeypatch.setitem(config.CAST_RELEASE, kind, release)
        monkeypatch.setitem(config.ITEM_COOLDOWN, kind, cd)
        monkeypatch.setitem(config.CAST_INTERRUPT, kind, interrupt)
        if bound:
            monkeypatch.setattr(config, "CAST_BOUND", (kind,))
    return set_


def run(m, seconds, cmd=None):
    for _ in range(round(seconds / DT)):
        m.step(DT, {m.blue.id: cmd or Command()})


def test_instant_by_default():
    m = new_match()
    b = m.blue
    b.items[0] = "shield"
    m.step(DT, {b.id: Command(use_slot=0)})
    assert "shield" in b.effects and b.casting is None and b.items[0] is None


def test_cast_holds_mage_and_fires_at_end(cast):
    cast("shield", 1.0)
    m = new_match()
    b = m.blue
    b.items[0] = "shield"
    m.step(DT, {b.id: Command(use_slot=0)})
    assert b.busy and b.items[0] is None              # артефакт потрачен сразу
    x, shots = b.x, len(m.bullets)
    run(m, 0.5, Command(move=(1, 0), fire=True))
    assert b.x == x and len(m.bullets) == shots and "shield" not in b.effects
    run(m, 0.6)
    assert "shield" in b.effects and not b.busy


def test_release_inside_cast(cast):
    cast("shield", 1.0, release=0.3)
    m = new_match()
    b = m.blue
    b.items[0] = "shield"
    m.step(DT, {b.id: Command(use_slot=0)})
    run(m, 0.4)
    assert "shield" in b.effects and b.busy


def test_cooldown_between_charges(cast):
    m = new_match()
    b = m.blue
    kind = next(k for k in __import__("duel.items", fromlist=["CHARGE_ITEMS"]).CHARGE_ITEMS if k != "watertrio")
    cast(kind, 0.0, cd=3.0)
    b.items[0] = kind
    m.step(DT, {b.id: Command(use_slot=0)})
    left = b.item_charges[0]
    run(m, 1.0)
    m.step(DT, {b.id: Command(use_slot=0)})
    assert b.item_charges[0] == left                  # кулдаун: заряд не тратится
    run(m, 2.1)
    m.step(DT, {b.id: Command(use_slot=0)})
    assert b.item_charges.get(0, 0) == left - 1 or b.items[0] is None


def test_damage_breaks_cast_before_release(cast):
    cast("shield", 1.0)
    m = new_match()
    b = m.blue
    b.items[0] = "shield"
    m.step(DT, {b.id: Command(use_slot=0)})
    run(m, 0.3)
    m.hurt_player(b, 1, hit=True)
    assert not b.busy and b.items[0] is None
    run(m, 1.0)
    assert "shield" not in b.effects


@pytest.mark.parametrize("bound", [False, True])
def test_break_after_release(cast, bound):
    cast("speed", 2.0, release=0.2, bound=bound)
    m = new_match()
    b = m.blue
    b.items[0] = "speed"
    m.step(DT, {b.id: Command(use_slot=0)})
    run(m, 0.3)
    assert "speed" in b.effects
    m.hurt_player(b, 1, hit=True)
    assert not b.busy
    assert ("speed" in b.effects) is (not bound)


@pytest.mark.parametrize("interrupt,breaks", [(("damage",), False), (("damage", "burn"), True)])
def test_burn_breaks_only_with_burn(cast, interrupt, breaks):
    cast("shield", 1.0, interrupt=interrupt)
    m = new_match()
    b = m.blue
    b.items[0] = "shield"
    m.step(DT, {b.id: Command(use_slot=0)})
    m.hurt_player(b, 1, hit=False)
    assert b.busy is not breaks


def test_cast_ends_with_action(cast):
    cast("speed", 30.0, release=0.0)
    m = new_match()
    b = m.blue
    b.items[0] = "speed"
    m.step(DT, {b.id: Command(use_slot=0)})
    assert b.busy
    b.effects.pop("speed")
    run(m, DT)
    assert not b.busy


@pytest.mark.parametrize("kind", ["teleport", "gust", "shopsteal", "overclock"])
def test_wind_cast_and_release_draw(kind):
    """Анимации Ветра рисуются во время каста и после срабатывания (без ошибок)."""
    import pygame
    from duel import render
    from duel.snapshot import snapshot
    pygame.font.init()
    m = new_match()
    m.set_heroes({"blue": "wind", "red": "fire"})
    b = m.blue
    b.items[0] = kind
    surf = pygame.Surface((1400, 900))
    font = pygame.font.Font(None, 14)
    m.step(DT, {b.id: Command(use_slot=0, move=(1, 0))})
    for _ in range(80):
        render.draw_field(surf, snapshot(m), font)
        m.step(DT, {b.id: Command(move=(1, 0))})
    assert b.fire_fx is None or b.fire_fx["kind"] == kind


def test_cast_breaks_after_enough_damage(cast, monkeypatch):
    """Каст сбивается, только когда за время каста набралось CAST_BREAK_DAMAGE урона."""
    import duel.rules.items as rules_items
    monkeypatch.setattr(rules_items, "CAST_BREAK_DAMAGE", 5)
    cast("shield", 1.0, interrupt=("damage",))
    m = new_match()
    b = m.blue
    b.items[0] = "shield"
    m.step(DT, {b.id: Command(use_slot=0)})
    m.hurt_player(b, 3, hit=True)
    assert b.busy                                  # 3 из 5 — каст идёт
    m.hurt_player(b, 2, hit=True)
    assert not b.busy                              # набралось 5 — сбит
