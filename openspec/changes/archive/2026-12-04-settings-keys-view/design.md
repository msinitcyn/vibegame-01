# Design

## Context

`draw_settings`/`settings_key` и `draw_keys`/`keys_key` пока в `Game`, но их состояние можно вынести
до перевода логики: так экранный модуль получит готовый объект, а не десяток полей `Game`.

## Decisions

### `SettingsView`

`main_rows` и `advanced_rows` — списки строк; `page` выбирает, какой из них вернёт `rows`; `back` и
`index` — как раньше. `Game.settings_rows` — свойство: геттер `view.rows`, сеттер пишет в
`main_rows`/`advanced_rows` по текущей странице (тесты присваивают `settings_page, settings_rows = …`).

### `KeysView`

`tab`, `col`, `row`, `wait`, `msg` — всё состояние экрана клавиш. `Game.keys_tab` раньше брался через
`getattr(self, "keys_tab", "hotseat")`; теперь у `KeysView.tab` есть значение по умолчанию.

### Что остаётся

`Game` — 12 свойств-адаптеров; `settings_rows` сложнее остальных (динамическая таблица). Экраны
`draw_settings`/`settings_key`/`draw_keys`/`keys_key` не меняются.

## Risks

- **`settings_rows` — свойство с сеттером:** порядок `settings_page, settings_rows = …` важен; тест
  проверяет обе страницы.
- **`Game` вырос на адаптеры** (+22 строки); уменьшение — после перевода самих экранов.
- **Поведение не менялось**, но ручная проверка страниц настроек и экрана клавиш — за пользователем.
