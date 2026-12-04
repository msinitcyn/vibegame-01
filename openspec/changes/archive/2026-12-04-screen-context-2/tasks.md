# Tasks

## 1. Код

- [x] 1.1 `screen_lang_pick.py`: `LangPick`, `draw`/`key`/`choose`; `Game.lang_pick` и делегаты
- [x] 1.2 `screen_update.py`: `draw`/`key`; делегаты `Game.draw_update`/`update_key`; `update_frame`
  не тронут
- [x] 1.3 `ScreenContext.apply_keys`/`start_intro`

## 2. Проверки

- [x] 2.1 `pytest -q tests/test_first_start.py tests/test_update.py tests/test_mouse_ui.py
  tests/test_crash_reports.py tests/test_screen_context.py`
- [x] 2.2 `pyflakes main.py duel tests tools` — чисто
- [x] 2.3 Отпечаток правил без пересохранения
- [x] 2.4 Полный `pytest -q` — зелёный
- [x] 2.5 `openspec validate screen-context-2 --strict`

## 3. Документация

- [x] 3.1 Обновить `B3c.md` и `docs/architecture-plan.md`
- [x] 3.2 Заархивировать изменение; `openspec validate --specs --strict`
