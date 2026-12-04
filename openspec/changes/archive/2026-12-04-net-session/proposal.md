# Proposal

## Why

После A5 партия живёт в `Session`, после B1 окно и звук — в `App`, но сеть и лобби по-прежнему
размазаны по `Game`, `NetClientMixin`, `LobbyMixin` и `AwayMixin`: 47 полей (`net`, `me`, `net_*`,
`lobby_*`, `finder`, `incoming`/`outgoing`, `seeking`, `join_*`, `reconnect_*`, `host_server`,
`warmup`) пишутся из четырёх классов. Это второй по величине клубок после партии — часть `B2` плана
`A5b`.

## What Changes

- Новый `duel/net_session.py`: `NetSession` — соединение партии, своё место, комната и фаза, места,
  паузы, лобби-список, поиск серверов, вызовы, свой сервер, адреса и возврат после обрыва.
- `Game` создаёт `self.net_session`; старые поля — свойства-адаптеры (`net_property`).
- `enter_net`/`leave_net`/`lobby_frame`/`net_frame` продолжают писать те же поля — теперь в
  `NetSession`; поведение не меняется.
- Контрактные тесты: `enter_net` заполняет `NetSession`, сообщения `state`/`seats`/`pause` видны через
  `Game.net_seats`, `leave_net` сбрасывает сессию.
- `PROTO`, формат сообщений и сервер (`duel/room.py`) не затрагиваются.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `network`: состояние сетевого клиента и лобби живёт в одном объекте `NetSession`, а `Game` отдаёт
  его через свойства-адаптеры. Проводной формат и поведение MUST NOT меняться.

## Impact

- Новый файл `duel/net_session.py`; правки `duel/game.py` (адаптеры, инициализация), тесты
  `tests/test_net_session.py`.
- `duel/client_net.py`, `duel/client_lobby.py`, `duel/client_away.py`, `duel/screens_net.py` — только
  чтение/запись прежних имён через адаптеры, без переписывания.
- `PROTO`, снимок, команды, реплеи, сервер и правила не затрагиваются.
