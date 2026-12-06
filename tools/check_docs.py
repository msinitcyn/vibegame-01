"""Сторож путей в документах: полные пути `duel/...py`, `tests/...py`, `tools/...py`.

Ищет inline-пути в `docs/**/*.md` и `openspec/specs/**/*.md`, которых нет в репозитории.
Исторические пути — в `HISTORY` с причиной; короткие имена и glob/`...` не проверяются.

    .venv/bin/python tools/check_docs.py            # все документы
    .venv/bin/python tools/check_docs.py FILE...    # выбранные
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERN = re.compile(r"`([^`\s]+\.py)`")

# Пути, которых больше нет: только история/план, не инструкции. Причина обязательна.
HISTORY = {
    "duel/server.py": "разложен на пакет duel/server/ в A9",
    "duel/config.py": "разложен на пакет duel/config/ в A6",
    "duel/entities.py": "разложен на пакет duel/entities/ в A8",
    "duel/client/screen_stack.py": "перенесён в duel/screen_stack.py в B3c",
    "tools/dead_methods.py": "появится в A13-3",
}


def documents():
    """Все документы для проверки: docs и спеки OpenSpec."""
    return sorted(Path("docs").rglob("*.md")) + sorted(Path("openspec/specs").rglob("*.md"))


def paths(text):
    """Полные пути из inline-кода; короткие имена и шаблоны пропускаются."""
    for m in PATTERN.finditer(text):
        path = m.group(1)
        if not path.startswith(("duel/", "tests/", "tools/")):
            continue
        if "..." in path or any(ch in path for ch in "*?<>…"):
            continue
        yield path


def missing(paths_to_check):
    """[(файл, строка, путь)]: пути, которых нет и которые не в HISTORY."""
    found = []
    for name in paths_to_check:
        f = Path(name)
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            for path in paths(line):
                if path in HISTORY or (ROOT / path).exists():
                    continue
                found.append((str(f), i, path))
    return found


def main(argv):
    files = argv[1:] or [str(p) for p in documents()]
    bad = missing(files)
    for name, line, path in bad:
        print(f"{name}:{line}: нет {path}")
    if bad:
        print(f"несуществующих путей: {len(bad)}")
        return 1
    print(f"пути в порядке: {len(files)} файлов")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
