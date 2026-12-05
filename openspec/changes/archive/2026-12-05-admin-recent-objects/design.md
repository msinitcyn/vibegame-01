# Design

## Context

См. `proposal.md` — Why. После A11-2a `Game` держит `seat_ctl`/`away`, но `AdminMixin` и
`RecentMixin` остаются примесями: их состояние пишется в `Game.__dict__`, а зависимости (лобби,
уведомления, меню, повтор) берутся через `self`. Оба миксина — листья: их состояние не делят другие
миксины, кроме чтения экранами. Ограничения те же: зелёный отпечаток, неизменный `PROTO`, общая
фикстура `game` и браузерный цикл без потоков.

## Goals / Non-Goals

**Goals:**

- Убрать `AdminMixin`/`RecentMixin` из MRO `Game`; держать `game.admin` и `game.recent`.
- Перенести состояние админ-меню и «Последних игр» в объекты.
- Сделать зависимости конструкторами; `ScreenContext` отдаёт объекты и делегирует их состояние.
- Сохранить таблицу экранов: четыре тонких делегата на `Game` вместо десяти `screen_method`.
- Не менять поведение, вид, форматы, `PROTO` и баланс.

**Non-Goals:**

- Не менять механизм таблицы экранов (`Screen.draw`/`key` — строки) — это A12.
- Не переносить остальные миксины (Addons/Chat/Lobby/NetClient/Menus/Input) — следующие части A11-2.
- Не чистить мёртвые методы (`side_device`, `recent_click`) — A13-3.

## Decisions

### `Admin` — состояние и экран админ-меню

Класс остаётся в `duel/client_admin.py`. Конструктор:

```python
Admin(net_session, app, ui, screen_stack, away, account_admin, notify, sync_menu)
```

- `account_admin()` — вошёл ли админ (поле `Game` меняется после ответа сервера, поэтому колбэк, а не
  значение);
- `notify(text)` — уведомление лобби (пока `LobbyMixin`);
- `sync_menu()` — пересобрать меню после Esc (пока `MenusMixin`).

Состояние: `list`, `index`, `back`, `uploading`, `notice` — поля объекта (было `admin_list`,
`admin_index`, `admin_back`, `admin_uploading`, `admin_notice`). Методы — `open`, `build`, `message`,
`log`, `row`, `upload`, `delete`, `click`, `key`, `draw`; `@screen_method` не нужен: экран и клавиши
зовут объект напрямую, а `state` — `screen_stack.name`/`replace`. Порядок строк, куски base64,
тексты и кнопки переносятся дословно.

### `Recent` — состояние и экран «Последних игр»

Класс остаётся в `duel/client_recent.py`. Конструктор:

```python
Recent(net_session, screen_stack, session, start_replay, notify, server_can,
       account_user, player_name, context)
```

- `session` — чтобы выставить `replay_back = "recent"` перед повтором;
- `start_replay(data)` — запуск повтора (пока `Game`);
- `server_can(feature)` — умеет ли сервер «Последние игры» (пока `LobbyMixin`);
- `account_user()`/`player_name()` — вкладка «мои» (поля `Game` меняются, поэтому колбэки);
- `context()` — `ScreenContext` для общих экранных функций `screen_recent.draw/key` (экран общий,
  переписывать его на объект — A12).

Состояние: `list`, `index`, `mine`, `loading`, `parts` — поля объекта. Методы — `open`, `rows`,
`message`, `watch`, `key`, `wheel`, `click`, `draw`, `players`. `rows` использует чистый
`screen_recent.rows_for(items, mine, names)`, чтобы правило «все/мои» было одно и на экране, и в
`watch`.

### Проводка и таблица экранов

`Game.__init__` создаёт `self.admin`/`self.recent` после `ui`/`away`. Таблица экранов по-прежнему
зовёт методы `Game` по строке, поэтому на `Game` остаются четыре тонких делегата:
`draw_admin()` → `self.admin.draw()`, `admin_key(sc)` → `self.admin.key(sc)`,
`draw_recent()` → `self.recent.draw(self.context)`, `recent_key(sc)` → `self.recent.key(self.context, sc)`.
Остальные методы наружу — через `game.admin.*`/`game.recent.*`.

`ScreenContext` получает свойства `admin`/`recent` и методы `open_admin`/`open_recent` (кнопки
лобби в `screens_net.py`); состояние «Последних игр» (`recent_list`, `recent_index`, `recent_mine`,
`recent_loading`) и `recent_watch` делегируются объекту — экранный модуль `screen_recent.py` не
переписывается.

### Сброс состояния

`Admin`/`Recent` создаются один раз на `Game`; их `open()` сбрасывает поля теми же присваиваниями,
что раньше писались в `Game.__dict__` (список/строка/загрузка/куски). Общая фикстура `game` не
получит состояния от прошлого теста.

### Тесты и сторож

`tests/test_admin_ui.py` и `tests/test_recent_games.py` переводятся на `game.admin.*` /
`game.recent.*`; `tests/test_client_objects.py` дополнительно проверяет отсутствие примесей в MRO,
экземпляры объектов, отсутствие их состояния в `Game.__dict__` и доступность через контекст.

## Risks / Trade-offs

- [Колбэки `Admin`/`Recent` захвачены на `Game.__init__`] → подмена `game.notify`/`server_can`
  после создания объекта не видна внутри; в тестах такой подмены нет. Если понадобится — передадим
  провайдер, а не функции.
- [Таблица экранов всё ещё ждёт методы `Game`] → четыре тонких делегата; их снимет A12 вместе с
  `ScreensMixin`.
- [Состояние админа/«Последних игр» останется в `Game.__dict__` у старых экземпляров] → `open()`
  пишет только в объект; сторож проверяет имена.
- [Куски повтора и порядок `ui.hit`] → код переносится дословно, порядок рисования не меняется.
- [Браузер] → в объектах нет потоков и блокирующих ожиданий.

## Migration Plan

1. Создать `Admin`, перевести `Game`/`ScreenContext`/меню/лобби/экраны/тесты админа; быстрый набор.
2. Создать `Recent`, перевести лобби/события колеса/`screen_recent`/тесты; быстрый набор.
3. Расширить сторож, pyflakes, отпечаток, полный прогон.
4. Обновить план (доска, метрики, Refinement), A11 и очередь; отчёт пользователю.
5. Откат — revert правок; данные и форматы не меняются.
