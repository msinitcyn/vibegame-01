# Design

## Context

См. `proposal.md` — Why. `InputMixin` — последняя крупная примесь A11-2: 43 метода, 75
зависимостей. Состояние ввода (`mouse_*`, `walk_*`, `aim_*`, `keys_net`, `armed`, `drag_item`,
`pad_index`, `pause_index`, `focused`, `hits`, `ui_mouse`, `movie*`, `_field_bg`, `pick_ctl`,
`seats`, `entry_*`, `watching`) широко читается экранами, `NetClient`, `Lobby`, `Chat`, `Seats` и
тестами. Ограничения: зелёный отпечаток, `PROTO` не меняется, общая фикстура `game`, браузер.

## Goals / Non-Goals

**Goals:**

- Убрать `InputMixin` из MRO `Game`; держать `game.input`.
- Перенести поведение и зависимости в объект; сохранить все точки входа и тесты.
- Не менять вид, протокол, снимок/команды/реплеи и баланс.

**Non-Goals:**

- Не переносить состояние ввода в объект в этом шаге — это делает закрытие A11 вместе со снятием
  делегатов (как у `Menus`).
- Не трогать `ScreensMixin`/`ScreenFrames` (A11 close/A12), `tools/build_web.py` (отдельная
  проверка после шага).

## Decisions

### `InputContext` и `Input`

```python
InputContext(app, session, net_session, play_view, screen_stack, chat, settings_view,
             keys_view, pads, seat_ctl, addon_screens, context,
             account_text, leave_room, end_movie, net_pick_control, net_pick_side,
             net_pick_switch, send_ready, set_name, set_replay_dir, start_movie,
             start_warmup, stop_warmup, sync_menu, restart, replay_key,
             pick_field_click, pick_field_key, popup, item_at, shop_at, shop_cursor,
             shops_visible, human_pids, keys_key, lobby_chat_type,
             get_state, set_state)
```

Объекты и действия — явно. Состояние ввода читается/пишется через `get_state`/`set_state`;
`InputContext.__getattr__/__setattr__` направляют имена из `STATE_FIELDS` в `Game`.
`STATE_FIELDS`: `_field_bg`, `aim_reset`, `aim_source`, `armed`, `common_keys`, `controls`,
`drag_item`, `entry_name`, `entry_row`, `focused`, `hits`, `hover_from`, `keys_net`, `menu_index`,
`mouse_captured`, `mouse_pos`, `mouse_quiet`, `movie`, `movie_back`, `pad_index`, `pause_index`,
`pick_ctl`, `seats`, `stick_aim`, `ui_mouse`, `walk_code`, `walk_hold`, `walk_pid`, `walk_to`,
`watching`.

`Input` переносит тела методов дословно: `self.<зависимость>` → `self.ctx.<зависимость>`,
`self.<состояние>` → `self.ctx.<состояние>`. `PAUSE_ROWS`/`NET_PAUSE_ROWS`/`WALK_ARRIVE`/`_DIRS`
остаются на `Input`; `Game` получает копии публичных констант для тестов.

### Делегаты и совместимость

На `Game` остаются однострочные делегаты 43 методов (`on_key`, `on_text`, `on_mouse_*`, `axis`,
`aim_for`, `pad_held`, `pause_key_p`, …). `Game.on_event` и экраны зовут их как раньше;
`monkeypatch` тестов видит вызовы через `Game`. `Game` создаёт `input` после `menus` и
`apply_keys`, чтобы константы/клавиши уже были готовы.

### Сторож

`tests/test_client_objects.py` проверяет: `InputMixin` нет в MRO, `game.input` — экземпляр,
в `vars(game.input)` нет самого `Game`, `WALK_ARRIVE` совпадает. Состояние пока остаётся в
`Game.__dict__` — осознанное отклонение до закрытия A11.

## Risks / Trade-offs

- [Состояние ввода остаётся в `Game`] → один источник, но объект не владеет полями; перенос — при
  закрытии A11.
- [43 делегата] → `game.py` растёт; снимаются при закрытии A11.
- [Центральный `on_key`] → порядок ветвей переносится дословно; тесты и `Game.on_event` покрывают.
- [Живой прокси состояния] → `get_state`/`set_state` читают `Game` в момент вызова; ошибка имени
  будет явной.
- [Браузер] → в объекте нет потоков и блокирующих ожиданий; `build_web` проверяется после шага.

## Migration Plan

1. Создать `InputContext`/`Input`, перевести `Game`; быстрый набор.
2. Сторож и прогон тестов ввода/геймпада/мыши/паузы/прицела.
3. pyflakes, отпечаток, полный прогон, затем `tools/build_web.py` (браузер — за пользователем).
4. План (доска, метрики, Refinement), A11, очередь; отчёт.
5. Откат — revert правок; данные и форматы не меняются.
