# Design

## Context

См. `proposal.md`. `ScreenFrames` был последней примесью; его методы — маршрутизация кадра и
подготовки экрана, а не состояние.

## Decisions

- `duel/ui/screen_frame.py:ScreenRouter(ctx)` — тот же прокси к `ScreenContext`, что PlayUI/MenuScreens.
- `Game.frame` вызывает `screen_router.screen_frame`; `prep_*` находятся через `Game.__getattr__`
  (объект `screen_router` в `_OBJECT_ATTRS`).
- `ScreenContext` получает четыре пересылки к `Game` для prep-методов.
- Линейные цели A11 не достигаются: рост `duel/` — это новые фичи после A10, а `game.py`
  содержит ядро; закрываем A11 по архитектурным целям, решение фиксируем в Refinement.

## Risks

- `Game.__getattr__` по-прежнему магия; A13-3 может заменить/сторожить.
- `screen_router` создаётся после `input`, но до первого кадра.
