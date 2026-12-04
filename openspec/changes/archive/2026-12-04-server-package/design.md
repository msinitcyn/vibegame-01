# Design

## Context

`duel/server.py` (1148 строк) держит `Server`, `start_in_thread`, `users_command` и `main`; внутри —
TCP/WebSocket-приём, лобби, аккаунты, загрузка ботов, «Последние игры» и такт всех комнат.
`duel/room.py` (744 строки) держит `Room` и `Seat`: места, фазы, чтение сообщений, боты, отсчёт,
такт партии, повтор и файл ошибки. Сетевые сообщения собираются словарями прямо в этих файлах,
а `Room.tick` сам вызывает `Conn.encode` и раскладывает строку по соединениям. `duel/net.py`
описывает провод (JSON-строки, `PROTO`), `duel/wire.py` — только команды такта.

Ограничение: сервер работает в проде, браузерная версия ходит по WebSocket, а `PROTO` и сообщения
менять нельзя. Старые клиенты должны видеть тот же провод, старые тесты — те же имена.

## Goals / Non-Goals

**Goals:**

- Пакет `duel/server/` с файлами по причинам изменения: протокол, комната, такт партии, транспорт,
  лобби, фасад `Server`.
- Прежние импорты: `from duel.server import Server, start_in_thread, main, open_fd, …` и
  `from duel.room import Room, Seat, clean_name, team_of, HOLD, …` работают без правок.
- `python -m duel.server` и `python -m duel.server users …` работают как раньше.
- `Room` не собирает JSON и не знает про `Conn.encode`; транспорт не импортирует правила партии.
- Контрактные тесты: сообщения старого клиента разбираются теми же функциями, форма снимка не меняется.
- Поведение, отпечаток правил, повторы и `PROTO` не меняются.

**Non-Goals:**

- Не менять сетевой формат, `PROTO`, `duel/wire.py`, снимок, события и команды.
- Не менять поведение лобби, комнат, ботов, аккаунтов и ограничений сервера.
- Не переписывать `duel/net.py` (низкоуровневый `Conn` остаётся там) и `duel/ws.py`.
- Не менять `deploy/` и `RUNBOOK.md` в части команд запуска (только описание дерева файлов).

## Decisions

### Карта модулей

| Файл | Содержимое |
|---|---|
| `duel/server/protocol.py` | типы сообщений (`hello`, `state`, `seat`, …), сборка сообщений сервера и комнаты; чтение `type` |
| `duel/server/room.py` | `Seat`, `Room` (места, фазы, `read`, чат, пауза, сведения, повтор, файл ошибки) |
| `duel/server/runner.py` | `RunnerMixin`: `new_match`, `bot_for`, `rebuild_bots`, `start_countdown`, `tick`, `play_tick`, `rec` |
| `duel/server/transport.py` | `open_fd`, `create_listeners`, `TransportMixin` (`accept`, `accept_from`), `broadcast` |
| `duel/server/lobby.py` | `LobbyMixin`: участники, вызовы, поиск, боты, комнаты, `handle` вне комнаты |
| `duel/server/__init__.py` | `Server` — фасад и общий такт; аккаунты, боты, «Последние игры», `start_in_thread`, `main` |
| `duel/server/__main__.py` | `main()` для `python -m duel.server` |
| `duel/room.py` | реэкспорт старых имён из `duel/server/room.py` |

`RunnerMixin` и `LobbyMixin` — примеси без собственного состояния: они читают и пишут поля `Room`
и `Server`. Так код разъезжается по файлам, но объекты и их поля остаются прежними (тесты и
`Server` обращаются к `room.match`, `server.rooms` и т. п. напрямую). Альтернатива — выносить
состояние в отдельные объекты — в этом шаге отклонена: она меняет владельцев состояния и рискует
сетевым поведением.

### Протокол

`protocol.py` — единственное место, где перечислены типы сообщений. Он собирает сообщения функциями
(`hello`, `rooms`, `lobby`, `seat`, `state`, `chat`, `pong`, `challenge…`, `auth…`, `bots…`) и отдаёт
обычные словари — `duel/net.py: Conn.send` по-прежнему сериализует их в JSON. `Room` передаёт в
`state()` готовые значения (снимок, места, события) и не пишет ключи провода руками. Команды такта
разбираются в `duel/wire.py`, как и раньше; `protocol` их не дублирует.

`protocol.state()` перечисляет все поля снимка комнаты явно. Это защищает от потери поля при
переносе и позволяет контрактному тесту сравнить набор ключей с `duel/net.py`. Порядок ключей —
как в прежнем словаре; JSON от порядка не зависит, но так диффы читаемее.

### Транспорт и комната

`transport.broadcast(conns, msg)` один раз сериализует сообщение и рассылает `send_line` тем
соединениям, у которых он есть (TCP и WebSocket), иначе `send` (тестовые объекты). Это ровно
прежняя логика `Room.tick`, вынесенная из комнаты. `transport.py` импортирует `Conn`/`WSConn` и
`protocol`, но не `match`, `room` и `snapshot` — правил партии он не знает.

`Room` наследует `RunnerMixin`; `Server` — `LobbyMixin` и `TransportMixin`. Это сохраняет
`isinstance`, поля и прямые вызовы методов, которых много в тестах. `duel/room.py` остаётся
тонким реэкспортом, чтобы `from duel.room import Room` и `HOLD` работали как раньше.

### Совместимость запуска и тестов

`duel/server.py` как файл удаляется: пакет и модуль с одним именем Python не различает надёжно.
`python -m duel.server` начинает работать через `duel/server/__main__.py`; `from duel.server import …`
идёт через `__init__.py`. Команды `deploy/spellgunners.service` и `RUNBOOK.md` не меняются.

Тесты патчат через `duel.server` три константы (`JOIN_WAIT`, `CRASH_FILES_MAX`, `RECENT_CHUNK`).
Их использование (`read_lobby`, `save_crash_report`, `send_recent_game`) остаётся в
`duel/server/__init__.py`, поэтому подмена атрибута пакета по-прежнему действует. Остальные
константы реэкспортируются; тесты, которые их только импортируют, не ломаются.

### Таблица сообщений

`type` — единственный дискриминатор; ни одно сообщение не меняет форму. «Разбирает» — место, где
читаются поля; «собирает» — функция `protocol.py` (или `net.Conn` для `z`).

| Типы | Разбирает | Собирает | Примечание |
|---|---|---|---|
| `hello` | клиент (`duel/net.py`) | `transport.accept_from` → `protocol.hello` | версия, `PROTO`, `features` |
| `rooms` | клиент / лобби | `LobbyMixin.send_rooms` → `protocol.rooms` | запрос и ответ — один `type` |
| `lobby`, `lobby_chat_log`, `lobby_chat`, `recent`, `recent_part`, `bots`, `bot_error`, `bot_uploaded`, `bot_deleted`, `auth` | клиент / `LobbyMixin.handle` | `LobbyMixin`/`Server` → `protocol` | аккаунты и админка |
| `challenged`, `challenge_over`, `declined` | клиент / лобби | `LobbyMixin` → `protocol` | вызовы и поиск |
| `seat`, `watch`, `full`, `noroom` | клиент / лобби | `Room.seat`/`LobbyMixin` → `protocol` | вход в комнату |
| `state` | клиент (`client_net`) | `RunnerMixin.tick` → `protocol.state` → `transport.broadcast` | снимок 30 раз в секунду |
| `pong`, `chat` | клиент | `Room.read_player`/`Room.chat` → `protocol` | чат комнаты |
| `room_closed`, `bye` | клиент | `Server.tick`/`Server.close` → `protocol` | закрытие комнаты/сервера |
| `z` | клиент (`Conn.recv`) | `net.Conn.start_compress` | маркер сжатого потока |
| `rooms`, `create`, `join`, `leave`, `lobby`, `wait`, `recent`, `recent_get`, `admin_bots`, `bot_upload`, `bot_delete`, `lobby_chat`, `challenge`, `cancel`, `answer`, `seek`, `unseek`, `team_game`, `bot_game`, `register`, `login`, `resume`, `logout`, `crash`, `compress` | `LobbyMixin.handle`/`Server` | клиент | вне комнаты |
| `cmd`, `buy`, `ready`, `name`, `hero`, `seat_bot`, `switch`, `pick`, `bot`, `bot_level`, `net_report`, `ping`, `chat`, `test_mode`, `test`, `menu`, `pause`, `resume` | `Room.read_player` | клиент | в комнате; `cmd`/`buy` — через `duel/wire.py` |

## Risks / Trade-offs

- **Гонка с другими агентами за `duel/server.py`/`duel/room.py`** → шаг касается только серверных
  файлов; перед правками проверяется `git status`, чужие untracked-файлы не трогаются.
- **Потеря поля сообщения при переносе** → контрактный тест сравнивает набор ключей `state` с
  ожидаемым; полный прогон ловит поведение.
- **Циклы импортов** (`lobby → room`, `room → runner`, `transport → net`) → зависимости направлены
  вниз: `protocol` не импортирует пакет, `transport` не импортирует `room`/`runner`, `lobby`
  импортирует `room`, `__init__` собирает их вместе.
- **Примеси разрастаются в новый god object** → `Server` остаётся фасадом, а `lobby`/`runner` —
  тематические примеси без своего состояния; следующий шаг может вынести состояние лобби.
- **`python -m duel.server`** → проверяется отдельным тестом `main(["--help"])` и ручным
  `--help`; systemd-команда не меняется.
- **Старые тесты патчат константы пакета** → три «патчащиеся» константы остаются в `__init__.py`;
  это закреплено тестом подмены `JOIN_WAIT`.

## Migration Plan

1. Создать пакет, перенести `Room`/`Seat` и `Server`, оставив реэкспорты; удалить старый
   `duel/server.py` после появления `__init__.py`.
2. Перевести сообщения комнаты и лобби на `protocol.py`; проверить форму `state` контрактным тестом.
3. Прогнать быстрые сетевые тесты, pyflakes и отпечаток; затем полный прогон.
4. Откат — revert коммита шага (коммит делает пользователь по запросу).
