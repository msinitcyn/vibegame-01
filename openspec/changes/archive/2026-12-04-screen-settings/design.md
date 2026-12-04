# Design

## Context

`SettingsView`/`KeysView` уже отделяют состояние. Осталось убрать логику экранов из `Game`, не меняя
их вид и клавиши.

## Decisions

### Настройки — модуль

`screen_settings.draw(ctx, view)` рисует строки текущей страницы, `key` обрабатывает W/S/A/D/Enter/Esc
и действия строк, `click` — половину строки. Действия (`open_keys`, `open_advanced`, `open_replays`,
`close_settings`, `check_updates_now`, `set_language`, `set_name`, `set_replay_dir`) — делегаты
`ScreenContext`; настройки и звук — `ctx.app.settings`/`ctx.app.audio`.

### Клавиши — модуль

`screen_keys` хранит `KEY_ROWS`, `row_kind`, `cols`, `cell`, `save`, `tab_switch`; `draw` рисует
вкладки/ячейки, `key` — навигацию и назначение, `pick` — выбор ячейки/сброс. `open_screen` сбрасывает
`KeysView` и включает действующий набор. `Game.KEY_ROWS` остаётся для тестов.

### Что остаётся

`hit`/`button`/`wrap` — в `Game` через контекст; `Updater`/`update_frame` — в `Game`; `ctx.game` —
временный.

## Risks

- **Большие экраны** (~380 строк) без golden-тестов: поведение покрыто существующими тестами, но
  ручная проверка настроек/клавиш — за пользователем.
- **`ctx` вырос** делегатами действий; это граница, а не перенос логики обратно.
- **`settings_rows`** остаётся динамическим свойством `Game`; модуль читает `view.rows`.

## Migration Plan

Один коммит, откат — revert. Форматы и сеть не затрагиваются.
