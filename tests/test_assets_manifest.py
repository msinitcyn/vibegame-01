"""Манифест иконок: покрытие, хеши, воспроизводимость и защита сборки."""
import json
from pathlib import Path

import pygame

from duel.items import ITEMS
from tools import assets

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "assets/icons/manifest.json"


def _entries():
    return assets.load_manifest(MANIFEST)["icons"]


def test_manifest_covers_every_item():
    data = assets.load_manifest(MANIFEST)
    assert data["version"] == 1
    assert data["hash"] == "sha256-rgba"
    ids = [entry["id"] for entry in data["icons"]]
    assert ids == sorted(ITEMS)
    assert [entry["file"] for entry in data["icons"]] == [
        f"assets/icons/{kind}.png" for kind in sorted(ITEMS)
    ]


def test_every_game_icon_is_32x32_with_alpha_and_matching_hash():
    for entry in _entries():
        width, height, has_alpha, digest = assets.inspect(ROOT / entry["file"])
        assert (width, height) == (32, 32), entry["id"]
        assert has_alpha, entry["id"]
        assert digest == entry["hash"], entry["id"]


def test_every_source_reproduces_its_icon():
    for entry in _entries():
        width, height, _, digest = assets.inspect(ROOT / entry["source"])
        assert (width, height) == (32, 32), (entry["id"], entry["source"])
        assert digest == entry["hash"], (entry["id"], entry["source"])


def test_validate_is_clean():
    errors, _warnings = assets.validate(MANIFEST)
    assert errors == []


def test_build_reproduces_every_icon_from_sources(tmp_path):
    out = tmp_path / "icons"
    assert assets.build(MANIFEST, out) == 0
    entries = _entries()
    assert {path.name for path in out.glob("*.png")} == {
        f"{entry['id']}.png" for entry in entries
    }
    for entry in entries:
        assert assets.pixel_hash(out / f"{entry['id']}.png") == entry["hash"], entry["id"]


def test_build_does_not_overwrite_edited_icon_without_force(tmp_path):
    out = tmp_path / "icons"
    assert assets.build(MANIFEST, out) == 0
    entry = _entries()[0]
    path = out / f"{entry['id']}.png"
    broken = pygame.image.load(str(path))
    broken.fill((1, 2, 3, 255))
    pygame.image.save(broken, str(path))
    broken_hash = assets.pixel_hash(path)
    assert broken_hash != entry["hash"]

    assert assets.build(MANIFEST, out) == 1
    assert assets.pixel_hash(path) == broken_hash

    assert assets.build(MANIFEST, out, force=True) == 0
    assert assets.pixel_hash(path) == entry["hash"]


def _mini_root(tmp_path, entry):
    root = tmp_path / "root"
    icon = root / entry["file"]
    source = root / entry["source"]
    icon.parent.mkdir(parents=True, exist_ok=True)
    source.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes((ROOT / entry["file"]).read_bytes())
    source.write_bytes((ROOT / entry["source"]).read_bytes())
    manifest = root / "manifest.json"
    manifest.write_text(
        json.dumps(
            {"version": 1, "hash": "sha256-rgba", "icons": [entry]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return root, manifest, icon, source


def test_validate_detects_broken_icon_and_source(tmp_path):
    entry = _entries()[0]
    root, manifest, icon, source = _mini_root(tmp_path, entry)
    assert assets.validate(manifest, root=root, items=[entry["id"]]) == ([], [])

    saved = icon.read_bytes()
    icon.unlink()                                   # временная копия, не файл проекта
    errors, _ = assets.validate(manifest, root=root, items=[entry["id"]])
    assert any("нет файла" in error for error in errors), errors
    icon.write_bytes(saved)

    icon.write_bytes(b"not a png")
    errors, _ = assets.validate(manifest, root=root, items=[entry["id"]])
    assert any("не читается" in error for error in errors), errors
    icon.write_bytes(saved)

    pygame.image.save(pygame.Surface((16, 16)), str(icon))
    errors, _ = assets.validate(manifest, root=root, items=[entry["id"]])
    assert any("16×16" in error for error in errors), errors
    icon.write_bytes(saved)

    pygame.image.save(pygame.Surface((32, 32)), str(icon))
    errors, _ = assets.validate(manifest, root=root, items=[entry["id"]])
    assert any("альфа" in error or "не совпадают" in error for error in errors), errors
    icon.write_bytes(saved)

    pygame.image.save(pygame.Surface((32, 32), pygame.SRCALPHA), str(source))
    errors, _ = assets.validate(manifest, root=root, items=[entry["id"]])
    assert any("source не воспроизводит" in error for error in errors), errors
