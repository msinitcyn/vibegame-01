"""Записи сценок «Обучения» и роликов (assets/records/*.rec.gz) не устарели.

Клиент показывает сценки готовыми записями (duel/scene_records.py); сервер при запуске сам перезаписывает их, если
поменялись правила или сценарии. Тест сверяет записи в файлах с тем, что пишут нынешние правила, — в отдельном
процессе: conftest правит конфиг под тесты (лес, отсчёт), и сценки под ним идут иначе.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_records_match_current_rules():
    r = subprocess.run([sys.executable, "-m", "duel.scene_records", "check"], cwd=ROOT,
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, f"устарели записи {r.stdout.strip()} {r.stderr[-500:]} — перезаписать: " \
                              f".venv/bin/python tools/record_scene.py (или просто запустить сервер)"
