"""Пакет содержимого: в нём все артефакты, герои, эффекты и значки; сборка повторяема и без pygame."""
import json
import subprocess
import sys
from pathlib import Path

from duel import content_pack, effects
from duel.heroes import PLAYABLE_HEROES
from duel.items import ARTIFACTS

ROOT = Path(__file__).resolve().parents[1]


def test_pack_has_every_item_hero_effect_and_icon(tmp_path):
    version = content_pack.build(tmp_path / "pack")
    manifest = json.loads((tmp_path / "pack/manifest.json").read_text(encoding="utf-8"))
    data = json.loads((tmp_path / "pack/content.json").read_text(encoding="utf-8"))
    assert manifest["version"] == version and "content.json" in manifest["files"]
    assert set(data["items"]) == set(ARTIFACTS)
    assert set(data["heroes"]["playable"]) == set(PLAYABLE_HEROES) == set(data["shops"])
    assert set(effects.EFFECTS) <= set(data["effects"]["durations"]) | set(data["effects"]["flags"])
    for kind, item in data["items"].items():
        if item["icon"]:
            assert item["icon"] in manifest["files"], kind
        assert data["texts"]["en"]["item"][kind] and data["texts"]["en"]["help"][kind]
    icons = json.loads((ROOT / "assets/icons/manifest.json").read_text(encoding="utf-8"))
    files = [e["file"] for v in icons.values() if isinstance(v, list) for e in v if isinstance(e, dict) and "file" in e]
    for f in files:
        assert f.removeprefix("assets/") in manifest["files"], f
    for rel, meta in manifest["files"].items():
        assert (tmp_path / "pack/files" / rel).stat().st_size == meta["size"]


def test_pack_is_deterministic(tmp_path):
    assert content_pack.build(tmp_path / "a") == content_pack.build(tmp_path / "b")


def test_pack_builds_without_pygame(tmp_path):
    code = ("import sys; sys.modules['pygame'] = None\n"
            "from duel import content_pack\n"
            f"print(content_pack.build({str(tmp_path / 'p')!r}))")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
