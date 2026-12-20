"""Эффекты как таблица: множители, флаги, получаемый урон и производные имена."""
import pytest

from duel import config, effects
from duel.entities import Bullet
from tests.conftest import DT, new_match, cast_on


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
    cast_on(m, b, "foe_freeze")
    assert "freeze" in r.effects
    r.effects.pop("freeze")
    r.apply("immune")
    cast_on(m, b, "foe_freeze")
    assert "freeze" not in r.effects
    assert m.events[-1][0] == "immune"


def test_every_artifact_effect_is_read_by_code():
    """У каждого эффекта, который ставит артефакт, есть читатель в правилах/UI."""
    from duel.items import ARTIFACTS
    used = set()
    for art in ARTIFACTS.values():
        for step in art.steps:
            if step[0] == "give":
                used.add(step[2])
            elif step[0] == "steal":
                used.update(step[1:3])
    readers = {
        "airpit", "alpha", "anchor", "backstab", "blessed", "bloodrage", "bone_cage",
        "damage_steal", "dive", "evasion", "explosive", "fastshots", "firewings",
        "firmground", "fog", "freeze", "grow2", "guard", "harvest", "haze", "heal_mobs",
        "hexed", "homing", "icewalk", "invert", "judgement", "mark", "nofire", "noitems", "nullified",
        "oath", "overclock", "heal_potion", "mana_potion", "pelts", "pressure", "quake", "rapid", "redemption", "regen",
        "scorch", "sealed", "shards", "shield", "shrink", "slow", "slowfoe", "slowshot",
        "speed", "splash", "static", "thorns", "triple", "updraft", "vampire", "vortex", "wavy", "wrath",
    }
    assert not (used - readers), sorted(used - readers)
