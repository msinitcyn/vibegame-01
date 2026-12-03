# Tasks

## 1. Объект инвентаря

- [x] 1.1 Добавить `duel/inventory.py`: `Slot` и `Inventory` (add, take, swap, sell_all, снаряжение, кулдауны, данные снимка); проверить `python -c "from duel.inventory import Inventory"` без pygame
- [x] 1.2 Добавить в `tests/test_inventory.py` чистые тесты: стопки, swap со стопками и зарядами, расход заряда, очередь при полном инвентаре, `sell_all`; проверить `pytest -q tests/test_inventory.py`

## 2. Адаптеры Player

- [x] 2.1 Заменить поля `Player` на `inventory` и свойства-адаптеры (`items`, `item_counts`, `item_charges`, `queue`, `gear`, `item_cd`, методы add/take/swap); проверить `pytest -q tests/test_inventory_ui.py tests/test_items.py tests/test_snapshot.py`
- [x] 2.2 Добавить в `tests/test_inventory.py` тесты адаптеров (запись через `p.items[...]`, `p.items = [...]`, `p.item_charges[...]`, `queue`, `gear`); проверить `pytest -q tests/test_inventory.py`

## 3. Перевод правил и потребителей

- [x] 3.1 Перевести `duel/rules/items.py` и `duel/rules/economy.py` на `Inventory`; проверить `pytest -q tests/test_cast.py tests/test_items.py tests/test_water.py tests/test_gear.py tests/test_shops.py`
- [x] 3.2 Перевести `duel/match.py` (swap, sell_out, respawn, summary) на `Inventory`; проверить `pytest -q tests/test_lives.py tests/test_match.py -k "not fingerprint"`
- [x] 3.3 Перевести `duel/snapshot.py`, `duel/brain.py`, `duel/ai_env.py` на `Inventory`; проверить `pytest -q tests/test_snapshot.py tests/test_brain.py tests/test_ai.py`
- [x] 3.4 Перевести остальных читателей (`scene.py`, `room.py`, `lab.py`, `testcmd.py`) и проверить `grep` по старым полям; быстрые тесты затронутого

## 4. Интеграционные тесты и проверки

- [x] 4.1 Добавить в `tests/test_inventory.py` тесты через `Match`: очередь при полном инвентаре, продажа при гибели, кулдаун по виду артефакта; проверить `pytest -q tests/test_inventory.py`
- [x] 4.2 Проверить отпечаток правил без пересохранения: `pytest -q tests/test_match.py -k fingerprint`
- [x] 4.3 Проверить `pyflakes main.py duel tests tools` — чисто
- [x] 4.4 Запустить полный `pytest -q` — зелёный

## 5. Документация и refinement

- [x] 5.1 Обновить `docs/architecture-plan.md`: доска, метрики, refinement A2; проверить `openspec validate inventory-object --strict`
- [x] 5.2 Заархивировать изменение и проверить `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение после проверок (скилл openspec-archive-change).
- Сообщить пользователю, что проверить руками (инвентарь в 1×1/2×2, drag-and-drop, смерть с продажей).
