"""Пакет entities: старые импорты, отсутствие циклов, размеры файлов и браузерная сборка."""

import os
import subprocess
import sys
from pathlib import Path

from duel import entities
from duel.entities import common, lanes, mobs, obstacles, pickups, projectiles, summons, units, zones

ROOT = Path(__file__).resolve().parents[1]

CLASS_NAMES = [
    "Unit", "Player", "Clone",
    "Mob", "MobShot",
    "Bullet", "Beam", "_Point",
    "Summon", "Sentry", "Obstacle",
    "Zone", "PullZone", "FireRing",
    "IceTrail", "WaterPuddle", "AcidRain", "Wall", "Rocket", "Blast", "Smoke", "FireTrail",
    "Wind", "Surge", "WaterLane", "BlackHole", "BoneHands", "Flask",
    "Artifact", "AmmoPack", "SupplyPoint", "Money", "Shop",
]
HELPER_NAMES = ["make_bullets", "zone_at", "in_arena", "push_out_of_arena", "dist_to_segment"]
MODULES = [common, lanes, mobs, obstacles, pickups, projectiles, summons, units, zones]


def test_all_old_names_are_available_from_duel_entities():
    expected = set(CLASS_NAMES + HELPER_NAMES)
    assert set(entities.__all__) == expected
    for name in expected:
        assert getattr(entities, name) is not None, name
        assert getattr(entities, name).__module__.startswith("duel.entities"), name


def test_reexports_are_the_same_objects_as_submodules():
    owners = {
        "Unit": units, "Player": units, "Clone": units,
        "Mob": mobs, "MobShot": mobs,
        "Bullet": projectiles, "Beam": projectiles, "_Point": projectiles,
        "make_bullets": projectiles,
        "Summon": summons, "Sentry": summons, "Obstacle": obstacles,
        "Zone": zones, "PullZone": zones, "FireRing": zones, "IceTrail": zones,
        "WaterPuddle": zones, "AcidRain": zones, "Wall": zones,
        "Artifact": pickups, "AmmoPack": pickups, "SupplyPoint": pickups, "Money": pickups, "Shop": pickups,
        "zone_at": common, "in_arena": common, "push_out_of_arena": common,
        "dist_to_segment": common,
    }
    for name, module in owners.items():
        assert getattr(entities, name) is getattr(module, name), name


def test_package_files_are_under_500_lines():
    package = ROOT / "duel" / "entities"
    assert not (ROOT / "duel" / "entities.py").exists()
    sizes = {p.name: len(p.read_text(encoding="utf-8").splitlines())
             for p in sorted(package.glob("*.py"))}
    assert sizes and max(sizes.values()) < 500, sizes
    assert sizes["units.py"] > 300 and sizes["zones.py"] > 200    # классы действительно разъехались


def test_each_module_imports_without_cycles():
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", DUEL_NO_UPDATE_CHECK="1")
    for module in ("common", "mobs", "pickups", "projectiles", "summons", "units", "zones"):
        subprocess.run(
            [sys.executable, "-c", f"import duel.entities.{module}"],
            cwd=ROOT, env=env, check=True, capture_output=True, text=True,
        )
    subprocess.run(
        [sys.executable, "-c", "import duel.entities, duel.match, duel.snapshot"],
        cwd=ROOT, env=env, check=True, capture_output=True, text=True,
    )


def test_browser_build_copies_entities_package(tmp_path):
    from tools.build_web import copy_tree

    copy_tree(ROOT / "duel", tmp_path / "duel", convert=False)
    assert (tmp_path / "duel" / "entities" / "__init__.py").is_file()
    assert (tmp_path / "duel" / "entities" / "units.py").is_file()
    assert (tmp_path / "duel" / "entities" / "zones.py").is_file()
    assert not (tmp_path / "duel" / "entities.py").exists()
