# Design

## Context

См. `proposal.md` — Why. Сторож `tests/test_ui_frames.py` уже фиксирует 5 кадров. `ScreensMixin`
содержал 46 методов и 1058 строк; `ScreenContext` уже отдаёт экранам `app/session/...`, часть
полей и делегатов. Нужно перенести код без изменения вызовов и порядка `ui.hit`.

## Goals / Non-Goals

**Goals:**

- `screens.py` < 400 (получилось 150), код кадра — в `duel/ui/play.py`.
- `PlayUI` работает от `ScreenContext`, не от `Game`.
- Хеши кадров те же; тесты и таблица экранов без переписывания.

**Non-Goals:**

- Не менять `render.py` (чистые функции поля) и `range_overlay.py`.
- Не дробить `play.py` на `hud/shop/previews` в этом шаге: один модуль проще сверить по хешам.
- Не трогать `MenuScreensMixin`/`NetScreensMixin` — это A11 close/A12.

## Decisions

### `PlayUI` и `ScreenContext`

`duel/ui/play.py` — `class PlayUI: __init__(ctx)`, `__getattr__`/`__setattr__` пересылают
неизвестные имена в `ScreenContext`. Поэтому тела методов перенесены дословно: `self.app`,
`self.session`, `self.ui.hit`, `self.ensure_layout` работают как раньше, но `self` — `PlayUI`.

`ScreenContext` получил свойства/методы, которых не хватало отрисовке: `layout`, `shop_hover`,
`mouse_pos`, `mouse_captured`, `key_names`, `item_hover`, `drag_item`, `pause_index`,
`_big_field`, `_field_bg`, `_scene_field`, `armed_slot`, `countdown_left`, `mouse_button_side`,
`my_pids`, `net_match`, `pad_of`, `pause_rows`, `pause_select`, `pick_field_candidates`,
`pid_layout`, `pointer`, `reach_for`, `replay_banner`, `shake_offset`, `side_color`, `side_hero`,
`ensure_layout`. Это тонкие пересылки к `Game`, как остальные делегаты B3c.

### `ScreensMixin` — обёртки

`screens.py` (150 строк) оставляет `ScreensMixin(MenuScreensMixin, NetScreensMixin)` с
однострочными обёртками: `return PlayUI(self.context).<method>(*args, **kwargs)`. Внутри
`PlayUI.draw` вызывает свои методы, поэтому один объект на кадр; внешние точечные вызовы создают
`PlayUI` на вызов.

### Совместимость тестов

`test_team_net` патчил `duel.screens.draw_icon`; символ теперь в `duel.ui.play` — тест обновлён.
`Game.__init__` инициализирует `pick_spell = {}`, чтобы экран выбора героев в изоляции не падал
на `ScreenContext.pick_spell`.

## Risks / Trade-offs

- [`PlayUI` пересылает неизвестные имена в контекст] → ошибка имени будет явной
  `AttributeError`; контекст остаётся единственным мостиком к `Game`.
- [Один `play.py` на 1067 строк] → меньше модулей; при желании делится на hud/shop/previews без
  изменения хешей.
- [Хеши зависят от окружения] → сторож уже принят; сцена магазина держится на layout.
- [Патчи тестов по старым модулям] → обновлены; скрытые патчи по `duel.screens` нужно
  перенаправить в `duel.ui.play`.

## Migration Plan

1. Создать `PlayUI`, перенести методы, обернуть `ScreensMixin`; добавить делегаты контекста.
2. Прогнать `test_ui_frames`, затем точечные тесты, pyflakes, полный прогон.
3. Документы/план, архив; `build_web` — при закрытии A11.
