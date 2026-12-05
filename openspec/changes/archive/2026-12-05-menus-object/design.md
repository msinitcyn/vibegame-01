# Design

## Context

См. `proposal.md` — Why. `MenusMixin` — 59 методов, 48 зависимостей: меню, настройки, клавиши,
обновление, повторы, справка, язык, локальный выбор героев. Часть состояния уже живёт в объектах
(`Session`, `App`, `SettingsView`, `KeysView`, `LangPick`, `Seats`, `LocalPick`), часть — в
`Game.__dict__` (`menu`, `menu_index`, `help_*`, `replay_*`, `pick_*`, `common_keys`…). Состояние
широко читают другие примеси, экраны и тесты. Ограничения: зелёный отпечаток, `PROTO` не меняется,
общая фикстура `game`, экраны получают `ScreenContext`.

## Goals / Non-Goals

**Goals:**

- Убрать `MenusMixin` из MRO `Game`; держать `game.menus`.
- Перенести поведение и зависимости в объект, сохранить все точки входа.
- Не переписывать экраны и тесты: делегаты `Game` и `ScreenContext` остаются.
- Не менять вид, протокол, снимок/команды/реплеи и баланс.

**Non-Goals:**

- Не переносить состояние меню в объект в этом шаге — это делает закрытие A11 вместе со снятием
  делегатов (см. Risks).
- Не трогать `MenuScreensMixin` (экраны меню), `InputMixin`, `ScreensMixin`.
- Не менять `SettingsView`/`KeysView`/`LangPick`/`LocalPick` и модель `duel/pick/`.

## Decisions

### `MenusContext` и `Menus`

```python
MenusContext(app, session, net_session, play_view, away, admin, seat_ctl, context,
             start, start_movie, start_replay, connect_web, open_join,
             toggle_intro_on_start, human_pids, ensure_layout, draw_update,
             clear_hits, set_mouse_quiet, get_state, set_state)
```

Объекты и действия — явно. Состояние меню объект читает и пишет через `get_state(name)`/
`set_state(name, value)`; `MenusContext.__getattr__/__setattr__` направляют имена из
`STATE_FIELDS` в `Game` (живой доступ, без копии). `STATE_FIELDS`: `menu`, `menu_index`,
`menu_message`, `help_page/index/full/land`, `land_index`, `about_row`, `replay_list/index/
folders/folder_i/back/opened`, `settings_view`, `keys_view`, `lang_pick`, `pick_ctl`,
`pick_hp/bot/spell`, `_test_lineups`, `common_keys`, `controls`, `key_names`, `keys_net`,
`state`, `heroes`, `test_bot`.

`Menus` переносит тела методов дословно: `self.<зависимость>` → `self.ctx.<зависимость>`,
`self.<состояние>` → `self.ctx.<состояние>`. `self.hits = []` → `ctx.clear_hits()`,
`self.mouse_quiet = True` → `ctx.set_mouse_quiet(True)`. `base_menu`/`land_items`/`LAND_COLS`/
`KEY_ROWS` остаются на `Menus`; `Game` получает такие же константы и делегаты для совместимости.

### Порядок создания

`Game.__init__` создаёт `menus` после `admin`/`recent`/`lobby` и до вызова `apply_keys()`: сам
`apply_keys` теперь метод объекта, а `menu`/`settings_view` уже созданы. `menu` инициализируется
после `menus` (`self.menu = self.base_menu()`), остальные поля состояния — как раньше.

### Делегаты и совместимость

На `Game` остаются однострочные делегаты всех 59 методов (`menu_key`, `settings_key`,
`open_pick`, `apply_keys`, …), поэтому таблица экранов, `ScreenContext._forward`,
`_SCREEN_METHODS`, `monkeypatch` в тестах и `game.*` в тестах работают без изменений.
`base_menu`/`land_items` — статические методы, делегаты вызывают `Menus`; `KEY_ROWS`/`LAND_COLS`
копируются как константы.

### Сторож

`tests/test_client_objects.py` проверяет: `MenusMixin` нет в MRO, `game.menus` — экземпляр,
в `vars(game.menus)` нет самого `Game`. Состояние пока остаётся в `Game.__dict__` — это записано
как отклонение, а не как цель шага.

## Risks / Trade-offs

- [Состояние меню остаётся в `Game`] → один источник, но объект не владеет полями; при закрытии
  A11 состояние переносится и `menus` получит свои поля. Пока это осознанный компромисс ради
  зелёных экранов/тестов и меньшего diff.
- [Живой прокси состояния] → `MenusContext` читает `Game` в момент вызова; подмена `game.menu` и
  т. п. видна объекту. Если поле переименуют, ошибка будет явной (`AttributeError`).
- [59 делегатов] → `game.py` растёт; снимаются при закрытии A11.
- [Много методов с `self.context`] → `ScreenContext` остаётся прежним, экраны не переписываются.
- [Чужие коммиты] → master может уйти вперёд (`staff-charges`); мои файлы — `client_menus.py`,
  `game.py`; сверять `git log`/`git status` перед стартом.

## Migration Plan

1. Создать `MenusContext`/`Menus`, перевести `Game`, порядок `apply_keys`/`menu`; быстрый набор.
2. Сторож и проверка меню/настроек/повторов/справки/выбора героев.
3. pyflakes, отпечаток, полный прогон.
4. План (доска, метрики, Refinement), A11, очередь; отчёт.
5. Откат — revert правок; данные и форматы не меняются.
