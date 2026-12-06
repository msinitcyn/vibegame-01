"""Мёртвые методы в `duel/`: имя встречается только в собственном определении.

Осторожно: экранные методы и обработчики зовутся по строке (`getattr`), поэтому они исключены.
Отчёт — список; удалять только очевидное (A13-3).
"""
import ast
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted((ROOT / "duel").rglob("*.py"))
SEARCH = list(FILES) + sorted((ROOT / "tests").rglob("*.py")) + sorted((ROOT / "tools").rglob("*.py")) + [ROOT / "main.py"]
DYNAMIC = re.compile(r"^(draw_|prep_|on_|use_|do_|log_|_|.*_key$|.*_click$|.*_mouse$|.*_select$|.*_row$|.*_label$|.*_line$)")
KEEP = {"Api.replays_folder": "публичный API аддонов"}


def methods():
    for path in FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield path, node.name, sub.name, sub.lineno


def candidates():
    """Список (файл, строка, класс, метод) без очевидных динамических/внешних имён."""
    words = Counter()
    for p in SEARCH:
        words.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", p.read_text(encoding="utf-8")))
    dead = []
    for path, cls, name, line in methods():
        if name.startswith("__") or DYNAMIC.match(name) or f"{cls}.{name}" in KEEP:
            continue
        if words[name] <= 1:
            dead.append((str(path.relative_to(ROOT)), line, cls, name))
    return dead


def main():
    dead = candidates()
    for path, line, cls, name in dead:
        print(f"{path}:{line}: {cls}.{name}")
    print(f"кандидатов: {len(dead)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
