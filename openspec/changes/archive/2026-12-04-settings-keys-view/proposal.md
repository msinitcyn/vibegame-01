# Proposal

## Why

Перед переводом экранов «Настройки» и «Клавиши» на `ScreenContext` их состояние надо убрать с
`Game`: `settings_page`/`settings_back`/`settings_index`/`settings_rows`/`main_rows`/`advanced_rows`,
`keys_tab`/`keys_col`/`keys_row`/`keys_wait`/`keys_msg`. Это десять полей, которые пишут ввод и меню.

## What Changes

- `duel/settings_view.py`: `SettingsView` (страница, возврат, строка, две таблицы строк, `rows`) и
  `KeysView` (вкладка, колонка, строка, ожидание, сообщение); `view_property`.
- `Game.settings_view`/`keys_view`; старые имена — свойства-адаптеры; `settings_rows` — динамическое
  свойство над `SettingsView.rows` (сеттер пишет в таблицу текущей страницы).
- Тесты `tests/test_settings_view.py`: значения по умолчанию, адаптеры, переключение страниц.
- Сами экраны пока остаются в `Game`; их перевод на контекст — следующий шаг.

## Capabilities

### Modified Capabilities

- `client`: состояние настроек и клавиш живёт в `SettingsView`/`KeysView`; `Game` отдаёт его через
  адаптеры. Поведение экранов MUST NOT меняться.

## Impact

- Новый `duel/settings_view.py`; правки `duel/game.py`; тест `tests/test_settings_view.py`.
- Экраны, меню, правила и `PROTO` не переписываются.
