# Design

## Context

`lang_pick` рисует три кнопки и хранит `lang_index`/`lang_back`/`lang_then_intro` на `Game`;
`update` рисует `Updater` и обрабатывает Esc/Enter. Оба — простые экраны без больших зависимостей.

## Decisions

### `LangPick` — состояние выбора языка

`duel/screen_lang_pick.py`: `LangPick` с `index`, `back`, `then_intro`, `LANG_ORDER`, `order()`,
`open()`; `draw(ctx, state)`, `key(ctx, state, sc)`, `choose(ctx, state, code)`. `Game` создаёт
`self.lang_pick` и оставляет делегаты; `open_lang_pick` только зовёт `open` и ставит `state`.
`choose` пишет в `ctx.app.settings`, зовёт `ctx.apply_keys()`/`ctx.start_intro()` и
`ctx.screen_stack.replace(state.back)`.

### `update` — апдейтер передаёт делегат

`duel/screen_update.py`: `draw(ctx, u)`, `key(ctx, u, sc)`. `Game.draw_update` передаёт
`self.context` и `self.updater`; `Game.update_key` — тоже. `update_frame` (установка, `pygame.quit`,
перезапуск) остаётся в `Game`: это жизненный цикл приложения, не экран.

### Что осталось

`hit`/`button`/`wrap` всё ещё в `Game` через делегаты контекста; `ctx.game` — временно. Следующие
группы: настройки/клавиши, повторы/недавние, лобби/сеть, выбор героев.

## Risks

- **`lang_index`/`lang_back`/`lang_then_intro` исчезли с `Game`** — тесты и внешний код их не читали;
  `game.lang_order()` сохранён делегатом.
- **`update_frame` остался в `Game`** — при следующем шаге перенести вместе с `Updater` в `App`.
- **Поведение экранов не менялось**, но ручная проверка выбора языка и обновления — за пользователем.
