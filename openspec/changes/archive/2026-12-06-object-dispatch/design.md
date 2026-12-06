# Design

## Context

См. `proposal.md`. Снятие делегатов уменьшает `game.py`, но сохраняет старые имена для тестов и
таблицы экранов.

## Decisions

`Game.__getattr__`:

1. `_REMOVED_ADAPTERS` → `AttributeError` (старые адаптеры не находятся).
2. `draw_recent`/`recent_key` → обёртки с `self.context`.
3. `_ALIASES` — имена, отличающиеся от методов объекта (`draw_admin`, `net_frame`, `my_ready`, …).
4. `screen_methods(self, name)` — экранные модули.
5. `_OBJECT_ATTRS` — `hasattr(type(obj), name)`, чтобы не поймать колбэк-атрибут (`AddonScreens.on_key`
   иначе рекурсия).
6. Иначе `AttributeError`.

В `__init__` все колбэки, которые могут понадобиться до создания объекта, — лямбды (Away/Chat/
NetClient/Admin/Recent); иначе создание падает на `__getattr__`.

## Risks

- Динамический поиск скрывает опечатки; `AttributeError` в конце.
- `hasattr(type(obj), name)` — только методы класса, не поля-колбэки.
- Метрики цели A11 не достигнуты; это отдельное решение.
