"""Пакет содержимого для тонких клиентов: всё, что нужно для отрисовки и интерфейса, без правил игры.

    build(out_dir) -> версия (хеш)

В out_dir:
    content.json   — данные: константы конфига, артефакты, герои, эффекты, магазины, тексты по языкам
    manifest.json  — версия пакета и файлы ресурсов: путь -> {"sha": хеш, "size": байт}
    core.zip       — всё, без чего не начать игру, одним архивом (остальная музыка — отдельно)
    files/<путь>   — сами файлы (значки, спрайты, звуки, музыка, шрифты, эффекты, тексты, схема протокола)
Клиент скачивает manifest.json, сравнивает хеши с кешем и докачивает только изменившиеся файлы; в первый раз
(не хватает почти всего) берёт core.zip: сотни мелких файлов по одному качаются в разы дольше.
Версия — хеш content.json и списка файлов: одинаковые исходники — одна версия.
"""
import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
ASSET_DIRS = ("icons", "sprites", "sounds", "music", "fonts", "effects", "lang", "ground_variants",
              "movies", "protocol", "records", "scenarios")
ASSET_FILES = ("icon.png",)
SKIP_SUFFIXES = (".py", ".pyc", ".md")
FORMAT = 1
FIRST_MUSIC = "music/background-normal-01.mp3"      # для меню — в core.zip; прочая музыка потом, кроме музыки роликов


def _jsonable(value):
    """Значение в JSON-вид (кортежи — списки, множества — отсортированные списки) или исключение."""
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_jsonable(v) for v in value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    raise TypeError(type(value).__name__)


def config_values():
    """Все публичные константы конфига, которые можно записать в JSON."""
    from . import config
    out = {}
    for name in sorted(dir(config)):
        if not name.isupper() or name.startswith("_"):
            continue
        try:
            out[name] = _jsonable(getattr(config, name))
        except TypeError:
            continue
    return out


def items_data():
    from . import items
    from .config import CAST_AIM, ICON_ALIAS, ICON_ART_DIR
    out = {}
    for kind, a in items.ARTIFACTS.items():
        out[kind] = {
            "target": a.target, "color": list(a.color), "level": a.level, "hero": a.hero,
            "charges": a.charges, "targets": sorted(a.targets) if a.targets else [],
            "range": CAST_AIM.get(kind, (a.range, None))[0], "area": CAST_AIM.get(kind, (None, None))[1], "price": items.item_price(kind), "cast": items.is_cast(kind),
            "mana": items.mana_cost(kind) if items.is_cast(kind) else 0, "need_level": items.need_level(kind),
            "ring": list(items.ring_color(kind)), "icon": _icon(kind, ICON_ALIAS, ICON_ART_DIR),
            # табличка каста на экране выбора: [что (stat.<что>), значение с единицей, рост с уровнем]
            "stats": [[what, value + items.STAT_UNIT.get(what, ""), grow]
                      for what, value, grow in items.cast_stats_raw(kind)],
        }
    return out


def _icon(kind, alias, folder):
    """Файл значка в пакете (icons/<имя>.png) или None — рисуется кодом клиента."""
    name = alias.get(kind, kind)
    return f"icons/{name}.png" if (Path(folder) / f"{name}.png").exists() else None


def heroes_data():
    from . import heroes
    from .config import HEROES
    return {
        "playable": list(heroes.PLAYABLE_HEROES),
        "factions": list(heroes.FACTIONS),
        "faction": dict(heroes.HERO_FACTION),
        "all": _jsonable(HEROES),
        "stats": _jsonable(heroes.STATS),
        "card_stats": {h: _jsonable(heroes.card_stats(h)) for h in heroes.PLAYABLE_HEROES},
    }


def shops_data():
    from . import items
    from .heroes import PLAYABLE_HEROES
    return {h: {"stock": _jsonable(items.shop_items(h)), "casts": list(items.hero_casts(h))}
            for h in PLAYABLE_HEROES}


def effects_data():
    from . import effects, items
    return {"durations": _jsonable(effects.durations()), "flags": _jsonable(effects.flags()),
            "bad": sorted(effects.bad_effects()), "icon": dict(items.EFFECT_ICON)}


def texts_data():
    """Готовые тексты по языкам: имена и описания артефактов (с числами из конфига)."""
    from . import i18n, items
    out = {}
    was = i18n._lang
    for code in i18n.LANGS:
        i18n.set_lang(code)
        out[code] = {"item": {k: items.item_name(k) for k in items.ARTIFACTS},
                     "help": {k: items.item_help(k) for k in items.ARTIFACTS}}
    if was:
        i18n.set_lang(was)
    return out


def fields_data():
    """Геометрия поля по режимам — из неё клиент сам рисует фон (чья каждая клетка;
    client/scripts/render/field_bg.gd). Координаты — поля (y от верха окна, поле — с top)."""
    from . import field
    from .config import CELL_COLS, CELL_ROWS
    from .adventure import level_field
    out = {}
    for mode, f in [(m, field.for_mode(m)) for m in ("1v1", "2v2")] + [("adventure", level_field())]:
        out[mode] = {
            "left": f.left, "right": f.right, "top": f.top, "bottom": f.bottom,
            "arena": list(f.arena),
            "cols": CELL_COLS, "rows": CELL_ROWS, "lands": list(f.lands),      # чья каждая клетка, по номерам
        }
    return out


def content():
    from .logs import version
    return {"format": FORMAT, "game": version(), "config": config_values(), "items": items_data(),
            "heroes": heroes_data(), "shops": shops_data(), "effects": effects_data(), "texts": texts_data(),
            "fields": fields_data()}


def asset_files():
    """Файлы ресурсов пакета: [(путь в пакете, путь на диске)] по порядку."""
    out = []
    for name in ASSET_FILES:
        p = ASSETS / name
        if p.is_file():
            out.append((name, p))
    for d in ASSET_DIRS:
        base = ASSETS / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix not in SKIP_SUFFIXES and "__pycache__" not in p.parts:
                out.append((p.relative_to(ASSETS).as_posix(), p))
    return out


def _sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def core_music():
    """Музыка, нужная сразу: дорожка меню и дорожки роликов (movies/<имя>/movie.json «music» — имя файла
    в assets/music): вступительный ролик идёт при первом запуске, до докачки остальной музыки."""
    out = {FIRST_MUSIC}
    for movie in sorted((ASSETS / "movies").glob("*/movie.json")):
        track = json.loads(movie.read_text(encoding="utf-8")).get("music", "")
        if track:
            out.add(f"music/{track}")
    return sorted(out)


def is_core(rel):
    """Нужен ли файл до начала игры (client/scripts/content/pack.gd качает такие первыми)."""
    return not rel.startswith("music/") or rel in core_music()


def _bundle(out_dir, files):
    """core.zip: файлы is_core под теми же путями; время в архиве постоянное — одинаковые файлы дают один архив."""
    path = out_dir / "core.zip"
    with zipfile.ZipFile(path, "w") as z:
        for rel in sorted(files):
            if not is_core(rel):
                continue
            info = zipfile.ZipInfo(rel, (2020, 1, 1, 0, 0, 0))
            packed = rel.endswith((".png", ".mp3", ".gz"))            # уже сжаты
            info.compress_type = zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED
            z.writestr(info, (out_dir / "files" / rel).read_bytes())
    return {"path": path.name, "size": path.stat().st_size}


def build(out_dir):
    """Собрать пакет в out_dir (старое содержимое заменяется). Возвращает версию."""
    out_dir = Path(out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "files").mkdir(parents=True)
    data = json.dumps(content(), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    files = {"content.json": {"sha": _sha(data), "size": len(data)}}
    for rel, src in asset_files():
        raw = src.read_bytes()
        files[rel] = {"sha": _sha(raw), "size": len(raw)}
        dst = out_dir / "files" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src, dst)
        except OSError:
            shutil.copyfile(src, dst)
    version = _sha(json.dumps(files, sort_keys=True).encode())
    (out_dir / "content.json").write_bytes(data)
    (out_dir / "files" / "content.json").write_bytes(data)
    manifest = {"format": FORMAT, "version": version, "files": files, "first_music": FIRST_MUSIC,
                "core_music": core_music(),
                "bundle": _bundle(out_dir, files)}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                           encoding="utf-8")
    return version
