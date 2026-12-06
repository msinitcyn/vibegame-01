"""A13-3: имена `ScreenContext` ведут к живым методам/полям, а не в пустоту."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "duel" / "screen_context.py").read_text(encoding="utf-8")

# Поля, которые заводятся позже первого кадра; причина — рядом.
DEFERRED = {
    "_addresses": "кэш адресов сервера, Lobby.create_own_server",
    "_help_focus": "фокус справки, ставится при открытии вкладки",
    "about_row": "строка «Об игре», ставится при открытии",
    "help_land": "земля справки, ставится при выборе квадратика",
    "land_index": "индекс земли справки, ставится при выборе",
    "shop_hover": "наведение на магазин, ставится в draw_shops",
    "item_hover": "наведение на артефакт, ставится при движении мыши",
    "drag_item": "перетаскиваемый артефакт, ставится при захвате",
    "_big_field": "поверхность 2×2, создаётся в первом кадре",
    "_field_bg": "фон поля, создаётся в первом кадре",
    "_scene_field": "сценка справки, создаётся при показе",
    "mouse_quiet": "флаг «мышь не двигалась», ставится в on_mouse_move",
    "pick_ctl": "контроллер выбора, создаётся в open_pick",
    "web_tried": "флаг попытки веб-подключения, ставится в open_join",
}


def _names(pattern):
    return set(re.search(pattern, SOURCE, re.S).group(1).split())


def test_screen_methods_resolve(game):
    methods = _names(r"_SCREEN_METHODS = frozenset\(\"\"\"(.*?)\"\"\"")
    missing = [n for n in sorted(methods) if not hasattr(game, n)]
    assert not missing, missing


def test_forward_fields_exist_or_deferred(game):
    pairs = re.findall(r'(\w+) = _forward\("(\w+)"\)', SOURCE)
    missing = []
    for attr, field in pairs:
        try:
            getattr(game, field)
        except AttributeError:
            if field not in DEFERRED:
                missing.append((attr, field))
    assert not missing, missing


def test_static_screen_methods_resolve(game):
    inner = re.search(r"_SCREEN_STATIC_METHODS = frozenset\(\[(.*?)\]\)", SOURCE, re.S).group(1)
    static = {a or b for a, b in re.findall(r"'([^']+)'|\"([^\"]+)\"", inner)}
    for name in sorted(static):
        assert hasattr(game, name), name
