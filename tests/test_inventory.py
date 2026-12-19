"""Инвентарь как отдельный объект: стопки, заряды, очередь, снаряжение, продажа, кулдауны.

Без окна и приложения: только `Inventory`, адаптеры `Player` и партия (`Match`).
"""
import pytest

from duel import config
from duel.inventory import Inventory, Slot
from duel.match import Match
from duel.snapshot import snapshot
from tests.conftest import DT


def make_inventory(size=config.INVENTORY_SIZE):
    return Inventory(size)


def make_match():
    return Match(seed=1, heroes={"blue": "fire", "red": "frost"})


# ---------------------------------------------------------------- сам Inventory

def test_empty_inventory_has_empty_slots():
    inv = make_inventory()
    assert inv.kinds() == [None] * config.INVENTORY_SIZE
    assert inv.counts() == [0] * config.INVENTORY_SIZE
    assert inv.charges() == [0] * config.INVENTORY_SIZE
    assert inv.queue == [] and inv.gear == [] and inv.cooldowns == {}


def test_add_stacks_same_kind_and_takes_next_slot():
    inv = make_inventory()
    inv.add("triple")
    inv.add("triple")
    inv.add("shield")
    assert inv.kinds()[:2] == ["triple", "shield"]
    assert inv.counts()[:2] == [2, 1]
    assert inv.slots[0] == Slot(kind="triple", count=2, charges=None)


def test_add_goes_to_queue_when_full():
    inv = make_inventory(2)
    inv.add("triple")
    inv.add("shield")
    inv.add("heal")
    assert inv.queue == ["heal"]
    assert all(slot.kind is not None for slot in inv.slots)


def test_take_from_stack_keeps_one_and_refills_charges():
    inv = make_inventory()
    inv.add("watertrio")
    inv.add("watertrio")
    inv.set_charge(0, 1)
    assert inv.take(0) == "watertrio"
    assert inv.slots[0].count == 1
    assert inv.slots[0].charges == config.CHARGE_ITEMS["watertrio"]   # новая штука из стопки — целая


def test_take_fills_slot_from_queue():
    inv = make_inventory(2)
    inv.add("triple")
    inv.add("shield")
    inv.add("heal")
    inv.take(0)
    assert inv.kinds() == ["heal", "shield"]
    assert inv.queue == [] and inv.counts()[0] == 1


def test_swap_moves_stack_and_charges_together():
    inv = make_inventory(4)
    inv.set_kind(0, "watertrio")
    inv.slots[0].count = 3
    inv.set_charge(0, 1)
    inv.set_kind(1, "shield")
    inv.swap(0, 1)
    assert inv.kinds()[:2] == ["shield", "watertrio"]
    assert inv.slots[0] == Slot(kind="shield", count=1, charges=None)
    assert inv.slots[1] == Slot(kind="watertrio", count=3, charges=1)
    assert inv.charge(1) == 1


def test_swap_out_of_range_does_nothing():
    inv = make_inventory(2)
    inv.set_kind(0, "shield")
    inv.swap(0, 2)
    inv.swap(0, 0)
    assert inv.kinds() == ["shield", None]


def test_charge_defaults_to_full_supply_and_can_be_used_up():
    inv = make_inventory()
    inv.add("watertrio")
    assert inv.charge(0) == config.CHARGE_ITEMS["watertrio"]
    inv.set_charge(0, 1)
    inv.set_charge(0, inv.charge(0) - 1)
    assert inv.charge(0) == 0
    inv.take(0)
    assert inv.kinds() == [None] * config.INVENTORY_SIZE
    assert all(slot.charges is None for slot in inv.slots)


def test_sell_all_expands_stacks_and_clears_inventory():
    inv = make_inventory()
    inv.add("triple")
    inv.add("triple")
    inv.add("shield")
    inv.queue.append("heal")
    inv.gear.append("boots")
    assert inv.sell_all() == ["triple", "triple", "shield", "heal", "boots"]
    assert inv.kinds() == [None] * config.INVENTORY_SIZE
    assert inv.queue == [] and inv.gear == []


def test_cooldowns_are_per_kind_and_tick_down():
    inv = make_inventory()
    inv.set_cooldown("shield", 2.0)
    assert inv.cooldown("shield") == 2.0 and inv.cooldown("heal") == 0.0
    inv.tick_cooldowns(0.5)
    assert inv.cooldown("shield") == pytest.approx(1.5)
    inv.tick_cooldowns(5.0)
    assert "shield" not in inv.cooldowns
    assert inv.cooldown("shield") == 0.0


def test_snapshot_data_has_items_counts_charges():
    inv = make_inventory()
    inv.add("triple")
    inv.add("triple")
    inv.set_kind(1, "watertrio")
    inv.set_charge(1, 2)
    assert inv.snapshot_data() == {
        "items": ["triple", "watertrio", None, None],
        "counts": [2, 1, 0, 0],
        "charges": [0, 2, 0, 0],
    }


# ---------------------------------------------------------------- адаптеры Player

def test_player_items_adapter_reads_and_writes_slots():
    p = make_match().blue
    p.items[0], p.items[1] = "triple", "shield"
    assert [s.kind for s in p.inventory.slots[:2]] == ["triple", "shield"]
    assert p.items[:2] == ["triple", "shield"]

    p.items = ["speed", None, None, None]
    assert p.inventory.kinds() == ["speed", None, None, None]
    assert p.items == ["speed", None, None, None]

    p.items[:2] = ["heal", "wall"]
    assert p.inventory.kinds()[:2] == ["heal", "wall"]


def test_player_charges_adapter_is_a_view():
    p = make_match().blue
    p.items[0], p.items[1] = "triple", "shield"
    p.item_charges = {1: 2}
    assert p.item_charges == {1: 2}
    p.item_charges[0] = 3
    assert p.inventory.slots[0].charges == 3
    assert p.item_charges == {0: 3, 1: 2}
    del p.item_charges[0]
    assert p.item_charges == {1: 2}
    assert 0 not in p.item_charges


def test_player_queue_and_gear_adapters_share_lists():
    p = make_match().blue
    p.queue = ["heal"]
    p.queue.append("wall")
    p.gear = ["boots"]
    p.gear.append("sword")
    assert p.inventory.queue == ["heal", "wall"]
    assert p.inventory.gear == ["boots", "sword"]
    assert p.queue is p.inventory.queue and p.gear is p.inventory.gear


def test_player_item_cd_adapter_is_cooldowns_dict():
    p = make_match().blue
    p.item_cd = {"shield": 2.0}
    assert p.inventory.cooldowns == {"shield": 2.0}
    p.inventory.set_cooldown("heal", 1.0)
    assert p.item_cd == {"shield": 2.0, "heal": 1.0}
    p.item_cd = {}
    assert p.inventory.cooldowns == {}


# ---------------------------------------------------------------- партия и снимок

def test_queue_waits_for_free_slot_in_match():
    m = make_match()
    p = m.blue
    for kind in ("speed", "shield", "wall", "heal"):
        p.add_item(kind)
    p.add_item("cleanse")
    assert p.queue == ["cleanse"]
    p.take_item(0)
    assert p.items[0] == "cleanse" and p.queue == []


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_charge_is_spent_by_use_item():
    m = make_match()
    p = m.blue
    p.items[0] = "watertrio"
    assert p.inventory.charge(0) == config.CHARGE_ITEMS["watertrio"]
    m.use_item(p, 0)
    assert p.inventory.charge(0) == config.CHARGE_ITEMS["watertrio"] - 1
    assert p.items[0] == "watertrio"           # пачка не потрачена целиком


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_last_charge_removes_pack():
    m = make_match()
    p = m.blue
    p.items[0] = "watertrio"
    p.item_charges[0] = 1
    m.use_item(p, 0)
    assert p.items[0] is None
    assert 0 not in p.item_charges


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_sell_out_pays_for_stacks_queue_and_gear():
    m = make_match()
    p = m.blue
    p.money = 5
    p.add_item("triple")
    p.add_item("triple")
    p.items[1] = "shield"
    p.queue = ["heal"]
    p.gear = ["boots"]
    p.inventory.set_cooldown("shield", 3.0)
    kinds = ["triple", "triple", "shield", "heal", "boots"]
    gain = sum(int(config.ITEM_PRICES[k] * config.SELL_SHARE) for k in kinds) + config.DEATH_BONUS
    m.sell_out(p)
    assert p.money == 5 + gain
    assert p.inventory.kinds() == [None] * config.INVENTORY_SIZE
    assert p.queue == [] and p.gear == []
    assert p.inventory.cooldowns == {}


def test_snapshot_keeps_inventory_format():
    m = make_match()
    p = m.blue
    p.items[0] = "shield"
    p.add_item("triple")
    p.add_item("triple")
    p.queue = ["heal"]
    p.gear = ["boots"]
    p.item_charges[0] = 2
    row = next(pl for pl in snapshot(m)["players"] if pl["id"] == "blue")
    assert row["items"] == ["shield", "triple", None, None]
    assert row["counts"] == [1, 2, 0, 0]
    assert row["charges"] == [2, 0, 0, 0]
    assert row["queue"] == ["heal"] and row["gear"] == ["boots"]
    assert row["item_cd"] == [0, 0, 0, 0]


def test_cooldown_is_per_kind_not_per_slot_in_snapshot():
    m = make_match()
    p = m.blue
    p.items[0], p.items[1] = "shield", "shield"
    p.inventory.set_cooldown("shield", 2.0)
    row = next(pl for pl in snapshot(m)["players"] if pl["id"] == "blue")
    assert row["item_cd"][0] == row["item_cd"][1] > 0


def test_new_life_clears_cooldowns():
    m = make_match()
    p = m.blue
    p.inventory.set_cooldown("shield", 3.0)
    m.respawn(p)
    assert p.inventory.cooldowns == {}


def test_inventory_survives_match_step_with_swap_command():
    from duel.commands import Command
    m = make_match()
    p = m.blue
    p.items[0], p.items[1] = "triple", "shield"
    p.item_charges = {1: 2}
    m.step(DT, {"blue": Command(swap=(0, 1))})
    assert p.items[:2] == ["shield", "triple"]
    assert p.item_charges == {0: 2}


def test_charge_cast_recharges_each_charge_on_its_own():
    """Касты с зарядами: подряд без пауз; заряды кончились — кулдаун до ближайшего; каждый возвращается сам."""
    from duel.config import CHARGE_COOLDOWN, CHARGE_ITEMS
    from duel.inventory import Inventory
    inv = Inventory()
    inv.add("sentries")
    full, back = CHARGE_ITEMS["sentries"], CHARGE_COOLDOWN["sentries"]
    for k in range(full):
        assert inv.cooldown("sentries") == 0 and inv.spend_charge(0)
        inv.tick_cooldowns(1.0)
    assert inv.charge(0) == 0 and not inv.spend_charge(0)
    assert inv.cooldown("sentries") == pytest.approx(back - full)     # до возврата первого
    inv.tick_cooldowns(back - full + 0.01)
    assert inv.charge(0) == 1 and inv.cooldown("sentries") == 0
    inv.tick_cooldowns(back)
    assert inv.charge(0) == full and not inv.recharge
