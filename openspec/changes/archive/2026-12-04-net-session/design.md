# Design

## Context

`Game` и миксины делят 47 полей сети/лобби. `NetClientMixin` пишет 53 поля (включая диагностику),
`LobbyMixin` — 51. После `Session` и `App` это последний крупный клубок перед экранами (`B3`).
Карта полей — `tools/attr_map.py`; таблица владения A5 — в архиве `2026-12-03-app-session`.

## Goals / Non-Goals

**Goals:**

- Один `NetSession` на клиента: соединение, место, комната, фаза, места, паузы, лобби, поиск,
  вызовы, свой сервер, адрес и возврат после обрыва.
- `Game.net`, `Game.net_seats`, `Game.lobby_players`, `Game.incoming`, … — свойства-адаптеры;
  `enter_net`/`leave_net` и экраны не переписываются.
- Контрактные тесты без настоящей сети: заполнение при входе, сообщения комнаты, сброс при выходе.
- `PROTO`, формат сообщений, снимок и поведение MUST NOT меняться.

**Non-Goals:**

- Не переносить `duel/room.py`/`duel/server.py` — это A9.
- Не менять протокол, комнату и сетевой цикл.
- Не переносить диагностику связи (`net_log`, `net_stats`, `net_heard`, `net_ping`, `net_arrivals`,
  `net_captains`, `reconnecting`) и чат лобби (`lobby_chat/text/typing/swallow`) — это отдельные
  мелкие шаги вместе с B3.
- Не переносить аккаунты и админку (`account_*`, `acc_*`, `entry_*`, `admin_*`) — экранное состояние.

## Решение 1: состав `NetSession`

В объект входят 47 полей (по группам):

| Группа | Поля |
|---|---|
| Соединение партии | `net`, `me`, `net_seats`, `net_waiting`, `net_phase`, `net_paused`, `net_hold`, `net_menus`, `net_pauses`, `net_can_hold`, `net_countdown`, `net_room`, `net_spectators`, `net_test_mode`, `net_bot_level`, `net_bot_levels`, `net_addr`, `net_token`, `net_end`, `reconnect_until`, `menu_sent` |
| Лобби | `lobby_conn`, `lobby_addr`, `lobby_server`, `lobby_players`, `lobby_games`, `lobby_you`, `lobby_index`, `lobby_error`, `lobby_notice`, `lobby_id`, `lobby_bots`, `lobby_levels`, `finder`, `notice_until` |
| Вызовы и экран серверов | `incoming`, `outgoing`, `seeking`, `address`, `join_error`, `join_pick`, `join_touched` |
| Свой сервер и порты | `host_server`, `net_port`, `discovery_port` |
| Разминка и уведомления | `warmup`, `toast` |

`NetSession` — чистые данные без pygame: конструктор принимает `address`, `net_port`,
`discovery_port` (их берёт `Game` из настроек/конфига), остальные поля — значения по умолчанию,
повторяющие `Game.__init__`.

### Решение 2: адаптеры — свойства

`net_property(name)` — геттер/сеттер в `self.net_session`; 47 объявлений в `Game` рядом с
`session_property`/`app_property`. Альтернатива — заменить 191 присваивание на
`self.net_session.…` — отклонена: шум в диффе и потеря совместимости с тестами, которые читают
`game.net`/`game.lobby_players` (сеть и экраны).

### Решение 3: `enter_net`/`leave_net` остаются как есть

Их присваивания идут через адаптеры и попадают в `NetSession`. Добавлять `reset()` в этом шаге не
будем: у `leave_net` есть поведение (какие поля сбрасываются, какие нет), и его перенос — отдельный
риск. Проверяем контрактными тестами, что после `leave_net` `net`/`lobby_conn`/`me`/`warmup`/
`incoming`/`outgoing`/`seeking`/`net_waiting`/`toast`/`reconnect_until` сброшены, как раньше.

### Решение 4: что остаётся на `Game`

`net_log`, `net_stats`, `net_heard`, `net_ping`, `net_arrivals`, `net_log_t0`, `net_log_next`,
`net_lost_why`, `net_frame_at`, `reconnecting`, `net_captains`, `net_mode`, `net_page_hidden`,
`reconnect_tries`, `lost_at`, `next_try`, `ping_next`, `playback` — диагностика и воспроизведение
сетевого кадра; `lobby_chat`/`lobby_text`/`lobby_typing`/`lobby_swallow` — чат лобби. `NetClientMixin`
пишет их только у себя, делят их с другими миксинами меньше. Перенос — отдельным шагом после B3.

## Risks / Trade-offs

- **47 адаптеров** — новое поле сети надо заводить и в `NetSession`, и в `Game`; тест сверяет список.
- **`self.__dict__`**: `net_log` остаётся на `Game`, поэтому `__dict__.setdefault` в `client_net.py`
  не ломается; в `NetSession` таких полей нет.
- **`toast`/`warmup`** переносятся, хотя используются и вне сети; адаптер сохраняет поведение.
- **Тесты, патчащие `game.net`/`game.lobby_conn`**, работают через сеттер свойства; `monkeypatch`
  восстанавливает значение.

## Migration Plan

Один коммит, откат — revert. Проводной формат не меняется; старые клиенты/серверы совместимы.

## Open Questions

- Нужен ли `NetSession.reset()` вместо набора присваиваний в `leave_net`? Отложено до B3.
