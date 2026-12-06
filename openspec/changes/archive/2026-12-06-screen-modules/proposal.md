# Proposal

## Why

После A12-2 `ScreensMixin` вёл делегаты к `PlayUI`, но `MenuScreensMixin`/`NetScreensMixin` всё
ещё были примесями `Game`, а `screens.py` держал обёртки. A11 close требует экраны-модули без
примесей.

## What Changes

- `MenuScreensMixin`/`NetScreensMixin` → классы `MenuScreens`/`NetScreens` в `duel/ui/menus.py` и
  `duel/ui/net.py`, работающие от `ScreenContext`.
- `ScreensMixin` удалён; `Game.__getattr__` ищет экранный метод в `PlayUI`/`MenuScreens`/`NetScreens`
  через `duel/screens.py:screen_methods`.
- Старые `screens_menus.py`/`screens_net.py` — тонкие реэкспорты для совместимости.
- `Game` наследует только `ScreenFrames` (прямых примесей 1).
- Хеши кадров, поведение, вид, `PROTO` и баланс MUST NOT меняться.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: экранные методы меню/сети живут в модулях от `ScreenContext`; `Game` только
  диспетчеризует по имени.

## Impact

- Код: `duel/screens.py`, `duel/screens_menus.py`, `duel/screens_net.py`, новые `duel/ui/menus.py`,
  `duel/ui/net.py`, `duel/game.py`, `duel/screen_context.py`.
- Тесты: без смысловых правок; `test_ui_frames` — эталон.
- Документы: план, A11, очередь.
