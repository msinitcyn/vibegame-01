# Tasks

## 1. Модуль NetSession

- [x] 1.1 Добавить `duel/net_session.py`: `NetSession` с 47 полями и `net_property`; проверить
  `python -c "import sys, duel.net_session; print('pygame' in sys.modules)"` — False
- [x] 1.2 Создать `self.net_session` в `Game.__init__` до первых присваиваний; убрать дублирующие
  значения по умолчанию, оставить `address`/`net_port`/`discovery_port`
- [x] 1.3 Завести 47 свойств-адаптеров в `Game`; `pyflakes duel/game.py`

## 2. Сеть и лобби через адаптеры

- [x] 2.1 Проверить `enter_net`/`leave_net`/`leave_room`: после входа поля в `NetSession`, после
  выхода — прежние сбросы; ничего в `client_net.py` не переписывать
- [x] 2.2 Проверить `lobby_frame`/`net_frame`/`on_net_message`: `state`/`seats`/`pause`/`end` пишут в
  `NetSession`, `Game.net_seats`/`net_phase` их видят
- [x] 2.3 `PROTO`, формат сообщений и `duel/room.py` не менялись

## 3. Тесты

- [x] 3.1 `tests/test_net_session.py`: значения по умолчанию, адаптеры (все 47 → `Game.__dict__` их
  не содержит), `enter_net` с фейковым соединением, `leave_net` сбрасывает, `lobby`-сообщение
  обновляет список
- [x] 3.2 `pytest -q tests/test_net_session.py tests/test_network.py tests/test_team_net.py
  tests/test_net_menu.py tests/test_net_pause.py tests/test_lobby_server.py`

## 4. Проверки шага

- [x] 4.1 Отпечаток правил без пересохранения: `pytest -q tests/test_match.py -k fingerprint`
- [x] 4.2 `pyflakes main.py duel tests tools` — чисто
- [x] 4.3 Полный `pytest -q` — зелёный (в фоне, дождаться уведомления)
- [x] 4.4 `openspec validate net-session --strict` — valid

## 5. Документация и refinement

- [x] 5.1 Обновить `docs/arch-tasks/A5b.md` (B2 сделано) и `docs/architecture-plan.md` (метрики,
  refinement A5b/B2)
- [x] 5.2 Заархивировать изменение; `openspec validate --specs --strict` — зелёный

## Workflow follow-up

- Сообщить пользователю, что проверить вручную: вход в сетевую партию, лобби, паузы, обрыв и
  возврат, выход; `PROTO` не менялся.
