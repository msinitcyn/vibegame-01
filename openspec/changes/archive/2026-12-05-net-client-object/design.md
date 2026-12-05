# Design

## Context

См. `proposal.md` — Why. A11-2e вместе — два миксина; по правилу очереди он разделён: сначала
`NetClientMixin` (сетевая партия), затем `LobbyMixin` (серверы/лобби/аккаунт/разминка). Хвост
`NetClientMixin` тянет ввод (`axis`, `walk_move`, `aim_for`, `pad_held`), партию (`restart`,
`tick_popups`, `handle_events`), лобби (`show_lobby`, `saved_account`, `open_join`) и меню
(`sync_menu`, `pick_pool`). Ограничения те же: зелёный отпечаток, `PROTO` не меняется, общая
фикстура `game`, браузер без потоков.

## Goals / Non-Goals

**Goals:**

- Убрать `NetClientMixin` из MRO `Game`; держать `game.net_client`.
- Перенести состояние сети/переподключения/журнала/выбора в объект.
- Сделать зависимости явными через `NetContext`.
- Сохранить точки входа и весь протокол; не трогать `LobbyMixin`.

**Non-Goals:**

- Не выносить `LobbyMixin` — это часть 2 (A11-2e).
- Не менять `duel/net.py`, формат сообщений, `PROTO`, сервер и правила.
- Не убирать тонкие делегаты `Game` — это закрытие A11.

## Decisions

### `NetContext` и `NetClient`

```python
NetContext(app, session, net_session, play_view, chat, held, screen_stack,
           aim_for, axis, pad_held, walk_move, reach_for, player_name, restart,
           tick_popups, handle_events, show_lobby, open_join, saved_account,
           sync_menu, pick_pool, account_user)
```

Объекты — напрямую; чужие действия и изменяемые значения — колбэками. `NetClient(ctx)` хранит
состояние: `ping`, `arrivals`, `stats`, `ping_next`, `captains`, `mode`, `heard`, `log`, `log_next`,
`log_t0`, `lost_why`, `lost_at`, `page_hidden`, `frame_at`, `next_try`, `reconnect_tries`,
`reconnecting`, `pick_focus`, `_pick_ctl`, `_pool_sent`, `playback`.

Методы: `frame`, `send_commands`, `pending`, `command_message`, `on_message`, `on_state`,
`stats_reset`, `my_stats`, `journal`, `journal_tick`, `send_report`, `show_playback`,
`try_reconnect`, `watching` (свойство), `pick_control`, `pick_send`, `pick_side`, `sync_pool`,
`pick_switch`, `ready`, `send_ready`, `enter`, `leave_room`, `leave`. Тела переносятся дословно;
`self.<зависимость>` → `self.ctx.<зависимость>`, состояние — поля объекта.

### Тонкие делегаты `Game`

Таблица экранов, лобби, `Away`, ввод и тесты зовут прежние имена, поэтому на `Game` остаются
однострочные делегаты: `net_frame`, `net_stats_reset`, `my_net_stats`, `on_net_message`,
`net_pick_control`, `net_pick_side`, `net_pick_switch`, `my_ready`, `send_ready`, `enter_net`,
`leave_room`, `leave_net`, а также свойства `watching`, `net_mode`, `net_captains`, `net_stats`
(у последних трёх — сеттеры, тесты так подменяют состояние сервера). Это сохраняет экраны,
`ScreenContext` и сетевые тесты; снять делегаты — в закрытии A11.

### Проводка и порядок

`Game.__init__` создаёт `net_client` после `chat` (чату нужен `net_stats`/`watching`; `Away`
получает `net_frame`/`leave_net` как прежние делегаты `Game`). Колбэки `NetContext` указывают на
методы `Game`, существующие к моменту вызова: `show_lobby`/`open_join`/`saved_account` —
`LobbyMixin`, `sync_menu`/`pick_pool` — `MenusMixin`, остальные — ввод/партия. `ChatContext`
продолжает читать `net_stats` и `watching` через свойства-делегаты.

### Сброс и общая фикстура

`Game.__init__` зовёт `net_stats_reset` (делегат → `NetClient.stats_reset`), `enter` сбрасывает
`playback`, журнал и выбор, `leave` — сеть и состояние. Порядок и моменты те же, что раньше.

## Risks / Trade-offs

- [Много зависимостей] → `NetContext`; объект не хранит `Game`.
- [Делегаты `Game` — временный мост] → они однострочные и покрыты сетевыми тестами; снимаются в
  закрытии A11 вместе с `__setattr__`-сторожем.
- [Свойства с сеттерами (`net_mode`/`net_captains`/`net_stats`)] → один владелец — объект; сеттеры
  нужны тестам, которые подменяют ответ сервера вручную.
- [Обрыв/переподключение] → код переносится дословно, `Reconnect`/`Playback` не меняются.
- [Браузер] → в объекте нет потоков и блокирующих ожиданий.

## Migration Plan

1. Создать `NetContext`/`NetClient`, перевести `Game` и свойства-делегаты; быстрый набор.
2. Добавить сторож в `tests/test_client_objects.py`; прогнать сетевые тесты.
3. pyflakes, отпечаток, полный прогон.
4. Обновить план (доска, метрики, Refinement), A11 и очередь; отчёт.
5. Откат — revert правок; данные и форматы не меняются.
