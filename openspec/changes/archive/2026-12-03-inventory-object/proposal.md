# Proposal

## Why

Инвентарь мага размазан по полям `Player` (`items`, `item_counts`, `item_charges`, `queue`, `gear`,
`item_cd`): стопки, перестановка и расход зарядов правятся в нескольких местах, а продажа при гибели
обнуляет их вручную. Один объект-владелец убирает расхождения, не меняя поведение партии.

## What Changes

- Новый `duel/inventory.py`: `Slot(kind, count, charges)` и `Inventory(slots, queue, gear, cooldowns)`
  с `add`, `take`, `swap`, `sell_all`, `tick_cooldowns` и данными для снимка.
- `Player` хранит `inventory`; старые `p.items`, `p.item_counts`, `p.item_charges`, `p.queue`, `p.gear`,
  `p.item_cd` остаются свойствами-адаптерами (чтение и запись) для существующих тестов и UI.
- Правила (`duel/rules/*`, `match.py`), снимок, бот (`brain.py`, `ai_env.py`) и сервер читают инвентарь
  через `Inventory`.
- Новые тесты `tests/test_inventory.py`: стопки, swap с зарядами, расход заряда, очередь при полном
  инвентаре, продажа при гибели, кулдауны.
- **Не меняется:** правила и баланс, формат снимка (`PROTO` не поднимается), старые реплеи,
  `p.casting` остаётся состоянием мага, `gear` — отдельным списком, а не ячейкой.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `artifacts`: добавлено требование «Инвентарь как отдельный объект» — ячейки, очередь, снаряжение и
  кулдауны принадлежат одному владельцу, при этом поведение партии и формат снимка не меняются.

## Impact

- Новый файл: `duel/inventory.py`; тесты: `tests/test_inventory.py`.
- Правки: `duel/entities.py`, `duel/match.py`, `duel/rules/items.py`, `duel/rules/economy.py`,
  `duel/snapshot.py`, `duel/brain.py`, `duel/ai_env.py`, `duel/scene.py`, `duel/room.py`, `duel/lab.py`,
  `duel/testcmd.py`.
- Сеть и реплеи: без изменений (формат снимка и команды те же).
