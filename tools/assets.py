"""Манифест иконок артефактов: проверка и сборка.

    .venv/bin/python tools/assets.py validate
    .venv/bin/python tools/assets.py build
    .venv/bin/python tools/assets.py build --check
    .venv/bin/python tools/assets.py build --out /tmp/icons

`assets/icons/manifest.json` — источник истины о том, какой вариант сырья финальный.
`assets/icons` по-прежнему можно править напрямую: `build` не перезапишет отличающийся
файл без `--force` и никогда не удаляет лишние файлы. Проверка «собрать с нуля» —
`build --check` (во временный каталог) или `build --out <пустой каталог>`.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from duel.items import ITEMS  # noqa: E402

MANIFEST = ROOT / "assets/icons/manifest.json"
ICONS_DIR = ROOT / "assets/icons"
HASH_ALGO = "sha256-rgba"
SIZE = (32, 32)
_HEX = re.compile(r"^[0-9a-f]{64}$")


def _ensure_display():
    """convert_alpha() требует видеорежим; в тестах и tools он dummy."""
    if pygame.display.get_surface() is not None:
        return
    if not pygame.display.get_init():
        pygame.display.init()
    pygame.display.set_mode((1, 1))


def inspect(path):
    """(ширина, высота, есть ли альфа, sha256 RGBA-пикселей)."""
    _ensure_display()
    surf = pygame.image.load(str(path))
    width, height = surf.get_size()
    has_alpha = bool(surf.get_flags() & pygame.SRCALPHA)
    digest = hashlib.sha256(pygame.image.tostring(surf.convert_alpha(), "RGBA")).hexdigest()
    return width, height, has_alpha, digest


def pixel_hash(path):
    return inspect(path)[3]


def load_manifest(path=MANIFEST):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: не читается: {exc}") from exc


def _check_structure(manifest, items):
    errors = []
    if not isinstance(manifest, dict):
        return ["манифест: ожидается объект JSON"]
    if manifest.get("version") != 1:
        errors.append("манифест: version должен быть 1")
    if manifest.get("hash") != HASH_ALGO:
        errors.append(f"манифест: hash должен быть {HASH_ALGO}")
    icons = manifest.get("icons")
    if not isinstance(icons, list) or not icons:
        return errors + ["манифест: icons — непустой список"]
    seen = set()
    for index, entry in enumerate(icons):
        where = f"манифест: запись #{index}"
        if not isinstance(entry, dict):
            errors.append(f"{where}: ожидается объект")
            continue
        kind = entry.get("id")
        if not isinstance(kind, str) or not kind:
            errors.append(f"{where}: id — непустая строка")
            continue
        where = f"манифест: {kind}"
        if kind in seen:
            errors.append(f"{where}: id повторяется")
        seen.add(kind)
        if kind not in items:
            errors.append(f"{where}: id нет в ITEMS")
        if entry.get("file") != f"assets/icons/{kind}.png":
            errors.append(f"{where}: file должен быть assets/icons/{kind}.png")
        if entry.get("size") != [SIZE[0], SIZE[1]]:
            errors.append(f"{where}: size должен быть [32, 32]")
        digest = entry.get("hash")
        if not isinstance(digest, str) or not _HEX.match(digest):
            errors.append(f"{where}: hash — sha256 в нижнем регистре")
        source = entry.get("source")
        if not isinstance(source, str) or not source:
            errors.append(f"{where}: source — непустая строка")
        elif Path(source).is_absolute() or ".." in Path(source).parts:
            errors.append(f"{where}: source должен быть относительным путём без ..")
        variant = entry.get("variant")
        if not isinstance(variant, str) or not variant:
            errors.append(f"{where}: variant — непустая строка")
    missing = sorted(set(items) - seen)
    extra = sorted(seen - set(items))
    if missing:
        errors.append("манифест: нет записей для " + ", ".join(missing))
    if extra:
        errors.append("манифест: лишние id " + ", ".join(extra))
    return errors


def _check_file(root, entry, field, need_alpha=False):
    """Проверить PNG из манифеста; вернуть (ошибки, хеш)."""
    kind = entry["id"]
    path = root / entry[field]
    if not path.exists():
        return [f"{kind}: нет файла {entry[field]}"], None
    try:
        width, height, has_alpha, digest = inspect(path)
    except (OSError, pygame.error) as exc:
        return [f"{kind}: {entry[field]} не читается: {exc}"], None
    errors = []
    if (width, height) != SIZE:
        errors.append(f"{kind}: {entry[field]} — {width}×{height}, нужно 32×32")
    if need_alpha and not has_alpha:
        errors.append(f"{kind}: {entry[field]} без альфа-канала")
    return errors, digest


def validate(manifest_path=MANIFEST, root=ROOT, items=None):
    """Проверить манифест и файлы; вернуть (ошибки, предупреждения)."""
    items = list(ITEMS if items is None else items)
    try:
        manifest = load_manifest(manifest_path)
    except ValueError as exc:
        return [str(exc)], []
    errors = _check_structure(manifest, items)
    if errors:
        return errors, []
    warnings = []
    icons_dir = root / "assets/icons"
    files = set()
    for entry in manifest["icons"]:
        kind = entry["id"]
        file_errors, digest = _check_file(root, entry, "file", need_alpha=True)
        errors.extend(file_errors)
        if digest is not None and digest != entry["hash"]:
            errors.append(f"{kind}: пиксели не совпадают с манифестом")
        source_errors, source_digest = _check_file(root, entry, "source")
        errors.extend(source_errors)
        if source_digest is not None and source_digest != entry["hash"]:
            errors.append(f"{kind}: source не воспроизводит иконку")
        files.add(entry["file"])
    if icons_dir.is_dir():
        known = {Path(name).name for name in files}
        for path in sorted(icons_dir.glob("*.png")):
            if path.name not in known:
                warnings.append(f"assets/icons: лишний PNG {path.name} (не в манифесте)")
    return errors, warnings


def _copy_atomic(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=dst.name + ".", suffix=".tmp", dir=dst.parent)
    try:
        with os.fdopen(fd, "wb") as out, src.open("rb") as inp:
            shutil.copyfileobj(inp, out)
        os.replace(tmp_name, dst)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise


def build(manifest_path=MANIFEST, out=ICONS_DIR, force=False, check=False):
    """Собрать иконки из source. Возвращает 0/1; ничего не удаляет."""
    try:
        manifest = load_manifest(manifest_path)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    errors = _check_structure(manifest, list(ITEMS))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    if check:
        with tempfile.TemporaryDirectory(prefix="icons-check-") as tmp:
            rc = build(manifest_path, Path(tmp), force=False, check=False)
            if rc != 0:
                return rc
            for entry in manifest["icons"]:
                built = Path(tmp) / f"{entry['id']}.png"
                if not built.exists() or pixel_hash(built) != entry["hash"]:
                    print(f"{entry['id']}: сборка не совпала с манифестом", file=sys.stderr)
                    return 1
            print(f"проверка: {len(manifest['icons'])} иконок собираются из source")
            return 0
    target = Path(out)
    target.mkdir(parents=True, exist_ok=True)

    conflicts = []
    for entry in manifest["icons"]:
        kind = entry["id"]
        source_errors, source_digest = _check_file(ROOT, entry, "source")
        if source_errors:
            errors.extend(source_errors)
        elif source_digest != entry["hash"]:
            errors.append(f"{kind}: source не воспроизводит иконку")
        path = target / f"{kind}.png"
        if path.exists() and not force:
            try:
                if pixel_hash(path) != entry["hash"]:
                    conflicts.append(kind)
            except (OSError, pygame.error) as exc:
                errors.append(f"{kind}: {path} не читается: {exc}")
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    if conflicts:
        print(
            "не перезаписываю отличающиеся иконки: "
            + ", ".join(conflicts)
            + " (правка вручную? обновите манифест или используйте --force)",
            file=sys.stderr,
        )
        return 1

    written = skipped = 0
    for entry in manifest["icons"]:
        kind = entry["id"]
        path = target / f"{kind}.png"
        if path.exists() and pixel_hash(path) == entry["hash"]:
            skipped += 1
            continue
        _copy_atomic(ROOT / entry["source"], path)
        written += 1
    print(f"собрано: {written}, уже на месте: {skipped}, всего: {len(manifest['icons'])}")
    print(f"каталог: {target}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Манифест иконок артефактов")
    sub = parser.add_subparsers(dest="command", required=True)
    p_validate = sub.add_parser("validate", help="проверить манифест и иконки")
    p_validate.add_argument("--manifest", default=str(MANIFEST))
    p_build = sub.add_parser("build", help="собрать иконки из source")
    p_build.add_argument("--manifest", default=str(MANIFEST))
    p_build.add_argument("--out", default=str(ICONS_DIR), help="каталог назначения")
    p_build.add_argument("--force", action="store_true", help="перезаписать отличающиеся файлы")
    p_build.add_argument("--check", action="store_true", help="собрать во временный каталог и сравнить")
    args = parser.parse_args(argv)

    if args.command == "validate":
        errors, warnings = validate(args.manifest)
        for warning in warnings:
            print(warning)
        for error in errors:
            print(error, file=sys.stderr)
        if errors:
            print(f"ошибок: {len(errors)}", file=sys.stderr)
            return 1
        print(f"иконок: {len(ITEMS)}, манифест в порядке")
        return 0
    return build(args.manifest, Path(args.out), args.force, args.check)


if __name__ == "__main__":
    raise SystemExit(main())
