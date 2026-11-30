"""Общие шаги артефактов: урон, лечение, кража, притяжение, телепорт, пули и призыв."""
from duel.config import NAPALM_DAMAGE, PULL_FORCE
from duel.entities import Bullet, Mob
from duel.field import F
from duel.snapshot import snapshot
from tests.conftest import DT, new_match


def test_damage_area_hits_mobs_and_heal():
    m = new_match()
    b = m.blue
    mob = Mob(*F().arena, hp=20)
    m.mobs.append(mob)
    m.apply_step(b, m.red, ("damage_area", "mobs", "arena", 300, NAPALM_DAMAGE))
    assert mob.hp == 20 - NAPALM_DAMAGE
    b.hp = 5
    m.apply_step(b, m.red, ("heal", "self", 4))
    assert b.hp == 9


def test_steal_pull_teleport_and_clear_bullets():
    m = new_match()
    b, r = m.blue, m.red
    m.apply_step(b, r, ("steal", "rapid", "sapped"))
    assert "rapid" in b.effects and "sapped" in r.effects
    r.x, r.y = b.x + 100, b.y
    m.apply_step(b, r, ("pull", 200, PULL_FORCE))
    m.update_pull_zones(0.4)
    assert r.x < b.x + 100
    r.x, r.y = b.x + 120, b.y
    m.apply_step(b, r, ("teleport", "behind"))
    assert F().left <= b.x <= F().right and F().top <= b.y <= F().bottom
    assert not m.blocked(b.x, b.y, b.radius)
    shot = Bullet(b.x + 20, b.y, 0, 0, r)
    m.bullets.append(shot)
    m.apply_step(b, r, ("clear_bullets",))
    assert not shot.alive


def test_summon_lives_fights_and_expires():
    m = new_match()
    b, r = m.blue, m.red
    r.x, r.y = b.x + 40, b.y
    m.apply_step(b, r, ("summon", "wolf", "chase"))
    wolf = m.summons[0]
    hp = r.hp
    m.update_summons(1.1)
    assert r.hp < hp or wolf.x > b.x
    assert snapshot(m)["summons"][0]["kind"] == "wolf"
    wolf.life = 0.01
    m.update_summons(DT)
    assert not m.summons


def test_summon_can_be_killed_and_block_type_waits():
    m = new_match()
    b, r = m.blue, m.red
    m.apply_step(b, r, ("summon", "wolf", "chase"))
    wolf = m.summons[0]
    wolf.hurt(99)
    m.update_summons(DT)
    assert not m.summons
    m.apply_step(b, r, ("summon", "cloud", "turret"))
    cloud = m.summons[0]
    assert cloud.behavior == "turret" and cloud.range > 0
    cloud.life = 0
    m.update_summons(DT)
    assert not m.summons


def test_damage_push_and_dash_steps():
    m = new_match()
    b, r = m.blue, m.red
    hp = r.hp
    m.apply_step(b, r, ("damage", "foe", 2))
    assert r.hp == hp - 2
    r.x, r.y = b.x + 80, b.y
    m.apply_step(b, r, ("push", 200, 50))
    m.update_pull_zones(0.4)
    assert r.x > b.x + 80
    r.x, r.y = b.x + 20, b.y
    m.apply_step(b, r, ("dash", 100))
    assert F().left <= b.x <= F().right and F().top <= b.y <= F().bottom


def test_zone_aura_heals_and_burns():
    m = new_match(); b, r = m.blue, m.red
    b.hp = 10
    m.apply_step(b, r, ("zone", 120, 2.0, None, "slow", 3, True))
    m.update_zones(0.5)
    assert b.hp > 10
    r.x, r.y = b.x, b.y
    m.update_zones(0.5)
    assert "slow" in r.effects
