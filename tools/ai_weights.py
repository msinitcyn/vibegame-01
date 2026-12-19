"""Отчёт весов сети ИИ-бота: что сеть ценит в вариантах (линейная часть оценки) и какие общие входы влияют сильнее.

    .venv/bin/python tools/ai_weights.py all-v2              # assets/ai/all-v2.json
    .venv/bin/python tools/ai_weights.py all-v2-best --top 30
    .venv/bin/python tools/ai_weights.py path/to/net.json

Линейная часть: оценка варианта = Σ вес × признак + … — плюс: вариант с этим признаком сеть любит, минус — избегает
(признаки нормированы примерно в [0, 1], поэтому веса сравнимы). Общие входы — по норме их столбца в первом слое:
чем больше, тем сильнее вход влияет на решения (знака нет: влияние идёт через всю сеть).
"""
import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from duel.ai_policy import AI_DIR, FORMAT  # noqa: E402


def report(data, top=25):
    lines = []
    names = data["option_inputs"]
    w = data["linear"]["w"][0]
    pairs = sorted(zip(names, w), key=lambda p: -abs(p[1]))
    lines.append(f"Сеть {data.get('name', '?')}: признаков варианта {len(names)}, общих входов {len(data['inputs'])}")
    info = data.get("info") or {}
    if info:
        lines.append("Обучение: " + ", ".join(f"{k} {v}" for k, v in info.items()))
    lines.append("")
    lines.append("Признаки варианта (линейная часть), по убыванию силы:")
    for n, v in pairs[:top]:
        lines.append(f"  {v:+8.3f}  {n}")
    lines.append("")
    first = data["trunk"][0]["w"]
    norms = [math.sqrt(sum(row[j] ** 2 for row in first)) for j in range(len(data["inputs"]))]
    ranked = sorted(zip(data["inputs"], norms), key=lambda p: -p[1])
    lines.append("Общие входы, по силе влияния (норма столбца первого слоя):")
    for n, v in ranked[:top]:
        lines.append(f"  {v:8.3f}  {n}")
    lines.append("  …самые слабые: " + ", ".join(n for n, _ in ranked[-5:]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("name", help="имя сети в assets/ai/ или путь к .json")
    ap.add_argument("--top", type=int, default=25)
    a = ap.parse_args(argv)
    path = Path(a.name)
    if not path.suffix:
        path = AI_DIR / f"{a.name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        raise SystemExit(f"{path}: формат {data.get('format')}, отчёт — для формата {FORMAT}")
    print(report(data, a.top))


if __name__ == "__main__":
    main()
