# Proposal

## Why

Экраны «Повторы» и «Последние игры» всё ещё живут методами `Game` (`draw_replays`, `replays_key`,
`replay_click`, `draw_recent`, `recent_key`, `recent_click`, `recent_wheel`) и читают десятки полей
`Game` напрямую. Это последний крупный остаток B3c перед лобби/сетью и выбором героев.

## What Changes

- `duel/screen_replays.py`: `draw(ctx)`, `draw_row(ctx, r, rect, sel)`, `key(ctx, sc)`, `click(ctx, i)`
  и хелперы строки повтора (`REPLAY_MODES`, `hero_name`).
- `duel/screen_recent.py`: `draw(ctx)`, `key(ctx, sc)`, `wheel(ctx, dy)`, `click(ctx, i)`,
  `rows(ctx)`, `players(r)`.
- `Game.draw_replays`/`replays_key`/`replay_click`/`draw_replay_row`/`draw_recent`/`recent_key`/
  `recent_click`/`recent_wheel`/`recent_rows`/`recent_players` — тонкие делегаты (тесты и аддоны
  ходят через них).
- `ScreenContext` получает узкие свойства и делегаты состояния повторов/«Последних игр»;
  `ctx.game` заменён приватным `_game` (экраны его не используют).

## Capabilities

### Modified Capabilities

- `client`: «Повторы» и «Последние игры» SHALL рисоваться и обрабатывать ввод через `ScreenContext`.
  Вид, клавиши, порядок строк, ленивое чтение файлов и переходы MUST NOT меняться.

## Impact

- Новые `duel/screen_replays.py`, `duel/screen_recent.py`; правки `duel/client_menus.py`,
  `duel/client_recent.py`, `duel/screens_menus.py`, `duel/screen_context.py`, `duel/game.py`.
- `PROTO`, снимок, команды, повторы и правила не затрагиваются.
