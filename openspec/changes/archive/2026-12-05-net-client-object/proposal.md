# Proposal

## Why

A11-2d вынес из MRO `Game` чат и консоль. Следующий по плану A11-2e — `LobbyMixin` +
`NetClientMixin`; вместе это ~1100 строк и 45–47 зависимостей на каждый миксин. Поэтому A11-2e
разделён на две части (правило очереди: пункт больше одного захода). Первая часть — `NetClientMixin`
(`duel/client_net.py`, 394 строки): кадр сетевой партии, команды, переподключение, журнал связи,
выбор героев/готовность и вход/выход из комнаты. Его состояние (`net_ping`, `net_arrivals`,
`net_stats`, `net_captains`, `net_mode`, `net_heard`, `net_log`, `reconnecting`, …) лежит в
`Game.__dict__`, а зависимости видны только через `self`.

## What Changes

- `NetClientMixin` → класс `NetClient` + узкий `NetContext` (`duel/client_net.py`): окно, сессия,
  сеть, `play_view`, чат, зажатые клавиши и стек экранов — объектами; изменяемые/чужие действия —
  колбэками (`aim_for`, `axis`, `pad_held`, `walk_move`, `reach_for`, `player_name`, `restart`,
  `tick_popups`, `handle_events`, `show_lobby`, `open_join`, `saved_account`, `sync_menu`,
  `pick_pool`, `account_user`).
- Состояние сетевого клиента — поля объекта (`ping`, `arrivals`, `stats`, `captains`, `mode`,
  `heard`, `log`, `lost_*`, `reconnecting`, `playback`, …), а не `Game.__dict__`.
- `Game` больше не наследует `NetClientMixin`, держит `game.net_client`. Точки входа, которые зовут
  экраны, лобби, `Away` и тесты (`net_frame`, `enter_net`, `leave_net`, `net_pick_*`, `my_ready`,
  `send_ready`, `net_stats_reset`, `my_net_stats`, `on_net_message`), остаются тонкими делегатами
  `Game`, а `watching`/`net_mode`/`net_captains`/`net_stats` — свойствами-делегатами: поведение
  точек входа не меняется, снять их — в закрытии A11.
- `LobbyMixin` в этой части не трогается — это A11-2e, часть 2.
- Поведение, сетевые сообщения, `PROTO`, снимок/команды/реплеи, вид и баланс MUST NOT меняться.

**BREAKING (внутри кода):** состояние сетевого клиента больше не живёт в `Game.__dict__`; владелец —
`game.net_client`. Старые имена на `Game` оставлены только как тонкие делегаты/свойства.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Сетевой клиент — объект»: состояние сетевой партии и
  переподключения принадлежит объекту, `Game` только пересылает точки входа; протокол, команды и
  поведение не меняются.

## Impact

- Код: `duel/client_net.py`, `duel/game.py`, `duel/screen_context.py`.
- Тесты: `tests/test_client_objects.py`; остальные тесты сетевой игры должны остаться без изменений
  (точки входа — прежние делегаты).
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A11.md`, `docs/queue/README.md`.
- Не затрагивается: `LobbyMixin`, `duel/net.py`/`PROTO`, сервер, правила, баланс, снимок, реплеи.
