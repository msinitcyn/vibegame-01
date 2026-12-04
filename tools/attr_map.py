"""Карта атрибутов `Game`: кто пишет и кто читает `self.*` в приложении и его миксинах.

Нужна для шагов, где общее состояние `Game` разносится по владельцам (A5): видно, какие поля
делят несколько миксинов, а какие живут в одном. Разбор — по AST, без запуска игры.

    .venv/bin/python tools/attr_map.py            # таблица Markdown
    .venv/bin/python tools/attr_map.py --tsv      # то же таблицами через табуляцию
    .venv/bin/python tools/attr_map.py --attr snap   # одно поле: кто пишет и читает
"""
import argparse
import ast
import collections
import glob
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [str(ROOT / "duel" / "game.py"), str(ROOT / "duel" / "screen_table.py")] + sorted(
    glob.glob(str(ROOT / "duel" / "client_*.py"))) + sorted(glob.glob(str(ROOT / "duel" / "screens*.py")))


def classes():
    """{файл: класс: (пишет, читает)} — атрибуты `self.X` без имён методов."""
    out, methods = {}, set()
    for name in FILES:
        tree = ast.parse(Path(name).read_text(encoding="utf-8"), name)
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            writes, reads = set(), set()
            for sub in ast.walk(node):
                if (isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name)
                        and sub.value.id == "self"):
                    (writes if isinstance(sub.ctx, ast.Store) else reads).add(sub.attr)
            methods |= {n.name for n in node.body if isinstance(n, ast.FunctionDef)}
            out[f"{Path(name).relative_to(ROOT)}:{node.name}"] = (writes, reads)
    # вызовы методов соседних миксинов выглядят как чтение self.метод — это не состояние
    return {key: (writes - methods - {"__dict__"}, reads - methods - {"__dict__"})
            for key, (writes, reads) in out.items()}


def ownership(parsed):
    """{атрибут: (пишут, читают)} — классы в алфавитном порядке."""
    by_attr = collections.defaultdict(lambda: (set(), set()))
    for key, (writes, reads) in parsed.items():
        cls = key.split(":")[1]
        for attr in writes:
            by_attr[attr][0].add(cls)
        for attr in reads:
            by_attr[attr][1].add(cls)
    return by_attr


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tsv", action="store_true", help="таблицы через табуляцию вместо Markdown")
    ap.add_argument("--attr", help="показать только это поле")
    args = ap.parse_args()
    by_attr = ownership(classes())
    if args.attr:
        writes, reads = by_attr[args.attr]
        print(f"пишут:  {', '.join(sorted(writes)) or '—'}")
        print(f"читают: {', '.join(sorted(reads)) or '—'}")
        return
    rows = sorted(by_attr.items(), key=lambda kv: -(len(kv[1][0]) + len(kv[1][1])))
    if args.tsv:
        for attr, (writes, reads) in rows:
            print(f"{attr}\t{','.join(sorted(writes))}\t{','.join(sorted(reads))}")
        return
    print("| Атрибут | Пишут | Читают |")
    print("|---|---|---|")
    for attr, (writes, reads) in rows:
        print(f"| `{attr}` | {', '.join(sorted(writes)) or '—'} | {', '.join(sorted(reads)) or '—'} |")


if __name__ == "__main__":
    main()
