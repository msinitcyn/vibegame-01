# Tasks

## 1. Повторы

- [x] 1.1 `screen_replays.py`: `draw`/`draw_row`/`key`/`click`; `Game` — делегаты
- [x] 1.2 Убрать тело `draw_replays`/`replays_key`/`replay_click`/`draw_replay_row` из миксинов

## 2. «Последние игры»

- [x] 2.1 `screen_recent.py`: `draw`/`key`/`wheel`/`click`/`rows`/`players`; общий `draw_row`
- [x] 2.2 `Game` — делегаты; `recent_wheel` из `on_event`

## 3. Контекст

- [x] 3.1 `ScreenContext`: свойства/делегаты повторов и последних игр; `ctx.game` → `_game`

## 4. Проверки

- [x] 4.1 `pytest -q tests/test_replays_menu.py tests/test_recent_games.py tests/test_mouse_ui.py
  tests/test_i18n.py`
- [x] 4.2 `pyflakes main.py duel tests tools` — чисто
- [x] 4.3 Отпечаток правил без пересохранения
- [x] 4.4 Полный `pytest -q` — зелёный
- [x] 4.5 `openspec validate screen-context-replays --strict`

## 5. Документация

- [x] 5.1 Обновить `docs/arch-tasks/B3c.md` и `docs/architecture-plan.md`
- [x] 5.2 Заархивировать изменение; `openspec validate --specs --strict`
