# Tasks

## 1. Замер и быстрое разделение

- [x] 1.1 `pytest -q --durations=0`: записать таблицу медленных тестов и время полного прогона в `design.md`
- [x] 1.2 Зарегистрировать `slow`/`fast` в `pyproject.toml`, добавить `fast`-hook в `tests/conftest.py`; проверить `pytest -q -m fast tests/test_imports.py`
- [x] 1.3 Пометить `slow` сетевые модули и долгие партии; проверить `pytest --collect-only -q -m slow` и `-m "not slow"`
- [x] 1.4 Измерить `pytest -q -m "not slow"`; дожать до < 60 с, записать время и число тестов в `design.md`

## 2. Изоляция и параллельность

- [x] 2.1 Добавить `pytest-xdist` в dev-группу `pyproject.toml` (не ставить); записать команду установки в `RUNBOOK.md`
- [x] 2.2 Сделать `free_udp_port()` в `tests/test_discovery.py` worker-aware; проверить с `PYTEST_XDIST_WORKER=gw0/gw1/gw2`
- [x] 2.3 Починить флейк `test_client_game_plays_over_network` (ждать `phase=play`, жать огонь каждый кадр); 10 прогонов подряд зелёные
- [x] 2.4 Проверить остальную изоляцию (файлы/порты/глобальное состояние) и записать остаточный риск в `design.md`

## 3. Protocol-границы

- [x] 3.1 `duel/protocols.py`: `LifeProvider`, `MatchFlow`, `Session`, `NetTransport`, `Screen`, `Renderer`; проверить импорт без pygame
- [x] 3.2 Аннотировать `Match`/`MatchFlow` (`LifeProvider`) и `transport.broadcast` (`NetTransport`); проверить `import duel.match, duel.server.transport`
- [x] 3.3 `tests/test_protocols.py`: `isinstance` конкретных классов под протоколы; проверить `pytest -q tests/test_protocols.py`

## 4. Чистота импортов

- [x] 4.1 `tests/test_imports.py`: правило-модули и новые слои A1–A9 в чистом процессе; проверить `pytest -q tests/test_imports.py`

## 5. CI и документация

- [x] 5.1 Добавить шаг быстрых тестов в `.github/workflows/ci.yml` перед полным; проверить YAML глазами и быстрым прогоном команды
- [x] 5.2 Обновить `RUNBOOK.md` (быстрый/полный/параллельный прогон, правило `slow`); проверить команды как записаны
- [x] 5.3 Обновить `docs/architecture-plan.md` (доска, метрики, refinement) и `docs/arch-tasks/A10.md` (итог); `openspec validate types-fast-tests --strict`

## 6. Проверки шага

- [x] 6.1 `pyflakes main.py duel tests tools` — чисто
- [x] 6.2 `pytest -q -m "not slow"` — зелёный и < 60 с
- [x] 6.3 `pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 6.4 Полный `pytest -q` в фоне — зелёный
- [x] 6.5 `openspec validate --specs --strict` — зелёный (учесть известный красный `match` чужого коммита, если остался)

## Workflow follow-up

- Заархивировать изменение `types-fast-tests` после проверок.
- Обновить доску и refinement, сообщить пользователю команду установки `pytest-xdist`.
