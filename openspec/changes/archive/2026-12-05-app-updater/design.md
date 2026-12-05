# Design

## Context

`Updater` не зависит от pygame и живёт дольше одной партии; его состояние читают меню и экран
обновления. `update_frame` вызывается из главного кадра `Game.frame` и делает `install()`.

## Decisions

### Updater — в App

`App` уже владеет окном, звуком, настройками и шрифтами. `App.__init__` создаёт `Updater`, поэтому
состояние обновления не сбрасывается вместе с партией и не принадлежит правилам.

### update_frame — в App

`App.update_frame(draw)` принимает функцию отрисовки (`Game.draw_update`), потому что `App` не знает
экранов. Логика прежняя: `ready` → `installing` → `draw()` → `install()`; `False` — ошибка,
`True` — выход, не-`None` — рестарт на Linux. `Game.update_frame()` остаётся делегатом для `frame`.

### Совместимость

`Game.updater` — `app_property`, чтобы существующие тесты/меню (`game.updater`) работали; A11-1
уберёт этот адаптер вместе с остальными.

## Risks

- `App` теперь импортирует `Updater`/`restart`; цикла нет (`update.py` не импортирует `app.py`).
- Тест `test_update` подменяет `game.updater` — свойство пишет в `app.updater`; проверено.
- Ручная проверка установки на Linux/Windows — за пользователем (не запускали).

## Migration Plan

Один коммит; откат — revert. Сеть и форматы не затрагиваются.
