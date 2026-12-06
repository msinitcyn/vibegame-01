# Design

## Context

См. `proposal.md`. Сторож появился в A11-1, чтобы ловить `game.replay = ...` после удаления
свойств-адаптеров. К A11-2 все адаптеры удалены, состояние — у `Session`/`App`/`NetSession`/
`PlayView` и объектов (`seats`, `away`, `admin`, `recent`, `addon_screens`, `chat`, `net_client`,
`lobby`, `menus`, `input`).

## Decisions

- Удалить метод `Game.__setattr__` целиком. Обычное присваивание снова работает как в Python.
- `_OWNER_FIELDS`/`_VIEW_FIELDS`/`_REMOVED_ADAPTERS`/`_FACADE_NAMES` оставить: тест
  `test_game_has_no_removed_adapters` проверяет, что таких свойств нет, а
  `test_duel_code_does_not_use_facade_or_removed_names` — что код их не читает.
- Удалить `test_removed_name_assignment_raises_with_owner_hint` (он проверял сторож).
- Риск: код, который писал в старое имя, теперь молча заведёт поле на `Game`. Такого кода нет:
  сторож был переходным, `duel/` и тесты переведены на владельцев/объекты.

## Risks / Trade-offs

- [Молчаливое второе поле] → остаётся риск для будущего кода; тесты на отсутствие адаптеров и
  карта атрибутов (`tools/attr_map.py`) помогают. Это цена закрытия A11.
