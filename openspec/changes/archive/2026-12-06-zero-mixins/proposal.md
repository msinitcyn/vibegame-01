# Proposal

## Why

После A11 close 2b у `Game` осталась одна прямая примесь — `ScreenFrames` (кадр экрана по таблице).
A11 требует «без миксинов»; это последняя часть закрытия.

## What Changes

- `ScreenFrames` → `ScreenRouter` в `duel/ui/screen_frame.py` от `ScreenContext`; `screen_frame`,
  `prep_lobby`, `prep_settings`, `prep_join` перенесены.
- `Game` больше не наследует `ScreenFrames` (баз — `object`), держит `screen_router`;
  `Game.frame` зовёт `screen_router.screen_frame`; таблица экранов/тесты по-прежнему зовут
  `prep_*` и `screen_frame` через `Game.__getattr__`.
- `ScreenContext` получил `background_play`/`poll_connecting`/`join_autopick`/`lobby_frame`.
- **A11 закрывается без линейных целей:** `game.py` 1254 при цели ≤400, `duel/` 31 989 при цели
  < 29 515. Решение и причина (рост функционала после A10) записаны в Refinement; отдельный
  слимминг возможен позже.
- Поведение, вид, кадры, `PROTO` и баланс MUST NOT меняться.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: `Game` не наследует примеси; кадр экрана — объект от `ScreenContext`.

## Impact

- Код: `duel/screen_table.py`, новый `duel/ui/screen_frame.py`, `duel/game.py`, `duel/screen_context.py`.
- Тесты: без правок.
- Документы: план, A11, очередь.
