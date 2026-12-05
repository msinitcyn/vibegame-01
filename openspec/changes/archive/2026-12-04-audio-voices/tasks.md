# Tasks

## 1. Менеджер голосов

- [x] 1.1 `duel/audio.py`: `self.channels`, `_free_channel`, `_start_loop`; проверить импорт и `pytest -q tests/test_sounds.py`
- [x] 1.2 `set_loops` сверяет `get_sound() is snd` и перезапускает потерянный цикл, не глуша чужой звук
- [x] 1.3 `set_volumes` и тишина трогают только каналы, где звучит наш цикл

## 2. Тесты

- [x] 2.1 `test_loop_restarts_after_channel_reuse`: канал занят выстрелом — шаги возвращаются, выстрел цел
- [x] 2.2 `test_one_shot_does_not_stop_loop`: выстрел не отбирает канал у шагов
- [x] 2.3 Существующие `tests/test_sounds.py`, `tests/test_keys_volume.py`, `tests/test_movie.py` — зелёные

## 3. Проверки и документация

- [x] 3.1 `pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Быстрый `pytest -q -m "not slow"` — зелёный, < 60 с
- [x] 3.3 Полный `pytest -q` в фоне — зелёный
- [x] 3.4 `openspec validate audio-voices --strict` — зелёный
- [x] 3.5 Refinement в `docs/architecture-plan.md`, итог в новом `docs/arch-tasks/` или `RUNBOOK.md`, если нужно

## Workflow follow-up

- Заархивировать `audio-voices` после проверок.
