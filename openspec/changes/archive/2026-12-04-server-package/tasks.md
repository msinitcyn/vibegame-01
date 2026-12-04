# Tasks

## 1. Пакет и реэкспорт

- [x] 1.1 `duel/server/protocol.py`: типы сообщений, сборка `hello`/`rooms`/`lobby`/`seat`/`state`/`chat`/`pong`/`challenge`/`auth`/`bots`/`recent`, чтение `type`; проверка — `import duel.server.protocol`
- [x] 1.2 `duel/server/transport.py`: `open_fd`, `create_listeners`, `TransportMixin.accept/accept_from`, `broadcast`; проверка — `import duel.server.transport`
- [x] 1.3 `duel/server/room.py` (`Seat`, `Room`) и `duel/server/runner.py` (`RunnerMixin`: партия, боты, отсчёт); проверка — импорт модулей без циклов
- [x] 1.4 `duel/server/lobby.py` (`LobbyMixin`: участники, вызовы, комнаты, `handle`) и `duel/server/__init__.py` (`Server`, `start_in_thread`, `users_command`, `main`); старый `duel/server.py` заменён пакетом; проверка — `from duel.server import Server, start_in_thread, main`
- [x] 1.5 `duel/server/__main__.py` и `duel/room.py`-реэкспорт; проверка — `python -m duel.server --help`

## 2. Сообщения

- [x] 2.1 `Room.tick` собирает снимок через `protocol.state`, `Room.read_player` — через `protocol.pong`/`protocol.chat`/`protocol.seat`; `Room` не вызывает `Conn.encode`
- [x] 2.2 `LobbyMixin` и `Server` строят сообщения через `protocol` (hello, rooms, lobby, auth, bots, recent, challenge, room_closed, bye)
- [x] 2.3 Таблица «тип сообщения — кто разбирает» в `design.md`; новые типы не появляются

## 3. Тесты

- [x] 3.1 `tests/test_server_package.py`: реэкспорт старых имён, отсутствие циклов, `python -m duel.server --help`, набор и типы сообщений, `state`-ключи, `open_fd`
- [x] 3.2 Контракт старого клиента: записанные `cmd`/`buy`/`join`/`seat`/`ready`/`pause` разбираются как до шага; `protocol` не меняет `PROTO`
- [x] 3.3 Подмена `duel.server.JOIN_WAIT` по-прежнему влияет на `read_lobby`; существующие сетевые тесты зелёные

## 4. Проверки и документация

- [x] 4.1 `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 4.2 `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 4.3 Полный `.venv/bin/python -m pytest -q` — зелёный
- [x] 4.4 `docs/architecture-plan.md`: статус A9, метрики, refinement; `docs/arch-tasks/A9.md` — итог; `RUNBOOK.md`, `openspec/config.yaml` — новое дерево
- [x] 4.5 `openspec validate server-package --strict` и `openspec validate --specs --strict` — чисто

## Workflow follow-up

- Заархивировать изменение `server-package` после проверок и обновить доску.
