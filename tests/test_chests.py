"""Сундуки приключения и банка маны с точки маны арены. openspec: adventure-chests."""
import pytest

from duel import config, field
from duel.adventure import make_level
from duel.config import CHEST_AMMO, CHEST_MONEY, CHEST_XP, POTION_STACK, SUPPLY_MANA_POTIONS
from duel.entities import AmmoPack
from duel.snapshot import snapshot


@pytest.fixture
def level():
    m = make_level(3, "fire")
    with field.use(m.field):
        yield m


def _open(m, c):
    m.blue.x, m.blue.y = c.x, c.y
    m.update_chests()


def test_same_seed_same_chests_and_loot():
    """То же зерно — те же сундуки и те же награды."""
    def loot(seed):
        m = make_level(seed, "fire")
        with field.use(m.field):
            for c in m.chests:
                _open(m, c)
        return [(c.x, c.y, c.loot, c.n) for c in m.chests]
    a = make_level(3, "fire")
    assert len(a.chests) == config.ADVENTURE_CHESTS and not a.ammo_packs
    assert loot(3) == loot(3)


def test_open_gives_one_reward_and_second_time_nothing(level):
    """Открыл — одна награда и событие chest; открытый сундук пуст и второй раз ничего не даёт."""
    m, c = level, level.chests[0]
    p = m.blue
    before = (p.ammo, p.money, p.xp, dict(p.inventory.potions))
    _open(m, c)
    assert c.opened and c.loot in config.CHEST_WEIGHTS
    assert any(e[0] == "chest" for e in m.events)
    gained = {"ammo": p.ammo - before[0], "money": p.money - before[1], "xp": p.xp - before[2]}
    if c.loot in ("mana_potion", "heal_potion"):
        assert p.inventory.potions.get(c.loot, 0) == before[3].get(c.loot, 0) + 1     # банка, не мана и не жизни
    else:
        assert gained[c.loot] == {"ammo": CHEST_AMMO, "money": CHEST_MONEY, "xp": CHEST_XP}[c.loot]
    after = (p.ammo, p.money, p.xp, dict(p.inventory.potions))
    m.events.clear()
    _open(m, c)
    assert (p.ammo, p.money, p.xp, dict(p.inventory.potions)) == after and not m.events


def test_potion_not_mana(level, monkeypatch):
    """Банка маны из сундука — в ячейку банок, мана не меняется."""
    monkeypatch.setattr(config, "CHEST_WEIGHTS", {"mana_potion": 1})
    m = level
    m.blue.mana = 0
    _open(m, m.chests[0])
    assert m.blue.inventory.potions.get("mana_potion") == 1 and m.blue.mana == 0


def test_full_stack_potion_excluded(level, monkeypatch):
    """Стек банок полон — банка не выпадает, выпадает другое."""
    monkeypatch.setattr(config, "CHEST_WEIGHTS", {"mana_potion": 5, "ammo": 1})
    m = level
    m.blue.inventory.potions["mana_potion"] = POTION_STACK
    for c in m.chests[:5]:
        _open(m, c)
        assert c.loot == "ammo"


def test_fog_remembers_chests(level):
    """Туман помнит сундук каким видел: открытый вдали остаётся открытым в снимке."""
    m = level
    p = m.blue
    c = m.chests[0]
    _open(m, c)
    assert any(s["id"] == c.id and s["opened"] for s in snapshot(m, p.team)["chests"])
    p.x, p.y = m.adventure.exit                                 # ушёл далеко
    assert any(s["id"] == c.id and s["opened"] for s in snapshot(m, p.team)["chests"])


def test_arena_mana_point_gives_potion(match):
    """Арена: пачка на точке маны кладёт банку маны; стек полон — пачка всё равно пропадает."""
    p = match.blue
    match.mobs.clear()
    match.supply.clear()
    p.mana = 0
    match.ammo_packs[:] = [AmmoPack(p.x, p.y, "mana", SUPPLY_MANA_POTIONS, life=1e9)]
    match.update_ammo(0.01)
    assert p.inventory.potions.get("mana_potion") == SUPPLY_MANA_POTIONS and p.mana == 0 and not match.ammo_packs
    p.inventory.potions["mana_potion"] = POTION_STACK
    match.ammo_packs[:] = [AmmoPack(p.x, p.y, "mana", SUPPLY_MANA_POTIONS, life=1e9)]
    match.update_ammo(0.01)
    assert p.inventory.potions["mana_potion"] == POTION_STACK and not match.ammo_packs
