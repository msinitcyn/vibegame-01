"""Звуки в пакете сжаты: клиент качает их при первом запуске. Не прошёл — tools/import_sounds.py --compress."""
from pathlib import Path

import pytest

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def is_mono(path):
    """Моно ли MP3 — по заголовку первого кадра (ищем синхрослово)."""
    data = path.read_bytes()
    i = 0
    if data[:3] == b"ID3":                # метка в начале файла: её длина — 4 байта по 7 бит
        i = 10 + sum((b & 0x7F) << s for b, s in zip(data[6:10], (21, 14, 7, 0)))
    while not (data[i] == 0xFF and data[i + 1] & 0xE0 == 0xE0):
        i += 1
    return (data[i + 3] >> 6) == 3


@pytest.mark.parametrize("path", sorted((ASSETS / "sounds").glob("*.mp3")), ids=lambda p: p.stem)
def test_sound_is_mono_and_small(path):
    assert is_mono(path), f"{path.name}: стерео — несжатый"
    assert path.stat().st_size < 300_000, f"{path.name}: слишком большой"
