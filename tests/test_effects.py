"""Эффекты как таблица: множители, флаги, получаемый урон и производные имена."""
import pytest

from duel import config, effects
from duel.entities import Bullet
from tests.conftest import DT, new_match


def test_two_slows_multiply():
    m = new_match()
    b = m.blue
    base = b.speed
    b.apply("sapped")
    b.apply("slow")
    assert b.speed == pytest.approx(base * (1 - config.SPEEDSTEAL) * (1 - config.WATER_SLOW))


def test_taken_effect_increases_bullet_damage():
    m = new_match()
    b, r = m.blue, m.red
    r.apply("hexed")
    hp = r.hp
    m.bullets = [Bullet(r.x, r.y, 0, 0, b)]
    m.update_bullets(DT)
    assert r.hp == hp - config.BULLET_DAMAGE * config.HEX_TAKEN


def test_effect_flags_and_derived_tables():
    assert effects.has_flag(type("U", (), {"effects": {"nofire": 1}})(), "nofire")
    assert set(config.WEAPON_ITEMS) == {"triple", "wavy", "rapid"}
    assert config.DURATION["freeze"] == 3.0 and config.DURATION["immune"] == 6
    assert {"freeze", "nofire", "slow"} <= set(config.BAD_EFFECTS)


def test_give_step_artifact_and_immune_reflect():
    m = new_match()
    b, r = m.blue, m.red
    m.apply_item(b, "foe_freeze")
    assert "freeze" in r.effects
    r.effects.pop("freeze")
    r.apply("immune")
    m.apply_item(b, "foe_freeze")
    assert "freeze" not in r.effects
    assert m.events[-1][0] == "immune"
