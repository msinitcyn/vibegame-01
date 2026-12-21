"""Сторож `assets/lang/en.json`: ключи, которые нигде не читаются.

Ищет точные строки-ключи и собираемые префиксы (`"pick.do." + …`, `f"item.{kind}"`). Динамические
семейства — в `PREFIXES` с причиной; `ru.json`/`fi.json` не проверяются (переводы отложены).
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = list(Path(ROOT / "duel").rglob("*.py")) + list(Path(ROOT / "tools").rglob("*.py")) + [ROOT / "main.py"] \
    + list(Path(ROOT / "client/scripts").rglob("*.gd")) \
    + list(Path(ROOT / "client/config").glob("*.json"))   # Godot-клиент: код и правила (navigation.json — тексты кнопок)

# Префиксы, которые собираются в рантайме; причина обязательна.
PREFIXES = {
    "pick.do.": "pick.model: имя стадии выбора",
    "pick.undo.": "pick.model: имя снятой стадии",
    "bot_level.": "bot_level_name: уровень бота",
    "hero.": "имя героя",
    "scenario.": "assets/scenarios/*.json: подсказки комнаты-сценария",
    "item.": "item_name: вид артефакта",
    "help.": "item_help: подсказка артефакта",
    "land.": "имя земли",
    "name.": "имя места",
    "net.err.": "код сетевой ошибки",
    "acc.err.": "код ошибки аккаунта",
    "admin.err.": "код ошибки админ-запроса",
    "aim_mode.": "режим прицела",
    "feat.": "возможность сервера",
    "keys.": "подпись клавиши",
    "lobby.closed.": "причина закрытия лобби",
    "lobby.declined.": "причина отказа",
    "lobby.st.": "статус игрока в лобби",
    "replays.mode.": "режим повтора",
    "settings.": "строка настроек",
    "update.": "состояние обновления",
    "update.err.": "ошибка обновления",
    "basic.": "раздел справки",
    "note.": "заметка",
    "sec.": "секунды",
    "subs.": "подпись",
    "ITEM_PRICES.": "не ключ перевода (префикс цены)",
}


def source_text():
    return "\n".join(p.read_text(encoding="utf-8") for p in FILES)


def dead_keys():
    """Ключи en.json, которые не встречаются ни строкой, ни через известный префикс."""
    texts = json.loads((ROOT / "assets/lang/en.json").read_text(encoding="utf-8"))
    src = source_text()
    prefixes = set(re.findall(r'["\']([a-zA-Z0-9_.]+\.)["\']\s*\+', src))
    prefixes |= set(re.findall(r'f["\']([a-zA-Z0-9_.]+\.)\{', src))
    prefixes |= set(PREFIXES)
    return sorted(k for k in texts if k not in src and not any(k.startswith(p) for p in prefixes))


if __name__ == "__main__":
    bad = dead_keys()
    print("\n".join(bad) if bad else "мёртвых ключей нет")
    raise SystemExit(1 if bad else 0)
