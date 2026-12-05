"""Сторож документации: спеки OpenSpec должны проходить строгую проверку.

Тест быстрый и не ходит в сеть. Если CLI `openspec` не установлен (например, в чужом окружении),
тест пропускается: отсутствие инструмента — не расхождение спек.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _openspec():
    exe = shutil.which("openspec")
    if not exe:
        pytest.skip("openspec CLI не установлен — сторож спек пропущен")
    return exe


def _validate_specs(exe):
    return subprocess.run(
        [exe, "validate", "--specs", "--strict"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _assert_green(proc):
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


def test_specs_validate_strict():
    """`openspec validate --specs --strict` — код 0 (без `| tail`, чтобы не спрятать ошибку)."""
    _assert_green(_validate_specs(_openspec()))


def test_guard_reports_nonzero(monkeypatch):
    """Сторож не молчит, если validate вернул ошибку."""
    class Proc:
        returncode = 1
        stdout = "spec match: очень длинное требование"
        stderr = ""

    monkeypatch.setattr(shutil, "which", lambda _name: "openspec")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: Proc())
    with pytest.raises(AssertionError, match="очень длинное требование"):
        _assert_green(_validate_specs(_openspec()))
