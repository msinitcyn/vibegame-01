"""Пакет содержимого: в нём все артефакты, герои, эффекты и значки; сборка повторяема и без pygame."""
import json
import subprocess
import sys
import zipfile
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
    assert (tmp_path / "a/core.zip").read_bytes() == (tmp_path / "b/core.zip").read_bytes()


def test_core_zip_has_everything_but_other_music(tmp_path):
    content_pack.build(tmp_path / "pack")
    manifest = json.loads((tmp_path / "pack/manifest.json").read_text(encoding="utf-8"))
    with zipfile.ZipFile(tmp_path / "pack/core.zip") as z:
        assert set(z.namelist()) == {rel for rel in manifest["files"] if content_pack.is_core(rel)}
        assert manifest["first_music"] in z.namelist()
        for track in manifest["core_music"]:        # музыка роликов — сразу: вступительный ролик при первом запуске
            assert track in z.namelist()
        assert z.read("content.json") == (tmp_path / "pack/content.json").read_bytes()
    movie = json.loads((content_pack.ASSETS / "movies" / "intro" / "movie.json").read_text(encoding="utf-8"))
    assert "music/" + movie["music"] in manifest["core_music"]
    assert manifest["bundle"] == {"path": "core.zip", "size": (tmp_path / "pack/core.zip").stat().st_size}


def test_pack_builds_without_pygame(tmp_path):
    code = ("import sys; sys.modules['pygame'] = None\n"
            "from duel import content_pack\n"
            f"print(content_pack.build({str(tmp_path / 'p')!r}))")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
