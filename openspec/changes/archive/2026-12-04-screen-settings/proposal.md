# Proposal

## Why

Состояние настроек/клавиш уже в `SettingsView`/`KeysView`, но сами экраны
`draw_settings`/`settings_key`/`settings_click` и `draw_keys`/`keys_key` ещё в `Game`. Переводим их
на `ScreenContext`, как `crash_ask`/`lang_pick`/`update`.

## What Changes

- `duel/screen_settings.py`: `draw(ctx, view)`, `key(ctx, view, sc)`, `click(ctx, view, i, rect)`.
- `duel/screen_keys.py`: `open_screen`, `draw`, `key`, `pick` и хелперы вкладок/ячеек/сохранения.
- `Game.draw_settings`/`settings_key`/`settings_click`/`draw_keys`/`keys_key`/`keys_pick`/`open_keys` —
  тонкие делегаты; `KEY_ROWS` остаётся на `Game` для тестов.
- `ScreenContext` получает делегаты действий настроек/клавиш (`back_button`, `open_keys`,
  `open_advanced`, `check_updates_now`, `set_language`, `net_keys_mode`, …).
- Тесты не меняем: `test_i18n`, `test_update`, `test_replays_menu`, `test_keys_volume`,
  `test_mouse_walk`, `test_keys_net` уже ходят через публичные методы `Game`.

## Capabilities

### Modified Capabilities

- `client`: «Настройки» и «Клавиши» получают `ScreenContext`; их состояние — в `SettingsView`/
  `KeysView`. Вид и поведение MUST NOT меняться.

## Impact

- Новые `duel/screen_settings.py`, `duel/screen_keys.py`; правки `duel/game.py`,
  `duel/client_menus.py`, `duel/screens_menus.py`, `duel/screen_context.py`.
- `PROTO`, снимок и правила не затрагиваются.
