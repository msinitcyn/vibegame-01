# Tasks

## 1. Пакет `duel/ui`

- [x] 1.1 Добавить `duel/ui/pointer.py`: `Pointer` с `screen_to_field`, `field_to_screen`, `scale`; проверка — `tests/test_ui_layout.py` (round-trip точка → поле → экран, 1×1 и 2×2).
- [x] 1.2 Добавить `duel/ui/layout.py`: `FrameLayout`, `chips_for`, `build_layout`; проверка — `pytest -q tests/test_ui_layout.py` (чистота: два вызова дают одинаковый результат, `Game` не меняется).
- [x] 1.3 Экспортировать API из `duel/ui/__init__.py`; проверка — импорт `duel.ui` без окна и без побочных эффектов (`python -c "import duel.ui"`).

## 2. Геометрия по зонам

- [x] 2.1 Инвентарь 1×1: ячейки из layout вместо `inventory_rects` в draw; проверка — `tests/test_inventory_ui.py` зелёный, координаты те же.
- [x] 2.2 Инвентарь 2×2: ячейки из layout в `draw_team_hud`; проверка — тест 2×2 в `tests/test_ui_layout.py`.
- [x] 2.3 Статус-бар 1×1: снаряжение и значки эффектов из layout, включая масштабирование строк; проверка — `test_hud_has_item_and_status_hits` и новый тест совпадения ширин.
- [x] 2.4 Магазин и карточки выбора героя: строки и карточки из layout; проверка — тесты магазина/выбора героя.
- [x] 2.5 Прямоугольники поля и HUD, якоря подсказок в layout; проверка — `tests/test_ui_layout.py`.

## 3. Кадр и ввод

- [x] 3.1 `Game.draw()` строит layout до отрисовки; `draw_hud()`/`draw_shops()`/`draw_pick_field()` рисуют по нему; проверка — `pytest -q tests/test_game.py tests/test_inventory_ui.py`.
- [x] 3.2 `item_hits`/`status_hits`/`shop_hits`/`pick_field_rects` — свойства-адаптеры над layout; проверка — существующие тесты, читающие эти поля, зелёные.
- [x] 3.3 Ввод и `shop_cursor`/`draw_cursor` используют `Pointer` и layout; проверка — `pytest -q tests/test_inventory_ui.py tests/test_aiming.py tests/test_mouse_walk.py`.
- [x] 3.4 Убрать старые присваивания hit-полей из draw и `Game.__init__`; проверка — `pyflakes` чист, `grep item_hits =` пуст.

## 4. Проверки и документация

- [x] 4.1 `pyflakes main.py duel tests tools` — чисто.
- [x] 4.2 Отпечаток правил: `pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения эталона.
- [x] 4.3 Полный прогон `.venv/bin/python -m pytest -q` — зелёный.
- [x] 4.4 `openspec validate ui-frame-layout --strict` и `openspec validate --specs --strict` — зелёные.
- [x] 4.5 Обновить `docs/architecture-plan.md`: A1 `done`, метрики, refinement-запись; проверить, что `docs/arch-tasks/A2.md` не требует правок.

## Workflow follow-up

- Заархивировать изменение `ui-frame-layout` после зелёных проверок.
- Отчитаться пользователю: что сделать руками (1×1, 2×2, магазин, drag-and-drop, пауза, геймпад, захваченный курсор над статус-баром).
