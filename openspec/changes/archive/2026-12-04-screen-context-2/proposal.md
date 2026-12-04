# Proposal

## Why

`crash_ask` уже на `ScreenContext`. Следующая группа — `lang_pick` и `update`: у них мало общего
состояния, но `lang_pick` держит выбор языка на `Game`, а `update` рисует апдейтер. Переводим оба
одним изменением, чтобы не плодить шаги.

## What Changes

- `duel/screen_lang_pick.py`: `LangPick` (индекс, куда вернуться, нужен ли ролик) и
  `draw`/`key`/`choose`; `Game.lang_pick`, делегаты `open_lang_pick`/`lang_order`/`choose_lang`/
  `lang_pick_key`/`draw_lang_pick`.
- `duel/screen_update.py`: `draw`/`key`; `Game.draw_update`/`update_key` — делегаты; `update_frame`
  (установка) остаётся в `Game`.
- `ScreenContext`: делегаты `apply_keys`/`start_intro` (пока в `Game`).
- Тестов не добавляем: `test_first_start`, `test_update`, `test_mouse_ui` уже проверяют поведение
  через делегаты.

## Capabilities

### Modified Capabilities

- `client`: `lang_pick` и `update` получают `ScreenContext`; выбор языка — в `LangPick`. Вид и
  поведение MUST NOT меняться.

## Impact

- Новые `duel/screen_lang_pick.py`, `duel/screen_update.py`; правки `duel/game.py`,
  `duel/client_menus.py`, `duel/screens_menus.py`, `duel/screen_context.py`.
- `PROTO`, снимок и правила не затрагиваются.
