"""Переводы. Тексты — данные: assets/lang/<язык>.json (ключ -> строка). Пока в игре только английский (LANGS):
новые строки пишем только в en.json, а русский и финский (SHELVED) лежат до перевода «скопом».

t("ключ", **числа) — строка на текущем языке. Нет перевода — английская, нет и её — русская.
Числа подставляются через {имя}, например t("popup.ammo", n=20).
"""
import sys

LANGS = {"en": "English"}                         # языки в игре (меню выбора языка — из них)
SHELVED = {"ru": "Русский", "fi": "Suomi"}         # отложены до перевода скопом (тексты не удаляем)
DEFAULT_LANG = "en"
_lang = DEFAULT_LANG


def guess_lang():
    """Язык системы, если он есть в игре (ru_RU.UTF-8 -> ru; на Windows — Russian_Russia), иначе английский.
    Только чтобы подсветить строку на экране выбора языка при первом запуске."""
    import locale
    import os
    names = {"russian": "ru", "finnish": "fi", "english": "en"}
    cands = [os.environ.get(k, "") for k in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")]
    if sys.platform == "emscripten":                  # браузер: язык из его настроек
        try:
            import platform as js
            cands.insert(0, str(js.window.navigator.language or ""))
        except Exception:
            pass
    try:
        cands.append(locale.getlocale()[0] or "")
    except (ValueError, TypeError):
        pass
    for c in cands:
        c = c.lower()
        for code in LANGS:
            if c[:2] == code:
                return code
        for name, code in names.items():
            if c.startswith(name):
                return code
    return "en"


def set_lang(code):
    global _lang
    _lang = code if code in LANGS else DEFAULT_LANG


def get_lang():
    return _lang


def t(key, **kw):
    text = TEXTS[_lang].get(key) or TEXTS["en"].get(key) or TEXTS["ru"][key]
    return text.format(**kw) if kw else text


def _load():
    """Тексты всех языков из assets/lang/*.json."""
    import json
    from .config import ASSETS
    out = {}
    for path in sorted((ASSETS / "lang").glob("*.json")):
        with open(path, encoding="utf-8") as f:
            out[path.stem] = json.load(f)
    base = out.get("en", {})                  # новые тексты можно добавлять только в en
    for lang, texts in out.items():
        if lang != "en":
            for key, text in base.items():
                texts.setdefault(key, text)
    return out


TEXTS = _load()
