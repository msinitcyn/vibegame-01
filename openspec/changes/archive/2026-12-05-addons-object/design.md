# Design

## Context

См. `proposal.md` — Why. После A11-2b `Game` держит `seat_ctl`/`away`/`admin`/`recent`, но
`AddonsMixin` остаётся примесью: 19 экранных методов и их состояние пишутся в `Game.__dict__`, а
зависимости берутся через `self`. Миксин — лист: его состояние читают только его же экраны, тесты и
ввод/колесо. Ограничения те же: зелёный отпечаток, неизменный `PROTO`, общая фикстура `game`,
браузерный цикл без потоков и неизменный API аддонов.

## Goals / Non-Goals

**Goals:**

- Убрать `AddonsMixin` из MRO `Game`; держать `game.addon_screens`.
- Перенести состояние списка аддонов и экрана аддона в объект.
- Сделать зависимости конструкторами; `ScreenContext` отдаёт объект.
- Сохранить таблицу экранов: четыре тонких делегата на `Game`.
- Не менять поведение, вид, API аддонов, форматы, `PROTO` и баланс.

**Non-Goals:**

- Не менять менеджер аддонов (`duel/addons.py`), встроенные аддоны и их API.
- Не менять механизм таблицы экранов (`Screen.draw`/`key` — строки) — это A12.
- Не переносить остальные миксины (Chat/Lobby/NetClient/Menus/Input) — следующие части A11-2.
- Не чистить мёртвые методы и белый список контекста целиком — A13-3.

## Decisions

### `AddonScreens` — объект экранов аддонов

Класс остаётся в `duel/client_addons.py`. Конструктор:

```python
AddonScreens(app, ui, screen_stack, addons, on_key, ui_mouse)
```

- `app` — окно и шрифты (`screen`, `big`, `small`, `tiny`, `tiny_text`);
- `ui` — `hit`, `wrap`, `back_button`;
- `screen_stack` — имя текущего экрана и `replace` (вместо `Game.state`);
- `addons()` — колбэк: тесты подменяют `game.addons` после создания `Game`, поэтому менеджер читается
  каждый раз, а не захватывается значением;
- `on_key(sc)` — переходы экранов по синтетической клавише из щелчка (как раньше `self.on_key`);
- `ui_mouse()` — курсор в меню (меняется в `on_mouse_move`; колбэк, а не значение).

Методы: `open`, `list_rows`, `key_list`, `draw_list`, `open_item`, `build`, `selectable`, `current`,
`fire`, `text_click`, `text_drag`, `selection_text`, `copy`, `key_item`, `text`, `wheel`, `click`,
`label`, `draw_item`, `mono`. `@screen_method` не нужен: объект и так получает контекст экрана, а
`state` — `screen_stack.name`/`replace`.

Состояние — поля объекта (было в `Game.__dict__`):

| Было | Стало |
|---|---|
| `addons_index` | `list_index` |
| `addon_rows` | `rows` |
| `addon_screen` | `screen` |
| `addon_index` | `index` |
| `addon_scroll` | `scroll` |
| `addon_sel` | `sel` |
| `addon_sel_anchor` | `sel_anchor` |
| `addon_drag` | `drag` |
| `addon_text_box` | `text_box` |
| `addon_notice_until` | `notice_until` |
| `addon_notice_text` | `notice` |
| `memo["_addon_mono"]` | `_mono` |

Порядок строк, `ui.hit`, `pygame.display.flip`, тексты, `ROW_H`/`TEXT_LINE` и порядок вызовов
переносятся дословно.

### Проводка и таблица экранов

`Game.__init__` создаёт `self.addon_screens` после `self.ui` и менеджера аддонов. Таблица экранов
по-прежнему зовёт методы `Game` по строке, поэтому остаются четыре тонких делегата:

```python
draw_addons() → self.addon_screens.draw_list()
addons_key(sc) → self.addon_screens.key_list(sc)
draw_addon() → self.addon_screens.draw_item()
addon_key(sc) → self.addon_screens.key_item(sc)
```

Остальные методы наружу — через `game.addon_screens.*`.

### `ScreenContext`

Добавляется свойство `addon_screens`; `ctx.open_addons()` зовёт `game.addon_screens.open()`.
Пересылки `addon_drag`/`addon_index`/… и `mono` убираются: их владелец — объект, а экранных модулей,
которые читали бы эти имена через контекст, нет. Свойство `ctx.addons` (менеджер) остаётся — его
проверяет экран настроек.

### Ввод, колесо и мышь

- `client_input.on_text` → `self.addon_screens.text(text)`;
- `client_input.on_mouse_move` → `self.addon_screens.drag` и `self.addon_screens.text_drag(pos)`;
- `client_input.on_mouse_up` → `self.addon_screens.drag = False`;
- `game.on_event` (колесо на экране `addon`) → `self.addon_screens.wheel(e.y)`.

Порядок проверок и условия те же: экран `addon` проверяется по `self.state` (`screen_stack.name`).

### Сброс состояния

`open()` сбрасывает `list_index` и `rows`, `open_item()` — состояние экрана аддона, как раньше
сбрасывали `open_addons`/`open_addon_screen`. Общая фикстура `game` не получит состояния прошлого
теста; сторож проверяет, что старых имён нет в `Game.__dict__`.

### Тесты и сторож

`tests/test_addons.py` переводится на `game.addon_screens.*`; `tests/test_client_objects.py`
дополнительно проверяет отсутствие `AddonsMixin` в MRO, экземпляр объекта, отсутствие его состояния
в `Game.__dict__` и доступность через контекст. `duel/addons.py` и его тестовые сценарии не меняются.

## Risks / Trade-offs

- [Колбэки `addons()`/`on_key`/`ui_mouse()` захвачены на `Game.__init__`] → подмена атрибутов
  `game.addons` работает (менеджер читается колбэком), подмена `game.on_key`/`game.ui_mouse` — нет;
  в тестах такой подмены нет. Если понадобится — передадим провайдер.
- [Таблица экранов всё ещё ждёт методы `Game`] → четыре тонких делегата; их снимет A12.
- [Экран аддона хранит живые виджеты] → объект живёт столько же, сколько `Game`; состояние
  сбрасывается в `open_item`, как раньше.
- [Порядок `ui.hit` и отрисовки] → код переносится дословно, порядок не меняется.
- [Браузер] → в объекте нет потоков и блокирующих ожиданий; на WEB аддонов нет, как и раньше.

## Migration Plan

1. Создать `AddonScreens`, перевести `Game`/`ScreenContext`/ввод/колесо; быстрый набор.
2. Перевести `tests/test_addons.py`, расширить сторож; быстрый набор.
3. pyflakes, отпечаток, полный прогон.
4. Обновить план (доска, метрики, Refinement), A11 и очередь; отчёт пользователю.
5. Откат — revert правок; данные и форматы не меняются.
