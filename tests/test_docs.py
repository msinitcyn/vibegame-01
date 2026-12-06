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


def test_instructions_have_no_missing_paths():
    """README/A11–A13 и спеки: полные пути в обратных кавычках существуют (история — в whitelist)."""
    from tools import check_docs

    files = ["docs/arch-tasks/README.md", "docs/arch-tasks/A11.md", "docs/arch-tasks/A12.md",
             "docs/arch-tasks/A13.md"] + [str(p) for p in check_docs.documents()
                                          if str(p).startswith("openspec/specs/")]
    assert check_docs.missing(files) == []


def test_check_docs_reports_missing(tmp_path):
    from tools import check_docs

    doc = tmp_path / "sample.md"
    doc.write_text("см. `duel/no_such_file.py`\n", encoding="utf-8")
    assert check_docs.missing([str(doc)])
