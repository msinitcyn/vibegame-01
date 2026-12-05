# Design

## Context

См. `proposal.md` — Why. После A11-2d и A11-2e-1 у `Game` четыре примеси: `ScreensMixin`,
`MenusMixin`, `InputMixin`, `ScreenFrames`. `LobbyMixin` — самая большая из оставшихся: 51 метод,
~700 строк, 47 зависимостей (сеть, матч, меню, стек экранов, чат, админ, «Последние игры», ввод,
разминка). Ограничения: зелёный отпечаток, неизменный `PROTO`, общая фикстура `game`, браузер без
потоков, активные чужие изменения OpenSpec (`staff-charges`, `obstacles`, `pick-session`) не трогать.

## Goals / Non-Goals

**Goals:**

- Убрать `LobbyMixin` из MRO `Game`; держать `game.lobby`.
- Перенести состояние лобби/входа/аккаунта/разминки в объект.
- Сделать зависимости явными через `LobbyContext`.
- Сохранить все прежние точки входа и `monkeypatch` в тестах.
- Не менять поведение, протокол, вид и баланс.

**Non-Goals:**

- Не убирать тонкие делегаты `Game` — это закрытие A11.
- Не менять `Lobby` на сервере (`duel/server/lobby.py`) и чат лобби.
- Не менять `MenusMixin`/`InputMixin` — следующие части A11-2.

## Decisions

### `LobbyContext` и `Lobby`

```python
LobbyContext(app, net_session, session, play_view, away, chat, recent, admin, screen_stack,
             held, player_name, bot_level, set_name, restart, count_down, rec, record_local,
             handle_events, pad_held, axis, walk_move, aim_for, reach_for, enter_net,
             leave_net, open_lobby, stop_own_server, sync_menu, set_menu_index,
             set_menu_message, heroes, forget_addresses)
```

Объекты — напрямую; изменяемые/чужие действия — колбэками. `Lobby(ctx)` хранит `lobby_chat`,
`lobby_typing`, `lobby_text`, `lobby_swallow`, `entry_name`, `entry_row`, `acc_name`,
`acc_password`, `acc_row`, `acc_error`, `acc_register`, `server_db`, `server_info`, `warm_acc`,
`warm_bot`, `connecting`, `account_user`, `account_admin`.

Методы остаются прежними по имени (`join_key`, `lobby_frame`, `start_warmup`, …); тела переносятся
дословно: `self.<зависимость>` → `self.ctx.<зависимость>`, состояние — поля объекта.
`self.state` → `screen_stack.name`/`replace`, `menu_index`/`menu_message` — колбэки.

### Колбэки с поздним связыванием

Все колбэки `LobbyContext` — лямбды, читающие метод `Game` в момент вызова, а не захваченные
bound methods. Это сохраняет `monkeypatch.setattr(game, "open_lobby", …)`,
`…("stop_own_server", …)`, `…("lobby_frame", …)`: тесты подменяют точки входа уже после создания
`Game`, и объект должен видеть подмену.

### `Game.held` — стабильный set

Объекты `Chat`/`NetClient`/`Lobby` держат ссылку на `game.held`. Тесты и `selftest` присваивают
`game.held = set()` / `{...}`; при обычном атрибуте ссылка в объектах устаревала. `held` стал
свойством: геттер отдаёт один и тот же `set`, сеттер копирует значение и переносит его в этот set.
`|=`/`-=` работают (копия берётся до `clear`, иначе set очистил бы сам себя).

### Тонкие делегаты и свойства `Game`

`Game` держит `lobby`, а прежние методы (`join_key`, `lobby_frame`, `open_join`, `server_can`,
`start_warmup`, `warm_frame`, …) — однострочные делегаты; состояние лобби на `Game` — свойства
`_lobby_field` (get/set в объект), в том числе `account_user`/`account_admin`, которые читают
`Admin`, `Recent`, `Chat` и `NetClient`. Это временный мост до закрытия A11.

### Тесты

Сетевые/лобби/аккаунтные тесты не переписываются по смыслу: они продолжают звать `game.*` и
`ScreenContext` через делегаты и `_forward`. `tests/test_client_objects.py` дополняется сторожем:
`LobbyMixin` нет в MRO, `game.lobby` — объект, его состояние не в `Game.__dict__`, `held` сохраняет
идентичность для всех трёх контекстов.

## Risks / Trade-offs

- [Делегаты/свойства `Game`] → временный мост, снимается при закрытии A11.
- [Позднее связывание колбэков] → подмена методов `Game` видна объекту; цена — лямбда на вызов.
- [Стабильный `held`] → присваивание больше не создаёт новый set; код, который ждёт новый объект,
  сломался бы, но такого кода нет (проверено тестами и `selftest`).
- [Чужие коммиты] → во время работы master ушёл вперёд (`9a3f946`, `0796b06`, `staff-charges`);
  мои файлы не задеты, отпечаток перепроверен на новом эталоне.
- [Браузер] → в объекте нет потоков и блокирующих ожиданий.

## Migration Plan

1. Создать `LobbyContext`/`Lobby`, перевести `Game`; сделать `held` стабильным; быстрый набор.
2. Добавить сторож, прогнать сетевые/лобби/аккаунтные тесты.
3. pyflakes, отпечаток на текущем эталоне, полный прогон.
4. Обновить план (доска, метрики, Refinement), A11 и очередь; отчёт.
5. Откат — revert коммита `48d6008` (код) и этого изменения; данные и форматы не меняются.
