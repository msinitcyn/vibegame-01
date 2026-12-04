# Proposal

## Why

Экраны по-прежнему читают весь `Game`. Начать `B3c` с инфраструктуры и одного простого экрана:
`ScreenContext` с `session`/`app`/`net_session`/`play_view`/`screen_stack` и перевод `crash_ask`,
у которого нет собственного состояния.

## What Changes

- Новый `duel/screen_context.py`: `ScreenContext` и `screen_context(game)`; узкие делегаты
  `hit`/`hovered`/`button`/`wrap` (пока живут в `Game`), `game` — временно для старых хелперов.
- `Game.context` — свойство, собирающее контекст.
- `duel/screen_crash_ask.py`: `draw(ctx)`, `key(ctx, sc)`, `answer(ctx, yes)` — логика экрана
  «Отправлять отчёты о падениях?» вынесена из `Game`.
- `Game.draw_crash_ask`, `Game.crash_ask_key`, `Game.crash_answer` — тонкие делегаты; таблица
  экранов и поведение не меняются.
- Тесты `tests/test_screen_context.py`: контекст, делегаты, отрисовка и ответ.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: экран получает `ScreenContext`, а не весь `Game`; первый переведённый экран — `crash_ask`.
  Вид, переходы и поведение MUST NOT меняться.

## Impact

- Новые файлы `duel/screen_context.py`, `duel/screen_crash_ask.py`; правки `duel/game.py`,
  `duel/screens_menus.py`, `duel/client_menus.py`; тест `tests/test_screen_context.py`.
- Остальные экраны не тронуты; `PROTO`, снимок и правила не затрагиваются.
