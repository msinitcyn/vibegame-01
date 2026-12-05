# Design

## Context

См. `proposal.md` — Why. `Game` (834 строки) собран из 12 миксинов; после A11-1 поля состояния
читаются у владельцев (`session`, `app`, `net_session`, `play_view`), но методы всё ещё лежат в
миксинах и зовут друг друга через `self`. `AwayMixin` и `SeatsMixin` — листья: `Away` держит только
уведомления в `net_session`, `Seats` — состояние списков «кто играет»; другие миксины их состояние не
пишут. Ограничения те же: зелёный отпечаток, неизменный `PROTO`, общая фикстура `game` на сессию
pytest и браузерный цикл без потоков.

## Goals / Non-Goals

**Goals:**

- Убрать `AwayMixin`/`SeatsMixin` из MRO `Game`; держать `game.away` и `game.seat_ctl`.
- Сделать зависимости конструкторами: у `Away` — владельцы и пять действий экранов, у `Seats` —
  `pads`, `bot_level`, `ui`, `app` и колбэк «места сменились».
- Перенести состояние мест в объект (сейчас это `Game.__dict__` после `init_seats`).
- Перевести код `duel/`, `ScreenContext` и тесты на новые пути; добавить сторож структуры.
- Не менять поведение, вид, форматы, `PROTO` и баланс.

**Non-Goals:**

- Не переносить остальные миксины (Admin/Recent/Addons/Chat/Lobby/NetClient/Menus/Input) — следующие
  части A11-2.
- Не менять `ScreenStack`, `Game.state`, `hits`/layout-свойства, `movie_frame` — это A11-2/A12.
- Не чистить мёртвые методы (`side_device`) и не переименовывать модули — A13-3.

## Decisions

### `Seats` — модель мест и её экран

`class Seats` остаётся в `duel/client_seats.py` (имя модуля не меняем: меньше шума, `tools/attr_map.py`
продолжает его видеть). Конструктор:

```python
Seats(pads, bot_level, ui, app, changed)
```

- `pads` — `Gamepads`: `seat_options` строит список устройств;
- `bot_level()` — уровень бота из настроек (вызывается при `init_seats`/`set_seat`);
- `ui` — `ScreenUI`: `hit`/`hovered` и `hits` (открытый список очищает `ui.hits`, как раньше);
- `app` — экран и шрифты для рисования ряда;
- `changed()` — колбэк «места сменились»: `Game` сбрасывает выбор героев через `pick_ctl`
  (`ctl.session.reset(side)`), не отдавая `Seats` весь `Game` и не зная про `pick` напрямую.

Состояние: `mode`, `who`, `open`, `opt`, `focus`, `captain`, `who_2v2` (последний выбор 2×2) —
поля объекта, а не `Game`. `init_seats` вызывается на `open_pick` и пересоздаёт их, как раньше;
`who_2v2` намеренно живёт между выборами. Публичные методы сохраняют имена (`seat_options`,
`set_seat`, `pick_side`, `seats_key`, `draw_seats_row`, …), чтобы диффы экранов и тестов были
механическими.

### `Away` — уход в меню и уведомления

`class Away` остаётся в `duel/client_away.py`. Состояния у него нет — только `net_session.toast` и
`incoming`. Конструктор:

```python
Away(net_session, app, ui, screen_stack,
     net_frame, leave_net, lobby_frame, poll_connecting, answer_challenge)
```

Пять действий — методы других миксинов, которые ещё не вынесены (A11-2e), поэтому передаются
явными колбэками; `screen_stack` даёт «где мы» (`name`) и переход (`replace`) без `Game.state`.
`is_away()` заменяет прежний `away()`, чтобы `game.away.away()` не читалось как двойное отрицание.
`back_to_server`, `disconnect`, `show_toast`, `chat_toast`, `background_net`, `show_frame`,
`draw_away_overlay` и обработчики уведомления переносятся без изменения порядка вызовов и рисования.
`_real_flip` и `TOAST_TIME` остаются модульными.

### Проводка в `Game`

`Game.__init__` создаёт оба объекта после `pads`, `ui`, `app`, `net_session`, `screen_stack`:
`self.seat_ctl = Seats(...)`, `self.away = Away(...)`, а `pygame.display.flip` подменяет уже
`self.away.show_frame`. `Game` больше не наследует `AwayMixin`/`SeatsMixin`; внешние вызовы
(`client_menus`, `client_chat`, `client_lobby`, `client_admin`, `screen_table`, `client_input`,
`screens_menus`) идут через `self.away`/`self.seat_ctl`.

`ScreenContext` получает свойства `away`/`seat_ctl`; его `_forward` больше не пересылает
`connected`, `draw_seats_row`, `seats_key`, `pick_side`, `side_is_bot`, `side_device` — экран
берёт метод у объекта. Это тот же приём, что `pick_ctl`/`settings_view` в контексте.

### Сброс состояния

`Seats` создаётся один раз на `Game`, но `init_seats` сбрасывает `mode`/`who`/`open`/`opt`/`focus`/
`captain` теми же присваиваниями, что раньше писались в `Game.__dict__`, — общая фикстура `game`
не получит состояния от прошлого теста. `Away` состояния не накапливает; `net_session.toast`
сбрасывается там же, где и раньше (`start`, `leave_net`, `enter_net`, тесты).

### Тесты и сторож

Тесты мест читают `game.seat_ctl.mode/who/captain/...`, тесты меню — `game.away.disconnect()`.
`test_movie` больше не прячет `captain`/`seat_who`/`seat_mode` в `game.__dict__` (их там нет), а
проверяет, что ролик рисуется при стартовом состоянии. Новый `tests/test_client_objects.py`
сторожит: в MRO `Game` нет `SeatsMixin`/`AwayMixin`; `game.away`/`game.seat_ctl` — экземпляры
`Away`/`Seats`; у объектов нет ссылки обратно на `Game` в полях (переданы владельцы и колбэк).

## Risks / Trade-offs

- [Колбэки `Away` захвачены на `Game.__init__`] → `monkeypatch.setattr(game, "lobby_frame", …)` после
  создания объекта не подменит его внутри `Away`; в тестах такой подмены нет, а порядок вызовов не
  меняется. Если понадобится — передадим провайдер действий, а не пять функций.
- [Пропущенный вызов старого имени] → `AttributeError` при первом же тесте/кадре; pyflakes ловит
  неиспользуемые импорты, быстрый набор — экраны.
- [Состояние мест осталось в `Game.__dict__` у старых экземпляров] → `init_seats` пишет только в
  объект; тест-сторож проверяет, что `seat_*`/`captain` не появляются в `Game.__dict__`.
- [Порядок рисования мест/уведомлений] → код рисования переносится дословно, `ui.hit` вызывается в
  том же порядке; `hits` открытого списка по-прежнему очищается в `draw_seat_dropdown`.
- [Браузер] → в `Away` нет потоков и блокирующих ожиданий; `show_frame` остаётся синхронным.

## Migration Plan

1. Создать `Seats`, перевести `Game`/экраны/`ScreenContext`/тесты мест; быстрый набор.
2. Создать `Away`, перевести `Game`/вызовы/`ScreenContext`/тесты меню; быстрый набор.
3. Добавить сторож объектов, pyflakes, отпечаток, полный прогон.
4. Обновить план (доска, метрики, Refinement), A11 и очередь; отчёт пользователю.
5. Откат — revert правок; данные и форматы не меняются, миграция не нужна.
