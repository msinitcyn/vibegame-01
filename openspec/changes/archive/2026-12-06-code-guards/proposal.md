# Proposal

## Why

A13-3: после переделки выбора героев и A11/A12 часть имён `ScreenContext` и ключей `en.json`
могла устареть; мёртвые методы никто не ловил. Нужны сторожа, чтобы расхождение находил тест.

## What Changes

- `tests/test_screen_context_guard.py`: каждый `_SCREEN_METHODS` резолвится на живом `Game`;
  `_forward` — существует или в списке «заводится позже» с причиной; статические методы — резолвятся.
- `tools/check_lang.py` + тест: ключи `en.json`, которые нигде не читаются; `ru.json`/`fi.json` не трогаем.
- Удалены 65 мёртвых ключей `en.json`; `test_i18n` больше не требует равенства наборов (в ru/fi старые
  переводы допустимы).
- `tools/dead_methods.py` + тест: методы `duel/`, имя которых встречается только в определении;
  динамические (`draw_*`, `prep_*`, `use_*`, обработчики) и API аддонов исключены.
- Удалены очевидно мёртвые: `Menus.choose_lang/crash_answer`, `Seats.side_device`,
  `Player.swap_slots`, `CombatRules.lasso_target`, `MobsRules.free_mob_spot`,
  `Pointer.screen_rect_to_field`.
- Поведение, `PROTO`, баланс MUST NOT меняться.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `tooling`: сторожа `ScreenContext`, ключей `en.json` и мёртвых методов.

## Impact

- Тесты: `test_screen_context_guard.py`, `test_dead_methods.py`, `test_i18n.py`.
- Инструменты: `tools/check_lang.py`, `tools/dead_methods.py`.
- Данные: `assets/lang/en.json` (только en).
