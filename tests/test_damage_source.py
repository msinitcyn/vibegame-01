"""У каждого урона — источник: все вызовы hurt_player / hurt_unit в коде игры передают by= явно (кому заслуга;
None — ничей: мобы, земля мобов). Иначе золото за урон молча уйдёт не тому."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_every_damage_call_names_its_source():
    bare = []
    for path in sorted((ROOT / "duel").rglob("*.py")):
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\.hurt_(player|unit)\(", line) and "def hurt_" not in line and "by=" not in line:
                bare.append(f"{path.relative_to(ROOT)}:{no}: {line.strip()}")
    assert bare == []
